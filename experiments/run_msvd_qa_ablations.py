"""Run reproducible open-ended VideoQA ablations and aggregate seed results."""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

ABLATIONS = {
    "A0_visual_mean": ["--fusion-kind", "mean", "--modalities", "visual"],
    "A1_equal_mean_all": [
        "--fusion-kind",
        "mean",
        "--modalities",
        "visual",
        "audio",
        "text",
    ],
    "A2_no_audio": ["--modalities", "visual", "text"],
    "A3_no_text": ["--modalities", "visual", "audio"],
    "A4_uniform_gate": ["--uniform-gate"],
    "A5_no_cross_modal": ["--no-cross-modal"],
    "A6_no_temporal": ["--no-temporal"],
    "A7_full": [],
}

MUSIC_AVQA_ABLATIONS = {
    "Q0_question_only": [
        "--fusion-kind",
        "mean",
        "--modalities",
        "visual",
        "--no-question-router",
        "--question-only",
        "--contrastive-weight",
        "0",
    ],
    "A0_visual_mean": [
        "--fusion-kind",
        "mean",
        "--modalities",
        "visual",
        "--no-question-router",
    ],
    "A1_audio_mean": [
        "--fusion-kind",
        "mean",
        "--modalities",
        "audio",
        "--no-question-router",
    ],
    "A2_equal_mean_av": [
        "--fusion-kind",
        "mean",
        "--modalities",
        "visual",
        "audio",
        "--no-question-router",
    ],
    "A3_visual_learned": ["--modalities", "visual", "--no-question-router"],
    "A4_audio_learned": ["--modalities", "audio", "--no-question-router"],
    "A5_uniform_gate": ["--modalities", "visual", "audio", "--uniform-gate"],
    "A6_no_cross_modal": [
        "--modalities",
        "visual",
        "audio",
        "--no-cross-modal",
    ],
    "A7_no_temporal": ["--modalities", "visual", "audio", "--no-temporal"],
    "A8_no_question_router": [
        "--modalities",
        "visual",
        "audio",
        "--no-question-router",
    ],
    "A9_full": ["--modalities", "visual", "audio"],
}

