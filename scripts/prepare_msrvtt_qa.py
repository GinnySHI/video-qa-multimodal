"""Prepare the official MSRVTT-QA split as a compact multimodal feature store.

Unlike the distributed MSVD clips, MSR-VTT videos retain their soundtracks.
The script therefore produces genuine visual, acoustic, and ASR-text masks and
is the primary dataset preparation entry point for multimodal ablations.
"""

from __future__ import annotations

import argparse
import json
import math
import time
from collections import Counter
from pathlib import Path

import numpy as np
import torch
from transformers import (
    CLIPModel,
    CLIPProcessor,
    WhisperForConditionalGeneration,
    WhisperProcessor,
)

try:
    from scripts.prepare_msvd_qa import (
        SPLITS,
        encode_audio,
        encode_clip_images,
        encode_clip_texts,
        extract_audio,
        normalize_answer,
        question_type,
        safe_extract_tar,
        sample_video_frames,
    )
except ModuleNotFoundError:  # Direct script execution.
    from prepare_msvd_qa import (
        SPLITS,
        encode_audio,
        encode_clip_images,
        encode_clip_texts,
        extract_audio,
        normalize_answer,
        question_type,
        safe_extract_tar,
        sample_video_frames,
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--archive",
        type=Path,
        default=Path("data/msrvtt_qa/raw/msrvttqa.tar.gz"),
    )
    parser.add_argument("--work-dir", type=Path, default=Path("data/msrvtt_qa/work"))
    parser.add_argument("--output", type=Path, default=Path("data/msrvtt_qa/msrvtt_qa_features.pt"))
    parser.add_argument("--windows", type=int, default=4)
    parser.add_argument("--frames-per-window", type=int, default=2)
    parser.add_argument("--clip-model", default="openai/clip-vit-base-patch32")
    parser.add_argument("--whisper-model", default="openai/whisper-base")
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    parser.add_argument("--question-batch-size", type=int, default=256)
    parser.add_argument("--no-asr", action="store_true")
    parser.add_argument(
        "--max-videos", type=int, help="Debug-only prefix; omit for standard results"
    )
    return parser.parse_args()


def find_one(root: Path, name: str) -> Path:
    matches = [path for path in root.rglob(name) if path.is_file()]
    if len(matches) != 1:
        raise FileNotFoundError(f"expected one {name} under {root}, found {len(matches)}")
    return matches[0]


def load_annotations(root: Path) -> tuple[dict, dict]:
    annotations = {}
    paths = {}
    for split in SPLITS:
        path = find_one(root, f"{split}_qa.json")
        paths[split] = str(path)
        annotations[split] = json.loads(path.read_text(encoding="utf-8"))
    return annotations, paths


def build_video_index(root: Path) -> dict[int, Path]:
    index = {}
    for extension in ("*.mp4", "*.avi", "*.webm", "*.mov", "*.mkv"):
        for path in root.rglob(extension):
            stem = path.stem.lower().removeprefix("video").removeprefix("vid")
            if stem.isdigit():
                index[int(stem)] = path
    return index


