"""Train learned multimodal fusion on an official open-ended VideoQA split.

The historical filename is kept for compatibility, but the feature-store
metadata drives the dataset name and split sizes.  Both MSVD-QA and
MSRVTT-QA stores produced by this project are supported.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Dict, Iterable, Iterator, List, Sequence

import numpy as np
import torch
from torch import Tensor
from torch.nn import functional as F

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.multimodal.fusion import MODALITIES
from src.multimodal.training import modality_dropout
from src.multimodal.videoqa import VideoQABenchmarkModel, in_batch_video_contrastive_loss


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/msvd_qa/msvd_qa_features.pt"))
    parser.add_argument(
        "--output-dir", type=Path, default=Path("experiments/msvd_qa/full_seed2026")
    )
    parser.add_argument("--name", default="full")
    parser.add_argument("--modalities", nargs="+", choices=MODALITIES, default=list(MODALITIES))
    parser.add_argument("--fusion-kind", choices=("learned", "mean"), default="learned")
    parser.add_argument("--no-cross-modal", action="store_true")
    parser.add_argument("--no-temporal", action="store_true")
    parser.add_argument("--no-question-router", action="store_true")
    parser.add_argument("--question-only", action="store_true")
    parser.add_argument("--uniform-gate", action="store_true")
    parser.add_argument("--epochs", type=int, default=25)
    parser.add_argument("--patience", type=int, default=6)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--questions-per-video", type=int, default=4)
    parser.add_argument("--learning-rate", type=float, default=2e-4)
    parser.add_argument(
        "--fusion-learning-rate",
        type=float,
        default=5e-5,
        help="Lower LR for pretrained-feature adapters and fusion blocks.",
    )
    parser.add_argument("--weight-decay", type=float, default=1e-2)
    parser.add_argument("--contrastive-weight", type=float, default=0.05)
    parser.add_argument("--gate-balance-weight", type=float, default=0.01)
    parser.add_argument("--router-weight", type=float, default=0.2)
    parser.add_argument("--modality-dropout", type=float, default=0.15)
    parser.add_argument("--hidden-dim", type=int, default=512)
    parser.add_argument("--answer-hidden-dim", type=int, default=512)
    parser.add_argument("--num-heads", type=int, default=8)
    parser.add_argument("--cross-modal-layers", type=int, default=1)
    parser.add_argument("--temporal-layers", type=int, default=1)
    parser.add_argument("--dropout", type=float, default=0.1)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    parser.add_argument("--num-workers", type=int, default=0)
    parser.add_argument(
        "--validation-only",
        action="store_true",
        help="Tune on validation without evaluating or exposing the test split.",
    )
    return parser.parse_args()


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False


def batches(values: Sequence[int], batch_size: int) -> Iterator[Sequence[int]]:
    for start in range(0, len(values), batch_size):
        yield values[start : start + batch_size]


def unique_video_train_batches(
    split: dict,
    batch_size: int,
    questions_per_video: int,
    seed: int,
) -> Iterator[List[int]]:
    """Yield batches with one question per video, preventing false negatives."""
    groups: Dict[int, List[int]] = defaultdict(list)
    for index, video_id in enumerate(split["video_ids"].tolist()):
        groups[int(video_id)].append(index)
    rng = random.Random(seed)
    video_ids = sorted(groups)
    shuffled_questions = {}
    for video_id, indices in groups.items():
        shuffled_questions[video_id] = indices.copy()
        rng.shuffle(shuffled_questions[video_id])
    for round_index in range(questions_per_video):
        rng.shuffle(video_ids)
        selected = [
            (
                video_id,
                shuffled_questions[video_id][round_index % len(shuffled_questions[video_id])],
            )
            for video_id in video_ids
        ]
        for chunk in batches(selected, batch_size):
            yield [index for _, index in chunk]


def gather_video_batch(videos: dict, indices: Tensor, device: torch.device) -> dict:
    return {
        "features": {
            name: videos[name][indices].to(device=device, dtype=torch.float32, non_blocking=True)
            for name in MODALITIES
        },
        "mask": videos["modality_mask"][indices].to(device, non_blocking=True),
        "quality": videos["quality"][indices].to(
            device=device, dtype=torch.float32, non_blocking=True
        ),
        "timestamps": videos["timestamps"][indices].to(
            device=device, dtype=torch.float32, non_blocking=True
        ),
    }


def gate_balance_loss(gates: Tensor, mask: Tensor) -> Tensor:
    available = mask.to(gates.dtype)
    uniform = available / available.sum(dim=-1, keepdim=True).clamp_min(1.0)
    return ((gates - uniform).pow(2) * available).sum() / available.sum().clamp_min(1.0)


def relation_router_loss(gates: Tensor, relations: Sequence[str], modality_mask: Tensor) -> Tensor:
    """Supervise the question router when a dataset supplies modality labels."""
    targets = torch.zeros_like(gates)
    supervised = torch.zeros(gates.shape[0], dtype=torch.bool, device=gates.device)
    for index, relation in enumerate(relations):
        normalized = str(relation).strip().lower().replace("_", "-")
        if normalized in {"audio-visual", "audiovisual", "visual-audio"}:
            targets[index, 0:2] = 0.5
        elif normalized == "visual":
            targets[index, 0] = 1.0
        elif normalized == "audio":
            targets[index, 1] = 1.0
        elif normalized in {"text", "subtitle", "subtitles"}:
            targets[index, 2] = 1.0
        else:
            continue
        supervised[index] = True
    if not supervised.any():
        return gates.sum() * 0.0

    available = modality_mask.any(dim=1).to(gates.dtype)
    targets = targets * available
    missing_target = supervised & (targets.sum(dim=-1) == 0)
    targets[missing_target] = available[missing_target]
    targets = targets / targets.sum(dim=-1, keepdim=True).clamp_min(1.0)
    return -(targets[supervised] * gates[supervised].clamp_min(1e-8).log()).sum(dim=-1).mean()


def clustered_bootstrap_ci(
    video_ids: Sequence[int], metrics: Dict[str, Sequence[float]], samples: int, seed: int
) -> dict:
    """Bootstrap videos, not questions, because questions share the same clip."""
    groups: Dict[int, List[int]] = defaultdict(list)
    for index, video_id in enumerate(video_ids):
        groups[int(video_id)].append(index)
    cluster_ids = sorted(groups)
    rng = np.random.default_rng(seed)
    distributions = {name: [] for name in metrics}
    arrays = {name: np.asarray(values, dtype=np.float64) for name, values in metrics.items()}
    for _ in range(samples):
        sampled = rng.choice(cluster_ids, size=len(cluster_ids), replace=True)
        indices = np.fromiter(
            (index for video_id in sampled for index in groups[int(video_id)]), dtype=np.int64
        )
        for name, values in arrays.items():
            distributions[name].append(float(values[indices].mean()))
    return {
        name: [float(np.quantile(values, 0.025)), float(np.quantile(values, 0.975))]
        for name, values in distributions.items()
    }


@torch.inference_mode()
def fuse_videos(
    model: VideoQABenchmarkModel,
    videos: dict,
    video_indices: Sequence[int],
    device: torch.device,
    batch_size: int,
) -> tuple[Tensor, Tensor, Tensor]:
    model.eval()
    fused_rows = []
    gate_rows = []
    modality_rows = []
    for chunk in batches(list(video_indices), batch_size):
        indices = torch.tensor(chunk, dtype=torch.long)
        batch = gather_video_batch(videos, indices, device)
        mask = model._apply_modality_ablation(batch["mask"])
        if model.fusion is None:
            output = model._mean_fusion(batch["features"], mask)
        else:
            output = model.fusion(batch["features"], mask, batch["timestamps"], batch["quality"])
        fused_rows.append(output.embeddings.cpu())
        gate_rows.append(output.gates.cpu())
        if output.modality_embeddings is None:
            raise RuntimeError("fusion output must retain modality tokens for benchmark routing")
        modality_rows.append(output.modality_embeddings.cpu())
    return torch.cat(fused_rows), torch.cat(gate_rows), torch.cat(modality_rows)


@torch.inference_mode()
def evaluate_split(
    model: VideoQABenchmarkModel,
    store: dict,
    split_name: str,
    device: torch.device,
    batch_size: int,
    bootstrap_samples: int = 0,
    bootstrap_seed: int = 2026,
    include_per_question: bool = False,
) -> dict:
    split = store["splits"][split_name]
    videos = store["videos"]
    pool_indices = sorted(set(int(index) for index in split["video_indices"].tolist()))
    fused_pool, gates, modality_pool = fuse_videos(model, videos, pool_indices, device, batch_size)
    modality_mask_pool = model._apply_modality_ablation(videos["modality_mask"][pool_indices])
    pool_lookup = {video_index: position for position, video_index in enumerate(pool_indices)}
    answer_vocab = store["answer_vocab"]
    correct = 0
    top5_correct = 0
    reciprocal_ranks = []
    retrieval_r1 = []
    retrieval_r5 = []
    retrieval_r10 = []
    answer_hits = []
    evaluated_video_ids = []
    by_type: Dict[str, List[int]] = defaultdict(lambda: [0, 0])
    by_relation: Dict[str, List[int]] = defaultdict(lambda: [0, 0])
    relation_gate_sums: Dict[str, Tensor] = defaultdict(lambda: torch.zeros(len(MODALITIES)))
    relation_gate_counts: Dict[str, int] = defaultdict(int)
    question_gate_rows = []

    video_mean = F.normalize(fused_pool.mean(dim=1), dim=-1).to(device)
    question_count = len(split["question_ids"])
    order = list(range(question_count))
    for chunk in batches(order, batch_size * 4):
        indices = torch.tensor(chunk, dtype=torch.long)
        pool_positions = torch.tensor(
            [pool_lookup[int(value)] for value in split["video_indices"][indices].tolist()],
            dtype=torch.long,
        )
        windows = fused_pool[pool_positions].to(device)
        modality_windows = modality_pool[pool_positions].to(device)
        selected_modality_mask = modality_mask_pool[pool_positions].to(device)
        questions = split["question_embeddings"][indices].to(device, dtype=torch.float32)
        logits, _, question_gates = model.classify_windows(
            windows, questions, modality_windows, selected_modality_mask
        )
        question_gates_cpu = question_gates.cpu()
        question_gate_rows.append(question_gates_cpu)
        predictions = logits.argmax(dim=-1).cpu().tolist()
        top5 = logits.topk(min(5, logits.shape[-1]), dim=-1).indices.cpu().tolist()
        targets = split["answer_ids"][indices].tolist()
        types = [split["question_types"][index] for index in chunk]
        relations = [
            split.get("question_relations", split["question_types"])[index] for index in chunk
        ]
        for prediction, choices, target, qtype, relation, question_gate in zip(
            predictions, top5, targets, types, relations, question_gates_cpu
        ):
            hit = int(target >= 0 and prediction == target)
            correct += hit
            answer_hits.append(float(hit))
            top5_correct += int(target >= 0 and target in choices)
            by_type[qtype][0] += hit
            by_type[qtype][1] += 1
            by_relation[relation][0] += hit
            by_relation[relation][1] += 1
            relation_gate_sums[relation] += question_gate
            relation_gate_counts[relation] += 1
        evaluated_video_ids.extend(split["video_ids"][indices].tolist())

        normalized_questions = F.normalize(model.question_norm(questions), dim=-1)
        retrieval_scores = normalized_questions @ video_mean.T
        true_scores = retrieval_scores.gather(1, pool_positions.to(device).unsqueeze(1))
        ranks = (retrieval_scores > true_scores).sum(dim=1) + 1
        ranks = ranks.cpu().numpy()
        reciprocal_ranks.extend((1.0 / ranks).tolist())
        retrieval_r1.extend((ranks <= 1).astype(float).tolist())
        retrieval_r5.extend((ranks <= 5).astype(float).tolist())
        retrieval_r10.extend((ranks <= 10).astype(float).tolist())

    available = store["videos"]["modality_mask"][pool_indices]
    gate_means = {}
    for modality_index, modality in enumerate(MODALITIES):
        selected = gates[..., modality_index][available[..., modality_index]]
        gate_means[modality] = float(selected.mean()) if selected.numel() else 0.0
    all_question_gates = torch.cat(question_gate_rows)
    question_router_gate_means = {
        modality: float(all_question_gates[:, modality_index].mean())
        for modality_index, modality in enumerate(MODALITIES)
    }
    report = {
        "questions": question_count,
        "videos": len(pool_indices),
        "answer_accuracy": correct / question_count,
        "answer_top5_accuracy": top5_correct / question_count,
        "answer_vocab_coverage": float((split["answer_ids"] >= 0).float().mean()),
        "retrieval_recall@1": float(np.mean(retrieval_r1)),
        "retrieval_recall@5": float(np.mean(retrieval_r5)),
        "retrieval_recall@10": float(np.mean(retrieval_r10)),
        "retrieval_mrr": float(np.mean(reciprocal_ranks)),
        "gate_means": gate_means,
        "question_router_gate_means": question_router_gate_means,
        "by_question_type": {
            name: {"correct": values[0], "questions": values[1], "accuracy": values[0] / values[1]}
            for name, values in sorted(by_type.items(), key=lambda item: -item[1][1])
        },
        "by_question_relation": {
            name: {
                "correct": values[0],
                "questions": values[1],
                "accuracy": values[0] / values[1],
                "question_router_gate_means": {
                    modality: float(
                        relation_gate_sums[name][modality_index]
                        / max(relation_gate_counts[name], 1)
                    )
                    for modality_index, modality in enumerate(MODALITIES)
                },
            }
            for name, values in sorted(by_relation.items(), key=lambda item: -item[1][1])
        },
    }
    if bootstrap_samples > 0:
        report["cluster_bootstrap_95_ci"] = clustered_bootstrap_ci(
            evaluated_video_ids,
            {
                "answer_accuracy": answer_hits,
                "retrieval_recall@1": retrieval_r1,
                "retrieval_recall@5": retrieval_r5,
                "retrieval_recall@10": retrieval_r10,
                "retrieval_mrr": reciprocal_ranks,
            },
            bootstrap_samples,
            bootstrap_seed,
        )
        report["bootstrap_samples"] = bootstrap_samples
    if include_per_question:
        report["per_question"] = {
            "video_ids": [int(value) for value in evaluated_video_ids],
            "answer_correct": answer_hits,
        }
    return report


def main() -> None:
    args = parse_args()
    set_seed(args.seed)
    device_name = "cuda" if args.device == "auto" and torch.cuda.is_available() else args.device
    if device_name == "auto":
        device_name = "cpu"
    device = torch.device(device_name)
    store = torch.load(args.data, map_location="cpu", weights_only=False)
    dataset_name = str(store["metadata"].get("dataset", "unknown"))
    if not all(name in store.get("splits", {}) for name in ("train", "val", "test")):
        raise ValueError("feature store must contain official train/val/test splits")

    dims = {name: int(store["videos"][name].shape[-1]) for name in MODALITIES}
    fusion_config = {
        "input_dims": dims,
        "output_dim": 512,
        "hidden_dim": args.hidden_dim,
        "num_heads": args.num_heads,
        "cross_modal_layers": args.cross_modal_layers,
        "temporal_layers": args.temporal_layers,
        "dropout": args.dropout,
        "use_cross_modal": not args.no_cross_modal,
        "use_temporal": not args.no_temporal,
        "gate_mode": "uniform" if args.uniform_gate else "learned",
    }
    model = VideoQABenchmarkModel(
        fusion_config,
        num_answers=len(store["answer_vocab"]),
        answer_hidden_dim=args.answer_hidden_dim,
        allowed_modalities=args.modalities,
        fusion_kind=args.fusion_kind,
        use_question_router=not args.no_question_router,
        question_only=args.question_only,
        dropout=args.dropout,
    ).to(device)
    if model.fusion is None:
        parameter_groups = [{"params": model.parameters(), "lr": args.learning_rate}]
    else:
        fusion_parameters = list(model.fusion.parameters())
        fusion_parameter_ids = {id(parameter) for parameter in fusion_parameters}
        head_parameters = [
            parameter
            for parameter in model.parameters()
            if id(parameter) not in fusion_parameter_ids
        ]
        parameter_groups = [
            {"params": head_parameters, "lr": args.learning_rate},
            {"params": fusion_parameters, "lr": args.fusion_learning_rate},
        ]
    optimizer = torch.optim.AdamW(parameter_groups, weight_decay=args.weight_decay)
    scaler = torch.amp.GradScaler("cuda", enabled=device.type == "cuda")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    full_checkpoint = args.output_dir / "benchmark_best.pt"
    fusion_checkpoint = args.output_dir / "temporal_fusion.pt"
    history = []
    best_accuracy = -1.0
    stale_epochs = 0
    train_split = store["splits"]["train"]
    videos = store["videos"]
    started = time.perf_counter()

    print(
        f"name={args.name} device={device} modalities={args.modalities} "
        f"fusion={args.fusion_kind} answers={len(store['answer_vocab'])}",
        flush=True,
    )
    for epoch in range(1, args.epochs + 1):
        model.train()
        losses = defaultdict(list)
        for question_indices in unique_video_train_batches(
            train_split,
            args.batch_size,
            args.questions_per_video,
            args.seed + epoch,
        ):
            question_index = torch.tensor(question_indices, dtype=torch.long)
            video_index = train_split["video_indices"][question_index]
            batch = gather_video_batch(videos, video_index, device)
            batch["mask"] = modality_dropout(
                model._apply_modality_ablation(batch["mask"]),
                args.modality_dropout,
                training=True,
            )
            questions = train_split["question_embeddings"][question_index].to(
                device, dtype=torch.float32
            )
            targets = train_split["answer_ids"][question_index].to(device)
            semantic_keys = [
                (
                    " ".join(train_split["questions"][index].lower().split()),
                    int(train_split["answer_ids"][index]),
                )
                for index in question_indices
            ]
            question_relations = [
                train_split.get("question_relations", train_split["question_types"])[index]
                for index in question_indices
            ]
            positive_mask = torch.tensor(
                [[left == right for right in semantic_keys] for left in semantic_keys],
                dtype=torch.bool,
                device=device,
            )
            optimizer.zero_grad(set_to_none=True)
            with torch.amp.autocast(device_type=device.type, enabled=device.type == "cuda"):
                output = model(
                    batch["features"],
                    batch["mask"],
                    batch["timestamps"],
                    questions,
                    batch["quality"],
                )
                answer_loss = F.cross_entropy(output.answer_logits, targets)
                contrastive = in_batch_video_contrastive_loss(
                    model.question_norm(questions),
                    output.window_embeddings,
                    positive_mask=positive_mask,
                )
                balance = gate_balance_loss(output.gates, output.modality_mask)
                router = relation_router_loss(
                    output.question_modality_gates,
                    question_relations,
                    output.modality_mask,
                )
                total = (
                    answer_loss
                    + args.contrastive_weight * contrastive
                    + args.gate_balance_weight * balance
                    + (0.0 if args.no_question_router else args.router_weight) * router
                )
            scaler.scale(total).backward()
            scaler.unscale_(optimizer)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(optimizer)
            scaler.update()
            losses["total"].append(float(total.detach()))
            losses["answer"].append(float(answer_loss.detach()))
            losses["contrastive"].append(float(contrastive.detach()))
            losses["router"].append(float(router.detach()))

        validation = evaluate_split(model, store, "val", device, args.batch_size)
        epoch_row = {
            "epoch": epoch,
            "loss": {name: float(np.mean(values)) for name, values in losses.items()},
            "validation": validation,
        }
        history.append(epoch_row)
        accuracy = validation["answer_accuracy"]
        print(
            f"epoch={epoch:02d} loss={epoch_row['loss']['total']:.4f} "
            f"val_acc={accuracy:.4f} val_R@1={validation['retrieval_recall@1']:.4f} "
            f"val_MRR={validation['retrieval_mrr']:.4f}",
            flush=True,
        )
        if accuracy > best_accuracy:
            best_accuracy = accuracy
            stale_epochs = 0
            torch.save(
                {
                    "model_state_dict": model.state_dict(),
                    "fusion_config": fusion_config,
                    "answer_vocab": store["answer_vocab"],
                    "allowed_modalities": args.modalities,
                    "fusion_kind": args.fusion_kind,
                    "use_question_router": not args.no_question_router,
                    "question_only": args.question_only,
                    "answer_hidden_dim": args.answer_hidden_dim,
                    "validation_metrics": validation,
                    "seed": args.seed,
                    "experiment": args.name,
                },
                full_checkpoint,
            )
            if model.fusion is not None:
                torch.save(
                    {
                        "model_state_dict": model.fusion.state_dict(),
                        "model_config": fusion_config,
                        "validation_metrics": validation,
                        "seed": args.seed,
                        "dataset": f"{dataset_name} official split",
                        "trained_modalities": list(args.modalities),
                    },
                    fusion_checkpoint,
                )
        else:
            stale_epochs += 1
            if stale_epochs >= args.patience:
                print(f"early_stop epoch={epoch} patience={args.patience}", flush=True)
                break

    checkpoint = torch.load(full_checkpoint, map_location=device, weights_only=False)
    model.load_state_dict(checkpoint["model_state_dict"])
    validation = evaluate_split(
        model,
        store,
        "val",
        device,
        args.batch_size,
        bootstrap_samples=1000,
        bootstrap_seed=args.seed,
        include_per_question=True,
    )
    test = None
    if not args.validation_only:
        test = evaluate_split(
            model,
            store,
            "test",
            device,
            args.batch_size,
            bootstrap_samples=1000,
            bootstrap_seed=args.seed,
            include_per_question=True,
        )
    result = {
        "experiment": args.name,
        "seed": args.seed,
        "dataset": store["metadata"],
        "config": vars(args) | {"data": str(args.data), "output_dir": str(args.output_dir)},
        "model_parameters": sum(parameter.numel() for parameter in model.parameters()),
        "best_epoch": max(history, key=lambda row: row["validation"]["answer_accuracy"])["epoch"],
        "validation": validation,
        "test": test,
        "history": history,
        "elapsed_seconds": time.perf_counter() - started,
        "checkpoint": str(full_checkpoint),
        "fusion_checkpoint": str(fusion_checkpoint) if fusion_checkpoint.exists() else None,
    }
    result_path = args.output_dir / "result.json"
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    if test is None:
        print(
            f"val_acc={validation['answer_accuracy']:.4f} validation_only=true "
            f"result={result_path}",
            flush=True,
        )
    else:
        print(
            f"test_acc={test['answer_accuracy']:.4f} "
            f"test_R@1={test['retrieval_recall@1']:.4f} "
            f"test_MRR={test['retrieval_mrr']:.4f} result={result_path}",
            flush=True,
        )


if __name__ == "__main__":
    main()
