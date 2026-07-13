"""Model-free smoke tests for the standard MSVD-QA training pipeline."""

import torch

from experiments.run_msvd_qa_ablations import paired_cluster_deltas
from scripts.train_msvd_qa import (
    evaluate_split,
    relation_router_loss,
    unique_video_train_batches,
)
from src.multimodal.videoqa import VideoQABenchmarkModel


def make_store():
    generator = torch.Generator().manual_seed(4)
    videos = 6
    windows = 3
    dimension = 8
    visual = torch.randn(videos, windows, dimension, generator=generator)
    video_indices = torch.arange(videos).repeat_interleave(2)
    questions = visual.mean(dim=1)[video_indices]
    split = {
        "question_ids": torch.arange(videos * 2),
        "video_ids": (video_indices + 1).clone(),
        "video_indices": video_indices,
        "question_embeddings": questions.half(),
        "answer_ids": torch.arange(videos * 2) % 3,
        "questions": ["what happens?" for _ in range(videos * 2)],
        "answers": ["answer" for _ in range(videos * 2)],
        "question_types": ["what" for _ in range(videos * 2)],
    }
    return {
        "answer_vocab": ["a", "b", "c"],
        "videos": {
            "video_ids": torch.arange(1, videos + 1),
            "visual": visual.half(),
            "audio": torch.randn(videos, windows, dimension, generator=generator).half(),
            "text": torch.randn(videos, windows, dimension, generator=generator).half(),
            "modality_mask": torch.ones(videos, windows, 3, dtype=torch.bool),
            "quality": torch.zeros(videos, windows, 3, 3).half(),
            "timestamps": torch.arange(windows).repeat(videos, 1).float(),
        },
        "splits": {"train": split, "val": split, "test": split},
    }


def test_unique_video_batches_do_not_create_false_negatives():
    split = make_store()["splits"]["train"]
    selected_by_video = {}
    for batch in unique_video_train_batches(split, 4, questions_per_video=2, seed=9):
        selected_video_ids = split["video_ids"][batch].tolist()
        assert len(selected_video_ids) == len(set(selected_video_ids))
        for question_index, video_id in zip(batch, selected_video_ids):
            selected_by_video.setdefault(video_id, set()).add(question_index)
    assert all(len(question_indices) == 2 for question_indices in selected_by_video.values())


def test_standard_evaluator_reports_answer_retrieval_and_cluster_ci():
    store = make_store()
    model = VideoQABenchmarkModel(
        {
            "input_dims": {"visual": 8, "audio": 8, "text": 8},
            "output_dim": 8,
            "hidden_dim": 16,
            "num_heads": 2,
            "cross_modal_layers": 1,
            "temporal_layers": 1,
            "dropout": 0.0,
        },
        num_answers=3,
        answer_hidden_dim=16,
        allowed_modalities=("visual",),
        fusion_kind="mean",
        dropout=0.0,
    )
    report = evaluate_split(
        model,
        store,
        "test",
        torch.device("cpu"),
        batch_size=3,
        bootstrap_samples=20,
        bootstrap_seed=5,
    )
    assert report["questions"] == 12
    assert report["videos"] == 6
    assert 0.0 <= report["answer_accuracy"] <= 1.0
    assert report["retrieval_recall@1"] >= 0.5
    assert "answer_accuracy" in report["cluster_bootstrap_95_ci"]


def test_router_supervision_rewards_question_modality_alignment():
    mask = torch.ones(3, 2, 3, dtype=torch.bool)
    aligned = torch.tensor([[0.90, 0.05, 0.05], [0.05, 0.90, 0.05], [0.48, 0.48, 0.04]])
    reversed_gates = torch.tensor([[0.05, 0.90, 0.05], [0.90, 0.05, 0.05], [0.10, 0.10, 0.80]])
    relations = ["Visual", "Audio", "Audio-Visual"]
    assert relation_router_loss(aligned, relations, mask) < relation_router_loss(
        reversed_gates, relations, mask
    )


def test_paired_cluster_delta_uses_matching_question_outcomes():
    def run(seed, outcomes):
        return {
            "seed": seed,
            "test": {
                "per_question": {
                    "video_ids": [1, 1, 2, 2],
                    "answer_correct": outcomes,
                }
            },
        }

    results = {
        "A0_visual_mean": [run(1, [1, 0, 0, 0]), run(2, [1, 0, 0, 0])],
        "A9_full": [run(1, [1, 1, 1, 0]), run(2, [1, 1, 1, 0])],
    }
    rows = paired_cluster_deltas(results, samples=20, seed=4)
    visual_row = next(row for row in rows if row["ablated_model"] == "A0_visual_mean")
    assert visual_row["accuracy_delta"] == 0.5
    assert visual_row["clusters"] == 2
