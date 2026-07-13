"""Prepare the official MUSIC-AVQA train/val/test split for learned fusion.

MUSIC-AVQA is used as the primary multimodal benchmark because its distributed
videos retain synchronized audio and its annotations identify visual, audio,
and audio-visual questions.  Instrumental audio is encoded acoustically with
Whisper; ASR text is intentionally masked because transcription of music would
mostly be hallucinated text rather than a trustworthy subtitle modality.
"""

from __future__ import annotations

import argparse
import ast
import json
import math
import random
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
        encode_clip_images,
        encode_clip_texts,
        extract_audio,
        l2_normalize,
        normalize_answer,
        sample_video_frames,
    )
except ModuleNotFoundError:  # Direct ``python scripts/prepare_music_avqa.py`` execution.
    from prepare_msvd_qa import (
        encode_clip_images,
        encode_clip_texts,
        extract_audio,
        l2_normalize,
        normalize_answer,
        sample_video_frames,
    )

SPLIT_FILES = {"train": "avqa-train.json", "val": "avqa-val.json", "test": "avqa-test.json"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data/music_avqa/raw"))
    parser.add_argument("--work-dir", type=Path, default=Path("data/music_avqa/work"))
    parser.add_argument(
        "--output", type=Path, default=Path("data/music_avqa/music_avqa_features.pt")
    )
    parser.add_argument("--windows", type=int, default=4)
    parser.add_argument("--frames-per-window", type=int, default=2)
    parser.add_argument("--clip-model", default="openai/clip-vit-base-patch32")
    parser.add_argument("--whisper-model", default="openai/whisper-base")
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    parser.add_argument("--question-batch-size", type=int, default=256)
    parser.add_argument(
        "--split-mode",
        choices=("official", "video_disjoint"),
        default="official",
        help="Use the published QA split or a supplementary 80/10/10 split grouped by video.",
    )
    parser.add_argument(
        "--split-seed",
        type=int,
        default=2026,
        help="Seed for the supplementary video-disjoint split.",
    )
    parser.add_argument(
        "--max-videos", type=int, help="Debug-only prefix; omit for standard results"
    )
    parser.add_argument(
        "--start-video-index",
        type=int,
        default=0,
        help="Cache-only range start after sorting video IDs.",
    )
    parser.add_argument(
        "--feature-shards",
        type=int,
        default=1,
        help="Number of disjoint feature-cache workers.",
    )
    parser.add_argument(
        "--feature-shard-index",
        type=int,
        default=0,
        help="Zero-based worker index used with --feature-shards.",
    )
    parser.add_argument(
        "--cache-only",
        action="store_true",
        help="Populate this worker's cache shard without assembling a .pt store.",
    )
    return parser.parse_args()


def parse_type(value) -> tuple[str, str]:
    if isinstance(value, str):
        try:
            value = ast.literal_eval(value)
        except (SyntaxError, ValueError):
            value = [value]
    values = list(value) if isinstance(value, (list, tuple)) else [str(value)]
    relation = str(values[0]) if values else "Unknown"
    category = str(values[1]) if len(values) > 1 else "Unknown"
    return relation, category


def make_video_disjoint_split(
    annotations: dict[str, list[dict]], seed: int = 2026
) -> dict[str, list[dict]]:
    """Regroup all official questions so no video occurs in two splits.

    The published MUSIC-AVQA JSON files partition QA pairs, not video IDs.  This
    deterministic supplementary split is therefore reported separately from
    official benchmark numbers and is useful for measuring unseen-video
    generalization without changing the model or features.
    """
    rows = [row for split in ("train", "val", "test") for row in annotations[split]]
    # The official files contain a handful of repeated (video, question, answer)
    # triples.  Deduplicate only for this non-official diagnostic split.
    unique_rows = {}
    for row in rows:
        key = (
            str(row["video_id"]),
            " ".join(str(row["question_content"]).lower().split()),
            normalize_answer(row["anser"]),
        )
        unique_rows.setdefault(key, row)
    rows = list(unique_rows.values())

    video_ids = sorted({str(row["video_id"]) for row in rows})
    random.Random(seed).shuffle(video_ids)
    train_end = int(0.8 * len(video_ids))
    val_end = train_end + int(0.1 * len(video_ids))
    membership = {
        video_id: split
        for split, values in (
            ("train", video_ids[:train_end]),
            ("val", video_ids[train_end:val_end]),
            ("test", video_ids[val_end:]),
        )
        for video_id in values
    }
    result = {split: [] for split in ("train", "val", "test")}
    for row in rows:
        result[membership[str(row["video_id"])]].append(row)
    return result


def select_feature_shard(video_ids: list[str], shard_count: int, shard_index: int) -> list[str]:
    if shard_count < 1 or not 0 <= shard_index < shard_count:
        raise ValueError("feature shard index must be in [0, shard_count)")
    return [
        video_id for index, video_id in enumerate(video_ids) if index % shard_count == shard_index
    ]


@torch.inference_mode()
def encode_acoustic_windows(
    audio: np.ndarray,
    windows: int,
    model: WhisperForConditionalGeneration,
    processor: WhisperProcessor,
    device: torch.device,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    dimension = int(model.config.d_model)
    if audio.size < windows * 800:
        return (
            np.zeros((windows, dimension), dtype=np.float32),
            np.zeros(windows, dtype=bool),
            np.zeros((windows, 3), dtype=np.float32),
        )
    segments = []
    for window in range(windows):
        start = int(window * len(audio) / windows)
        end = int((window + 1) * len(audio) / windows)
        segments.append(audio[start:end])
    inputs = processor(segments, sampling_rate=16000, return_tensors="pt")
    hidden = model.get_encoder()(input_features=inputs.input_features.to(device)).last_hidden_state
    rows = []
    mask = []
    quality = []
    for index, segment in enumerate(segments):
        rms = float(np.sqrt(np.mean(segment**2))) if segment.size else 0.0
        # A silent interval is still a valid acoustic observation.  Availability
        # means that an audio stream covers the window; RMS remains a separate
        # quality signal for the learned reliability gate.
        available = segment.size >= 800
        valid_tokens = min(hidden.shape[1], max(1, int(len(segment) / 16000 * 50)))
        vector = hidden[index, :valid_tokens].float().mean(dim=0).cpu().numpy()
        rows.append(vector if available else np.zeros(dimension, dtype=np.float32))
        mask.append(available)
        quality.append(
            [math.log1p(valid_tokens), 1.0, float(np.clip(rms * 10.0, 0.0, 1.0))]
            if available
            else [0.0, 0.0, 0.0]
        )
    normalized = l2_normalize(np.stack(rows))
    normalized[~np.asarray(mask)] = 0.0
    return normalized, np.asarray(mask, dtype=bool), np.asarray(quality, dtype=np.float32)


def main() -> None:
    args = parse_args()
    if args.feature_shards < 1 or not 0 <= args.feature_shard_index < args.feature_shards:
        raise ValueError("feature shard index must be in [0, feature_shards)")
    if args.feature_shards > 1 and not args.cache_only:
        raise ValueError("sharded extraction requires --cache-only; assemble after workers finish")
    if args.start_video_index and not args.cache_only:
        raise ValueError("--start-video-index is only valid with --cache-only")
    device_name = "cuda" if args.device == "auto" and torch.cuda.is_available() else args.device
    if device_name == "auto":
        device_name = "cpu"
    device = torch.device(device_name)
    print(f"device={device}")
    official_annotations = {
        split: json.loads((args.data_dir / filename).read_text(encoding="utf-8"))
        for split, filename in SPLIT_FILES.items()
    }
    annotations = (
        make_video_disjoint_split(official_annotations, args.split_seed)
        if args.split_mode == "video_disjoint"
        else official_annotations
    )
    video_ids = sorted({str(row["video_id"]) for rows in annotations.values() for row in rows})
    if args.max_videos:
        video_ids = video_ids[: args.max_videos]
    if args.start_video_index:
        video_ids = video_ids[args.start_video_index :]
    video_paths = {path.stem: path for path in (args.data_dir / "videos").glob("*.mp4")}
    missing = [video_id for video_id in video_ids if video_id not in video_paths]
    if missing:
        raise FileNotFoundError(f"missing {len(missing)} MUSIC-AVQA videos, e.g. {missing[:5]}")

    clip_model = CLIPModel.from_pretrained(args.clip_model).to(device).eval()
    clip_processor = CLIPProcessor.from_pretrained(args.clip_model)
    whisper_model = (
        WhisperForConditionalGeneration.from_pretrained(args.whisper_model).to(device).eval()
    )
    whisper_processor = WhisperProcessor.from_pretrained(args.whisper_model)
    cache_dir = args.work_dir / "feature_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    feature_video_ids = select_feature_shard(
        video_ids, args.feature_shards, args.feature_shard_index
    )
    started = time.perf_counter()

    for position, video_id in enumerate(feature_video_ids, 1):
        cache_path = cache_dir / f"{video_id}.npz"
        cache_valid = False
        if cache_path.exists():
            with np.load(cache_path) as cached:
                version = int(cached["feature_version"]) if "feature_version" in cached.files else 0
                cache_valid = version == 2
        if not cache_valid:
            video_path = video_paths[video_id]
            frames, duration, frame_groups = sample_video_frames(
                video_path, args.windows, args.frames_per_window
            )
            visual, consistency = encode_clip_images(
                frames, frame_groups, clip_model, clip_processor, device
            )
            raw_audio = extract_audio(video_path)
            acoustic, audio_mask, audio_quality = encode_acoustic_windows(
                raw_audio, args.windows, whisper_model, whisper_processor, device
            )
            modality_mask = np.zeros((args.windows, 3), dtype=bool)
            modality_mask[:, 0] = True
            modality_mask[:, 1] = audio_mask
            quality = np.zeros((args.windows, 3, 3), dtype=np.float32)
            quality[:, 0, 0] = math.log1p(args.frames_per_window)
            quality[:, 0, 1] = consistency
            quality[:, 0, 2] = 1.0
            quality[:, 1] = audio_quality
            timestamps = (
                (np.arange(args.windows, dtype=np.float32) + 0.5)
                * max(duration, 1e-3)
                / args.windows
            )
            np.savez_compressed(
                cache_path,
                visual=visual.astype(np.float16),
                audio=acoustic.astype(np.float16),
                text=np.zeros((args.windows, 512), dtype=np.float16),
                modality_mask=modality_mask,
                quality=quality.astype(np.float16),
                timestamps=timestamps,
                duration=np.float32(duration),
                feature_version=np.int32(2),
            )
        if not args.cache_only:
            with np.load(cache_path) as item:
                rows.append({name: item[name].copy() for name in item.files})
        if position == 1 or position % 50 == 0 or position == len(feature_video_ids):
            elapsed = time.perf_counter() - started
            rate = position / max(elapsed, 1e-6)
            eta = (len(feature_video_ids) - position) / max(rate, 1e-6)
            print(
                f"videos={position}/{len(feature_video_ids)} rate={rate:.2f}/s "
                f"eta={eta/60:.1f}m shard={args.feature_shard_index}/{args.feature_shards}",
                flush=True,
            )

    if args.cache_only:
        print(
            f"cache_complete shard={args.feature_shard_index}/{args.feature_shards} "
            f"videos={len(feature_video_ids)} cache={cache_dir}",
            flush=True,
        )
        return

    video_lookup = {video_id: index for index, video_id in enumerate(video_ids)}
    train_answers = [normalize_answer(row["anser"]) for row in annotations["train"]]
    answer_counts = Counter(train_answers)
    answer_vocab = sorted(answer_counts, key=lambda answer: (-answer_counts[answer], answer))
    answer_to_id = {answer: index for index, answer in enumerate(answer_vocab)}
    split_store = {}
    for split, items in annotations.items():
        selected = [item for item in items if str(item["video_id"]) in video_lookup]
        questions = [str(item["question_content"]) for item in selected]
        print(f"encoding {split} questions={len(questions)}", flush=True)
        question_embeddings = encode_clip_texts(
            questions,
            clip_model,
            clip_processor,
            device,
            args.question_batch_size,
        )
        answers = [normalize_answer(item["anser"]) for item in selected]
        type_pairs = [parse_type(item.get("type", [])) for item in selected]
        split_store[split] = {
            "question_ids": torch.tensor([int(item["question_id"]) for item in selected]),
            "video_ids": torch.tensor([video_lookup[str(item["video_id"])] for item in selected]),
            "video_indices": torch.tensor(
                [video_lookup[str(item["video_id"])] for item in selected]
            ),
            "question_embeddings": torch.from_numpy(question_embeddings.astype(np.float16)),
            "answer_ids": torch.tensor([answer_to_id.get(answer, -1) for answer in answers]),
            "questions": questions,
            "answers": answers,
            "question_types": [f"{relation}/{category}" for relation, category in type_pairs],
            "question_relations": [relation for relation, _ in type_pairs],
        }

    def stack(name: str) -> torch.Tensor:
        return torch.from_numpy(np.stack([row[name] for row in rows]))

    mask = stack("modality_mask").bool()
    split_video_ids = {
        split: {str(item["video_id"]) for item in items} for split, items in annotations.items()
    }
    store = {
        "metadata": {
            "dataset": "MUSIC-AVQA",
            "official_split": SPLIT_FILES,
            "split_mode": args.split_mode,
            "split_seed": args.split_seed if args.split_mode == "video_disjoint" else None,
            "video_disjoint": args.split_mode == "video_disjoint",
            "official_annotation_counts": {
                name: len(items) for name, items in official_annotations.items()
            },
            "annotation_counts": {name: len(items) for name, items in annotations.items()},
            "split_video_counts": {name: len(values) for name, values in split_video_ids.items()},
            "split_video_overlap": {
                "train_val": len(split_video_ids["train"] & split_video_ids["val"]),
                "train_test": len(split_video_ids["train"] & split_video_ids["test"]),
                "val_test": len(split_video_ids["val"] & split_video_ids["test"]),
            },
            "video_count": len(video_ids),
            "video_file_bytes": sum(video_paths[video_id].stat().st_size for video_id in video_ids),
            "feature_cache_version": 2,
            "windows": args.windows,
            "frames_per_window": args.frames_per_window,
            "clip_model": args.clip_model,
            "whisper_model": args.whisper_model,
            "text_modality": "masked: MUSIC-AVQA has no subtitles; ASR on instrumental music is unreliable",
            "feature_dtype": "float16",
            "modality_window_coverage": {
                "visual": float(mask[..., 0].float().mean()),
                "audio": float(mask[..., 1].float().mean()),
                "text": float(mask[..., 2].float().mean()),
            },
        },
        "answer_vocab": answer_vocab,
        "answer_counts": dict(answer_counts),
        "videos": {
            "video_ids": torch.arange(len(video_ids)),
            "original_video_ids": video_ids,
            "visual": stack("visual"),
            "audio": stack("audio"),
            "text": stack("text"),
            "modality_mask": mask,
            "quality": stack("quality"),
            "timestamps": stack("timestamps").float(),
            "durations": stack("duration").float(),
            "transcripts": ["" for _ in rows],
        },
        "splits": split_store,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    torch.save(store, args.output)
    print(f"saved={args.output} size_mb={args.output.stat().st_size / 2**20:.1f}")


if __name__ == "__main__":
    main()
