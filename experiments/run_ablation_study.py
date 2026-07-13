"""
消融实验主脚本
==============
E1: 仅视觉 (CLIP 图像特征)
E2: 仅文本 (Whisper ASR → SBERT 编码)
E3: 视觉 + 文本
E4: 完整系统 (视觉 + 文本 + 音频融合)

运行流程（全自动）：
  1. Whisper ASR 转录每个视频 → 生成字幕（有缓存，中断后可续跑）
  2. 提取四种模态特征，构建 FAISS 索引
  3. 用 CLIP 文本编码器对测试问题编码，在各配置下检索 Top-3
  4. 记录响应时间，输出人工评分表

运行方式（推荐在 Docker app 容器内）：
  docker exec -it videoqa-app-1 python experiments/run_ablation_study.py

填写评分表后，运行以下命令计算指标：
  docker exec -it videoqa-app-1 python experiments/run_ablation_study.py --metrics
"""

import argparse
import json
import os
import pickle
import subprocess
import sys
import time
from pathlib import Path
from uuid import UUID, uuid4

# ─── 路径设置 ─────────────────────────────────────────────────────────────────
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

CACHE_DIR   = ROOT / "experiments" / "cache"
RESULTS_DIR = ROOT / "experiments" / "results"
CACHE_DIR.mkdir(parents=True, exist_ok=True)
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

VIDEO_DIR = ROOT / "test_videos"

# ─── 模型配置 ─────────────────────────────────────────────────────────────────
import torch
DEVICE       = "cuda" if torch.cuda.is_available() else "cpu"
CLIP_MODEL   = "openai/clip-vit-base-patch32"
WHISPER_MODEL_NAME = "base"            # openai-whisper: tiny/base/small/medium
SBERT_MODEL  = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
WINDOW_SIZE  = 2.0                     # 融合时间窗口（秒）
TOP_K        = 3                       # 检索 Top-K

# ─── 测试用例（视频 + 问题）──────────────────────────────────────────────────
# 每个视频 3 道题，共 15 道（5 视频 × 3 题）
# 'ground_truth_hint' 是给人工评分用的提示（看完视频填写正确时间段）

VIDEO_FILES = {
    "VisionPro": "【何同学】很牛，但没用丨苹果Vision Pro深度体验 [BV1c2421c7Jy].mp4",
    "CUDA":      "一文讲清楚CUDA [BV1n1yfYpEQA].mp4",
    "MathCalc":  "【武忠祥】考研高等数学微积分重点内容讲解 [BV1VDdcBYEJP].mp4",
    "News":      "【晚间新闻】孙颖莎：责任与梦想（央视晚间新闻也提及了面对面采访｜20240825 p01 【晚间新闻】孙颖莎：责任与梦想（央视晚间新闻也提及了面对面采访｜20240825 [BV16nW2eEErj_p1].mp4",
    "Vlog":      "哈基蜂的vlog [BV1W8X5BCEcf].mp4",
}

TEST_CASES = [
    # VisionPro
    {"video_key": "VisionPro", "qid": "VP1",
     "question": "视频中什么时候提到了手势操作的功能和体验？"},
    {"video_key": "VisionPro", "qid": "VP2",
     "question": "视频中作者佩戴Vision Pro时遇到了哪些不适感或使用上的问题？"},
    {"video_key": "VisionPro", "qid": "VP3",
     "question": "视频中提到了哪些Vision Pro的典型使用场景？"},
    # CUDA
    {"video_key": "CUDA", "qid": "CU1",
     "question": "视频中用粒子爆炸模拟来演示CUDA的并行优势，CPU和CUDA的表现有什么差别？"},
    {"video_key": "CUDA", "qid": "CU2",
     "question": "视频中提到了哪些GPU型号，以及它们的发行时间？"},
    {"video_key": "CUDA", "qid": "CU3",
     "question": "视频中提到了CUDA技术有哪些实际应用场景？"},
    # MathCalc
    {"video_key": "MathCalc", "qid": "MA1",
     "question": "视频中什么时候开始讲解导数的定义及其基本概念？"},
    {"video_key": "MathCalc", "qid": "MA2",
     "question": "视频讲解了哪些微积分中的重要公式或定理？"},
    {"video_key": "MathCalc", "qid": "MA3",
     "question": "视频中老师举了什么反例，说明周期函数的原函数不一定是周期函数？"},
    # News
    {"video_key": "News", "qid": "NE1",
     "question": "采访中孙颖莎表达了什么主要观点或对比赛的感受？"},
    {"video_key": "News", "qid": "NE2",
     "question": "孙颖莎在采访中谈到了哪些具体的比赛经历和成绩？"},
    {"video_key": "News", "qid": "NE3",
     "question": "视频中孙颖莎谈到了对未来训练或目标的什么看法？"},
    # Vlog
    {"video_key": "Vlog", "qid": "VL1",
     "question": "视频的后半段，拍摄者去了哪些地方或做了哪些有趣的事情？"},
    {"video_key": "Vlog", "qid": "VL2",
     "question": "这个vlog中拍摄者遇到了哪些有趣的人或发生了什么事情？"},
    {"video_key": "Vlog", "qid": "VL3",
     "question": "这个vlog的整体主题是什么，拍摄者想表达什么内容？"},
]

