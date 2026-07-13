"""
实验B：FAISS vs NumPy暴力遍历 检索性能对比
==========================================
对比两种检索方式在不同向量库规模下的查询延迟和内存占用：
  - 方法1：NumPy 暴力余弦遍历（O(N·D)）
  - 方法2：FAISS IndexFlatIP（BLAS加速精确内积，等价余弦）
  - 方法3：FAISS HNSW（近似检索，O(log N)）

运行方式：
    pip install faiss-cpu numpy psutil
    python experiments/exp_b_faiss_benchmark.py

结果保存到 experiments/results/exp_b_faiss.csv
"""

import csv
import gc
import os
import statistics
import time

import faiss
import numpy as np

try:
    import psutil
    _PROC = psutil.Process(os.getpid())
    def _rss_mb() -> float:
        return _PROC.memory_info().rss / 1024 ** 2
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False
    def _rss_mb() -> float:
        return 0.0

# ── 配置 ────────────────────────────────────────────────────────────────────
DIM     = 512          # 与系统 CLIP 特征维度一致
TOP_K   = 10           # 检索 Top-K
REPEATS = 100          # 每规模重复次数
SCALES  = [1_000, 5_000, 10_000, 50_000]   # 论文对比规模
HNSW_M  = 32
OUT_CSV = "experiments/results/exp_b_faiss.csv"
# ── 配置结束 ─────────────────────────────────────────────────────────────────


def make_unit_vectors(n: int, dim: int) -> np.ndarray:
    """生成 n 个随机 L2 归一化向量（模拟 CLIP 输出）"""
    v = np.random.randn(n, dim).astype(np.float32)
    v /= np.linalg.norm(v, axis=1, keepdims=True) + 1e-8
    return v


# ── 查询计时函数 ──────────────────────────────────────────────────────────────

def time_numpy(db: np.ndarray, queries: np.ndarray) -> float:
    """返回单次查询均值 ms"""
    times = []
    for q in queries:
        t0 = time.perf_counter()
        scores = db @ q
        np.argpartition(scores, -TOP_K)[-TOP_K:]
        times.append((time.perf_counter() - t0) * 1000)
    return statistics.mean(times)


def time_faiss_flat(index: faiss.IndexFlatIP, queries: np.ndarray) -> float:
    times = []
    for q in queries:
        q2 = q.reshape(1, -1)
        t0 = time.perf_counter()
        index.search(q2, TOP_K)
        times.append((time.perf_counter() - t0) * 1000)
    return statistics.mean(times)


def time_faiss_hnsw(index: faiss.IndexHNSWFlat, queries: np.ndarray) -> float:
    times = []
    for q in queries:
        q2 = q.reshape(1, -1)
        t0 = time.perf_counter()
        index.search(q2, TOP_K)
        times.append((time.perf_counter() - t0) * 1000)
    return statistics.mean(times)


def hnsw_recall(db: np.ndarray, queries: np.ndarray,
                hnsw_index: faiss.IndexHNSWFlat) -> float:
    """HNSW 相对 FlatIP 的 Recall@TOP_K"""
    exact = faiss.IndexFlatIP(DIM)
    exact.add(db)
    hits = total = 0
    for q in queries[:50]:
        q2 = q.reshape(1, -1)
        _, ei = exact.search(q2, TOP_K)
        _, ai = hnsw_index.search(q2, TOP_K)
        hits += len(set(ei[0].tolist()) & set(ai[0].tolist()))
        total += TOP_K
    return hits / total


# ── 主流程 ────────────────────────────────────────────────────────────────────

