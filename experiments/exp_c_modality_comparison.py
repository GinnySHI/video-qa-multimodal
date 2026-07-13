"""
实验C：单模态 vs 多模态 特征检索效果对比
=========================================
比较四种策略：纯视觉(CLIP)、纯文本(SBERT)、纯音频(Whisper)、多模态融合

运行方式（需要在项目根目录，且已安装依赖）：
    # 方式1：本地环境已装好依赖
    python experiments/exp_c_modality_comparison.py

    # 方式2：在 Docker 容器内运行（推荐，确保模型已下载）
    docker cp experiments/exp_c_modality_comparison.py <app容器名>:/app/experiments/
    docker exec -it <app容器名> python experiments/exp_c_modality_comparison.py

结果保存到 experiments/results_c_modality.csv
人工评分表保存到 experiments/scoring_sheet_c.txt

重要：运行前请先观看视频，根据实际内容修改下方 QUESTIONS 列表
"""

import csv
import os
import sys
import time

# 确保能导入 src 模块
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import faiss
import numpy as np
import torch
from transformers import CLIPModel, CLIPProcessor

# ── 配置区（请根据实际情况修改）────────────────────────────────────────────
VIDEO_PATH = "data/iphone_bed.mp4"   # 测试视频路径
VIDEO_ID_STR = "exp-c-test-video"    # 实验用临时 ID
TOP_K = 5                             # 检索 Top-K 片段
CLIP_MODEL = "openai/clip-vit-base-patch32"
WHISPER_MODEL = "openai/whisper-base"
SBERT_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
WINDOW_SIZE = 2.0  # 特征融合时间窗口（秒）

# ── 测试问题（请先观看视频，根据实际内容填写你知道答案的问题）──────────────
# 每个问题长度需在 10~500 字符之间
QUESTIONS = [
    "视频中展示的是什么类型的电子产品，请描述其外观特征？",
    "视频中展示的设备放置在什么物体或表面上？",
    "视频画面中的背景环境有哪些主要元素？",
    "视频中拍摄的主要物体是什么颜色或外观风格？",
    "视频中是否出现了设备的屏幕或界面内容？",
    "视频的整体光线和拍摄风格是什么样的？",
    "视频中是否有品牌名称或文字信息出现？",
    "视频中展示的设备有哪些可见的物理特征？",
    "视频的主要拍摄角度或构图方式是怎样的？",
    "根据视频内容，这个视频的主要主题是什么？",
]
# ── 配置结束 ─────────────────────────────────────────────────────────────────


def extract_all_features(video_path: str):
    """提取视频的三种单模态特征，返回 (visual, audio, text, fused)"""
    from uuid import UUID, uuid4
    from src.video_preprocessor.preprocessor import VideoPreprocessor
    from src.feature_extractor.extractor import FeatureExtractor

    video_id = uuid4()
    preprocessor = VideoPreprocessor()

    print(f"\n[1/4] 提取视频帧...", end="", flush=True)
    # 先获取时长
    import subprocess, json as _json
    probe = subprocess.run(
        ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_streams", video_path],
        capture_output=True, text=True, timeout=30
    )
    duration = None
    try:
        info = _json.loads(probe.stdout)
        for s in info.get("streams", []):
            if s.get("codec_type") == "video":
                duration = float(s.get("duration", 0)) or None
                break
    except Exception:
        pass

    frames = preprocessor.extract_frames(video_path=video_path, duration=duration)
    print(f" {len(frames)} 帧")

    print(f"[2/4] 加载多模态模型（CLIP + Whisper + SBERT）...", flush=True)
    extractor = FeatureExtractor(
        clip_model_name=CLIP_MODEL,
        whisper_model_name=WHISPER_MODEL,
        sbert_model_name=SBERT_MODEL,
        device=DEVICE,
    )

    print(f"[3/4] 提取视觉特征 (CLIP)...", end="", flush=True)
    t0 = time.perf_counter()
    visual = extractor.extract_visual_features(frames, video_id)
    print(f" {len(visual)} 个，{time.perf_counter()-t0:.1f}s")

    print(f"[4a] 提取音频特征 (Whisper)...", end="", flush=True)
    audio = []
    t0 = time.perf_counter()
    try:
        audio_data = preprocessor.extract_audio(video_path, duration)
        if audio_data and len(audio_data) > 0:
            audio, _ = extractor.extract_audio_features(audio_data, video_id)
    except Exception as e:
        print(f" 跳过（{e}）")
    if audio:
        print(f" {len(audio)} 个，{time.perf_counter()-t0:.1f}s")

    print(f"[4b] 提取文本特征 (SBERT)...", end="", flush=True)
    text = []
    t0 = time.perf_counter()
    try:
        subtitles = preprocessor.extract_subtitles(video_path)
        if subtitles:
            text = extractor.extract_text_features(subtitles, video_id)
    except Exception as e:
        print(f" 跳过（{e}）")
    if text:
        print(f" {len(text)} 个，{time.perf_counter()-t0:.1f}s")
    else:
        print(f" 0 个（无字幕流）")

    print(f"[4c] 融合多模态特征...", end="", flush=True)
    t0 = time.perf_counter()
    fused = extractor.fuse_features(
        visual_features=visual,
        audio_features=audio,
        text_features=text,
        video_id=video_id,
        window_size=WINDOW_SIZE,
    )
    print(f" {len(fused)} 个，{time.perf_counter()-t0:.1f}s")

    return visual, audio, text, fused


