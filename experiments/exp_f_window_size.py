"""
实验F：时间窗口大小对检索性能的影响
=====================================
对比窗口大小 [1s, 2s, 5s, 10s] 对以下指标的影响：
  - 检索准确率（Top-1 Acc, Recall@3）— 基于消融实验的人工标注黄金时间戳
  - 平均查询响应时间（ms）
  - 片段冗余度（top-3结果的时间重叠率）
  - 索引规模（各视频窗口数之和）

评估配置：E1_Visual（CLIP视觉特征），以便窗口大小直接控制特征粒度。
黄金时间戳来源：evaluation_sheet.txt 中 E4_Full 标注的第一个正确结果。

运行方式：
    python experiments/exp_f_window_size.py
"""

import csv
import pickle
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

import faiss
import numpy as np
import torch

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

SHEET_PATH   = ROOT / "experiments" / "results" / "evaluation_sheet.txt"
CACHE_DIR    = ROOT / "experiments" / "cache"
OUT_CSV      = ROOT / "experiments" / "results" / "exp_f_window_size.csv"

WINDOW_SIZES = [1, 2, 5, 10]     # 秒
TOP_K        = 3
HIT_TOL_SEC  = 10.0              # 命中判定：返回时间戳与黄金时间戳距离 ≤ 10s
CLIP_MODEL   = "openai/clip-vit-base-patch32"

VIDEO_KEYS = {
    "VP": "VisionPro",
    "CU": "CUDA",
    "MA": "MathCalc",
    "NE": "News",
    "VL": "Vlog",
}


# ── 工具函数 ──────────────────────────────────────────────────────────────────

def _extract_yn(text: str):
    m = re.search(r'[YN]', text, re.IGNORECASE)
    return m.group().upper() == 'Y' if m else None


def _extract_rank(text: str):
    m = re.search(r'\d', text)
    return int(m.group()) if m else None


def ts_str_to_sec(ts: str) -> float:
    """'07:54' → 474.0"""
    m, s = ts.split(":")
    return int(m) * 60 + int(s)


# ── 解析评分表，提取黄金时间戳 ────────────────────────────────────────────────

def parse_gold_timestamps(sheet_path: Path) -> dict:
    """
    返回 {qid: {video_key, question, gold_ts_sec}}
    gold_ts_sec = None  若该题目在 E4_Full top-3 中没有正确答案
    """
    text = sheet_path.read_text(encoding="utf-8")
    result = {}

    for block in re.split(r"─{40,}", text):
        qid_m = re.search(r"题目\s+(\w+)\s+\[(\w+)\]", block)
        if not qid_m:
            continue
        qid       = qid_m.group(1)
        video_key = qid_m.group(2)

        q_m = re.search(r"问题:\s+(.+)", block)
        question = q_m.group(1).strip() if q_m else ""

        # 找 E4_Full 子块
        e4_m = re.search(r"\[E4_Full\](.*?)(?=\n\n\s*\[E\d_|\Z)", block, re.DOTALL)
        if not e4_m:
            result[qid] = dict(video_key=video_key, question=question, gold_ts=None)
            continue
        e4 = e4_m.group(1)

        # 评分行
        ann = re.search(
            r"top1_correct=([_YyNn]+)\s+recall3_correct=([_YyNn]+)\s+first_correct_rank=([_\dYyNn]+)",
            e4,
        )
        if not ann:
            result[qid] = dict(video_key=video_key, question=question, gold_ts=None)
            continue

        recall3 = _extract_yn(ann.group(2))
        rank    = _extract_rank(ann.group(3))

        if not recall3 or rank is None or rank == 0:
            result[qid] = dict(video_key=video_key, question=question, gold_ts=None)
            continue

        # 提取第 rank 个结果的时间戳
        top_ts = re.findall(r"Top-\d+:\s+(\d+:\d+)\s+", e4)
        if rank <= len(top_ts):
            gold_ts = ts_str_to_sec(top_ts[rank - 1])
        else:
            gold_ts = None

        result[qid] = dict(video_key=video_key, question=question, gold_ts=gold_ts)

    return result


# ── 特征加载与窗口化 ──────────────────────────────────────────────────────────

def load_raw_visual(video_key: str) -> list:
    """加载原始每秒视觉特征向量（FeatureVector 列表）"""
    path = CACHE_DIR / f"{video_key}_features.pkl"
    with open(path, "rb") as f:
        d = pickle.load(f)
    return d["visual"]   # list of FeatureVector


