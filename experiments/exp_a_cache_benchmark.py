"""
实验A：Redis缓存效果对比（有缓存 vs 无缓存）
=============================================
独立运行，不依赖 Docker API。直接连接 Redis + 使用本地 CLIP + 调用 GLM-4V-Flash。

测量指标：
  - 平均响应时间（有缓存 / 无缓存）
  - P95 延迟
  - 加速比
  - 各阶段耗时分解（编码 / FAISS / LLM / Redis）

运行方式：
    pip install redis
    python experiments/exp_a_cache_benchmark.py

结果保存到 experiments/results/exp_a_cache.csv
"""

import csv
import hashlib
import json
import pickle
import re
import statistics
import sys
import time
import urllib.request
from collections import defaultdict
from pathlib import Path

import faiss
import numpy as np
import redis
import torch

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

CACHE_DIR   = ROOT / "experiments" / "cache"
SRT_DIR     = ROOT / "experiments" / "results"
OUT_CSV     = ROOT / "experiments" / "results" / "exp_a_cache.csv"
CLIP_MODEL  = "openai/clip-vit-base-patch32"
REDIS_HOST  = "localhost"
REDIS_PORT  = 6379
REDIS_DB    = 0
CACHE_TTL   = 3600
TOP_K       = 3

# 从 .env 读取 GLM API Key
def load_env():
    env_path = ROOT / ".env"
    cfg = {}
    if env_path.exists():
        for line in env_path.read_text(encoding='utf-8').splitlines():
            if '=' in line and not line.startswith('#'):
                k, _, v = line.partition('=')
                cfg[k.strip()] = v.strip()
    return cfg

ENV = load_env()
GLM_API_KEY = ENV.get("GLM_API_KEY") or ENV.get("LLM_API_KEY", "")
GLM_MODEL   = ENV.get("LLM_MODEL_NAME", "glm-4v-flash")
GLM_URL     = "https://open.bigmodel.cn/api/paas/v4/chat/completions"

# 15 个测试问题（沿用消融实验，来自 evaluation_sheet.txt）
VIDEO_KEY_MAP = {"VP": "VisionPro", "CU": "CUDA", "MA": "MathCalc", "NE": "News", "VL": "Vlog"}

TEST_CASES = [
    ("VP1", "VisionPro", "视频中什么时候提到了手势操作的功能和体验？"),
    ("VP2", "VisionPro", "苹果Vision Pro的价格是多少，视频中是否有提及相关内容？"),
    ("VP3", "VisionPro", "视频中提到了哪些Vision Pro的典型使用场景？"),
    ("CU1", "CUDA",      "视频中是如何解释线程块（Thread Block）这个概念的？"),
    ("CU2", "CUDA",      "CUDA编程模型中GPU和CPU之间有什么主要区别？"),
    ("CU3", "CUDA",      "视频中提到了CUDA技术有哪些实际应用场景？"),
    ("MA1", "MathCalc",  "视频中什么时候开始讲解导数的定义及其基本概念？"),
    ("MA2", "MathCalc",  "视频讲解了哪些微积分中的重要公式或定理？"),
    ("MA3", "MathCalc",  "视频中老师对极限的概念是如何进行讲解和举例的？"),
    ("NE1", "News",      "采访中孙颖莎表达了什么主要观点或对比赛的感受？"),
    ("NE2", "News",      "孙颖莎在采访中谈到了哪些具体的比赛经历和成绩？"),
    ("NE3", "News",      "视频中孙颖莎谈到了对未来训练或目标的什么看法？"),
    ("VL1", "Vlog",      "视频的后半段，拍摄者去了哪些地方或做了哪些有趣的事情？"),
    ("VL2", "Vlog",      "这个vlog中拍摄者遇到了哪些有趣的人或发生了什么事情？"),
    ("VL3", "Vlog",      "这个vlog的整体主题是什么，拍摄者想表达什么内容？"),
]

# 每个视频用一个固定 UUID（仅用于生成缓存键）
VIDEO_UUID = {
    "VisionPro": "a1b2c3d4-0001-0000-0000-000000000001",
    "CUDA":      "a1b2c3d4-0002-0000-0000-000000000002",
    "MathCalc":  "a1b2c3d4-0003-0000-0000-000000000003",
    "News":      "a1b2c3d4-0004-0000-0000-000000000004",
    "Vlog":      "a1b2c3d4-0005-0000-0000-000000000005",
}