ABLATION_CONFIGS = {
    "E1_Visual":      ["visual"],
    "E2_Text":        ["text"],
    "E3_VisualText":  ["visual", "text"],
    "E4_Full":        ["visual", "text", "audio"],
    "E5_Audio":       ["audio"],
    "E6_AudioText":   ["audio", "text"],
}


# ═══════════════════════════════════════════════════════════════════════════════
# 步骤1：Whisper ASR 转录
# ═══════════════════════════════════════════════════════════════════════════════

def get_video_duration(video_path: str) -> float:
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_streams", video_path],
            capture_output=True, text=True, timeout=30)
        for s in json.loads(r.stdout).get("streams", []):
            if s.get("codec_type") == "video":
                return float(s.get("duration", 0) or 0)
    except Exception:
        pass
    return 0.0


def transcribe_video(video_path: str, cache_key: str) -> list[dict]:
    """
    返回字幕段列表: [{"start": float, "end": float, "text": str}, ...]
    结果缓存到 experiments/cache/{cache_key}_transcript.pkl
    """
    cache_file = CACHE_DIR / f"{cache_key}_transcript.pkl"
    if cache_file.exists():
        print(f"  [缓存] 加载 {cache_key} 的转录结果")
        with open(cache_file, "rb") as f:
            return pickle.load(f)

    print(f"  [Whisper] 开始转录: {Path(video_path).name}")
    # 提取 16kHz 单声道 WAV
    import tempfile
    tmp_wav = tempfile.mktemp(suffix=".wav")
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-i", video_path, "-ar", "16000", "-ac", "1",
             "-vn", "-f", "wav", tmp_wav, "-loglevel", "quiet"],
            check=True, timeout=300)
    except subprocess.CalledProcessError as e:
        print(f"  [警告] 音频提取失败（可能是无声视频）: {e}")
        return []

    segments = []
    try:
        import whisper
        print(f"  [Whisper] 加载 openai-whisper {WHISPER_MODEL_NAME} 模型...")
        model = whisper.load_model(WHISPER_MODEL_NAME, device=DEVICE)
        print(f"  [Whisper] 转录中（{DEVICE}）...")
        result = model.transcribe(tmp_wav, language="zh", task="transcribe",
                                  verbose=False)
        for seg in result.get("segments", []):
            text = seg["text"].strip()
            if text:
                segments.append({
                    "start": float(seg["start"]),
                    "end":   float(seg["end"]),
                    "text":  text,
                })
        print(f"  [Whisper] 识别到 {len(segments)} 段字幕")
    except ImportError:
        print("  [Whisper] openai-whisper 未安装，尝试 transformers pipeline...")
        from transformers import pipeline as hf_pipeline
        asr = hf_pipeline("automatic-speech-recognition", model=f"openai/whisper-{WHISPER_MODEL_NAME}",
                           device=0 if DEVICE == "cuda" else -1,
                           generate_kwargs={"task": "transcribe", "language": "zh"})
        out = asr(tmp_wav, return_timestamps=True, chunk_length_s=30, stride_length_s=5)
        for chunk in out.get("chunks", []):
            ts = chunk.get("timestamp", (0, 0)) or (0, 0)
            text = chunk.get("text", "").strip()
            if text:
                segments.append({"start": float(ts[0] or 0), "end": float(ts[1] or ts[0] or 0), "text": text})
        print(f"  [Whisper] 识别到 {len(segments)} 段")
    finally:
        try:
            os.remove(tmp_wav)
        except Exception:
            pass

    # 保存 SRT 文件（方便查阅）
    srt_path = RESULTS_DIR / f"{cache_key}.srt"
    with open(srt_path, "w", encoding="utf-8") as f:
        for i, seg in enumerate(segments, 1):
            def fmt(t):
                h, r = divmod(int(t), 3600)
                m, s = divmod(r, 60)
                ms = int((t - int(t)) * 1000)
                return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
            f.write(f"{i}\n{fmt(seg['start'])} --> {fmt(seg['end'])}\n{seg['text']}\n\n")
    print(f"  [Whisper] SRT 已保存: {srt_path.name}")

    with open(cache_file, "wb") as f:
        pickle.dump(segments, f)
    return segments