def build_index(features, dim: int = 512) -> faiss.IndexFlatIP:
    """将特征列表写入 FAISS IndexFlatIP"""
    index = faiss.IndexFlatIP(dim)
    if not features:
        return index
    embeddings = np.array([f.embedding for f in features], dtype=np.float32)
    # 截断或零填充至 dim
    if embeddings.shape[1] != dim:
        new_emb = np.zeros((len(embeddings), dim), dtype=np.float32)
        copy_dim = min(embeddings.shape[1], dim)
        new_emb[:, :copy_dim] = embeddings[:, :copy_dim]
        embeddings = new_emb
    norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
    embeddings = embeddings / (norms + 1e-8)
    index.add(embeddings)
    return index


def encode_question_clip(question: str, dim: int = 512) -> np.ndarray:
    """使用 CLIP 文本编码器编码问题，与视觉特征共享语义空间"""
    model = CLIPModel.from_pretrained(CLIP_MODEL).to(DEVICE)
    processor = CLIPProcessor.from_pretrained(CLIP_MODEL)
    model.eval()
    inputs = processor(text=[question], return_tensors="pt", padding=True,
                       truncation=True, max_length=77)
    inputs = {k: v.to(DEVICE) for k, v in inputs.items()}
    with torch.no_grad():
        feat = model.get_text_features(**inputs)
    if hasattr(feat, "text_embeds"):
        feat = feat.text_embeds
    elif hasattr(feat, "pooler_output"):
        feat = feat.pooler_output
    feat = torch.nn.functional.normalize(feat, p=2, dim=1)
    return feat.cpu().numpy()[0]


def search_index(index: faiss.IndexFlatIP, query: np.ndarray, top_k: int):
    """返回 (scores, indices) 各 shape (top_k,)"""
    if index.ntotal == 0:
        return np.zeros(top_k), np.full(top_k, -1)
    k = min(top_k, index.ntotal)
    scores, ids = index.search(query.reshape(1, -1), k)
    return scores[0], ids[0]