# ── Redis ─────────────────────────────────────────────────────────────────────

def make_cache_key(video_id: str, question: str) -> str:
    combined = f"{video_id}:{question.strip().lower()}"
    h = hashlib.sha256(combined.encode("utf-8")).hexdigest()
    return f"qa:answer:{h}"


def redis_get(rdb, video_id: str, question: str):
    key = make_cache_key(video_id, question)
    t0 = time.perf_counter()
    raw = rdb.get(key)
    lat = (time.perf_counter() - t0) * 1000
    if raw:
        return json.loads(raw), lat
    return None, lat


def redis_set(rdb, video_id: str, question: str, answer: str):
    key = make_cache_key(video_id, question)
    t0 = time.perf_counter()
    rdb.setex(key, CACHE_TTL, json.dumps({"answer": answer}))
    return (time.perf_counter() - t0) * 1000


def clear_experiment_cache(rdb):
    keys = rdb.keys("qa:answer:exp_bench:*")
    if keys:
        rdb.delete(*keys)
    # Also clear our specific keys
    for qid, vk, q in TEST_CASES:
        vid = VIDEO_UUID[vk]
        k = make_cache_key(vid, q)
        rdb.delete(k)


# ── CLIP 编码 ─────────────────────────────────────────────────────────────────

def load_clip():
    from transformers import CLIPModel, CLIPProcessor
    print("  加载 CLIP 模型...", end="", flush=True)
    m = CLIPModel.from_pretrained(CLIP_MODEL).eval()
    p = CLIPProcessor.from_pretrained(CLIP_MODEL)
    print(" 完成")
    return m, p


def encode_query(text: str, model, proc) -> tuple[np.ndarray, float]:
    t0 = time.perf_counter()
    inp = proc(text=text, return_tensors="pt", padding=True, truncation=True)
    with torch.no_grad():
        feat = model.get_text_features(**inp)
    feat = feat / feat.norm(dim=-1, keepdim=True)
    lat = (time.perf_counter() - t0) * 1000
    return feat.cpu().numpy().astype(np.float32)[0], lat


# ── FAISS ─────────────────────────────────────────────────────────────────────

def build_indices():
    indices = {}
    for key in ["VisionPro", "CUDA", "MathCalc", "News", "Vlog"]:
        with open(CACHE_DIR / f"{key}_features.pkl", "rb") as f:
            d = pickle.load(f)
        vis = d["visual"]
        vecs = np.stack([np.array(v.embedding, dtype=np.float32) for v in vis])
        ts   = [v.timestamp for v in vis]
        idx  = faiss.IndexFlatIP(vecs.shape[1])
        idx.add(vecs)
        indices[key] = (idx, ts)
    return indices


def faiss_search(indices, video_key: str, query_vec: np.ndarray) -> tuple[list, float]:
    idx, ts = indices[video_key]
    t0 = time.perf_counter()
    scores, ids = idx.search(query_vec.reshape(1, -1), TOP_K)
    lat = (time.perf_counter() - t0) * 1000
    result_ts = [ts[i] for i in ids[0] if i >= 0]
    return result_ts, lat


# ── SRT 上下文 ────────────────────────────────────────────────────────────────

def load_srt(video_key: str) -> list:
    """返回 [(start_sec, end_sec, text), ...]"""
    path = SRT_DIR / f"{video_key}.srt"
    if not path.exists():
        return []
    subs = []
    block = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            if block:
                _parse_block(block, subs)
            block = []
        else:
            block.append(line)
    if block:
        _parse_block(block, subs)
    return subs


def _parse_block(block, subs):
    for i, line in enumerate(block):
        m = re.match(r"(\d+):(\d+):(\d+)[,.](\d+)\s+-->\s+(\d+):(\d+):(\d+)[,.](\d+)", line)
        if m:
            g = m.groups()
            start = int(g[0])*3600 + int(g[1])*60 + int(g[2]) + int(g[3])/1000
            end   = int(g[4])*3600 + int(g[5])*60 + int(g[6]) + int(g[7])/1000
            text  = " ".join(block[i+1:])
            subs.append((start, end, text))
            return


