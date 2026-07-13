"""Fast, model-free tests for the custom multimodal architecture."""

from dataclasses import dataclass

import numpy as np
import pytest
import torch

from src.multimodal.fusion import (
    AlignedGatedFusion,
    ModalityProjector,
    MultimodalTemporalFusion,
    build_temporal_windows,
)
from src.multimodal.reranker import QuestionIntent, TemporalCandidateReranker
from src.multimodal.training import modality_dropout, temporal_videoqa_loss
from src.multimodal.videoqa import (
    VideoQABenchmarkModel,
    in_batch_video_contrastive_loss,
)


def test_temporal_windows_have_stable_zero_origin():
    assert build_temporal_windows([1.2, 4.1], 2.0) == [
        (0.0, 2.0, 1.0),
        (2.0, 4.0, 3.0),
        (4.0, 6.0, 5.0),
    ]


def test_aligned_fusion_masks_missing_and_uses_reliability():
    fuser = AlignedGatedFusion(output_dim=4, temporal_radius=0)
    visual = np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32)
    text = np.array([0.0, 1.0, 0.0, 0.0], dtype=np.float32)
    fused, gates = fuser.fuse_window(
        {"visual": visual, "audio": None, "text": text},
        {"visual": 0.9, "audio": 0.0, "text": 0.3},
    )
    assert np.linalg.norm(fused) == pytest.approx(1.0, abs=1e-6)
    assert gates["audio"] == 0.0
    assert gates["visual"] > gates["text"]


def test_aligned_fusion_rejects_fake_dimension_alignment():
    fuser = AlignedGatedFusion(output_dim=4)
    with pytest.raises(ValueError, match="trainable projector"):
        fuser.fuse_window(
            {"visual": np.ones(4), "audio": None, "text": np.ones(3)},
            {"visual": 1.0, "text": 1.0},
        )


def test_residual_projector_preserves_pretrained_geometry_at_initialization():
    torch.manual_seed(3)
    projector = ModalityProjector(8, 16, 8, dropout=0.0)
    inputs = torch.randn(32, 8)
    outputs = projector(inputs)
    similarity = torch.cosine_similarity(inputs, outputs, dim=-1)
    assert similarity.mean() > 0.98

    outputs.sum().backward()
    assert projector.residual_scale.grad is not None


def test_trainable_fusion_shape_mask_normalization_and_gradients():
    torch.manual_seed(7)
    model = MultimodalTemporalFusion(
        input_dims={"visual": 8, "audio": 6, "text": 5},
        output_dim=12,
        hidden_dim=24,
        num_heads=3,
        temporal_layers=1,
        dropout=0.0,
    )
    features = {
        "visual": torch.randn(2, 4, 8),
        "audio": torch.randn(2, 4, 6),
        "text": torch.randn(2, 4, 5),
    }
    mask = torch.tensor(
        [
            [[1, 1, 1], [1, 0, 1], [1, 0, 0], [1, 1, 0]],
            [[1, 1, 0], [0, 1, 1], [1, 1, 1], [0, 0, 1]],
        ],
        dtype=torch.bool,
    )
    timestamps = torch.tensor([[1.0, 3.0, 5.0, 7.0], [1.0, 3.0, 5.0, 7.0]])
    output = model(features, mask, timestamps)
    assert output.embeddings.shape == (2, 4, 12)
    assert torch.allclose(output.embeddings.norm(dim=-1), torch.ones(2, 4), atol=1e-5)
    assert torch.all(output.gates[~mask] == 0)
    assert torch.allclose(output.gates.sum(dim=-1), torch.ones(2, 4), atol=1e-6)

    positives = torch.tensor([[1, 0, 0, 0], [0, 1, 1, 0]], dtype=torch.bool)
    loss = temporal_videoqa_loss(
        torch.randn(2, 12), output.embeddings, positives, output.gates, mask
    )
    loss.total.backward()
    assert torch.isfinite(loss.total)
    assert any(parameter.grad is not None for parameter in model.parameters())


