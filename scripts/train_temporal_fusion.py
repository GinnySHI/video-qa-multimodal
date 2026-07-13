"""Train the custom multimodal temporal fusion network on precomputed features.

The JSONL schema and an end-to-end workflow are documented in
``docs/MULTIMODAL_ALGORITHM_UPGRADE.md``. Samples may have different numbers of
windows; this script intentionally trains one video-question pair at a time so
no padding leaks into the temporal loss.
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Dict, Iterable, List

import numpy as np
import torch

from src.multimodal.fusion import MODALITIES, MultimodalTemporalFusion
from src.multimodal.training import modality_dropout, temporal_videoqa_loss


def read_jsonl(path: Path) -> List[dict]:
    samples = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                sample = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_number}: invalid JSON: {exc}") from exc
            samples.append(sample)
    if not samples:
        raise ValueError(f"dataset is empty: {path}")
    return samples


def validate_no_video_leakage(train: Iterable[dict], validation: Iterable[dict]) -> None:
    train_videos = {str(sample["video_id"]) for sample in train}
    validation_videos = {str(sample["video_id"]) for sample in validation}
    overlap = train_videos & validation_videos
    if overlap:
        preview = ", ".join(sorted(overlap)[:5])
        raise ValueError(
            f"video-level data leakage detected ({len(overlap)} videos), e.g. {preview}"
        )


def infer_model_config(sample: dict, args: argparse.Namespace) -> dict:
    features = sample["features"]
    input_dims = {name: len(features[name][0]) for name in MODALITIES}
    return {
        "input_dims": input_dims,
        "output_dim": args.output_dim,
        "hidden_dim": args.hidden_dim,
        "num_heads": args.num_heads,
        "cross_modal_layers": args.cross_modal_layers,
        "temporal_layers": args.temporal_layers,
        "dropout": args.dropout,
    }


def tensorize(sample: dict, device: torch.device) -> dict:
    features = {
        name: torch.tensor(sample["features"][name], dtype=torch.float32, device=device).unsqueeze(
            0
        )
        for name in MODALITIES
    }
    windows = next(iter(features.values())).shape[1]
    if any(value.shape[1] != windows for value in features.values()):
        raise ValueError(f"{sample.get('question_id')}: modality window counts differ")
    mask = torch.tensor(sample["modality_mask"], dtype=torch.bool, device=device).unsqueeze(0)
    timestamps = torch.tensor(sample["timestamps"], dtype=torch.float32, device=device).unsqueeze(0)
    positives = torch.tensor(sample["positive_mask"], dtype=torch.bool, device=device).unsqueeze(0)
    question = torch.tensor(
        sample["question_embedding"], dtype=torch.float32, device=device
    ).unsqueeze(0)
    quality = sample.get("quality")
    quality_tensor = (
        torch.tensor(quality, dtype=torch.float32, device=device).unsqueeze(0)
        if quality is not None
        else None
    )
    return {
        "features": features,
        "mask": mask,
        "timestamps": timestamps,
        "positives": positives,
        "question": question,
        "quality": quality_tensor,
    }


@torch.no_grad()
def evaluate(
    model: MultimodalTemporalFusion, samples: Iterable[dict], device: torch.device
) -> Dict[str, float]:
    model.eval()
    reciprocal_ranks = []
    recall_at_1 = []
    recall_at_3 = []
    for sample in samples:
        batch = tensorize(sample, device)
        output = model(batch["features"], batch["mask"], batch["timestamps"], batch["quality"])
        scores = torch.einsum(
            "bd,bwd->bw",
            torch.nn.functional.normalize(batch["question"], dim=-1),
            output.embeddings,
        )[0]
        ranking = scores.argsort(descending=True)
        positives = batch["positives"][0]
        correct_ranks = torch.nonzero(positives[ranking], as_tuple=False).flatten()
        first_rank = int(correct_ranks[0]) + 1
        reciprocal_ranks.append(1.0 / first_rank)
        recall_at_1.append(float(first_rank <= 1))
        recall_at_3.append(float(first_rank <= 3))
    return {
        "recall@1": float(np.mean(recall_at_1)),
        "recall@3": float(np.mean(recall_at_3)),
        "mrr": float(np.mean(reciprocal_ranks)),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train", type=Path, required=True)
    parser.add_argument("--validation", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("checkpoints/temporal_fusion.pt"))
    parser.add_argument("--epochs", type=int, default=20)
    parser.add_argument("--learning-rate", type=float, default=2e-4)
    parser.add_argument("--weight-decay", type=float, default=1e-2)
    parser.add_argument("--modality-dropout", type=float, default=0.15)
    parser.add_argument("--output-dim", type=int, default=512)
    parser.add_argument("--hidden-dim", type=int, default=768)
    parser.add_argument("--num-heads", type=int, default=8)
    parser.add_argument("--cross-modal-layers", type=int, default=1)
    parser.add_argument("--temporal-layers", type=int, default=2)
    parser.add_argument("--dropout", type=float, default=0.1)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(args.seed)
    device_name = "cuda" if args.device == "auto" and torch.cuda.is_available() else args.device
    if device_name == "auto":
        device_name = "cpu"
    device = torch.device(device_name)

    train_samples = read_jsonl(args.train)
    validation_samples = read_jsonl(args.validation)
    validate_no_video_leakage(train_samples, validation_samples)
    model_config = infer_model_config(train_samples[0], args)
    if len(train_samples[0]["question_embedding"]) != model_config["output_dim"]:
        raise ValueError("question embedding dimension must equal output_dim")
    model = MultimodalTemporalFusion(**model_config).to(device)
    optimizer = torch.optim.AdamW(
        model.parameters(), lr=args.learning_rate, weight_decay=args.weight_decay
    )

    best_mrr = -1.0
    args.output.parent.mkdir(parents=True, exist_ok=True)
    for epoch in range(1, args.epochs + 1):
        model.train()
        random.shuffle(train_samples)
        losses = []
        for sample in train_samples:
            batch = tensorize(sample, device)
            dropped_mask = modality_dropout(batch["mask"], args.modality_dropout, training=True)
            output = model(batch["features"], dropped_mask, batch["timestamps"], batch["quality"])
            loss = temporal_videoqa_loss(
                batch["question"],
                output.embeddings,
                batch["positives"],
                output.gates,
                dropped_mask,
            )
            optimizer.zero_grad(set_to_none=True)
            loss.total.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            optimizer.step()
            losses.append(float(loss.total.detach().cpu()))

        metrics = evaluate(model, validation_samples, device)
        print(
            f"epoch={epoch:03d} loss={np.mean(losses):.4f} "
            f"R@1={metrics['recall@1']:.4f} R@3={metrics['recall@3']:.4f} "
            f"MRR={metrics['mrr']:.4f}"
        )
        if metrics["mrr"] > best_mrr:
            best_mrr = metrics["mrr"]
            torch.save(
                {
                    "model_state_dict": model.state_dict(),
                    "model_config": model_config,
                    "validation_metrics": metrics,
                    "seed": args.seed,
                },
                args.output,
            )


if __name__ == "__main__":
    main()
