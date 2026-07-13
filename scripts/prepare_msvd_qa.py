"""Prepare the official MSVD-QA split as a compact multimodal feature store.

The script is resumable at video granularity.  It samples frames for CLIP,
extracts Whisper encoder states from the soundtrack, transcribes speech once
per clip, and embeds that transcript with the same CLIP text tower used for
questions.  MSVD-QA has no human subtitle track, so the text modality is
explicitly recorded as ASR-derived rather than presented as ground truth.
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import tarfile
import time
from collections import Counter
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

import cv2
import numpy as np
import torch
from PIL import Image
from transformers import (
    CLIPModel,
    CLIPProcessor,
    WhisperForConditionalGeneration,
    WhisperProcessor,
)

SPLITS = ("train", "val", "test")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tar", type=Path, default=Path("data/msvd_qa/raw/YouTubeClips.tar"))
    parser.add_argument(
        "--annotations",
        type=Path,
        default=Path("data/msvd_qa/annotations/MSVD-QA"),
    )
    parser.add_argument(
        "--mapping", type=Path, default=Path("data/msvd_qa/raw/youtube_mapping.txt")
    )
    parser.add_argument("--work-dir", type=Path, default=Path("data/msvd_qa/work"))
    parser.add_argument("--output", type=Path, default=Path("data/msvd_qa/msvd_qa_features.pt"))
    parser.add_argument("--windows", type=int, default=4)
    parser.add_argument("--frames-per-window", type=int, default=2)
    parser.add_argument("--clip-model", default="openai/clip-vit-base-patch32")
    parser.add_argument("--whisper-model", default="openai/whisper-base")
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    parser.add_argument("--question-batch-size", type=int, default=256)
    parser.add_argument(
        "--no-asr", action="store_true", help="Keep acoustic features but omit ASR text"
    )
    parser.add_argument(
        "--max-videos", type=int, help="Debug-only prefix; omit for standard results"
    )
    return parser.parse_args()


def normalize_answer(answer: str) -> str:
    return " ".join(str(answer).strip().lower().split())


def question_type(question: str) -> str:
    first = str(question).strip().lower().split(maxsplit=1)
    return first[0].rstrip("?,.!:") if first else "unknown"


def safe_extract_tar(archive: Path, destination: Path) -> None:
    marker = destination / ".extracted"
    if marker.exists():
        return
    destination.mkdir(parents=True, exist_ok=True)
    root = destination.resolve()
    with tarfile.open(archive) as handle:
        for member in handle.getmembers():
            target = (destination / member.name).resolve()
            if root not in target.parents and target != root:
                raise ValueError(f"unsafe tar member: {member.name}")
        handle.extractall(destination, filter="data")
    marker.write_text("ok\n", encoding="utf-8")


def read_mapping(path: Path) -> Dict[int, str]:
    result: Dict[int, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        source, target = line.rsplit(maxsplit=1)
        result[int(target.removeprefix("vid"))] = source
    if len(result) != 1970:
        raise ValueError(f"expected 1970 mapping rows, found {len(result)}")
    return result


def locate_video(video_root: Path, stem: str) -> Path:
    matches = [path for path in video_root.rglob(f"{stem}.*") if path.is_file()]
    if len(matches) != 1:
        raise FileNotFoundError(f"expected one video for {stem}, found {len(matches)}")
    return matches[0]


def l2_normalize(array: np.ndarray) -> np.ndarray:
    return array / np.maximum(np.linalg.norm(array, axis=-1, keepdims=True), 1e-8)


def sample_video_frames(
    path: Path, windows: int, frames_per_window: int
) -> Tuple[List[Image.Image], float, List[List[int]]]:
    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        raise RuntimeError(f"cannot open video: {path}")
    frame_count = max(int(capture.get(cv2.CAP_PROP_FRAME_COUNT)), 1)
    fps = float(capture.get(cv2.CAP_PROP_FPS))
    fps = fps if math.isfinite(fps) and fps > 1e-3 else 25.0
    duration = frame_count / fps
    frames: List[Image.Image] = []
    window_indices: List[List[int]] = []
    for window in range(windows):
        start = window / windows
        end = (window + 1) / windows
        positions = np.linspace(start, end, frames_per_window + 2)[1:-1]
        indices: List[int] = []
        for position in positions:
            frame_index = min(int(position * frame_count), frame_count - 1)
            capture.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
            ok, frame = capture.read()
            if not ok:
                continue
            frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            indices.append(len(frames))
            frames.append(Image.fromarray(frame))
        window_indices.append(indices)
    capture.release()
    if not frames or any(not indices for indices in window_indices):
        raise RuntimeError(f"failed to sample every temporal window from {path}")
    return frames, duration, window_indices


def extract_audio(path: Path) -> np.ndarray:
    command = [
        "ffmpeg",
        "-v",
        "error",
        "-i",
        str(path),
        "-map",
        "0:a:0?",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-f",
        "f32le",
        "pipe:1",
    ]
    completed = subprocess.run(command, capture_output=True, check=False)
    if completed.returncode != 0 or not completed.stdout:
        return np.empty(0, dtype=np.float32)
    audio = np.frombuffer(completed.stdout, dtype="<f4").copy()
    return np.clip(audio, -1.0, 1.0)


@torch.inference_mode()
def encode_clip_images(
    frames: List[Image.Image],
    window_indices: List[List[int]],
    model: CLIPModel,
    processor: CLIPProcessor,
    device: torch.device,
) -> Tuple[np.ndarray, np.ndarray]:
    inputs = processor(images=frames, return_tensors="pt")
    inputs = {name: value.to(device) for name, value in inputs.items()}
    embeddings = model.get_image_features(**inputs).float().cpu().numpy()
    embeddings = l2_normalize(embeddings)
    pooled = []
    consistency = []
    for indices in window_indices:
        rows = embeddings[indices]
        mean = l2_normalize(rows.mean(axis=0, keepdims=True))[0]
        pooled.append(mean)
        consistency.append(float(np.clip(np.mean(rows @ mean), 0.0, 1.0)))
    return np.stack(pooled), np.asarray(consistency, dtype=np.float32)


@torch.inference_mode()
def encode_clip_texts(
    texts: Iterable[str],
    model: CLIPModel,
    processor: CLIPProcessor,
    device: torch.device,
    batch_size: int,
) -> np.ndarray:
    values = list(texts)
    batches = []
    for start in range(0, len(values), batch_size):
        inputs = processor(
            text=values[start : start + batch_size],
            return_tensors="pt",
            padding=True,
            truncation=True,
            max_length=77,
        )
        inputs = {name: value.to(device) for name, value in inputs.items()}
        batch = model.get_text_features(**inputs).float().cpu().numpy()
        batches.append(l2_normalize(batch))
    return np.concatenate(batches) if batches else np.empty((0, 512), dtype=np.float32)


@torch.inference_mode()
def encode_audio(
    audio: np.ndarray,
    duration: float,
    windows: int,
    model: WhisperForConditionalGeneration,
    processor: WhisperProcessor,
    clip_model: CLIPModel,
    clip_processor: CLIPProcessor,
    device: torch.device,
    run_asr: bool,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, str, np.ndarray]:
    acoustic_dim = int(model.config.d_model)
    text_dim = int(clip_model.config.projection_dim)
    if audio.size < 1600 or float(np.sqrt(np.mean(audio**2))) < 1e-4:
        return (
            np.zeros((windows, acoustic_dim), dtype=np.float32),
            np.zeros((windows, text_dim), dtype=np.float32),
            np.zeros((windows, 2), dtype=bool),
            "",
            np.zeros((windows, 2, 3), dtype=np.float32),
        )

    inputs = processor(audio, sampling_rate=16000, return_tensors="pt")
    input_features = inputs.input_features.to(device)
    hidden = model.get_encoder()(input_features=input_features).last_hidden_state[0]
    valid_tokens = min(hidden.shape[0], max(1, int(min(duration, 30.0) * 50)))
    hidden = hidden[:valid_tokens].float().cpu().numpy()
    acoustic = []
    for window in range(windows):
        start = int(window * valid_tokens / windows)
        end = max(start + 1, int((window + 1) * valid_tokens / windows))
        acoustic.append(hidden[start:end].mean(axis=0))
    acoustic_array = l2_normalize(np.stack(acoustic))

    transcript = ""
    if run_asr:
        generated = model.generate(input_features=input_features, max_new_tokens=64)
        transcript = processor.batch_decode(generated, skip_special_tokens=True)[0].strip()
    if transcript:
        text_vector = encode_clip_texts(
            [transcript], clip_model, clip_processor, device, batch_size=1
        )[0]
        text = np.repeat(text_vector[None, :], windows, axis=0)
    else:
        text = np.zeros((windows, text_dim), dtype=np.float32)

    rms = float(np.clip(np.sqrt(np.mean(audio**2)) * 10.0, 0.0, 1.0))
    words = len(transcript.split())
    modality_mask = np.zeros((windows, 2), dtype=bool)
    modality_mask[:, 0] = True
    modality_mask[:, 1] = bool(transcript)
    quality = np.zeros((windows, 2, 3), dtype=np.float32)
    quality[:, 0] = (math.log1p(valid_tokens / windows), 1.0, rms)
    quality[:, 1] = (math.log1p(words), 1.0, min(words / 8.0, 1.0))
    return acoustic_array, text, modality_mask, transcript, quality


def load_annotations(directory: Path) -> Dict[str, List[dict]]:
    result = {}
    for split in SPLITS:
        path = directory / f"{split}_qa.json"
        result[split] = json.loads(path.read_text(encoding="utf-8"))
    counts = {name: len(rows) for name, rows in result.items()}
    if counts != {"train": 30933, "val": 6415, "test": 13157}:
        raise ValueError(f"unexpected MSVD-QA split sizes: {counts}")
    return result


def main() -> None:
    args = parse_args()
    if args.windows <= 0 or args.frames_per_window <= 0:
        raise ValueError("windows and frames-per-window must be positive")
    device_name = "cuda" if args.device == "auto" and torch.cuda.is_available() else args.device
    if device_name == "auto":
        device_name = "cpu"
    device = torch.device(device_name)
    print(f"device={device}")

    safe_extract_tar(args.tar, args.work_dir / "extracted")
    mapping = read_mapping(args.mapping)
    annotations = load_annotations(args.annotations)
    video_ids = sorted(mapping)
    if args.max_videos:
        video_ids = video_ids[: args.max_videos]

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
        cache_path = cache_dir / f"vid{video_id}.npz"
        if not cache_path.exists():
            video_path = locate_video(args.work_dir / "extracted", mapping[video_id])
            frames, duration, frame_groups = sample_video_frames(
                video_path, args.windows, args.frames_per_window
            )
            visual, visual_consistency = encode_clip_images(
                frames, frame_groups, clip_model, clip_processor, device
            )
            audio = extract_audio(video_path)
            acoustic, text, audio_text_mask, transcript, audio_text_quality = encode_audio(
                audio,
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
        if position == 1 or position % 25 == 0 or position == len(video_ids):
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

    store = {
        "metadata": {
            "dataset": "MSVD-QA",
            "official_split": {
                "train": "vid1-vid1200",
                "val": "vid1201-vid1450",
                "test": "vid1451-vid1970",
            },
            "annotation_counts": {name: len(rows) for name, rows in annotations.items()},
            "video_count": len(video_ids),
            "windows": args.windows,
            "frames_per_window": args.frames_per_window,
            "clip_model": args.clip_model,
            "whisper_model": args.whisper_model,
            "text_modality": "Whisper ASR encoded by CLIP text tower; MSVD-QA has no human subtitles",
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
