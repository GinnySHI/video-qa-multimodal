"""
实验E：CPU vs GPU 特征提取速度对比
=====================================
用同一段视频分别在 CPU 和当前设备上计时，产出对比表。

运行两次：
  # 第一次（CPU版 torch，当前）
  python experiments/exp_e_cpu_gpu_benchmark.py

  # 装好 CUDA 版 torch 后再运行一次
  python experiments/exp_e_cpu_gpu_benchmark.py

两次结果自动追加到同一个 CSV，方便对比。
"""

import csv
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

import torch

DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
DEVICE_LABEL = f"GPU ({torch.cuda.get_device_name(0)})" if DEVICE == "cuda" else "CPU"

# 用一段较短的视频做基准（避免太慢）
# 优先找短视频；若没有，取第一个存在的
CANDIDATE_VIDEOS = [
    ROOT / "test_videos" / "1️⃣0️⃣0️⃣秒了解C编程语言 [BV1Xq4y1c7kC].mp4",
    ROOT / "test_videos" / "【晚间新闻】孙颖莎：责任与梦想（央视晚间新闻也提及了面对面采访｜20240825 p01 【晚间新闻】孙颖莎：责任与梦想（央视晚间新闻也提及了面对面采访｜20240825 [BV16nW2eEErj_p1].mp4",
    ROOT / "test_videos" / "一文讲清楚CUDA [BV1n1yfYpEQA].mp4",
    ROOT / "data"        / "iphone_bed.mp4",
]

CLIP_MODEL   = "openai/clip-vit-base-patch32"
WHISPER_MODEL = "openai/whisper-base"
SBERT_MODEL  = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
OUT_CSV = ROOT / "experiments" / "results" / "exp_e_cpu_gpu.csv"
OUT_CSV.parent.mkdir(parents=True, exist_ok=True)


def get_duration(path: str) -> float:
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json",
             "-show_streams", path],
            capture_output=True, text=True, timeout=30)
        for s in json.loads(r.stdout).get("streams", []):
            if s.get("codec_type") == "video":
                return float(s.get("duration", 0) or 0)
    except Exception:
        pass
    return 0.0


