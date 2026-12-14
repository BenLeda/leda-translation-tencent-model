"""把 reports/eval_zh_<时间>.json 导成 CSV，方便直接丢进 Excel 看。

    python scripts/export_eval_csv.py                     # 取最新一份
    python scripts/export_eval_csv.py reports/xxx.json    # 指定文件
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
COLUMNS = [
    ("id", "编号"),
    ("scene", "场景"),
    ("target", "目标语"),
    ("source", "原文"),
    ("output", "译文"),
    ("latency_ms", "耗时ms"),
    ("review_passed", "review通过"),
    ("review_issues", "review问题"),
    ("missing_terms", "丢失术语"),
    ("missing_must_keep", "丢失实体"),
    ("needs_human", "需人工"),
    ("warnings", "警告"),
]


def _cell(value) -> str:
    if isinstance(value, (list, tuple)):
        return "；".join(str(item) for item in value)
    if isinstance(value, bool):
        return "是" if value else "否"
    return "" if value is None else str(value)


def latest_report() -> Path:
    reports = sorted((ROOT / "reports").glob("eval_zh_*.json"))
    if not reports:
        raise SystemExit("reports/ 下还没有评测结果")
    return reports[-1]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("report", nargs="?", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    source = args.report or latest_report()
    data = json.loads(source.read_text(encoding="utf-8"))
    out = args.out or source.with_suffix(".csv")

    with out.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow([label for _, label in COLUMNS])
        for row in data["rows"]:
            writer.writerow([_cell(row.get(key)) for key, _ in COLUMNS])

    summary = data["summary"]
    print(f"{out}")
    print(f"条数 {summary['cases']}，术语命中 {summary['term_hit_rate']}%，"
          f"实体保留 {summary['entity_keep_rate']}%，review 通过 {summary['review_pass_rate']}%，"
          f"p50 {summary['p50_ms']}ms / p90 {summary['p90_ms']}ms")


if __name__ == "__main__":
    main()

