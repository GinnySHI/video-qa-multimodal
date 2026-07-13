"""Evaluate temporal retrieval with bootstrap confidence intervals.

Input JSONL rows require ``scores`` and either ``positive_mask`` or
``positive_indices``. Optional ``question_type`` enables per-type error analysis.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np


def load_rows(path: Path):
    with path.open("r", encoding="utf-8") as handle:
        rows = [json.loads(line) for line in handle if line.strip()]
    if not rows:
        raise ValueError(f"empty predictions file: {path}")
    return rows


def per_question_metrics(row: dict) -> dict:
    scores = np.asarray(row["scores"], dtype=np.float64)
    if "positive_mask" in row:
        positives = np.asarray(row["positive_mask"], dtype=bool)
    else:
        positives = np.zeros(len(scores), dtype=bool)
        positives[np.asarray(row["positive_indices"], dtype=int)] = True
    if len(scores) != len(positives) or not positives.any():
        raise ValueError(f"invalid positive labels for {row.get('question_id')}")
    ranking = np.argsort(-scores, kind="stable")
    first_rank = int(np.flatnonzero(positives[ranking])[0]) + 1
    return {
        "recall@1": float(first_rank <= 1),
        "recall@3": float(first_rank <= 3),
        "recall@5": float(first_rank <= 5),
        "mrr": 1.0 / first_rank,
    }


def aggregate(items):
    return {key: float(np.mean([item[key] for item in items])) for key in items[0]}


def bootstrap(rows, items, samples: int, seed: int):
    """Cluster bootstrap by video so questions from one video stay dependent."""
    rng = np.random.default_rng(seed)
    values = {key: [] for key in items[0]}
    clusters = defaultdict(list)
    for index, row in enumerate(rows):
        clusters[str(row.get("video_id", f"question-{index}"))].append(index)
    cluster_ids = sorted(clusters)
    for _ in range(samples):
        sampled_clusters = rng.choice(cluster_ids, size=len(cluster_ids), replace=True)
        indices = [index for cluster_id in sampled_clusters for index in clusters[cluster_id]]
        for key in values:
            values[key].append(float(np.mean([items[index][key] for index in indices])))
    return {
        key: [float(np.quantile(metric, 0.025)), float(np.quantile(metric, 0.975))]
        for key, metric in values.items()
    }


def align_baseline(rows, baseline_rows):
    baseline = {str(row["question_id"]): row for row in baseline_rows}
    missing = [str(row["question_id"]) for row in rows if str(row["question_id"]) not in baseline]
    if missing:
        raise ValueError(f"baseline missing {len(missing)} question ids, e.g. {missing[:3]}")
    return [baseline[str(row["question_id"])] for row in rows]


def paired_delta_report(rows, current, baseline, samples: int, seed: int):
    deltas = [{key: item[key] - base[key] for key in item} for item, base in zip(current, baseline)]
    return {
        "point_estimate": aggregate(deltas),
        "bootstrap_95_ci": bootstrap(rows, deltas, samples, seed),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("predictions", type=Path)
    parser.add_argument("--bootstrap-samples", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--baseline", type=Path, help="Optional baseline JSONL for paired deltas")
    args = parser.parse_args()

    rows = load_rows(args.predictions)
    metrics = [per_question_metrics(row) for row in rows]
    by_type = defaultdict(list)
    for row, item in zip(rows, metrics):
        by_type[str(row.get("question_type", "unknown"))].append(item)
    report = {
        "questions": len(rows),
        "point_estimate": aggregate(metrics),
        "bootstrap_95_ci": bootstrap(rows, metrics, args.bootstrap_samples, args.seed),
        "by_question_type": {
            name: {"questions": len(items), **aggregate(items)}
            for name, items in sorted(by_type.items())
        },
        "bootstrap_samples": args.bootstrap_samples,
        "seed": args.seed,
    }
    if args.baseline:
        baseline_rows = align_baseline(rows, load_rows(args.baseline))
        baseline_metrics = [per_question_metrics(row) for row in baseline_rows]
        report["baseline"] = aggregate(baseline_metrics)
        report["paired_delta_vs_baseline"] = paired_delta_report(
            rows, metrics, baseline_metrics, args.bootstrap_samples, args.seed
        )
    output = json.dumps(report, ensure_ascii=False, indent=2)
    print(output)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output, encoding="utf-8")


if __name__ == "__main__":
    main()