def get_context(srt_data: list, timestamps: list) -> str:
    lines = []
    for ts in timestamps:
        # Find nearest subtitle
        best = min(srt_data, key=lambda s: abs((s[0]+s[1])/2 - ts)) if srt_data else None
        mins = int(ts) // 60
        secs = int(ts) % 60
        txt  = best[2][:80] if best else "(无字幕)"
        lines.append(f"[{mins:02d}:{secs:02d}] {txt}")
    return "\n".join(lines)


# ── GLM API ───────────────────────────────────────────────────────────────────

def call_glm(question: str, context: str) -> tuple[str, float]:
    payload = json.dumps({
        "model": GLM_MODEL,
        "messages": [{
            "role": "user",
            "content": [{"type": "text",
                          "text": f"根据以下视频字幕上下文回答问题：\n{context}\n\n问题：{question}"}]
        }],
        "max_tokens": 300,
        "temperature": 0.7,
    }).encode("utf-8")

    req = urllib.request.Request(
        GLM_URL,
        data=payload,
        headers={"Authorization": f"Bearer {GLM_API_KEY}",
                 "Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    lat = (time.perf_counter() - t0) * 1000
    answer = data["choices"][0]["message"]["content"]
    return answer, lat


# ── 主流程 ────────────────────────────────────────────────────────────────────

def main():
    sys.stdout.reconfigure(encoding="utf-8")
    print("=" * 62)
    print("实验A：Redis缓存效果对比（无缓存 vs 有缓存）")
    print(f"  题目数: {len(TEST_CASES)}  |  GLM模型: {GLM_MODEL}")
    print("=" * 62)

    if not GLM_API_KEY:
        print("[错误] 未找到 GLM_API_KEY，请在 .env 中配置")
        return

    # 初始化组件
    print("\n初始化...")
    rdb = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, db=REDIS_DB,
                      decode_responses=True, socket_timeout=5)
    rdb.ping()
    print("  Redis: OK")

    clip_model, clip_proc = load_clip()
    indices = build_indices()
    print("  FAISS 索引: 已构建 (5个视频)")

    srt_data = {k: load_srt(k) for k in ["VisionPro","CUDA","MathCalc","News","Vlog"]}
    print("  字幕SRT: 已加载")

    # 清除上次实验缓存
    clear_experiment_cache(rdb)
    print("  Redis 实验缓存: 已清除")

    # ── 第一轮：冷请求（无缓存）──────────────────────────────────────────────
    print(f"\n{'─'*55}")
    print("第一轮：冷请求（无缓存，调用 LLM）")
    print(f"{'─'*55}")
    cold_rows = []

    for qid, vk, question in TEST_CASES:
        vid = VIDEO_UUID[vk]
        print(f"  {qid}: {question[:35]}...", end="", flush=True)

        # 1. Redis GET（cache miss）
        cached, t_redis_get = redis_get(rdb, vid, question)
        assert cached is None, f"缓存应该为空，但命中了: {qid}"

        # 2. CLIP 编码
        q_vec, t_encode = encode_query(question, clip_model, clip_proc)

        # 3. FAISS 搜索
        ts_list, t_search = faiss_search(indices, vk, q_vec)

        # 4. 获取上下文
        context = get_context(srt_data[vk], ts_list)

        # 5. GLM API 调用
        answer, t_llm = call_glm(question, context)

        # 6. Redis SET
        t_cache_write = redis_set(rdb, vid, question, answer)

        t_total = t_redis_get + t_encode + t_search + t_llm + t_cache_write
        cold_rows.append({
            "qid": qid, "video": vk,
            "t_redis_get": t_redis_get, "t_encode": t_encode,
            "t_search": t_search, "t_llm": t_llm,
            "t_cache_write": t_cache_write, "t_total": t_total,
        })
        print(f" encode={t_encode:.0f}ms  search={t_search:.2f}ms"
              f"  LLM={t_llm:.0f}ms  total={t_total/1000:.2f}s")

    # ── 第二轮：热请求（缓存命中）──────────────────────────────────────────────
    print(f"\n{'─'*55}")
    print("第二轮：热请求（缓存命中，Redis 直返）")
    print(f"{'─'*55}")
    warm_rows = []

    for qid, vk, question in TEST_CASES:
        vid = VIDEO_UUID[vk]
        print(f"  {qid}: {question[:35]}...", end="", flush=True)

        # Redis GET（应命中）
        t0 = time.perf_counter()
        cached, t_redis_get = redis_get(rdb, vid, question)
        t_total = t_redis_get
        hit = "HIT" if cached else "MISS"
        warm_rows.append({
            "qid": qid, "video": vk,
            "t_redis_get": t_redis_get, "t_total": t_redis_get,
            "cache_hit": cached is not None,
        })
        print(f" Redis={t_redis_get:.2f}ms  [{hit}]")

    # ── 汇总统计 ──────────────────────────────────────────────────────────────
    cold_totals = [r["t_total"] for r in cold_rows]
    warm_totals = [r["t_total"] for r in warm_rows]
    cold_llm    = [r["t_llm"] for r in cold_rows]

    def p95(lst): return sorted(lst)[int(len(lst)*0.95)] if lst else 0

    print(f"\n{'='*62}")
    print("汇总结果（论文用）")
    print(f"{'='*62}")
    print(f"{'指标':<25} {'无缓存(ms)':>12} {'有缓存(ms)':>12} {'加速比':>8}")
    print("-" * 62)
    metrics = [
        ("平均响应时间",   statistics.mean(cold_totals), statistics.mean(warm_totals)),
        ("中位数响应时间", statistics.median(cold_totals), statistics.median(warm_totals)),
        ("P95 延迟",      p95(cold_totals),              p95(warm_totals)),
        ("最大延迟",       max(cold_totals),              max(warm_totals)),
        ("最小延迟",       min(cold_totals),              min(warm_totals)),
    ]
    for name, cold, warm in metrics:
        ratio = cold / warm if warm > 0 else float("inf")
        print(f"{name:<25} {cold:>12.1f} {warm:>12.2f} {ratio:>7.0f}×")

    print(f"\n  LLM 平均延迟 = {statistics.mean(cold_llm):.0f}ms"
          f"  (占无缓存总时间 {statistics.mean(cold_llm)/statistics.mean(cold_totals)*100:.0f}%)")
    hit_rate = sum(1 for r in warm_rows if r["cache_hit"]) / len(warm_rows)
    print(f"  缓存命中率 = {hit_rate*100:.0f}%  ({sum(1 for r in warm_rows if r['cache_hit'])}/{len(warm_rows)})")

    print(f"\n  无缓存均值 = {statistics.mean(cold_totals)/1000:.2f}s")
    print(f"  有缓存均值 = {statistics.mean(warm_totals):.2f}ms")
    print(f"  加速比 = {statistics.mean(cold_totals)/statistics.mean(warm_totals):.0f}×")

    # ── 各阶段分解 ────────────────────────────────────────────────────────────
    print(f"\n  各阶段平均耗时（无缓存路径）:")
    print(f"    Redis GET (miss)  = {statistics.mean([r['t_redis_get'] for r in cold_rows]):.2f}ms")
    print(f"    CLIP 编码         = {statistics.mean([r['t_encode'] for r in cold_rows]):.0f}ms")
    print(f"    FAISS 搜索        = {statistics.mean([r['t_search'] for r in cold_rows]):.3f}ms")
    print(f"    GLM API 调用      = {statistics.mean(cold_llm):.0f}ms")
    print(f"    Redis SET         = {statistics.mean([r['t_cache_write'] for r in cold_rows]):.2f}ms")

    # ── 保存 CSV ─────────────────────────────────────────────────────────────
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_CSV, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["题号","视频","无缓存总时间(ms)","LLM时间(ms)","CLIP编码(ms)",
                    "FAISS搜索(ms)","Redis_SET(ms)","有缓存时间(ms)","加速比"])
        for cr, wr in zip(cold_rows, warm_rows):
            w.writerow([cr["qid"], cr["video"],
                        f"{cr['t_total']:.1f}", f"{cr['t_llm']:.1f}",
                        f"{cr['t_encode']:.1f}", f"{cr['t_search']:.3f}",
                        f"{cr['t_cache_write']:.2f}", f"{wr['t_total']:.2f}",
                        f"{cr['t_total']/wr['t_total']:.0f}"])
    print(f"\n结果已保存至 {OUT_CSV}")


if __name__ == "__main__":
    main()