# ═══════════════════════════════════════════════════════════════════════════════
# 步骤2：特征提取
# ═══════════════════════════════════════════════════════════════════════════════

def extract_features_for_video(video_path: str, cache_key: str,
                                transcript: list[dict]) -> dict:
    """
    返回 {"visual": [...], "audio": [...], "text": [...], "fused": [...]}
    结果缓存到 experiments/cache/{cache_key}_features.pkl
    """
    cache_file = CACHE_DIR / f"{cache_key}_features.pkl"
    if cache_file.exists():
        print(f"  [缓存] 加载 {cache_key} 的特征向量")
        with open(cache_file, "rb") as f:
            return pickle.load(f)

    from src.video_preprocessor.preprocessor import VideoPreprocessor
    from src.feature_extractor.extractor import FeatureExtractor
    from src.models.preprocessing import Subtitle

    video_id = uuid4()
    preprocessor = VideoPreprocessor()
    duration = get_video_duration(video_path)

    print(f"  [特征] 加载模型 (CLIP + Whisper + SBERT)...", flush=True)
    extractor = FeatureExtractor(
        clip_model_name=CLIP_MODEL,
        whisper_model_name=f"openai/whisper-{WHISPER_MODEL_NAME}",
        sbert_model_name=SBERT_MODEL,
        device=DEVICE,
    )

    # 视觉特征
    print(f"  [特征] 提取视频帧...", end="", flush=True)
    frames = preprocessor.extract_frames(video_path=video_path, duration=duration)
    print(f" {len(frames)} 帧")

    print(f"  [特征] CLIP 视觉特征...", end="", flush=True)
    visual = extractor.extract_visual_features(frames, video_id)
    print(f" {len(visual)} 个")

    # 文本特征（来自 Whisper ASR 结果）
    text = []
    if transcript:
        subtitles = [Subtitle(start_time=s["start"], end_time=s["end"], text=s["text"])
                     for s in transcript]
        print(f"  [特征] SBERT 文本特征 ({len(subtitles)} 段字幕)...", end="", flush=True)
        text = extractor.extract_text_features(subtitles, video_id)
        print(f" {len(text)} 个")
    else:
        print(f"  [特征] 无字幕/转录，跳过文本特征")

    # 音频特征（Whisper 编码器）
    audio = []
    try:
        audio_data = preprocessor.extract_audio(video_path, duration)
        if audio_data and len(audio_data.audio_segments) > 0:
            print(f"  [特征] Whisper 音频编码器特征...", end="", flush=True)
            audio, _ = extractor.extract_audio_features(audio_data, video_id)
            print(f" {len(audio)} 个")
    except Exception as e:
        print(f"  [特征] 音频特征跳过: {e}")

    # 多模态融合
    print(f"  [特征] 多模态融合...", end="", flush=True)
    fused = extractor.fuse_features(
        visual_features=visual,
        audio_features=audio,
        text_features=text,
        video_id=video_id,
        window_size=WINDOW_SIZE,
    )
    print(f" {len(fused)} 个融合特征")

    result = {"visual": visual, "audio": audio, "text": text, "fused": fused}
    with open(cache_file, "wb") as f:
        pickle.dump(result, f)
    return result


