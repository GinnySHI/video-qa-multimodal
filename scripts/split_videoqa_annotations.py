"""Create leakage-safe train/validation/test JSONL splits grouped by video_id."""

from __future__ import annotations

import argparse
import json
import random
from collections import Counter, defaultdict
from pathlib import Path


def read_records(path: Path):
    if path.suffix.lower() == ".jsonl":
        with path.open("r", encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        for key in ("annotations", "questions", "data"):
            if isinstance(data.get(key), list):
                return data[key]
    if not isinstance(data, list):
        raise ValueError("input must be a JSON list/JSONL or contain annotations/questions/data")
    return data


def write_jsonl(path: Path, records) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--video-key", default="video_id")
    parser.add_argument("--train-ratio", type=float, default=0.70)
    parser.add_argument("--validation-ratio", type=float, default=0.15)
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args()
    if args.train_ratio <= 0 or args.validation_ratio <= 0:
        raise ValueError("split ratios must be positive")
    if args.train_ratio + args.validation_ratio >= 1:
        raise ValueError("train_ratio + validation_ratio must be less than 1")

    records = read_records(args.input)
    grouped = defaultdict(list)
    for record in records:
        if args.video_key not in record:
            raise KeyError(f"record missing {args.video_key}: {record}")
        grouped[str(record[args.video_key])].append(record)
    video_ids = sorted(grouped)
    random.Random(args.seed).shuffle(video_ids)
    train_end = max(1, round(len(video_ids) * args.train_ratio))
    validation_end = train_end + max(1, round(len(video_ids) * args.validation_ratio))
    assignments = {
        "train": video_ids[:train_end],
        "validation": video_ids[train_end:validation_end],
        "test": video_ids[validation_end:],
    }
    if not assignments["test"]:
        raise ValueError("too few videos for three non-empty splits")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    summary = {"seed": args.seed, "video_key": args.video_key, "splits": {}}
    for split_name, ids in assignments.items():
        split_records = [record for video_id in ids for record in grouped[video_id]]
        write_jsonl(args.output_dir / f"{split_name}.jsonl", split_records)
        question_types = Counter(
            str(record.get("question_type", "unknown")) for record in split_records
        )
        summary["splits"][split_name] = {
            "videos": len(ids),
            "questions": len(split_records),
            "question_types": dict(sorted(question_types.items())),
        }
    (args.output_dir / "split_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
