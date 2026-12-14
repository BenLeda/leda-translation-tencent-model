"""导出德语列的来源清单：哪些来自业务文件，哪些是模型补的。"""

from __future__ import annotations

import csv
import json
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
GLOSSARY = PROJECT_ROOT / "resources" / "cleaned" / "glossary.json"
CSV_OUT = PROJECT_ROOT / "resources" / "cleaned" / "glossary_de_audit.csv"
MD_OUT = PROJECT_ROOT / "docs" / "glossary-de-sources.md"

SOURCE_LABEL = {
    None: "业务文件《DE产品信息统一术语》",
    "machine": "模型按中英西推导",
    "machine_verified": "模型推导后经双模型+在线核对修正",
}


def main() -> None:
    entries = json.loads(GLOSSARY.read_text(encoding="utf-8"))

    rows = [
        {
            "zh": entry.get("zh-CN", ""),
            "en": entry.get("en", ""),
            "es": entry.get("es", ""),
            "de": entry.get("de", ""),
            "de_source": entry.get("de_source") or "business_file",
            "说明": SOURCE_LABEL.get(entry.get("de_source"), "模型推导后经双模型+在线核对修正"),
        }
        for entry in entries
    ]

    CSV_OUT.parent.mkdir(parents=True, exist_ok=True)
    with CSV_OUT.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["zh", "en", "es", "de", "de_source", "说明"])
        writer.writeheader()
        writer.writerows(rows)

    baseline = [row for row in rows if row["de_source"] == "business_file"]
    machine = [row for row in rows if row["de_source"] == "machine"]
    verified = [row for row in rows if row["de_source"] == "machine_verified"]

    lines = [
        "# 术语表德语来源清单",
        "",
        f"总计 {len(rows)} 条概念，德语全覆盖。逐条的来源在 `resources/cleaned/glossary_de_audit.csv`。",
        "",
        "| 来源 | 条数 |",
        "|---|---|",
        f"| 业务文件《DE产品信息统一术语》原样 | {len(baseline)} |",
        f"| 模型按中英西推导 | {len(machine)} |",
        f"| 模型推导后再经交叉审校修正 | {len(verified)} |",
        "",
        "## 一、业务文件里本来就有的（改动会破坏业务口径，不要动）",
        "",
        "| 中文 | 德语 |",
        "|---|---|",
    ]
    lines.extend(f"| {row['zh']} | {row['de']} |" for row in baseline)
    lines += [
        "",
        "## 二、模型新增的",
        "",
        f"共 {len(machine) + len(verified)} 条，其中 {len(verified)} 条被改过（改动明细见 `scripts/apply_de_fixes.py` 的注释）。",
        "整份清单见 `resources/cleaned/glossary_de_audit.csv`，按 `说明` 列筛选即可。",
        "",
    ]
    MD_OUT.parent.mkdir(parents=True, exist_ok=True)
    MD_OUT.write_text("\n".join(lines), encoding="utf-8")

    print(
        json.dumps(
            {
                "total": len(rows),
                "business_file": len(baseline),
                "machine": len(machine),
                "machine_verified": len(verified),
                "csv": str(CSV_OUT),
                "doc": str(MD_OUT),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
