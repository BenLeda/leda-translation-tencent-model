"""把同一次横评的四条链路按句对齐打印，方便人工看差异。

用法：
    python scripts/diff_arms.py eval/cross_eval_20261211_1520.json --ids zh-0003,zh-0015
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("path")
    parser.add_argument("--ids", default="")
    parser.add_argument("--arms", default="tencent_single,aliyun_locked,aliyun_polish")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    data = json.loads(pathlib.Path(args.path).read_text(encoding="utf-8"))
    arms = [a.strip() for a in args.arms.split(",") if a.strip()]
    want = {i.strip() for i in args.ids.split(",") if i.strip()}

    by_arm: dict[str, dict[str, dict]] = {}
    for arm in arms:
        rows = data["arms"].get(arm, {}).get("rows", [])
        by_arm[arm] = {r["id"]: r for r in rows}

    ids = sorted({i for arm in arms for i in by_arm[arm]})
    if want:
        ids = [i for i in ids if i in want]
    if args.limit:
        ids = ids[: args.limit]

    for case_id in ids:
        first = next((by_arm[a][case_id] for a in arms if case_id in by_arm[a]), None)
        if not first:
            continue
        print(f"=== {case_id}  [{first.get('scene')}]")
        print("原文:", first.get("source"))
        for arm in arms:
            row = by_arm[arm].get(case_id)
            if not row:
                print(f"  {arm}: -")
                continue
            if row.get("error"):
                print(f"  {arm}: ERROR {row['error']}")
                continue
            flag = "" if row.get("terms_hit", 0) == row.get("terms_total", 0) else "  <- 术语缺"
            print(f"  {arm} ({row['latency']:.2f}s): {row.get('output')}{flag}")
        print()


if __name__ == "__main__":
    sys.exit(main())