def run_benchmark(video_path: str):
    from uuid import uuid4
    from src.video_preprocessor.preprocessor import VideoPreprocessor
    from src.feature_extractor.extractor import FeatureExtractor

    video_id = uuid4()
    duration = get_duration(video_path)
    preprocessor = VideoPreprocessor()

    print(f"\n  视频: {Path(video_path).name[:50]}")
    print(f"  时长: {duration:.1f}s  设备: {DEVICE_LABEL}")

    # ── 模型加载时间 ──────────────────────────────────────────────────────
    print("  [1/5] 加载模型...", end="", flush=True)
    t0 = time.perf_counter()
    extractor = FeatureExtractor(
        clip_model_name=CLIP_MODEL,
        whisper_model_name=WHISPER_MODEL,
        sbert_model_name=SBERT_MODEL,
        device=DEVICE,
    )
    t_model_load = time.perf_counter() - t0
    print(f" {t_model_load:.2f}s")

    # ── 帧提取（纯 CPU/IO，与 GPU 无关，作为基线）──────────────────────
    print("  [2/5] 提取帧...", end="", flush=True)
    t0 = time.perf_counter()
    frames = preprocessor.extract_frames(video_path=video_path, duration=duration)
    t_frames = time.perf_counter() - t0
    print(f" {len(frames)} 帧, {t_frames:.2f}s")

    # ── 视觉特征提取（CLIP，GPU 差距最大）────────────────────────────────
    print("  [3/5] CLIP 视觉特征...", end="", flush=True)
    t0 = time.perf_counter()
    visual = extractor.extract_visual_features(frames, video_id)
    t_visual = time.perf_counter() - t0
    print(f" {len(visual)} 个, {t_visual:.2f}s")

    # ── 音频特征提取（Whisper encoder）───────────────────────────────────
    t_audio = 0.0
    n_audio = 0
    try:
        print("  [4/5] Whisper 音频特征...", end="", flush=True)
        t0 = time.perf_counter()
        audio_data = preprocessor.extract_audio(video_path, duration)
        if audio_data and len(audio_data) > 0:
            audio, _ = extractor.extract_audio_features(audio_data, video_id)
            n_audio = len(audio)
        t_audio = time.perf_counter() - t0
        print(f" {n_audio} 个, {t_audio:.2f}s")
    except Exception as e:
        print(f" 跳过 ({e})")

    # ── SBERT 文本特征（用假字幕测速）────────────────────────────────────
    from src.models.preprocessing import Subtitle
    dummy_subs = [
        Subtitle(start_time=float(i*2), end_time=float(i*2+2),
                 text=f"这是第{i+1}段测试字幕文本内容")
        for i in range(max(10, len(frames) // 2))
    ]
    print("  [5/5] SBERT 文本特征...", end="", flush=True)
    t0 = time.perf_counter()
    text = extractor.extract_text_features(dummy_subs, video_id)
    t_text = time.perf_counter() - t0
    print(f" {len(text)} 个, {t_text:.2f}s")

    t_total = t_frames + t_visual + t_audio + t_text

    return {
        "设备":           DEVICE_LABEL,
        "视频":           Path(video_path).name[:40],
        "时长(s)":        round(duration, 1),
        "帧数":           len(frames),
        "模型加载(s)":    round(t_model_load, 2),
        "帧提取(s)":      round(t_frames, 2),
        "CLIP视觉(s)":    round(t_visual, 2),
        "Whisper音频(s)": round(t_audio, 2),
        "SBERT文本(s)":   round(t_text, 2),
        "特征提取合计(s)": round(t_total, 2),
        "CLIP每帧(ms)":   round(t_visual / max(len(frames), 1) * 1000, 2),
        "torch版本":      torch.__version__,
    }


def main():
    # 找到可用视频
    video_path = None
    for p in CANDIDATE_VIDEOS:
        if p.exists():
            video_path = str(p)
            break
    if not video_path:
        print("[错误] 找不到测试视频，请检查路径")
        return

    print("=" * 60)
    print(f"实验E：CPU vs GPU 特征提取速度对比")
    print(f"  当前设备: {DEVICE_LABEL}")
    print(f"  torch: {torch.__version__}")
    print("=" * 60)

    result = run_benchmark(video_path)

    # ── 打印结果 ──────────────────────────────────────────────────────────
    print(f"\n{'='*60}")
    print(f"结果汇总 [{DEVICE_LABEL}]")
    print(f"{'='*60}")
    for k, v in result.items():
        print(f"  {k:<20}: {v}")

    # ── 追加到 CSV（两次运行会有两行，CPU 和 GPU 各一行）────────────────
    file_exists = OUT_CSV.exists()
    with open(OUT_CSV, "a", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(result.keys()))
        if not file_exists:
            writer.writeheader()
        writer.writerow(result)

    print(f"\n结果已追加到: {OUT_CSV}")

    # ── 如果已有两次数据，自动计算加速比 ────────────────────────────────
    rows = []
    with open(OUT_CSV, "r", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    if len(rows) >= 2:
        print(f"\n{'='*60}")
        print("GPU vs CPU 加速比（论文用）")
        print(f"{'='*60}")
        cpu_row = next((r for r in rows if r["设备"].startswith("CPU")), None)
        gpu_row = next((r for r in rows if r["设备"].startswith("GPU")), None)
        if cpu_row and gpu_row:
            metrics = [
                ("CLIP视觉(s)",     "CLIP 视觉特征提取"),
                ("Whisper音频(s)",  "Whisper 音频特征提取"),
                ("SBERT文本(s)",    "SBERT 文本特征提取"),
                ("特征提取合计(s)", "特征提取总计"),
            ]
            print(f"{'阶段':<20} {'CPU(s)':>8} {'GPU(s)':>8} {'加速比':>8}")
            print("-" * 50)
            for field, label in metrics:
                cpu_t = float(cpu_row.get(field, 0) or 0)
                gpu_t = float(gpu_row.get(field, 0) or 0)
                ratio = cpu_t / gpu_t if gpu_t > 0 else float("inf")
                print(f"{label:<20} {cpu_t:>8.2f} {gpu_t:>8.2f} {ratio:>7.1f}×")
    else:
        print(f"\n当前是第 {len(rows)} 次运行（需要 2 次才能计算加速比）")
        if DEVICE == "cpu":
            print("请安装 CUDA 版 torch 后再运行一次")


if __name__ == "__main__":
    main()