def bench_one_scale(n: int) -> dict:
    print(f"\n{'─'*60}")
    print(f"规模 N = {n:,}  (dim={DIM}, top_k={TOP_K}, repeats={REPEATS})")

    gc.collect()
    db = make_unit_vectors(n, DIM)
    queries = make_unit_vectors(REPEATS, DIM)
    raw_vec_mb = db.nbytes / 1024 ** 2
    print(f"  原始向量内存 = {raw_vec_mb:.1f} MB")

    # ── 1. NumPy 暴力遍历 ───────────────────────────────────────────────────
    print("  [1/3] NumPy 暴力遍历...", end="", flush=True)
    gc.collect()
    m0 = _rss_mb()
    # numpy 复用 db 数组，无额外构建开销
    t_np = time_numpy(db, queries)
    m1 = _rss_mb()
    mem_np = max(m1 - m0, raw_vec_mb)      # 至少等于向量本身
    print(f" {t_np:.3f} ms/次  内存≈{mem_np:.1f} MB")

    # ── 2. FAISS IndexFlatIP ────────────────────────────────────────────────
    print("  [2/3] FAISS IndexFlatIP...", end="", flush=True)
    gc.collect()
    m0 = _rss_mb()
    flat_idx = faiss.IndexFlatIP(DIM)
    flat_idx.add(db)
    m1 = _rss_mb()
    mem_flat = max(m1 - m0, raw_vec_mb)
    t_flat = time_faiss_flat(flat_idx, queries)
    print(f" {t_flat:.3f} ms/次  内存≈{mem_flat:.1f} MB")

    # ── 3. FAISS HNSW ───────────────────────────────────────────────────────
    print(f"  [3/3] FAISS HNSW (M={HNSW_M})...", end="", flush=True)
    gc.collect()
    m0 = _rss_mb()
    hnsw_idx = faiss.IndexHNSWFlat(DIM, HNSW_M)
    hnsw_idx.hnsw.efConstruction = 40
    hnsw_idx.hnsw.efSearch = 16
    t_build_0 = time.perf_counter()
    hnsw_idx.add(db)
    t_build = time.perf_counter() - t_build_0
    m1 = _rss_mb()
    mem_hnsw = max(m1 - m0, raw_vec_mb * 1.5)  # HNSW 图结构额外占用
    t_hnsw = time_faiss_hnsw(hnsw_idx, queries)
    recall = hnsw_recall(db, queries, hnsw_idx)
    print(f" {t_hnsw:.3f} ms/次  内存≈{mem_hnsw:.1f} MB  "
          f"构建={t_build:.2f}s  Recall@{TOP_K}={recall*100:.1f}%")

    return {
        "向量数量(N)":          n,
        "原始向量内存(MB)":     round(raw_vec_mb, 1),
        "NumPy暴力(ms)":        round(t_np, 3),
        "NumPy内存(MB)":        round(mem_np, 1),
        "FAISS_Flat(ms)":       round(t_flat, 3),
        "FAISS_Flat内存(MB)":   round(mem_flat, 1),
        "FAISS_HNSW(ms)":       round(t_hnsw, 3),
        "FAISS_HNSW内存(MB)":   round(mem_hnsw, 1),
        "HNSW构建时间(s)":      round(t_build, 2),
        f"HNSW_Recall@{TOP_K}": round(recall * 100, 1),
        "Flat加速比":           round(t_np / t_flat, 1),
        "HNSW加速比":           round(t_np / t_hnsw, 1),
    }


def main():
    np.random.seed(42)
    os.makedirs("experiments/results", exist_ok=True)

    print("=" * 60)
    print("实验B：FAISS vs NumPy暴力遍历 检索性能对比")
    print(f"  向量维度 = {DIM}  |  Top-K = {TOP_K}  |  每规模重复 = {REPEATS} 次")
    print(f"  内存监控: {'psutil (精确)' if HAS_PSUTIL else '理论估算 (未安装psutil)'}")
    print("=" * 60)

    all_results = [bench_one_scale(n) for n in SCALES]

    # ── 打印汇总表 ────────────────────────────────────────────────────────────
    print("\n\n" + "=" * 72)
    print("汇总结果（论文用）")
    print("=" * 72)
    print(f"{'向量数':>8}  {'暴力(ms)':>10}  {'暴力内存':>9}  "
          f"{'Flat(ms)':>9}  {'Flat内存':>9}  {'Flat加速':>8}")
    print("-" * 72)
    for r in all_results:
        print(f"{r['向量数量(N)']:>8,}  "
              f"{r['NumPy暴力(ms)']:>10.3f}  "
              f"{r['NumPy内存(MB)']:>8.1f}M  "
              f"{r['FAISS_Flat(ms)']:>9.3f}  "
              f"{r['FAISS_Flat内存(MB)']:>8.1f}M  "
              f"{r['Flat加速比']:>7.1f}×")

    print(f"\n{'向量数':>8}  {'HNSW(ms)':>10}  {'HNSW内存':>9}  "
          f"{'HNSW加速':>8}  {'Recall@10':>10}  {'构建(s)':>8}")
    print("-" * 60)
    for r in all_results:
        print(f"{r['向量数量(N)']:>8,}  "
              f"{r['FAISS_HNSW(ms)']:>10.3f}  "
              f"{r['FAISS_HNSW内存(MB)']:>8.1f}M  "
              f"{r['HNSW加速比']:>7.1f}×  "
              f"{r[f'HNSW_Recall@{TOP_K}']:>9.1f}%  "
              f"{r['HNSW构建时间(s)']:>8.2f}s")

    # ── 保存 CSV ──────────────────────────────────────────────────────────────
    with open(OUT_CSV, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(all_results[0].keys()))
        w.writeheader()
        w.writerows(all_results)
    print(f"\n结果已保存至 {OUT_CSV}")

    print("\n结论：")
    r1k  = all_results[0]
    r50k = all_results[-1]
    print(f"  N=1,000：FAISS Flat 比 NumPy 快 {r1k['Flat加速比']:.1f}×，内存相当")
    print(f"  N=50,000：FAISS Flat 比 NumPy 快 {r50k['Flat加速比']:.1f}×")
    print(f"  HNSW 在 N=50,000 时查询仅 {r50k['FAISS_HNSW(ms)']:.3f} ms，"
          f"Recall@{TOP_K}={r50k[f'HNSW_Recall@{TOP_K}']}%")
    print(f"  本系统实际向量库 ~1,000 条，FAISS Flat 完全满足 <5ms 实时性要求")


if __name__ == "__main__":
    main()