def main():
    print("=" * 70)
    print("实验C：单模态 vs 多模态 特征检索效果对比")
    print(f"  视频: {VIDEO_PATH}")
    print(f"  设备: {DEVICE}")
    print("=" * 70)

    # ── 提取特征 ──────────────────────────────────────────────────────────
    visual, audio, text, fused = extract_all_features(VIDEO_PATH)

    # ── 构建各模态 FAISS 索引 ─────────────────────────────────────────────
    print("\n构建 FAISS 索引...")
    idx_visual = build_index(visual)
    idx_audio  = build_index(audio)
    idx_text   = build_index(text)
    idx_fused  = build_index(fused)
    print(f"  视觉索引: {idx_visual.ntotal} 向量")
    print(f"  音频索引: {idx_audio.ntotal} 向量")
    print(f"  文本索引: {idx_text.ntotal} 向量")
    print(f"  多模态索引: {idx_fused.ntotal} 向量")

    # ── 预先加载 CLIP（避免每次重复加载）─────────────────────────────────
    print("\n加载 CLIP 文本编码器（用于问题编码）...", end="", flush=True)
    clip_model = CLIPModel.from_pretrained(CLIP_MODEL).to(DEVICE).eval()
    clip_proc  = CLIPProcessor.from_pretrained(CLIP_MODEL)
    print(" 完成")

    def encode_q(q: str) -> np.ndarray:
        inputs = clip_proc(text=[q], return_tensors="pt", padding=True,
                           truncation=True, max_length=77)
        inputs = {k: v.to(DEVICE) for k, v in inputs.items()}
        with torch.no_grad():
            feat = clip_model.get_text_features(**inputs)
        if hasattr(feat, "text_embeds"):
            feat = feat.text_embeds
        elif hasattr(feat, "pooler_output"):
            feat = feat.pooler_output
        feat = torch.nn.functional.normalize(feat, p=2, dim=1)
        return feat.cpu().numpy()[0]

    # ── 逐题检索 ──────────────────────────────────────────────────────────
    print("\n" + "=" * 70)
    print("开始逐题检索（Top-1 相似度分数）")
    print("=" * 70)

    records = []
    for qi, question in enumerate(QUESTIONS, 1):
        q_vec = encode_q(question)

        scores_v, _ = search_index(idx_visual, q_vec, TOP_K)
        scores_a, _ = search_index(idx_audio,  q_vec, TOP_K)
        scores_t, _ = search_index(idx_text,   q_vec, TOP_K)
        scores_f, _ = search_index(idx_fused,  q_vec, TOP_K)

        top1_v = float(scores_v[0]) if len(scores_v) > 0 else 0.0
        top1_a = float(scores_a[0]) if len(scores_a) > 0 else 0.0
        top1_t = float(scores_t[0]) if len(scores_t) > 0 else 0.0
        top1_f = float(scores_f[0]) if len(scores_f) > 0 else 0.0

        avg_v = float(np.mean(scores_v[:TOP_K])) if len(scores_v) > 0 else 0.0
        avg_a = float(np.mean(scores_a[:TOP_K])) if len(scores_a) > 0 else 0.0
        avg_t = float(np.mean(scores_t[:TOP_K])) if len(scores_t) > 0 else 0.0
        avg_f = float(np.mean(scores_f[:TOP_K])) if len(scores_f) > 0 else 0.0

        print(f"\n题{qi:02d}: {question}")
        print(f"       {'策略':<10} {'Top-1相似度':>12} {'Top-5均值':>10}")
        print(f"       {'纯视觉':<10} {top1_v:>12.4f} {avg_v:>10.4f}")
        print(f"       {'纯音频':<10} {top1_a:>12.4f} {avg_a:>10.4f}")
        print(f"       {'纯文本':<10} {top1_t:>12.4f} {avg_t:>10.4f}")
        print(f"       {'多模态':<10} {top1_f:>12.4f} {avg_f:>10.4f}")

        records.append({
            "题号": qi,
            "问题": question,
            "纯视觉_top1": round(top1_v, 4),
            "纯音频_top1": round(top1_a, 4),
            "纯文本_top1": round(top1_t, 4),
            "多模态_top1": round(top1_f, 4),
            "纯视觉_top5均值": round(avg_v, 4),
            "纯音频_top5均值": round(avg_a, 4),
            "纯文本_top5均值": round(avg_t, 4),
            "多模态_top5均值": round(avg_f, 4),
            # 人工评分列（运行后手动填写 1~5 分）
            "人工评分_纯视觉": "",
            "人工评分_纯音频": "",
            "人工评分_纯文本": "",
            "人工评分_多模态": "",
        })

    # ── 汇总统计 ──────────────────────────────────────────────────────────
    print("\n\n" + "=" * 70)
    print("汇总：各策略 Top-1 相似度均值")
    print("=" * 70)
    for key, label in [("纯视觉_top1", "纯视觉"), ("纯音频_top1", "纯音频"),
                       ("纯文本_top1", "纯文本"), ("多模态_top1", "多模态融合")]:
        vals = [r[key] for r in records]
        print(f"  {label:<10}: 均值={np.mean(vals):.4f}  最大={max(vals):.4f}  最小={min(vals):.4f}")

    # ── 保存 CSV ──────────────────────────────────────────────────────────
    out_csv = "experiments/results_c_modality.csv"
    with open(out_csv, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(records[0].keys()))
        writer.writeheader()
        writer.writerows(records)
    print(f"\n结果已保存至 {out_csv}")

    # ── 生成人工评分表 ────────────────────────────────────────────────────
    score_path = "experiments/scoring_sheet_c.txt"
    with open(score_path, "w", encoding="utf-8") as f:
        f.write("人工评分表 - 实验C 单模态 vs 多模态\n")
        f.write("评分标准：1=无关，2=较差，3=一般，4=较好，5=很好\n")
        f.write("=" * 80 + "\n\n")
        for r in records:
            f.write(f"题{r['题号']:02d}: {r['问题']}\n")
            f.write(f"  纯视觉 答案：（运行时调用API获取，填写相似度{r['纯视觉_top1']:.3f}对应的时间段内容）\n")
            f.write(f"    → 评分: ___\n")
            f.write(f"  纯音频 答案：（相似度{r['纯音频_top1']:.3f}）\n")
            f.write(f"    → 评分: ___\n")
            f.write(f"  纯文本 答案：（相似度{r['纯文本_top1']:.3f}）\n")
            f.write(f"    → 评分: ___\n")
            f.write(f"  多模态 答案：（相似度{r['多模态_top1']:.3f}）\n")
            f.write(f"    → 评分: ___\n\n")
    print(f"人工评分表已保存至 {score_path}")
    print("\n下一步：")
    print("  1. 打开 scoring_sheet_c.txt")
    print("  2. 对每道题每种策略检索到的时间片段，观察视频对应内容")
    print("  3. 按 1~5 评分并填入 results_c_modality.csv 的人工评分列")
    print("  4. 将均值填入论文表格")


if __name__ == "__main__":
    main()
