"""Evaluate a saved benchmark checkpoint without retraining it."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import torch

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.train_msvd_qa import evaluate_split, set_seed
from src.multimodal.videoqa import VideoQABenchmarkModel


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--bootstrap-samples", type=int, default=1000)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    checkpoint = torch.load(args.checkpoint, map_location="cpu", weights_only=False)
    store = torch.load(args.data, map_location="cpu", weights_only=False)
    seed = int(checkpoint.get("seed", 2026))
    set_seed(seed)
    device_name = "cuda" if args.device == "auto" and torch.cuda.is_available() else args.device
    if device_name == "auto":
        device_name = "cpu"
    device = torch.device(device_name)

    model = VideoQABenchmarkModel(
        checkpoint["fusion_config"],
        num_answers=len(checkpoint["answer_vocab"]),
        answer_hidden_dim=int(checkpoint.get("answer_hidden_dim", 512)),
        allowed_modalities=checkpoint.get("allowed_modalities", ("visual", "audio", "text")),
        fusion_kind=checkpoint.get("fusion_kind", "learned"),
        use_question_router=bool(checkpoint.get("use_question_router", True)),
        question_only=bool(checkpoint.get("question_only", False)),
        dropout=float(checkpoint["fusion_config"].get("dropout", 0.1)),
    ).to(device)
    model.load_state_dict(checkpoint["model_state_dict"])
    report = {
        "checkpoint": str(args.checkpoint),
        "dataset": store["metadata"],
        "seed": seed,
        "model_parameters": sum(parameter.numel() for parameter in model.parameters()),
        "validation": evaluate_split(
            model,
            store,
            "val",
            device,
            args.batch_size,
            args.bootstrap_samples,
            seed,
            True,
        ),
        "test": evaluate_split(
            model,
            store,
            "test",
            device,
            args.batch_size,
            args.bootstrap_samples,
            seed,
            True,
        ),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"test_acc={report['test']['answer_accuracy']:.4f} "
        f"test_top5={report['test']['answer_top5_accuracy']:.4f} output={args.output}"
    )


if __name__ == "__main__":
    main()
