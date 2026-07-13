"""Training objectives for the multimodal temporal fusion network."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict

import torch
from torch import Tensor
from torch.nn import functional as F


@dataclass
class LossOutput:
    total: Tensor
    contrastive: Tensor
    boundary: Tensor
    gate_balance: Tensor


def temporal_videoqa_loss(
    question_embeddings: Tensor,
    window_embeddings: Tensor,
    positive_mask: Tensor,
    gates: Tensor,
    modality_mask: Tensor,
    temperature: float = 0.07,
    boundary_weight: float = 0.25,
    gate_balance_weight: float = 0.02,
) -> LossOutput:
    """Multi-positive InfoNCE plus temporal localization and gate regularization.

    Args:
        question_embeddings: ``[batch, dim]``.
        window_embeddings: ``[batch, windows, dim]``.
        positive_mask: boolean ``[batch, windows]`` marking answer intervals.
        gates: ``[batch, windows, modalities]``.
        modality_mask: boolean tensor with the same shape as ``gates``.
    """
    if not positive_mask.any(dim=1).all():
        raise ValueError("each sample must contain at least one positive window")
    question_embeddings = F.normalize(question_embeddings, dim=-1)
    window_embeddings = F.normalize(window_embeddings, dim=-1)
    scores = torch.einsum("bd,bwd->bw", question_embeddings, window_embeddings)
    logits = scores / max(float(temperature), 1e-4)

    positive_logits = logits.masked_fill(~positive_mask.bool(), float("-inf"))
    contrastive = -(torch.logsumexp(positive_logits, dim=1) - torch.logsumexp(logits, dim=1)).mean()

    target = positive_mask.to(scores.dtype)
    target = target / target.sum(dim=1, keepdim=True).clamp_min(1.0)
    boundary = -(target * F.log_softmax(scores, dim=1)).sum(dim=1).mean()

    available = modality_mask.to(gates.dtype)
    uniform = available / available.sum(dim=-1, keepdim=True).clamp_min(1.0)
    gate_balance = ((gates - uniform).pow(2) * available).sum() / available.sum().clamp_min(1.0)

    total = contrastive + boundary_weight * boundary + gate_balance_weight * gate_balance
    return LossOutput(total, contrastive, boundary, gate_balance)


def modality_dropout(mask: Tensor, probability: float, training: bool = True) -> Tensor:
    """Drop available modalities while retaining at least one per window."""
    if not training or probability <= 0:
        return mask.bool()
    original = mask.bool()
    keep = torch.rand_like(original.to(torch.float32)) >= probability
    dropped = original & keep
    flat = dropped.reshape(-1, dropped.shape[-1])
    flat_original = original.reshape(-1, original.shape[-1])
    empty = ~flat.any(dim=-1)
    if empty.any():
        # Deterministic recovery is preferable for reproducible distributed runs.
        rows = torch.nonzero(empty, as_tuple=False).squeeze(-1)
        first_available = flat_original.to(torch.int64).argmax(dim=-1)
        flat[rows, first_available[rows]] = True
    return flat.reshape_as(dropped)