def test_modality_dropout_never_drops_every_available_modality():
    torch.manual_seed(1)
    mask = torch.tensor([[[1, 0, 1], [0, 1, 0]]], dtype=torch.bool)
    dropped = modality_dropout(mask, probability=1.0)
    assert dropped.any(dim=-1).all()
    assert not (dropped & ~mask).any()


def test_videoqa_benchmark_head_supports_architecture_ablations():
    fusion_config = {
        "input_dims": {"visual": 8, "audio": 8, "text": 8},
        "output_dim": 8,
        "hidden_dim": 16,
        "num_heads": 2,
        "cross_modal_layers": 1,
        "temporal_layers": 1,
        "dropout": 0.0,
        "use_cross_modal": False,
        "use_temporal": False,
        "gate_mode": "uniform",
    }
    model = VideoQABenchmarkModel(
        fusion_config,
        num_answers=7,
        answer_hidden_dim=16,
        allowed_modalities=("visual", "text"),
    )
    features = {name: torch.randn(3, 4, 8) for name in ("visual", "audio", "text")}
    mask = torch.ones(3, 4, 3, dtype=torch.bool)
    output = model(
        features,
        mask,
        torch.arange(4).repeat(3, 1).float(),
        torch.randn(3, 8),
    )
    assert output.answer_logits.shape == (3, 7)
    assert output.window_embeddings.shape == (3, 4, 8)
    assert torch.all(output.gates[..., 1] == 0)
    assert torch.allclose(output.gates[..., 0], output.gates[..., 2])
    assert output.question_modality_gates.shape == (3, 3)
    assert torch.allclose(output.question_modality_gates.sum(dim=-1), torch.ones(3))
    assert torch.all(output.question_modality_gates[..., 1] == 0)


def test_question_only_baseline_is_independent_of_video_features():
    config = {
        "input_dims": {"visual": 8, "audio": 8, "text": 8},
        "output_dim": 8,
    }
    model = VideoQABenchmarkModel(
        config,
        num_answers=4,
        answer_hidden_dim=16,
        allowed_modalities=("visual",),
        fusion_kind="mean",
        use_question_router=False,
        question_only=True,
        dropout=0.0,
    ).eval()
    mask = torch.ones(2, 3, 3, dtype=torch.bool)
    timestamps = torch.arange(3).repeat(2, 1).float()
    questions = torch.randn(2, 8)
    first = {name: torch.randn(2, 3, 8) for name in ("visual", "audio", "text")}
    second = {name: torch.randn(2, 3, 8) for name in ("visual", "audio", "text")}
    assert torch.allclose(
        model(first, mask, timestamps, questions).answer_logits,
        model(second, mask, timestamps, questions).answer_logits,
    )


def test_video_contrastive_loss_rewards_matching_pairs():
    question = torch.eye(4)
    matching_windows = question.unsqueeze(1).repeat(1, 2, 1)
    shuffled_windows = matching_windows.roll(1, dims=0)
    assert in_batch_video_contrastive_loss(
        question, matching_windows
    ) < in_batch_video_contrastive_loss(question, shuffled_windows)
    all_positive = torch.ones(4, 4, dtype=torch.bool)
    assert in_batch_video_contrastive_loss(
        question, shuffled_windows, positive_mask=all_positive
    ) == pytest.approx(0.0, abs=1e-6)


@dataclass
class Candidate:
    timestamp: float
    similarity: float


def test_temporal_reranker_understands_intent_and_diversifies_global_evidence():
    reranker = TemporalCandidateReranker(support_radius_seconds=5.0)
    assert reranker.classify_intent("视频最后的结果是什么？") is QuestionIntent.LATE
    assert reranker.classify_intent("请列举视频介绍了哪些应用") is QuestionIntent.GLOBAL

    candidates = [
        Candidate(10.0, 0.90),
        Candidate(11.0, 0.89),
        Candidate(50.0, 0.86),
        Candidate(90.0, 0.84),
    ]
    selected = reranker.rerank(
        candidates,
        question="请总结主要内容并列举要点",
        video_duration=100.0,
        top_k=3,
    )
    timestamps = {item.timestamp for item in selected}
    assert 50.0 in timestamps
    assert len(timestamps & {10.0, 11.0}) <= 1