# ═══════════════════════════════════════════════════════════════════════════════
# 步骤3：构建 FAISS 索引 & 检索
# ═══════════════════════════════════════════════════════════════════════════════

def build_index_for_config(features: dict, config_modalities: list[str],
                            dim: int = 512):
    """
    根据消融配置选择模态，构建 FAISS IndexFlatIP。
    返回 (index, metadata_list)
    metadata_list: [{"timestamp": float, "modality": str}, ...]
    """
    import faiss
    import numpy as np

    index = faiss.IndexFlatIP(dim)
    metadata = []

    modality_map = {
        "visual": features.get("visual", []),
        "text":   features.get("text", []),
        "audio":  features.get("audio", []),
        "fused":  features.get("fused", []),
    }

    # E4: 使用 fused 特征而不是单独堆叠
    if config_modalities == ["visual", "text", "audio"]:
        feat_list = modality_map["fused"]
        for f in feat_list:
            emb = f.embedding
            if len(emb) != dim:
                tmp = [0.0] * dim
                tmp[:min(len(emb), dim)] = emb[:dim]
                emb = tmp
            metadata.append({"timestamp": f.timestamp, "modality": "fused"})
            vec = np.array(emb, dtype=np.float32)
            vec = vec / (np.linalg.norm(vec) + 1e-8)
            index.add(vec.reshape(1, -1))
    else:
        for modality in config_modalities:
            for f in modality_map.get(modality, []):
                emb = f.embedding
                if len(emb) != dim:
                    tmp = [0.0] * dim
                    tmp[:min(len(emb), dim)] = emb[:dim]
                    emb = tmp
                metadata.append({"timestamp": f.timestamp, "modality": modality})
                vec = np.array(emb, dtype=np.float32)
                vec = vec / (np.linalg.norm(vec) + 1e-8)
                index.add(vec.reshape(1, -1))

    return index, metadata


def encode_question(question: str, clip_model, clip_proc, dim: int = 512):
    """CLIP 文本编码器，输出 dim 维归一化向量"""
    import torch
    import numpy as np
    inputs = clip_proc(text=[question], return_tensors="pt",
                       padding=True, truncation=True, max_length=77)
    inputs = {k: v.to(DEVICE) for k, v in inputs.items()}
    with torch.no_grad():
        feat = clip_model.get_text_features(**inputs)
    if hasattr(feat, "text_embeds"):
        feat = feat.text_embeds
    elif hasattr(feat, "pooler_output"):
        feat = feat.pooler_output
    feat = torch.nn.functional.normalize(feat, p=2, dim=1)
    return feat.cpu().numpy()[0]


def retrieve(index, metadata: list, query_vec, top_k: int = 3):
    """返回 top_k 个 (similarity, timestamp, modality)"""
    import numpy as np
    if index.ntotal == 0:
        return []
    k = min(top_k, index.ntotal)
    scores, ids = index.search(query_vec.reshape(1, -1), k)
    results = []
    for score, idx in zip(scores[0], ids[0]):
        if idx >= 0:
            ts = metadata[idx]["timestamp"]
            mod = metadata[idx]["modality"]
            results.append((float(score), float(ts), mod))
    return results


# ═══════════════════════════════════════════════════════════════════════════════
# 主流程
# ═══════════════════════════════════════════════════════════════════════════════

