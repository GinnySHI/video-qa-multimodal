"""
实验D：视频时长对处理性能的影响
==================================
测量不同时长视频的各阶段处理耗时。

前置步骤（先用 ffmpeg 切割视频）：
    ffmpeg -i data/iphone_bed.mp4 -t 30  -c copy data/test_30s.mp4
    ffmpeg -i data/iphone_bed.mp4 -t 60  -c copy data/test_60s.mp4
    ffmpeg -i data/iphone_bed.mp4 -t 90  -c copy data/test_90s.mp4
    ffmpeg -i data/iphone_bed.mp4 -t 120 -c copy data/test_120s.mp4

运行方式（推荐在 Docker 容器内）：
    docker exec -it <app容器名> python experiments/exp_d_video_length.py

结果保存到 experiments/results_d_videolength.csv
"""

import csv
import json
import os
import subprocess
import sys
import time
from uuid import uuid4

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import torch

# ── 配置 ────────────────────────────────────────────────────────────────────
CLIP_MODEL    = "openai/clip-vit-base-patch32"
WHISPER_MODEL = "openai/whisper-base"
SBERT_MODEL   = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
WINDOW_SIZE = 2.0

# 测试视频文件列表（确保切割步骤已完成）
TEST_VIDEOS = [
    ("data/test_30s.mp4",    "30s"),
    ("data/test_60s.mp4",    "60s"),
    ("data/test_90s.mp4",    "90s"),
    ("data/test_120s.mp4",   "120s"),
    ("data/iphone_bed.mp4",  "185.8s（完整）"),
]
# ── 配置结束 ─────────────────────────────────────────────────────────────────


def get_video_duration(video_path: str) -> float:
    """用 ffprobe 获取视频时长（秒）"""
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json",
             "-show_streams", video_path],
            capture_output=True, text=True, timeout=30
        )
        info = json.loads(result.stdout)
        for s in info.get("streams", []):
            if s.get("codec_type") == "video":
                return float(s.get("duration", 0))
    except Exception:
        pass
    return 0.0


def run_experiment_for_video(video_path: str, label: str, extractor, preprocessor):
    """对单个视频执行完整特征提取流程，返回各阶段耗时字典"""
    video_id = uuid4()
    duration = get_video_duration(video_path)
    result = {"视频标签": label, "实际时长(s)": round(duration, 1)}

    print(f"\n[{label}] 视频路径: {video_path}，时长: {duration:.1f}s")

    # 阶段1：视频预处理（帧提取）
    print(f"  阶段1: 视频预处理...", end="", flush=True)
    t0 = time.perf_counter()
    frames = preprocessor.extract_frames(video_path=video_path, duration=duration)
    t_preprocess = time.perf_counter() - t0
    result["提取帧数"] = len(frames)
    result["预处理时间(s)"] = round(t_preprocess, 2)
    print(f" {len(frames)} 帧，{t_preprocess:.2f}s")

    # 阶段2：视觉特征提取（CLIP）
    print(f"  阶段2: CLIP 视觉特征...", end="", flush=True)
    t0 = time.perf_counter()
    visual = extractor.extract_visual_features(frames, video_id)
    t_visual = time.perf_counter() - t0
    result["视觉特征数"] = len(visual)
    result["视觉特征时间(s)"] = round(t_visual, 2)
    print(f" {len(visual)} 个，{t_visual:.2f}s")

    # 阶段3：音频特征提取（Whisper）
    print(f"  阶段3: Whisper 音频特征...", end="", flush=True)
    t0 = time.perf_counter()
    audio = []
    try:
        audio_data = preprocessor.extract_audio(video_path, duration)
        if audio_data and len(audio_data) > 0:
            audio, _ = extractor.extract_audio_features(audio_data, video_id)
    except Exception as e:
        print(f" 跳过（{e}）", end="")
    t_audio = time.perf_counter() - t0
    result["音频特征数"] = len(audio)
    result["音频特征时间(s)"] = round(t_audio, 2)
    print(f" {len(audio)} 个，{t_audio:.2f}s")

    # 阶段4：文本特征提取（SBERT）
    print(f"  阶段4: SBERT 文本特征...", end="", flush=True)
    t0 = time.perf_counter()
    text = []
    try:
        subtitles = preprocessor.extract_subtitles(video_path)
        if subtitles:
            text = extractor.extract_text_features(subtitles, video_id)
    except Exception as e:
        print(f" 跳过（{e}）", end="")
    t_text = time.perf_counter() - t0
    result["文本特征数"] = len(text)
    result["文本特征时间(s)"] = round(t_text, 2)
    print(f" {len(text)} 个，{t_text:.2f}s")

    # 阶段5：多模态融合
    print(f"  阶段5: 多模态融合...", end="", flush=True)
    t0 = time.perf_counter()
    fused = extractor.fuse_features(
        visual_features=visual,
        audio_features=audio,
        text_features=text,
        video_id=video_id,
        window_size=WINDOW_SIZE,
    )
    t_fuse = time.perf_counter() - t0
    result["融合特征数"] = len(fused)
    result["融合时间(s)"] = round(t_fuse, 2)
    print(f" {len(fused)} 个，{t_fuse:.2f}s")

    # 总时间
    t_feature_total = t_visual + t_audio + t_text + t_fuse
    t_total = t_preprocess + t_feature_total
    result["特征提取总时间(s)"] = round(t_feature_total, 2)
    result["总处理时间(s)"] = round(t_total, 2)

    print(f"  ✓ 总计: 预处理={t_preprocess:.2f}s + 特征提取={t_feature_total:.2f}s = {t_total:.2f}s")
    return result