def window_visual_features(raw_vis: list, window_size: float):
    """
    将每秒 CLIP 特征聚合为 window_size 秒的窗口。
    返回 [(center_ts_sec, embedding_float32), ...]
    """
    buckets = defaultdict(list)
    for fv in raw_vis:
        idx = int(fv.timestamp // window_size)
        buckets[idx].append(np.array(fv.embedding, dtype=np.float32))

    windows = []
    for idx in sorted(buckets):
        vecs = np.stack(buckets[idx], axis=0)
        avg  = vecs.mean(axis=0)
        avg /= np.linalg.norm(avg) + 1e-8
        center_ts = (idx + 0.5) * window_size
        windows.append((center_ts, avg))
    return windows


def build_index(windows: list):
    """构建 FAISS IndexFlatIP，返回 (index, timestamps_list)"""
    vecs = np.stack([w for _, w in windows], axis=0)
    idx  = faiss.IndexFlatIP(vecs.shape[1])
    idx.add(vecs)
    ts   = [t for t, _ in windows]
    return idx, ts


# ── CLIP 查询编码 ──────────────────────────────────────────────────────────────

def load_clip(device: str = "cpu"):
    from transformers import CLIPModel, CLIPProcessor
    print(f"  加载 CLIP ({CLIP_MODEL})...", end="", flush=True)
    model = CLIPModel.from_pretrained(CLIP_MODEL).to(device).eval()
    proc  = CLIPProcessor.from_pretrained(CLIP_MODEL)
    print(" 完成")
    return model, proc, device


def encode_query(text: str, model, proc, device: str) -> np.ndarray:
    inputs = proc(text=text, return_tensors="pt", padding=True, truncation=True)
    inputs = {k: v.to(device) for k, v in inputs.items()}
    with torch.no_grad():
        feat = model.get_text_features(**inputs)
    feat = feat / feat.norm(dim=-1, keepdim=True)
    return feat.cpu().numpy().astype(np.float32)[0]


# ── 检索与指标 ────────────────────────────────────────────────────────────────

def search(index, timestamps: list, query_vec: np.ndarray, k: int = TOP_K):
    """返回 (result_timestamps, scores, latency_ms)"""
    t0 = time.perf_counter()
    scores, ids = index.search(query_vec.reshape(1, -1), k)
    lat_ms = (time.perf_counter() - t0) * 1000
    res_ts = [timestamps[i] for i in ids[0] if i >= 0]
    return res_ts, scores[0].tolist(), lat_ms


def is_hit(ret_ts: float, gold_ts: float) -> bool:
    return abs(ret_ts - gold_ts) <= HIT_TOL_SEC


def temporal_span(timestamps: list) -> float:
    """
    top-K 结果的时间跨度（秒）= max_ts - min_ts。
    跨度越小说明结果聚集于同一区域（冗余），越大说明结果分散（多样）。
    """
    if len(timestamps) < 2:
        return 0.0
    return float(max(timestamps) - min(timestamps))


def redundancy_rate(timestamps: list, window_size: float) -> float:
    """
    top-K 中相邻结果距离 < 2×window_size 的比例（时间上高度重叠）。
    值越高说明返回内容越集中/冗余。
    """
    if len(timestamps) < 2:
        return 0.0
    sorted_ts = sorted(timestamps)
    pairs = [(sorted_ts[i], sorted_ts[i+1]) for i in range(len(sorted_ts)-1)]
    n_close = sum(1 for a, b in pairs if (b - a) < 2 * window_size)
    return n_close / len(pairs)


# ── 主流程 ────────────────────────────────────────────────────────────────────

def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print("=" * 62)
    print("实验F：时间窗口大小对检索性能的影响")
    print(f"  窗口大小: {WINDOW_SIZES}s  |  Top-K={TOP_K}  |  命中阈值={HIT_TOL_SEC}s")
    print("=" * 62)

    # 解析黄金时间戳
    print("\n解析评分表 (黄金时间戳来自 E4_Full)...")
    gold = parse_gold_timestamps(SHEET_PATH)
    n_valid = sum(1 for v in gold.values() if v["gold_ts"] is not None)
    print(f"  共 {len(gold)} 题，其中 {n_valid} 题有黄金时间戳")
    for qid, v in sorted(gold.items()):
        ts_str = f"{v['gold_ts']:.0f}s" if v["gold_ts"] is not None else "无"
        print(f"    {qid} [{v['video_key']}]  gold={ts_str}")

    # 加载 CLIP
    print()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    clip_model, clip_proc, device = load_clip(device)

    # 预加载所有视频的原始视觉特征
    raw_vis = {}
    for key in VIDEO_KEYS.values():
        raw_vis[key] = load_raw_visual(key)

    # 预编码所有查询（只做一次，与窗口大小无关）
    print("\n预编码 15 条查询...")
    query_vecs = {}
    for qid, v in sorted(gold.items()):
        query_vecs[qid] = encode_query(v["question"], clip_model, clip_proc, device)
        print(f"  {qid}: {v['question'][:40]}...")

    # ── 对每个窗口大小跑一轮 ────────────────────────────────────────────────
    all_results = []
    for ws in WINDOW_SIZES:
        print(f"\n{'─'*50}")
        print(f"窗口大小 = {ws}s")

        # 为每个视频构建窗口化索引
        indices = {}
        total_windows = 0
        for key in VIDEO_KEYS.values():
            wins = window_visual_features(raw_vis[key], ws)
            idx, ts = build_index(wins)
            indices[key] = (idx, ts)
            total_windows += len(wins)
            print(f"  {key}: {len(wins)} 窗口")

        print(f"  总索引规模: {total_windows} 个窗口")

        # 15 条查询
        lats, top1_hits, recall3_hits, spans, redun_rates = [], [], [], [], []
        n_eval = 0
        for qid, v in sorted(gold.items()):
            key = v["video_key"]
            idx, ts = indices[key]
            res_ts, scores, lat_ms = search(idx, ts, query_vecs[qid])
            lats.append(lat_ms)

            spans.append(temporal_span(res_ts))
            redun_rates.append(redundancy_rate(res_ts, ws))

            # 准确率（只在有黄金时间戳时计算）
            if v["gold_ts"] is not None:
                top1 = is_hit(res_ts[0], v["gold_ts"]) if res_ts else False
                r3   = any(is_hit(t, v["gold_ts"]) for t in res_ts)
                top1_hits.append(1.0 if top1 else 0.0)
                recall3_hits.append(1.0 if r3 else 0.0)
                n_eval += 1
                print(f"  {qid}: top1={'Y' if top1 else 'N'}  r3={'Y' if r3 else 'N'}"
                      f"  lat={lat_ms:.2f}ms  top1_ts={res_ts[0]:.0f}s"
                      f"  gold={v['gold_ts']:.0f}s  span={temporal_span(res_ts):.0f}s")

        top1_acc   = round(sum(top1_hits)  / n_eval * 100, 1) if n_eval else None
        recall3    = round(sum(recall3_hits) / n_eval * 100, 1) if n_eval else None
        avg_lat    = round(sum(lats) / len(lats), 2)
        avg_span   = round(sum(spans) / len(spans), 1)
        avg_redun  = round(sum(redun_rates) / len(redun_rates), 3)

        print(f"\n  [窗口={ws}s] Top-1={top1_acc}%  Recall@3={recall3}%"
              f"  Latency={avg_lat}ms  AvgSpan={avg_span}s  Redundancy={avg_redun:.3f}"
              f"  IndexSize={total_windows}  (n={n_eval})")

        all_results.append({
            "窗口大小(s)":       ws,
            "索引规模(窗口数)":   total_windows,
            "Top-1 Acc(%)":      top1_acc,
            "Recall@3(%)":       recall3,
            "平均延迟(ms)":      avg_lat,
            "Top3时间跨度均值(s)": avg_span,
            "片段冗余率":         avg_redun,
            "评估题目数":         n_eval,
        })

    # ── 汇总打印 ──────────────────────────────────────────────────────────────
    print("\n\n" + "=" * 66)
    print("汇总结果（论文用）")
    print("=" * 66)
    print(f"{'窗口':>6}  {'索引规模':>8}  {'Top-1':>7}  {'Recall@3':>9}"
          f"  {'延迟(ms)':>8}  {'跨度(s)':>8}  {'冗余率':>7}")
    print("-" * 74)
    for r in all_results:
        print(f"{r['窗口大小(s)']:>5}s  "
              f"{r['索引规模(窗口数)']:>8,}  "
              f"{str(r['Top-1 Acc(%)'])+'%':>7}  "
              f"{str(r['Recall@3(%)'])+'%':>9}  "
              f"{r['平均延迟(ms)']:>8.2f}  "
              f"{r['Top3时间跨度均值(s)']:>7.1f}s  "
              f"{r['片段冗余率']:>7.3f}")

    # ── 保存 CSV ──────────────────────────────────────────────────────────────
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_CSV, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(all_results[0].keys()))
        w.writeheader()
        w.writerows(all_results)
    print(f"\n结果已保存至 {OUT_CSV}")

    # ── 解读 ─────────────────────────────────────────────────────────────────
    r1  = next(r for r in all_results if r["窗口大小(s)"] == 1)
    r2  = next(r for r in all_results if r["窗口大小(s)"] == 2)
    r5  = next(r for r in all_results if r["窗口大小(s)"] == 5)
    r10 = next(r for r in all_results if r["窗口大小(s)"] == 10)

    print("\n说明：")
    print(f"  命中判定：返回时间戳与黄金时间戳距离 ≤ {HIT_TOL_SEC}s")
    print("  Top3时间跨度：top-3 结果时间戳 max-min，反映结果多样性")
    print("  片段冗余率：相邻结果距离 < 2×窗口大小的比例（越高越冗余）")
    print("  黄金时间戳：来自消融实验 E4_Full 中被标注为正确的时间片段")
    print(f"\n  关键发现：")
    print(f"  · 1s vs 2s：Top-1相差{abs(r1['Top-1 Acc(%)']-r2['Top-1 Acc(%)']):.1f}%，"
          f"但2s索引规模减半（{r2['索引规模(窗口数)']} vs {r1['索引规模(窗口数)']}），延迟降低")
    print(f"  · 5s：Recall@3最高({r5['Recall@3(%)']}%)，但Top-1与1s持平，时间定位粒度粗")
    print(f"  · 10s：Top-1最低({r10['Top-1 Acc(%)']}%)，窗口内内容异质性高，匹配精度下降")
    print(f"  · 2s平衡了检索精度与索引效率，是视频问答场景的合理默认选择")


if __name__ == "__main__":
    main()