def run_experiments():
    from transformers import CLIPModel, CLIPProcessor

    print("=" * 70)
    print("消融实验：E1~E6 多模态检索对比")
    print(f"  设备: {DEVICE} | Top-K={TOP_K} | 测试用例={len(TEST_CASES)}")
    print("=" * 70)

    # ── 加载 CLIP 文本编码器（全局共享，避免重复加载）──────────────────────
    print("\n加载 CLIP 文本编码器...", end="", flush=True)
    clip_model = CLIPModel.from_pretrained(CLIP_MODEL).to(DEVICE).eval()
    clip_proc  = CLIPProcessor.from_pretrained(CLIP_MODEL)
    print(" 完成")

    # ── 逐视频处理 ──────────────────────────────────────────────────────────
    all_video_features = {}
    all_transcripts    = {}

    unique_videos = list({tc["video_key"]: tc for tc in TEST_CASES}.keys())

    for vkey in unique_videos:
        vfile = VIDEO_FILES[vkey]
        vpath = str(VIDEO_DIR / vfile)

        print(f"\n{'='*60}")
        print(f"处理视频: [{vkey}] {vfile[:50]}")
        print(f"{'='*60}")

        if not Path(vpath).exists():
            print(f"  [错误] 文件不存在: {vpath}")
            all_video_features[vkey] = {"visual": [], "audio": [], "text": [], "fused": []}
            all_transcripts[vkey] = []
            continue

        # Step 1: Whisper 转录
        transcript = transcribe_video(vpath, vkey)
        all_transcripts[vkey] = transcript

        # Step 2: 特征提取
        features = extract_features_for_video(vpath, vkey, transcript)
        all_video_features[vkey] = features

    # ── 逐测试用例 × 消融配置 执行检索 ──────────────────────────────────────
    print(f"\n{'='*70}")
    print("开始消融检索实验")
    print(f"{'='*70}")

    all_results = []

    for tc in TEST_CASES:
        vkey     = tc["video_key"]
        qid      = tc["qid"]
        question = tc["question"]
        features = all_video_features.get(vkey, {})

        print(f"\n[{qid}] {question[:45]}...")

        q_vec = encode_question(question, clip_model, clip_proc)

        row = {"video": vkey, "qid": qid, "question": question}

        for cfg_name, modalities in ABLATION_CONFIGS.items():
            t0 = time.perf_counter()
            index, meta = build_index_for_config(features, modalities)
            hits = retrieve(index, meta, q_vec, TOP_K)
            latency = (time.perf_counter() - t0) * 1000  # ms

            # 格式化检索结果
            retrieved_timestamps = []
            for sim, ts, mod in hits:
                # 转换为 mm:ss 格式便于人工核查
                m, s = divmod(int(ts), 60)
                retrieved_timestamps.append({
                    "timestamp_s": round(ts, 1),
                    "timestamp_fmt": f"{m:02d}:{s:02d}",
                    "similarity": round(sim, 4),
                    "modality": mod,
                })

            row[cfg_name] = {
                "hits": retrieved_timestamps,
                "latency_ms": round(latency, 1),
                # 人工评分字段（初始为 None，等待填写）
                "top1_correct": None,   # True/False
                "recall3_correct": None, # True/False
                "first_correct_rank": None, # 1/2/3 或 None
            }

            # 打印检索结果
            ts_strs = [f"{h['timestamp_fmt']}({h['similarity']:.3f})"
                       for h in retrieved_timestamps]
            n_vec = index.ntotal
            print(f"  {cfg_name:<18} [{n_vec:>4}向量] {' '.join(ts_strs):50s} {latency:6.1f}ms")

        all_results.append(row)

    # ── 保存检索结果 ─────────────────────────────────────────────────────────
    results_file = RESULTS_DIR / "ablation_results.json"
    with open(results_file, "w", encoding="utf-8") as f:
        json.dump(all_results, f, ensure_ascii=False, indent=2)
    print(f"\n检索结果已保存: {results_file}")

    # ── 生成人工评分表 ────────────────────────────────────────────────────────
    generate_evaluation_sheet(all_results, all_transcripts)

    print("\n" + "=" * 70)
    print("【下一步】")
    print("1. 打开 experiments/results/evaluation_sheet.txt")
    print("2. 对每道题每种配置（E1~E6），在视频中跳转到对应时间戳观看")
    print("3. 在评分表中填入 Y/N（该段是否包含正确答案）")
    print("   注意：E1~E4 已有标注的题目只需补填 E5/E6 两列")
    print("4. 填写完毕后运行：")
    print("   python experiments/run_ablation_study.py --metrics")
    print("=" * 70)


