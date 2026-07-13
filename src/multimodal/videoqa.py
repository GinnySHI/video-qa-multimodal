"""Benchmark head for training the fusion network on open-ended VideoQA.

The production system remains generative: it retrieves evidence and lets the
configured multimodal LLM write the answer.  Standard datasets such as
MSVD-QA, however, are conventionally evaluated with exact answer accuracy.
This small head makes that evaluation possible without coupling the online
service to a fixed answer vocabulary.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Mapping, Optional, Sequence

import torch
from torch import Tensor, nn
from torch.nn import functional as F

from .fusion import MODALITIES, FusionOutput, MultimodalTemporalFusion


@dataclass
class VideoQAOutput:
    answer_logits: Tensor
    window_embeddings: Tensor
    temporal_attention: Tensor
    gates: Tensor
    modality_mask: Tensor
    question_modality_gates: Tensor


class VideoQABenchmarkModel(nn.Module):
    """Question-conditioned answer classifier around the learned fusion model."""

    def __init__(
        self,
        fusion_config: Mapping[str, object],
        num_answers: int,
        answer_hidden_dim: int = 512,
        allowed_modalities: Sequence[str] = MODALITIES,
        fusion_kind: str = "learned",
        use_question_router: bool = True,
        question_only: bool = False,
        dropout: float = 0.1,
    ) -> None:
        super().__init__()
        if num_answers <= 0:
            raise ValueError("num_answers must be positive")
        invalid = set(allowed_modalities) - set(MODALITIES)
        if invalid:
            raise ValueError(f"unknown modalities: {sorted(invalid)}")
        if fusion_kind not in {"learned", "mean"}:
            raise ValueError("fusion_kind must be 'learned' or 'mean'")

        self.allowed_modalities = tuple(allowed_modalities)
        self.fusion_kind = fusion_kind
        self.use_question_router = bool(use_question_router)
        self.question_only = bool(question_only)
        self.output_dim = int(fusion_config.get("output_dim", 512))
        self.fusion: Optional[MultimodalTemporalFusion]
        if fusion_kind == "learned":
            self.fusion = MultimodalTemporalFusion(**fusion_config)
        else:
            input_dims = fusion_config["input_dims"]
            mismatched = {
                name: int(input_dims[name])
                for name in self.allowed_modalities
                if int(input_dims[name]) != self.output_dim
            }
            if mismatched:
                raise ValueError(
                    "mean fusion requires already aligned dimensions; "
                    f"got {mismatched}, output_dim={self.output_dim}"
                )
            self.fusion = None

        self.question_norm = nn.LayerNorm(self.output_dim)
        self.temporal_logit_scale = nn.Parameter(torch.tensor(math.log(1.0 / 0.07)))
        interaction_dim = self.output_dim * 4
        self.answer_head = nn.Sequential(
            nn.LayerNorm(interaction_dim),
            nn.Linear(interaction_dim, answer_hidden_dim),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(answer_hidden_dim, num_answers),
        )
        if self.use_question_router:
            self.question_router: Optional[nn.Module] = nn.Sequential(
                nn.LayerNorm(interaction_dim),
                nn.Linear(interaction_dim, answer_hidden_dim // 2),
                nn.GELU(),
                nn.Dropout(dropout),
                nn.Linear(answer_hidden_dim // 2, 1),
            )
            self.router_answer_head: Optional[nn.Module] = nn.Sequential(
                nn.LayerNorm(interaction_dim),
                nn.Linear(interaction_dim, answer_hidden_dim),
                nn.GELU(),
                nn.Dropout(dropout),
                nn.Linear(answer_hidden_dim, num_answers),
            )
            nn.init.zeros_(self.router_answer_head[-1].weight)
            nn.init.zeros_(self.router_answer_head[-1].bias)
            self.router_answer_scale = nn.Parameter(torch.tensor(math.atanh(0.1)))
        else:
            self.question_router = None
            self.router_answer_head = None
            self.register_parameter("router_answer_scale", None)

    def _apply_modality_ablation(self, mask: Tensor) -> Tensor:
        allowed = torch.tensor(
            [name in self.allowed_modalities for name in MODALITIES],
            dtype=torch.bool,
            device=mask.device,
        )
        result = mask.bool() & allowed.view(1, 1, -1)
        if not result.any(dim=-1).all():
            raise ValueError("ablation removed every available modality from a window")
        return result

    def _mean_fusion(self, features: Mapping[str, Tensor], mask: Tensor) -> FusionOutput:
        stacked = torch.stack([F.normalize(features[name], dim=-1) for name in MODALITIES], dim=2)
        available = mask.to(stacked.dtype)
        gates = available / available.sum(dim=-1, keepdim=True).clamp_min(1.0)
        fused = F.normalize((stacked * gates.unsqueeze(-1)).sum(dim=2), dim=-1)
        return FusionOutput(fused, gates, mask, stacked)

    def forward(
        self,
        features: Mapping[str, Tensor],
        modality_mask: Tensor,
        timestamps: Tensor,
        question_embeddings: Tensor,
        quality: Optional[Tensor] = None,
    ) -> VideoQAOutput:
        mask = self._apply_modality_ablation(modality_mask)
        if self.fusion is None:
            fusion_output = self._mean_fusion(features, mask)
        else:
            fusion_output = self.fusion(features, mask, timestamps, quality)

        answer_logits, temporal_attention, question_modality_gates = self.classify_windows(
            fusion_output.embeddings,
            question_embeddings,
            fusion_output.modality_embeddings,
            fusion_output.modality_mask,
        )
        return VideoQAOutput(
            answer_logits,
            fusion_output.embeddings,
            temporal_attention,
            fusion_output.gates,
            fusion_output.modality_mask,
            question_modality_gates,
        )

    def classify_windows(
        self,
        window_embeddings: Tensor,
        question_embeddings: Tensor,
        modality_embeddings: Optional[Tensor] = None,
        modality_mask: Optional[Tensor] = None,
    ) -> tuple[Tensor, Tensor, Tensor]:
        """Question-aware temporal selection and late modality routing."""
        question = F.normalize(self.question_norm(question_embeddings), dim=-1)
        logit_scale = self.temporal_logit_scale.exp().clamp(max=100.0)
        if self.question_only:
            temporal_attention = torch.full(
                window_embeddings.shape[:2],
                1.0 / window_embeddings.shape[1],
                device=window_embeddings.device,
                dtype=window_embeddings.dtype,
            )
            attended = torch.zeros_like(question)
        else:
            scores = torch.einsum("bd,bwd->bw", question, window_embeddings) * logit_scale
            temporal_attention = torch.softmax(scores, dim=-1)
            attended = torch.einsum("bw,bwd->bd", temporal_attention, window_embeddings)
        baseline_interaction = torch.cat(
            (question, attended, question * attended, (question - attended).abs()), dim=-1
        )
        answer_logits = self.answer_head(baseline_interaction)

        if (
            not self.question_only
            and self.use_question_router
            and modality_embeddings is not None
            and modality_mask is not None
            and self.question_router is not None
            and self.router_answer_head is not None
        ):
            valid = modality_mask.transpose(1, 2).bool()
            modality_scores = (
                torch.einsum("bd,bwmd->bwm", question, modality_embeddings) * logit_scale
            ).transpose(1, 2)
            masked_scores = modality_scores.masked_fill(
                ~valid, torch.finfo(modality_scores.dtype).min
            )
            modality_temporal_attention = torch.softmax(masked_scores, dim=-1) * valid.to(
                modality_scores.dtype
            )
            modality_temporal_attention = modality_temporal_attention / (
                modality_temporal_attention.sum(dim=-1, keepdim=True).clamp_min(1e-8)
            )
            summaries = torch.einsum(
                "bmw,bwmd->bmd", modality_temporal_attention, modality_embeddings
            )
            expanded_question = question.unsqueeze(1).expand_as(summaries)
            router_inputs = torch.cat(
                (
                    expanded_question,
                    summaries,
                    expanded_question * summaries,
                    (expanded_question - summaries).abs(),
                ),
                dim=-1,
            )
            router_logits = self.question_router(router_inputs).squeeze(-1)
            modality_present = valid.any(dim=-1)
            router_logits = router_logits.masked_fill(
                ~modality_present, torch.finfo(router_logits.dtype).min
            )
            question_modality_gates = torch.softmax(router_logits, dim=-1) * modality_present.to(
                router_logits.dtype
            )
            question_modality_gates = question_modality_gates / (
                question_modality_gates.sum(dim=-1, keepdim=True).clamp_min(1e-8)
            )
            question_evidence = torch.einsum("bm,bmd->bd", question_modality_gates, summaries)
            router_interaction = torch.cat(
                (
                    question,
                    question_evidence,
                    question * question_evidence,
                    (question - question_evidence).abs(),
                ),
                dim=-1,
            )
            answer_logits = answer_logits + self.router_answer_scale.tanh() * (
                self.router_answer_head(router_interaction)
            )
        else:
            if modality_mask is None:
                question_modality_gates = torch.zeros(
                    question.shape[0], len(MODALITIES), device=question.device
                )
            else:
                modality_present = modality_mask.any(dim=1).to(question.dtype)
                question_modality_gates = modality_present / modality_present.sum(
                    dim=-1, keepdim=True
                ).clamp_min(1.0)
        return answer_logits, temporal_attention, question_modality_gates


def in_batch_video_contrastive_loss(
    question_embeddings: Tensor,
    window_embeddings: Tensor,
    temperature: float = 0.07,
    positive_mask: Optional[Tensor] = None,
) -> Tensor:
    """Symmetric, optionally multi-positive question/video InfoNCE."""
    question = F.normalize(question_embeddings, dim=-1)
    video = F.normalize(window_embeddings.mean(dim=1), dim=-1)
    logits = question @ video.transpose(0, 1) / max(float(temperature), 1e-4)
    if positive_mask is None:
        positive_mask = torch.eye(logits.shape[0], dtype=torch.bool, device=logits.device)
    else:
        positive_mask = positive_mask.to(device=logits.device, dtype=torch.bool)
    if positive_mask.shape != logits.shape or not positive_mask.any(dim=1).all():
        raise ValueError("positive_mask must be square with at least one positive per row")

    def direction_loss(scores: Tensor, positives: Tensor) -> Tensor:
        positive_logits = scores.masked_fill(~positives, float("-inf"))
        return -(torch.logsumexp(positive_logits, dim=1) - torch.logsumexp(scores, dim=1)).mean()

    return 0.5 * (direction_loss(logits, positive_mask) + direction_loss(logits.T, positive_mask.T))
