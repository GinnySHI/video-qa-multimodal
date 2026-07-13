"""Multimodal temporal fusion.

This module deliberately separates two deployment modes:

* :class:`AlignedGatedFusion` is a parameter-free cold-start path. It assumes
  that semantic features already live in a shared vision-language space and
  performs reliability gating plus local temporal attention.
* :class:`MultimodalTemporalFusion` is the trainable research path. It learns
  modality-specific projections, cross-modal attention and a temporal
  Transformer and can be optimized with the losses in ``training.py``.

The separation prevents an untrained random fusion network from silently
degrading production retrieval while still making the architecture trainable.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import torch
from torch import Tensor, nn
from torch.nn import functional as F

MODALITIES: Tuple[str, ...] = ("visual", "audio", "text")


@dataclass
class FusionOutput:
    """Output of a fusion model.

    ``embeddings`` is ``[batch, windows, output_dim]`` and ``gates`` is
    ``[batch, windows, 3]`` in visual/audio/text order.
    """

    embeddings: Tensor
    gates: Tensor
    modality_mask: Tensor
    modality_embeddings: Optional[Tensor] = None


def build_temporal_windows(
    timestamps: Iterable[float], window_size: float
) -> List[Tuple[float, float, float]]:
    """Build stable zero-origin windows covering all non-negative timestamps."""
    if window_size <= 0:
        raise ValueError("window_size must be positive")
    values = [float(t) for t in timestamps]
    if not values:
        return []
    if min(values) < 0:
        raise ValueError("timestamps must be non-negative")

    # Starting at zero keeps window identities stable when a modality is absent
    # at the beginning of a video.
    last_index = int(math.floor(max(values) / window_size))
    return [
        (i * window_size, (i + 1) * window_size, (i + 0.5) * window_size)
        for i in range(last_index + 1)
    ]


def _masked_softmax(logits: Tensor, mask: Tensor, dim: int = -1) -> Tensor:
    """Softmax that returns zero for missing modalities and all-masked rows."""
    masked = logits.masked_fill(~mask, torch.finfo(logits.dtype).min)
    weights = torch.softmax(masked, dim=dim) * mask.to(logits.dtype)
    return weights / weights.sum(dim=dim, keepdim=True).clamp_min(1e-8)


class ModalityProjector(nn.Module):
    """Residual adapter from a pretrained encoder into the shared space.

    A randomly initialized replacement projection discards useful pretrained
    geometry at the start of training.  When dimensions already match, the
    identity path preserves that geometry and a bounded learned residual only
    needs to model cross-modal correction.  Heterogeneous dimensions retain a
    conventional learned skip projection.
    """

    def __init__(self, input_dim: int, hidden_dim: int, output_dim: int, dropout: float):
        super().__init__()
        self.skip = nn.Identity() if input_dim == output_dim else nn.Linear(input_dim, output_dim)
        self.net = nn.Sequential(
            nn.LayerNorm(input_dim),
            nn.Linear(input_dim, hidden_dim),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim, output_dim),
        )
        # tanh(atanh(0.1)) = 0.1: start close to the pretrained feature while
        # allowing the optimizer to strengthen, reverse or suppress the update.
        self.residual_scale = nn.Parameter(torch.tensor(math.atanh(0.1)))

    def forward(self, x: Tensor) -> Tensor:
        return F.normalize(self.skip(x) + self.residual_scale.tanh() * self.net(x), dim=-1)


class MultimodalTemporalFusion(nn.Module):
    """Question-agnostic window encoder for coarse video retrieval.

    The network first projects each encoder into a common space, adds modality
    and continuous-time embeddings, performs cross-modal attention within each
    window, learns reliability gates, and then contextualizes windows with a
    temporal Transformer. The final residual to the local fused representation
    makes optimization stable and preserves fine-grained window evidence.
    """

    def __init__(
        self,
        input_dims: Mapping[str, int],
        output_dim: int = 512,
        hidden_dim: int = 768,
        num_heads: int = 8,
        cross_modal_layers: int = 1,
        temporal_layers: int = 2,
        dropout: float = 0.1,
        use_cross_modal: bool = True,
        use_temporal: bool = True,
        gate_mode: str = "learned",
    ):
        super().__init__()
        missing = set(MODALITIES) - set(input_dims)
        if missing:
            raise ValueError(f"input_dims missing modalities: {sorted(missing)}")
        if output_dim % num_heads:
            raise ValueError("output_dim must be divisible by num_heads")
        if gate_mode not in {"learned", "uniform"}:
            raise ValueError("gate_mode must be 'learned' or 'uniform'")

        self.output_dim = output_dim
        self.use_cross_modal = bool(use_cross_modal)
        self.use_temporal = bool(use_temporal)
        self.gate_mode = gate_mode
        self.projectors = nn.ModuleDict(
            {
                name: ModalityProjector(input_dims[name], hidden_dim, output_dim, dropout)
                for name in MODALITIES
            }
        )
        self.modality_embedding = nn.Parameter(torch.empty(len(MODALITIES), output_dim))
        nn.init.normal_(self.modality_embedding, std=0.02)

        cross_layer = nn.TransformerEncoderLayer(
            d_model=output_dim,
            nhead=num_heads,
            dim_feedforward=hidden_dim,
            dropout=dropout,
            activation="gelu",
            batch_first=True,
            norm_first=True,
        )
        self.cross_modal_encoder = nn.TransformerEncoder(cross_layer, cross_modal_layers)

        # Quality features: log token count, within-window consistency and a
        # caller-provided confidence signal (ASR confidence, frame quality, ...).
        self.gate_network = nn.Sequential(
            nn.Linear(output_dim + 3, hidden_dim // 2),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim // 2, 1),
        )

        temporal_layer = nn.TransformerEncoderLayer(
            d_model=output_dim,
            nhead=num_heads,
            dim_feedforward=hidden_dim,
            dropout=dropout,
            activation="gelu",
            batch_first=True,
            norm_first=True,
        )
        self.temporal_encoder = nn.TransformerEncoder(temporal_layer, temporal_layers)
        self.output_norm = nn.LayerNorm(output_dim)
        # Keep a learnable but non-zero contribution from the actual
        # cross-modal/temporal path.  Without the floor, optimization can drive
        # this residual to zero and silently turn the "full" model into the
        # pretrained mean baseline.
        initial_probability = (0.10 - 0.02) / 0.98
        self.fusion_residual_logit = nn.Parameter(
            torch.tensor(math.log(initial_probability / (1.0 - initial_probability)))
        )

    @staticmethod
    def _time_encoding(times: Tensor, dim: int) -> Tensor:
        """Continuous sinusoidal encoding for timestamps in seconds."""
        half = dim // 2
        frequencies = torch.exp(
            torch.arange(half, device=times.device, dtype=times.dtype)
            * (-math.log(10_000.0) / max(half - 1, 1))
        )
        angles = times.unsqueeze(-1) * frequencies
        encoded = torch.cat((angles.sin(), angles.cos()), dim=-1)
        if encoded.shape[-1] < dim:
            encoded = F.pad(encoded, (0, dim - encoded.shape[-1]))
        return encoded

    def forward(
        self,
        features: Mapping[str, Tensor],
        modality_mask: Tensor,
        timestamps: Tensor,
        quality: Optional[Tensor] = None,
    ) -> FusionOutput:
        """Fuse batched per-window features.

        Args:
            features: tensors ``[batch, windows, input_dim]`` for each modality.
            modality_mask: boolean tensor ``[batch, windows, 3]``.
            timestamps: window centers ``[batch, windows]`` in seconds.
            quality: optional ``[batch, windows, 3, 3]`` quality statistics.
        """
        if modality_mask.dtype != torch.bool:
            modality_mask = modality_mask.bool()
        batch, windows, modalities = modality_mask.shape
        if modalities != len(MODALITIES):
            raise ValueError("modality_mask last dimension must be 3")
        if not modality_mask.any(dim=-1).all():
            raise ValueError("each window must contain at least one modality")

        projected = torch.stack(
            [self.projectors[name](features[name]) for name in MODALITIES], dim=2
        )
        available = modality_mask.to(projected.dtype)
        uniform_gates = available / available.sum(dim=-1, keepdim=True).clamp_min(1.0)
        pretrained_residual = (projected * uniform_gates.unsqueeze(-1)).sum(dim=2)
        time_encoding = self._time_encoding(timestamps, self.output_dim).unsqueeze(2)
        tokens = projected + self.modality_embedding.view(1, 1, 3, -1) + time_encoding

        flat_tokens = tokens.reshape(batch * windows, 3, self.output_dim)
        flat_mask = modality_mask.reshape(batch * windows, 3)
        if self.use_cross_modal:
            encoded = self.cross_modal_encoder(flat_tokens, src_key_padding_mask=~flat_mask)
        else:
            encoded = flat_tokens
        encoded = encoded.reshape(batch, windows, 3, self.output_dim)

        if quality is None:
            quality = torch.zeros(batch, windows, 3, 3, device=encoded.device, dtype=encoded.dtype)
        if self.gate_mode == "learned":
            gate_inputs = torch.cat((encoded, quality), dim=-1)
            gate_logits = self.gate_network(gate_inputs).squeeze(-1)
            gates = _masked_softmax(gate_logits, modality_mask)
        else:
            available = modality_mask.to(encoded.dtype)
            gates = available / available.sum(dim=-1, keepdim=True).clamp_min(1.0)
        local_fused = (encoded * gates.unsqueeze(-1)).sum(dim=2)

        if self.use_temporal:
            contextual = self.temporal_encoder(
                local_fused + self._time_encoding(timestamps, self.output_dim)
            )
        else:
            contextual = torch.zeros_like(local_fused)
        learned_update = self.output_norm(local_fused + contextual)
        fusion_update_scale = 0.02 + 0.98 * self.fusion_residual_logit.sigmoid()
        fused = F.normalize(
            pretrained_residual + fusion_update_scale * learned_update,
            dim=-1,
        )
        return FusionOutput(fused, gates, modality_mask, encoded)


class AlignedGatedFusion:
    """Parameter-free reliability gating for already aligned embeddings.

    This is not a substitute for training. It is a safe deployment fallback
    that avoids zero padding and never mixes a raw, unaligned acoustic vector
    into the semantic index at full strength.
    """

    def __init__(
        self,
        output_dim: int = 512,
        temporal_radius: int = 1,
        temperature: float = 0.35,
    ):
        self.output_dim = output_dim
        self.temporal_radius = max(0, int(temporal_radius))
        self.temperature = max(float(temperature), 1e-3)

    def _validate(self, embedding: np.ndarray, modality: str) -> np.ndarray:
        array = np.asarray(embedding, dtype=np.float32)
        if array.ndim != 1 or array.shape[0] != self.output_dim:
            raise ValueError(
                f"{modality} embedding must be {self.output_dim}D in cold-start mode; "
                "use the trainable projector for heterogeneous dimensions"
            )
        return array / (np.linalg.norm(array) + 1e-8)

    def fuse_window(
        self,
        embeddings: Mapping[str, Optional[np.ndarray]],
        reliability: Mapping[str, float],
    ) -> Tuple[np.ndarray, Dict[str, float]]:
        available: List[str] = []
        vectors: List[np.ndarray] = []
        logits: List[float] = []
        for modality in MODALITIES:
            value = embeddings.get(modality)
            if value is None:
                continue
            available.append(modality)
            vectors.append(self._validate(value, modality))
            score = float(np.clip(reliability.get(modality, 0.5), 1e-4, 1.0))
            logits.append(math.log(score) / self.temperature)
        if not vectors:
            raise ValueError("cannot fuse an empty window")

        logits_array = np.asarray(logits, dtype=np.float32)
        weights_array = np.exp(logits_array - logits_array.max())
        weights_array /= weights_array.sum()
        fused = sum(w * v for w, v in zip(weights_array, vectors))
        fused /= np.linalg.norm(fused) + 1e-8
        weights = {name: 0.0 for name in MODALITIES}
        weights.update({name: float(w) for name, w in zip(available, weights_array)})
        return fused.astype(np.float32), weights

    def contextualize(self, embeddings: Sequence[np.ndarray]) -> List[np.ndarray]:
        """Apply similarity-aware local temporal attention over fused windows."""
        if self.temporal_radius == 0 or len(embeddings) < 2:
            return [np.asarray(x, dtype=np.float32) for x in embeddings]
        matrix = np.stack(embeddings).astype(np.float32)
        output: List[np.ndarray] = []
        for index, query in enumerate(matrix):
            start = max(0, index - self.temporal_radius)
            end = min(len(matrix), index + self.temporal_radius + 1)
            neighbors = matrix[start:end]
            similarity = neighbors @ query
            distance = np.abs(np.arange(start, end) - index)
            logits = similarity / self.temperature - distance
            weights = np.exp(logits - logits.max())
            weights /= weights.sum()
            # Preserve local evidence and add contextual evidence residually.
            contextual = query + (weights[:, None] * neighbors).sum(axis=0)
            contextual /= np.linalg.norm(contextual) + 1e-8
            output.append(contextual.astype(np.float32))
        return output