def main():
    print("=" * 70)
    print("实验D：视频时长对处理性能的影响")
    print(f"  设备: {DEVICE}")
    print(f"  测试视频数: {len(TEST_VIDEOS)}")
    print("=" * 70)

    # 检查视频文件是否存在
    missing = [p for p, _ in TEST_VIDEOS if not os.path.exists(p)]
    if missing:
        print("\n[警告] 以下视频文件不存在，请先运行 ffmpeg 切割命令：")
        for p in missing:
            print(f"  {p}")
        print("\n切割命令：")
        print("  ffmpeg -i data/iphone_bed.mp4 -t 30  -c copy data/test_30s.mp4")
        print("  ffmpeg -i data/iphone_bed.mp4 -t 60  -c copy data/test_60s.mp4")
        print("  ffmpeg -i data/iphone_bed.mp4 -t 90  -c copy data/test_90s.mp4")
        print("  ffmpeg -i data/iphone_bed.mp4 -t 120 -c copy data/test_120s.mp4")
        # 跳过不存在的，继续处理存在的
        TEST_VIDEOS_VALID = [(p, l) for p, l in TEST_VIDEOS if os.path.exists(p)]
    else:
        TEST_VIDEOS_VALID = TEST_VIDEOS

    if not TEST_VIDEOS_VALID:
        print("[错误] 没有可用的测试视频，退出。")
        return

    # 一次性加载模型（避免重复加载）
    print("\n加载多模态模型（仅加载一次）...")
    from src.video_preprocessor.preprocessor import VideoPreprocessor
    from src.feature_extractor.extractor import FeatureExtractor

    t_load = time.perf_counter()
    extractor = FeatureExtractor(
        clip_model_name=CLIP_MODEL,
        whisper_model_name=WHISPER_MODEL,
        sbert_model_name=SBERT_MODEL,
        device=DEVICE,
    )
    preprocessor = VideoPreprocessor()
    print(f"模型加载完成，耗时 {time.perf_counter()-t_load:.1f}s")

    # 逐视频实验
    all_results = []
    for video_path, label in TEST_VIDEOS_VALID:
        res = run_experiment_for_video(video_path, label, extractor, preprocessor)
        all_results.append(res)

    # ── 打印汇总表 ────────────────────────────────────────────────────────
    print("\n\n" + "=" * 70)
    print("汇总结果（论文用）")
    print("=" * 70)
    print(f"{'视频':>12} {'时长':>7} {'帧数':>6} {'预处理':>8} {'特征提取':>9} {'融合':>7} {'总计':>8}")
    print("-" * 70)
    for r in all_results:
        print(
            f"{r['视频标签']:>12} "
            f"{r['实际时长(s)']:>6.1f}s "
            f"{r['提取帧数']:>6} "
            f"{r['预处理时间(s)']:>7.1f}s "
            f"{r['特征提取总时间(s)']:>8.1f}s "
            f"{r['融合时间(s)']:>6.1f}s "
            f"{r['总处理时间(s)']:>7.1f}s"
        )

    # 拟合线性关系：处理时间 = a * 时长 + b
    if len(all_results) >= 2:
        durations = [r["实际时长(s)"] for r in all_results]
        totals = [r["总处理时间(s)"] for r in all_results]
        import numpy as np
        coeffs = np.polyfit(durations, totals, 1)
        print(f"\n线性拟合：处理时间 ≈ {coeffs[0]:.3f} × 时长(s) + {coeffs[1]:.1f}s")
        print(f"  即每秒视频约需 {coeffs[0]:.2f}s 处理时间")

    # ── 保存 CSV ─────────────────────────────────────────────────────────
    out_path = "experiments/results_d_videolength.csv"
    if all_results:
        with open(out_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=list(all_results[0].keys()))
            writer.writeheader()
            writer.writerows(all_results)
        print(f"\n结果已保存至 {out_path}")


if __name__ == "__main__":
    main()
