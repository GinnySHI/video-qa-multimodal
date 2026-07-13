"""
将填写好的 evaluation_sheet.txt 解析并写入 evaluation_annotations.json
然后自动调用 compute_metrics() 输出最终表格。

运行：
    python experiments/parse_sheet_to_json.py
"""

import json
import re
from pathlib import Path

ROOT        = Path(__file__).parent.parent
SHEET_PATH  = ROOT / "experiments" / "results" / "evaluation_sheet.txt"
JSON_PATH   = ROOT / "experiments" / "results" / "evaluation_annotations.json"
RESULTS_PATH = ROOT / "experiments" / "results" / "ablation_results.json"

CONFIGS = ["E1_Visual", "E2_Text", "E3_VisualText", "E4_Full", "E5_Audio", "E6_AudioText"]

def extract_yn(text: str) -> bool | None:
    """从形如 '_Y_' / '__N_' / '_Y__' 的字符串里提取 True/False"""
    m = re.search(r'[YN]', text, re.IGNORECASE)
    if m:
        return m.group().upper() == 'Y'
    return None

def extract_rank(text: str) -> int | None:
    """从形如 '_2_' / '__0_' / '_N_' 里提取整数，N/无效→None"""
    m = re.search(r'\d', text)
    if m:
        return int(m.group())
    return None  # 'N' 或其他无效值→跳过MRR

def parse_sheet(sheet_path: Path) -> dict:
    """
    返回结构：
    {
      "VP1": {
        "E1_Visual": {"top1_correct": True, "recall3_correct": True, "first_correct_rank": 1},
        ...
      }, ...
    }
    """
    text = sheet_path.read_text(encoding='utf-8')
    annotations = {}

    # 按题目分块
    qid_blocks = re.split(r'─{40,}', text)
    for block in qid_blocks:
        # 找题目ID
        qid_match = re.search(r'题目\s+(\w+)\s+\[', block)
        if not qid_match:
            continue
        qid = qid_match.group(1)
        annotations[qid] = {}

        # 按配置分块
        cfg_blocks = re.split(r'\[E\d_\w+\]', block)
        cfg_headers = re.findall(r'\[(E\d_\w+)\]', block)

        for cfg_name, cfg_block in zip(cfg_headers, cfg_blocks[1:]):
            # 找评分行
            m = re.search(
                r'top1_correct=([_YyNn]+)\s+recall3_correct=([_YyNn]+)\s+first_correct_rank=([_\dYyNn]+)',
                cfg_block
            )
            if not m:
                annotations[qid][cfg_name] = {
                    "top1_correct": None,
                    "recall3_correct": None,
                    "first_correct_rank": None,
                }
                continue

            t1   = extract_yn(m.group(1))
            r3   = extract_yn(m.group(2))
            rank = extract_rank(m.group(3))

            # 一致性修正：若 top1=True，rank 必须为 1
            if t1 is True and (rank is None or rank != 1):
                rank = 1

            annotations[qid][cfg_name] = {
                "top1_correct": t1,
                "recall3_correct": r3,
                "first_correct_rank": rank,
            }

    return annotations


def compute_and_print(annotations: dict, results_path: Path):
    import statistics, csv

    if not results_path.exists():
        print("[错误] 找不到 ablation_results.json")
        return

    with open(results_path, encoding='utf-8') as f:
        all_results = json.load(f)

    # 合并注释
    for row in all_results:
        qid = row["qid"]
        if qid in annotations:
            for cfg in CONFIGS:
                if cfg in annotations[qid] and cfg in row:
                    ann = annotations[qid][cfg]
                    row[cfg]["top1_correct"]      = ann.get("top1_correct")
                    row[cfg]["recall3_correct"]    = ann.get("recall3_correct")
                    row[cfg]["first_correct_rank"] = ann.get("first_correct_rank")

    label_map = {
        "E1_Visual":     "Visual only (E1)",
        "E2_Text":       "Text only (E2)",
        "E3_VisualText": "Visual+Text (E3)",
        "E4_Full":       "Full System (E4)",
        "E5_Audio":      "Audio only (E5)",
        "E6_AudioText":  "Audio+Text (E6)",
    }

    summary = {}
    for cfg in CONFIGS:
        t1_vals, r3_vals, mrr_vals, lat_vals = [], [], [], []
        for row in all_results:
            d   = row.get(cfg, {})
            t1  = d.get("top1_correct")
            r3  = d.get("recall3_correct")
            rk  = d.get("first_correct_rank")
            lat = d.get("latency_ms")
            if t1  is not None: t1_vals.append(1.0 if t1 else 0.0)
            if r3  is not None: r3_vals.append(1.0 if r3 else 0.0)
            if rk  is not None: mrr_vals.append(1.0/rk if rk > 0 else 0.0)
            if lat is not None: lat_vals.append(lat)
        summary[cfg] = {
            "Top-1":   round(statistics.mean(t1_vals)  * 100, 1) if t1_vals  else None,
            "Recall3": round(statistics.mean(r3_vals)  * 100, 1) if r3_vals  else None,
            "MRR":     round(statistics.mean(mrr_vals),        3) if mrr_vals else None,
            "Latency": round(statistics.mean(lat_vals))          if lat_vals  else None,
            "n":       len(t1_vals),
        }

    print("\n" + "=" * 66)
    print("最终实验结果（论文用，基于 evaluation_sheet.txt）")
    print("=" * 66)
    print(f"{'方法':<22} {'Top-1 Acc':>10} {'Recall@3':>10} {'MRR':>8} {'Avg Latency':>12}")
    print("-" * 66)
    for cfg, label in label_map.items():
        s = summary[cfg]
        print(f"{label:<22} {str(s['Top-1'])+'%':>10} {str(s['Recall3'])+'%':>10}"
              f" {s['MRR']:>8.3f} {str(s['Latency'])+'ms':>12}  (n={s['n']})")

    # 保存 CSV
    csv_path = RESULTS_PATH.parent / "final_metrics.csv"
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        import csv as _csv
        w = _csv.writer(f)
        w.writerow(["方法", "Top-1 Acc (%)", "Recall@3 (%)", "MRR", "Avg Latency (ms)", "n"])
        for cfg, label in label_map.items():
            s = summary[cfg]
            w.writerow([label, s["Top-1"], s["Recall3"], s["MRR"], s["Latency"], s["n"]])
    print(f"\n结果已保存: {csv_path}")


def main():
    print(f"解析: {SHEET_PATH}")
    annotations = parse_sheet(SHEET_PATH)

    n_filled = sum(
        1 for qdata in annotations.values()
        for cfg_data in qdata.values()
        if cfg_data.get("top1_correct") is not None
    )
    print(f"解析到 {len(annotations)} 道题，{n_filled} 条有效标注")

    # 写入 JSON
    with open(JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(annotations, f, ensure_ascii=False, indent=2)
    print(f"已写入: {JSON_PATH}")

    # 直接计算并打印
    compute_and_print(annotations, RESULTS_PATH)


if __name__ == "__main__":
    main()
