"""把联网核出来的疑点整理成给业务确认的清单。"""

from __future__ import annotations

import csv
import json
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
VERIFY = PROJECT_ROOT / "resources" / "cleaned" / "glossary_de_web_verify.csv"
GLOSSARY = PROJECT_ROOT / "resources" / "cleaned" / "glossary.json"
OUT = PROJECT_ROOT / "docs" / "glossary-de-review.md"


def main() -> None:
    current = {entry.get("zh-CN", ""): entry.get("de", "") for entry in json.loads(
        GLOSSARY.read_text(encoding="utf-8")
    )}
    rows = [row for row in csv.DictReader(VERIFY.open(encoding="utf-8-sig")) if row["correct"] == "no"]

    lines = [
        "# 德语术语待确认清单",
        "",
        f"955 条模型补的德语，逐条拿德语网页核过一遍，{955 - len(rows)} 条通过，{len(rows)} 条有问题。",
        "下面每条都附了德语原文依据；「已改」是按依据直接修掉的，「待确认」是拿不准、需要业务拍板的。",
        "",
        "| 中文 | 英文 | 原译 | 建议 | 处理 | 依据（德语原文） |",
        "|---|---|---|---|---|---|",
    ]
    changed = pending = 0
    for row in rows:
        now = current.get(row["zh"], row["de"])
        fixed = now != row["de"]
        changed += fixed
        pending += not fixed
        evidence = (row["evidence"] or "").replace("|", "/")[:160]
        lines.append(
            "|" 
            + " | ".join(
                [
                    row["zh"],
                    row["en"],
                    row["de"],
                    row["better"] or "-",
                    f"已改为 {now}" if fixed else "待确认",
                    evidence or "-",
                ]
            )
            + " |"
        )

    lines += ["", f"已改 {changed} 条，待确认 {pending} 条。", ""]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({"flagged": len(rows), "changed": changed, "pending": pending, "out": str(OUT)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