METRICS = (
    "answer_accuracy",
    "answer_top5_accuracy",
    "retrieval_recall@1",
    "retrieval_recall@5",
    "retrieval_mrr",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/msvd_qa/msvd_qa_features.pt"))
    parser.add_argument("--output-dir", type=Path, default=Path("experiments/msvd_qa/ablations"))
    parser.add_argument("--seeds", type=int, nargs="+", default=[2026, 2027, 2028])
    parser.add_argument("--epochs", type=int, default=20)
    parser.add_argument("--patience", type=int, default=5)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--questions-per-video", type=int, default=3)
    parser.add_argument("--learning-rate", type=float, default=2e-4)
    parser.add_argument("--fusion-learning-rate", type=float, default=5e-5)
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    parser.add_argument("--profile", choices=("three_modal", "music_avqa"), default="three_modal")
    parser.add_argument("--only", nargs="+")
    parser.add_argument("--force", action="store_true")
    return parser.parse_args()


def run_one(args: argparse.Namespace, ablations: dict, name: str, seed: int) -> dict:
    run_dir = args.output_dir / name / f"seed{seed}"
    result_path = run_dir / "result.json"
    if result_path.exists() and not args.force:
        return json.loads(result_path.read_text(encoding="utf-8"))
    command = [
        sys.executable,
        "scripts/train_msvd_qa.py",
        "--data",
        str(args.data),
        "--output-dir",
        str(run_dir),
        "--name",
        name,
        "--seed",
        str(seed),
        "--epochs",
        str(args.epochs),
        "--patience",
        str(args.patience),
        "--batch-size",
        str(args.batch_size),
        "--questions-per-video",
        str(args.questions_per_video),
        "--learning-rate",
        str(args.learning_rate),
        "--fusion-learning-rate",
        str(args.fusion_learning_rate),
        "--device",
        args.device,
        *ablations[name],
    ]
    print("RUN", " ".join(command), flush=True)
    run_dir.mkdir(parents=True, exist_ok=True)
    with (run_dir / "train.log").open("w", encoding="utf-8") as log:
        completed = subprocess.run(
            command,
            stdout=log,
            stderr=subprocess.STDOUT,
            text=True,
            check=False,
        )
    if completed.returncode:
        tail = (run_dir / "train.log").read_text(encoding="utf-8", errors="replace")[-4000:]
        raise RuntimeError(f"{name} seed={seed} failed\n{tail}")
    return json.loads(result_path.read_text(encoding="utf-8"))


def aggregate(results: dict) -> list[dict]:
    rows = []
    for name, runs in results.items():
        row = {"experiment": name, "seeds": [run["seed"] for run in runs]}
        for split in ("validation", "test"):
            for metric in METRICS:
                values = np.asarray([run[split][metric] for run in runs], dtype=np.float64)
                row[f"{split}_{metric}_mean"] = float(values.mean())
                row[f"{split}_{metric}_std"] = float(values.std(ddof=1)) if len(values) > 1 else 0.0
        row["parameters"] = int(runs[0]["model_parameters"])
        row["mean_elapsed_seconds"] = float(np.mean([run["elapsed_seconds"] for run in runs]))
        rows.append(row)
    return rows


def aggregate_relations(results: dict) -> list[dict]:
    """Aggregate Audio/Visual/Audio-Visual accuracy across random seeds."""
    rows = []
    for name, runs in results.items():
        relations = sorted(
            {relation for run in runs for relation in run["test"]["by_question_relation"]}
        )
        for relation in relations:
            available = [
                run["test"]["by_question_relation"][relation]
                for run in runs
                if relation in run["test"]["by_question_relation"]
            ]
            values = np.asarray([item["accuracy"] for item in available], dtype=np.float64)
            row = {
                "experiment": name,
                "relation": relation,
                "accuracy_mean": float(values.mean()),
                "accuracy_std": float(values.std(ddof=1)) if len(values) > 1 else 0.0,
                "questions": int(available[0]["questions"]),
            }
            for modality in ("visual", "audio", "text"):
                gates = np.asarray(
                    [
                        item.get("question_router_gate_means", {}).get(modality, 0.0)
                        for item in available
                    ],
                    dtype=np.float64,
                )
                row[f"{modality}_router_gate_mean"] = float(gates.mean())
                row[f"{modality}_router_gate_std"] = (
                    float(gates.std(ddof=1)) if len(gates) > 1 else 0.0
                )
            rows.append(row)
    return rows


def paired_cluster_deltas(
    results: dict, full_name: str = "A9_full", samples: int = 1000, seed: int = 2026
) -> list[dict]:
    """Bootstrap paired per-question accuracy differences, clustered by video."""
    if full_name not in results:
        return []
    full_by_seed = {run["seed"]: run for run in results[full_name]}
    rows = []
    for name, runs in results.items():
        differences = []
        video_ids = None
        for run in runs:
            full = full_by_seed.get(run["seed"])
            if full is None:
                continue
            full_questions = full["test"].get("per_question")
            ablated_questions = run["test"].get("per_question")
            if not full_questions or not ablated_questions:
                continue
            if full_questions["video_ids"] != ablated_questions["video_ids"]:
                raise ValueError(f"per-question order differs for paired comparison: {name}")
            video_ids = np.asarray(full_questions["video_ids"], dtype=np.int64)
            differences.append(
                np.asarray(full_questions["answer_correct"], dtype=np.float64)
                - np.asarray(ablated_questions["answer_correct"], dtype=np.float64)
            )
        if not differences or video_ids is None:
            continue
        mean_difference = np.stack(differences).mean(axis=0)
        cluster_ids, inverse = np.unique(video_ids, return_inverse=True)
        cluster_sums = np.bincount(inverse, weights=mean_difference)
        cluster_counts = np.bincount(inverse)
        rng = np.random.default_rng(seed)
        distribution = np.empty(samples, dtype=np.float64)
        for sample_index in range(samples):
            selected = rng.integers(0, len(cluster_ids), size=len(cluster_ids))
            distribution[sample_index] = (
                cluster_sums[selected].sum() / cluster_counts[selected].sum()
            )
        rows.append(
            {
                "full_model": full_name,
                "ablated_model": name,
                "accuracy_delta": float(mean_difference.mean()),
                "ci95_low": float(np.quantile(distribution, 0.025)),
                "ci95_high": float(np.quantile(distribution, 0.975)),
                "seeds": len(differences),
                "clusters": int(len(cluster_ids)),
                "bootstrap_samples": samples,
            }
        )
    return rows


def markdown_report(
    dataset: dict,
    rows: list[dict],
    relation_rows: list[dict],
    delta_rows: list[dict],
) -> str:
    lines = [
        f"# {dataset.get('dataset', 'VideoQA')} ablation results",
        "",
        f"Split mode: `{dataset.get('split_mode', 'official')}`; "
        f"videos: {dataset.get('video_count', 'unknown')}; "
        f"seeds are reported as mean +/- sample standard deviation.",
        "",
        "| Experiment | Test Acc | Top-5 Acc | Retrieval R@1 | Parameters | Time / seed |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        lines.append(
            f"| {row['experiment']} | "
            f"{row['test_answer_accuracy_mean']:.4f} +/- {row['test_answer_accuracy_std']:.4f} | "
            f"{row['test_answer_top5_accuracy_mean']:.4f} +/- "
            f"{row['test_answer_top5_accuracy_std']:.4f} | "
            f"{row['test_retrieval_recall@1_mean']:.4f} +/- "
            f"{row['test_retrieval_recall@1_std']:.4f} | "
            f"{row['parameters']:,} | {row['mean_elapsed_seconds'] / 60:.1f} min |"
        )
    lines.extend(
        [
            "",
            "## Accuracy by question relation",
            "",
            "| Experiment | Relation | Accuracy | Visual route | Audio route | Questions |",
            "|---|---|---:|---:|---:|---:|",
        ]
    )
    for row in relation_rows:
        lines.append(
            f"| {row['experiment']} | {row['relation']} | "
            f"{row['accuracy_mean']:.4f} +/- {row['accuracy_std']:.4f} | "
            f"{row['visual_router_gate_mean']:.3f} | "
            f"{row['audio_router_gate_mean']:.3f} | "
            f"{row['questions']} |"
        )
    if delta_rows:
        lines.extend(
            [
                "",
                "## Paired clustered-bootstrap deltas",
                "",
                "Positive values mean the full model is more accurate.",
                "",
                "| Full model | Compared with | Accuracy delta | 95% CI |",
                "|---|---|---:|---:|",
            ]
        )
        for row in delta_rows:
            lines.append(
                f"| {row['full_model']} | {row['ablated_model']} | "
                f"{row['accuracy_delta']:+.4f} | "
                f"[{row['ci95_low']:+.4f}, {row['ci95_high']:+.4f}] |"
            )
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    args = parse_args()
    ablations = MUSIC_AVQA_ABLATIONS if args.profile == "music_avqa" else ABLATIONS
    selected = args.only or list(ablations)
    unknown = set(selected) - set(ablations)
    if unknown:
        raise ValueError(f"unknown ablations for {args.profile}: {sorted(unknown)}")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    results = {
        name: [run_one(args, ablations, name, seed) for seed in args.seeds] for name in selected
    }
    rows = aggregate(results)
    relation_rows = aggregate_relations(results)
    delta_rows = paired_cluster_deltas(results)
    report = {
        "dataset": next(iter(results.values()))[0]["dataset"],
        "seeds": args.seeds,
        "experiments": rows,
        "relation_experiments": relation_rows,
        "paired_accuracy_deltas": delta_rows,
    }
    json_path = args.output_dir / "ablation_summary.json"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    csv_path = args.output_dir / "ablation_summary.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    relation_csv_path = args.output_dir / "relation_summary.csv"
    with relation_csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(relation_rows[0]))
        writer.writeheader()
        writer.writerows(relation_rows)
    delta_csv_path = args.output_dir / "paired_delta_summary.csv"
    if delta_rows:
        with delta_csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(delta_rows[0]))
            writer.writeheader()
            writer.writerows(delta_rows)
    markdown_path = args.output_dir / "ablation_report.md"
    markdown_path.write_text(
        markdown_report(report["dataset"], rows, relation_rows, delta_rows), encoding="utf-8"
    )
    print(f"saved={json_path}")
    print(f"saved={csv_path}")
    print(f"saved={relation_csv_path}")
    if delta_rows:
        print(f"saved={delta_csv_path}")
    print(f"saved={markdown_path}")
    for row in rows:
        print(
            f"{row['experiment']}: Acc={row['test_answer_accuracy_mean']:.4f}"
            f"+/-{row['test_answer_accuracy_std']:.4f} "
            f"R@1={row['test_retrieval_recall@1_mean']:.4f}"
            f"+/-{row['test_retrieval_recall@1_std']:.4f}"
        )


if __name__ == "__main__":
    main()