def main() -> None:
    args = parse_args()
    if args.windows <= 0 or args.frames_per_window <= 0:
        raise ValueError("windows and frames-per-window must be positive")
    device_name = "cuda" if args.device == "auto" and torch.cuda.is_available() else args.device
    if device_name == "auto":
        device_name = "cpu"
    device = torch.device(device_name)
    print(f"device={device}")

    extracted = args.work_dir / "extracted"
    safe_extract_tar(args.archive, extracted)
    annotations, annotation_paths = load_annotations(extracted)
    video_index = build_video_index(extracted)
    annotated_video_ids = sorted(
        {int(row["video_id"]) for rows in annotations.values() for row in rows}
    )
    missing = [video_id for video_id in annotated_video_ids if video_id not in video_index]
    if missing:
        raise FileNotFoundError(f"missing {len(missing)} annotated videos, e.g. {missing[:5]}")
    video_ids = annotated_video_ids[: args.max_videos] if args.max_videos else annotated_video_ids

    clip_model = CLIPModel.from_pretrained(args.clip_model).to(device).eval()
    clip_processor = CLIPProcessor.from_pretrained(args.clip_model)
    whisper_model = (
        WhisperForConditionalGeneration.from_pretrained(args.whisper_model).to(device).eval()
    )
    whisper_processor = WhisperProcessor.from_pretrained(args.whisper_model)
    cache_dir = args.work_dir / "feature_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    video_rows = []

    for position, video_id in enumerate(video_ids, 1):
        cache_path = cache_dir / f"video{video_id}.npz"
        if not cache_path.exists():
            video_path = video_index[video_id]
            frames, duration, frame_groups = sample_video_frames(
                video_path, args.windows, args.frames_per_window
            )
            visual, visual_consistency = encode_clip_images(
                frames, frame_groups, clip_model, clip_processor, device
            )
            raw_audio = extract_audio(video_path)
            acoustic, text, audio_text_mask, transcript, audio_text_quality = encode_audio(
                raw_audio,
                duration,
                args.windows,
                whisper_model,
                whisper_processor,
                clip_model,
                clip_processor,
                device,
                not args.no_asr,
            )
            modality_mask = np.ones((args.windows, 3), dtype=bool)
            modality_mask[:, 1:] = audio_text_mask
            quality = np.zeros((args.windows, 3, 3), dtype=np.float32)
            quality[:, 0, 0] = math.log1p(args.frames_per_window)
            quality[:, 0, 1] = visual_consistency
            quality[:, 0, 2] = 1.0
            quality[:, 1:] = audio_text_quality
            timestamps = (
                (np.arange(args.windows, dtype=np.float32) + 0.5)
                * max(duration, 1e-3)
                / args.windows
            )
            np.savez_compressed(
                cache_path,
                visual=visual.astype(np.float16),
                audio=acoustic.astype(np.float16),
                text=text.astype(np.float16),
                modality_mask=modality_mask,
                quality=quality.astype(np.float16),
                timestamps=timestamps,
                duration=np.float32(duration),
                transcript=np.asarray(transcript),
            )
        with np.load(cache_path) as row:
            video_rows.append({name: row[name].copy() for name in row.files})
        if position == 1 or position % 50 == 0 or position == len(video_ids):
            elapsed = time.perf_counter() - started
            rate = position / max(elapsed, 1e-6)
            eta = (len(video_ids) - position) / max(rate, 1e-6)
            print(
                f"videos={position}/{len(video_ids)} rate={rate:.2f}/s eta={eta/60:.1f}m",
                flush=True,
            )

    video_id_to_index = {video_id: index for index, video_id in enumerate(video_ids)}
    train_answers = [normalize_answer(row["answer"]) for row in annotations["train"]]
    answer_counts = Counter(train_answers)
    answer_vocab = sorted(answer_counts, key=lambda answer: (-answer_counts[answer], answer))
    answer_to_id = {answer: index for index, answer in enumerate(answer_vocab)}
    split_store = {}
    for split, rows in annotations.items():
        selected = [row for row in rows if int(row["video_id"]) in video_id_to_index]
        questions = [str(row["question"]) for row in selected]
        print(f"encoding {split} questions={len(questions)}", flush=True)
        question_embeddings = encode_clip_texts(
            questions,
            clip_model,
            clip_processor,
            device,
            args.question_batch_size,
        )
        answers = [normalize_answer(row["answer"]) for row in selected]
        split_store[split] = {
            "question_ids": torch.tensor([int(row["id"]) for row in selected]),
            "video_ids": torch.tensor([int(row["video_id"]) for row in selected]),
            "video_indices": torch.tensor(
                [video_id_to_index[int(row["video_id"])] for row in selected]
            ),
            "question_embeddings": torch.from_numpy(question_embeddings.astype(np.float16)),
            "answer_ids": torch.tensor([answer_to_id.get(answer, -1) for answer in answers]),
            "questions": questions,
            "answers": answers,
            "question_types": [question_type(question) for question in questions],
        }

    def stack(name: str) -> torch.Tensor:
        return torch.from_numpy(np.stack([row[name] for row in video_rows]))

    counts = {name: len(rows) for name, rows in annotations.items()}
    store = {
        "metadata": {
            "dataset": "MSRVTT-QA",
            "official_split": annotation_paths,
            "annotation_counts": counts,
            "video_count": len(video_ids),
            "windows": args.windows,
            "frames_per_window": args.frames_per_window,
            "clip_model": args.clip_model,
            "whisper_model": args.whisper_model,
            "text_modality": "Whisper ASR encoded by CLIP text tower",
            "feature_dtype": "float16",
        },
        "answer_vocab": answer_vocab,
        "answer_counts": dict(answer_counts),
        "videos": {
            "video_ids": torch.tensor(video_ids),
            "visual": stack("visual"),
            "audio": stack("audio"),
            "text": stack("text"),
            "modality_mask": stack("modality_mask").bool(),
            "quality": stack("quality"),
            "timestamps": stack("timestamps").float(),
            "durations": stack("duration").float(),
            "transcripts": [str(row["transcript"]) for row in video_rows],
        },
        "splits": split_store,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    torch.save(store, args.output)
    print(f"saved={args.output} size_mb={args.output.stat().st_size / 2**20:.1f}")


if __name__ == "__main__":
    main()