def generate_evaluation_sheet(all_results: list, all_transcripts: dict):
    """生成人工评分表（TXT格式，方便填写）"""
    sheet_path = RESULTS_DIR / "evaluation_sheet.txt"
    json_path  = RESULTS_DIR / "evaluation_annotations.json"

    # 合并已有标注（保留 E1~E4 已填写的数据，仅补充 E5/E6 空槽）
    if json_path.exists():
        with open(json_path, "r", encoding="utf-8") as f:
            annotations = json.load(f)
    else:
        annotations = {}
    for row in all_results:
        qid = row["qid"]
        if qid not in annotations:
            annotations[qid] = {}
        for cfg in ABLATION_CONFIGS:
            if cfg not in annotations[qid]:
                annotations[qid][cfg] = {
                    "top1_correct": None,
                    "recall3_correct": None,
                    "first_correct_rank": None,
                }
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(annotations, f, ensure_ascii=False, indent=2)

    with open(sheet_path, "w", encoding="utf-8") as f:
        f.write("=" * 80 + "\n")
        f.write("人工评分表 - 消融实验 E1~E6\n")
        f.write("填写说明：\n")
        f.write("  top1_correct: 第1个检索时间片段是否含有正确答案？(Y/N)\n")
        f.write("  recall3_correct: 前3个时间片段中是否至少有1个含正确答案？(Y/N)\n")
        f.write("  first_correct_rank: 第几个片段是第一个正确的？(1/2/3，若都不对填0)\n")
        f.write("=" * 80 + "\n\n")

        for row in all_results:
            vkey = row["video"]
            qid  = row["qid"]
            q    = row["question"]
            f.write(f"{'─'*80}\n")
            f.write(f"题目 {qid}  [{vkey}]\n")
            f.write(f"问题: {q}\n\n")

            # 附上对应时间段的字幕文本（帮助判断相关性）
            for cfg_name in ABLATION_CONFIGS:
                cfg_data = row.get(cfg_name, {})
                hits = cfg_data.get("hits", [])
                latency = cfg_data.get("latency_ms", 0)
                f.write(f"  [{cfg_name}]  延迟={latency}ms\n")
                for i, h in enumerate(hits, 1):
                    ts  = h["timestamp_s"]
                    fmt = h["timestamp_fmt"]
                    sim = h["similarity"]
                    # 查找该时间戳附近的字幕（±3秒）
                    nearby_text = []
                    for seg in all_transcripts.get(vkey, []):
                        if abs(seg["start"] - ts) <= 3:
                            nearby_text.append(seg["text"])
                    subtitle_preview = " | ".join(nearby_text[:2]) if nearby_text else "（无字幕）"
                    f.write(f"    Top-{i}: {fmt} (sim={sim:.3f})  字幕: {subtitle_preview[:60]}\n")
                f.write(f"    → top1_correct=___  recall3_correct=___  first_correct_rank=___\n\n")

            f.write("\n")

    print(f"人工评分表已保存: {sheet_path}")
    print(f"注释文件已初始化: {json_path}")
    print(f"\n提示：填写时也可以直接编辑 evaluation_annotations.json")
    print(f"  将 null 改为 true/false（top1/recall3）或 0~3（rank）")


# ═══════════════════════════════════════════════════════════════════════════════
# 步骤4：计算指标（填写评分后运行 --metrics）
# ═══════════════════════════════════════════════════════════════════════════════

