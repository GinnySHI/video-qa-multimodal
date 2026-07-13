"""Trainable and cold-start multimodal reasoning components."""

from .fusion import (
    AlignedGatedFusion,
    FusionOutput,
    MultimodalTemporalFusion,
    build_temporal_windows,
)
from .reranker import QuestionIntent, TemporalCandidateReranker
from .videoqa import VideoQABenchmarkModel, in_batch_video_contrastive_loss

__all__ = [
    "AlignedGatedFusion",
    "FusionOutput",
    "MultimodalTemporalFusion",
    "QuestionIntent",
    "TemporalCandidateReranker",
    "VideoQABenchmarkModel",
    "build_temporal_windows",
    "in_batch_video_contrastive_loss",
]