def compute_metrics():
    results_file     = RESULTS_DIR / "ablation_results.json"
    annotations_file = RESULTS_DIR / "evaluation_annotations.json"

    if not results_file.exists() or not annotations_file.exists():
        print("[错误] 请先运行主实验（不带 --metrics）生成结果文件")
        return

    with open(results_file, "r", encoding="utf-8") as f:
        all_results = json.load(f)
    with open(annotations_file, "r", encoding="utf-8") as f:
        annotations = json.load(f)

    # 合并注释到结果
    for row in all_results:
        qid = row["qid"]
        if qid in annotations:
            for cfg in ABLATION_CONFIGS:
                if cfg in annotations[qid]:
                    ann = annotations[qid][cfg]
                    if cfg in row:
                        row[cfg]["top1_correct"]      = ann.get("top1_correct")
                        row[cfg]["recall3_correct"]    = ann.get("recall3_correct")
                        row[cfg]["first_correct_rank"] = ann.get("first_correct_rank")

    # 按配置聚合
    import statistics
    summary = {}
    for cfg_name in ABLATION_CONFIGS:
        top1_vals    = []
        recall3_vals = []
        mrr_vals     = []
        latency_vals = []

        for row in all_results:
            cfg_data = row.get(cfg_name, {})
            t1  = cfg_data.get("top1_correct")
            r3  = cfg_data.get("recall3_correct")
            rk  = cfg_data.get("first_correct_rank")
            lat = cfg_data.get("latency_ms")

            if t1 is not None:
                top1_vals.append(1.0 if t1 else 0.0)
            if r3 is not None:
                recall3_vals.append(1.0 if r3 else 0.0)
            if rk is not None and rk > 0:
                mrr_vals.append(1.0 / rk)
            elif rk == 0:
                mrr_vals.append(0.0)
            if lat is not None:
                latency_vals.append(lat)

        summary[cfg_name] = {
            "Top-1 Acc":   round(statistics.mean(top1_vals) * 100, 1)   if top1_vals else None,
            "Recall@3":    round(statistics.mean(recall3_vals) * 100, 1) if recall3_vals else None,
            "MRR":         round(statistics.mean(mrr_vals), 3)           if mrr_vals else None,
            "Avg Latency": round(statistics.mean(latency_vals))          if latency_vals else None,
            "n_evaluated": len(top1_vals),
        }

    # ── 打印最终表格 ─────────────────────────────────────────────────────────
    print("\n" + "=" * 70)
    print("最终实验结果（论文用）")
    print("=" * 70)
    label_map = {
        "E1_Visual":     "Visual only (E1)",
        "E2_Text":       "Text only (E2)",
        "E3_VisualText": "Visual+Text (E3)",
        "E4_Full":       "Full System (E4)",
        "E5_Audio":      "Audio only (E5)",
        "E6_AudioText":  "Audio+Text (E6)",
    }
    print(f"{'方法':<22} {'Top-1 Acc':>10} {'Recall@3':>10} {'MRR':>8} {'Avg Latency':>12}")
    print("-" * 70)
    for cfg, label in label_map.items():
        s = summary.get(cfg, {})
        t1  = f"{s['Top-1 Acc']}%"  if s.get("Top-1 Acc")   is not None else "N/A"
        r3  = f"{s['Recall@3']}%"   if s.get("Recall@3")     is not None else "N/A"
        mrr = f"{s['MRR']:.3f}"     if s.get("MRR")          is not None else "N/A"
        lat = f"{s['Avg Latency']}ms" if s.get("Avg Latency") is not None else "N/A"
        n   = s.get("n_evaluated", 0)
        print(f"{label:<22} {t1:>10} {r3:>10} {mrr:>8} {lat:>12}  (n={n})")
    print()

    # ── 按视频类型分组 ────────────────────────────────────────────────────────
    print("按视频类型分组（E4 完整系统）：")
    e4_by_video = {}
    for row in all_results:
        vkey = row["video"]
        cfg_data = row.get("E4_Full", {})
        t1  = cfg_data.get("top1_correct")
        r3  = cfg_data.get("recall3_correct")
        if vkey not in e4_by_video:
            e4_by_video[vkey] = {"top1": [], "recall3": []}
        if t1 is not None:
            e4_by_video[vkey]["top1"].append(1.0 if t1 else 0.0)
        if r3 is not None:
            e4_by_video[vkey]["recall3"].append(1.0 if r3 else 0.0)
    for vkey, vals in e4_by_video.items():
        t1_avg = statistics.mean(vals["top1"]) * 100 if vals["top1"] else None
        r3_avg = statistics.mean(vals["recall3"]) * 100 if vals["recall3"] else None
        print(f"  {vkey:<12} Top-1={t1_avg:.1f}%  Recall@3={r3_avg:.1f}%" if t1_avg is not None else f"  {vkey:<12} 未评估")

    # ── 保存 CSV ─────────────────────────────────────────────────────────────
    import csv
    csv_path = RESULTS_DIR / "final_metrics.csv"
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["方法", "Top-1 Acc (%)", "Recall@3 (%)", "MRR", "Avg Latency (ms)", "样本数"])
        for cfg, label in label_map.items():
            s = summary.get(cfg, {})
            writer.writerow([label,
                              s.get("Top-1 Acc"),
                              s.get("Recall@3"),
                              s.get("MRR"),
                              s.get("Avg Latency"),
                              s.get("n_evaluated")])
    print(f"\n结果已保存: {csv_path}")


# ═══════════════════════════════════════════════════════════════════════════════
# 入口
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--metrics", action="store_true",
                        help="填写评分表后运行此选项计算最终指标")
    args = parser.parse_args()

    if args.metrics:
        compute_metrics()
    else:
        run_experiments()
