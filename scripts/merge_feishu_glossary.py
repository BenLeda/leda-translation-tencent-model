"""把飞书术语表（西/英/中三列）并进 glossary.json。

飞书是业务自己维护的表，措辞优先于机器产出；德语这些表里没有，保持原样。
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path

import openpyxl


PROJECT_ROOT = Path(__file__).resolve().parents[1]
GLOSSARY = PROJECT_ROOT / "resources" / "cleaned" / "glossary.json"
FEISHU_DIR = PROJECT_ROOT / "resources" / "feishu"


def norm(value: str) -> str:
    return " ".join(re.sub(r"[^0-9a-z\u4e00-\u9fff]+", " ", (value or "").casefold()).split())


def variants(value: str) -> list[str]:
    return [part.strip() for part in re.split(r"[/、]", value or "") if part.strip()]


def read_sheets(paths: list[Path]) -> list[dict]:
    rows: list[dict] = []
    for path in paths:
        book = openpyxl.load_workbook(path, data_only=True)
        for sheet in book.worksheets:
            for raw in sheet.iter_rows(values_only=True):
                cells = [str(cell).strip() if cell is not None else "" for cell in raw]
                if not any(cells):
                    continue
                joined = " ".join(cells).casefold()
                if any(mark in joined for mark in ("english", "chinese", "原创", "原文")):
                    continue
                if "中文翻译" in joined or "英文翻译" in joined:
                    continue
                es, en, zh = (cells + ["", "", ""])[:3]
                if not zh and not en:
                    continue
                rows.append({"zh": zh, "en": en, "es": es, "sheet": sheet.title, "file": path.name})
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    files = sorted(FEISHU_DIR.glob("*.xlsx"))
    files = [path for path in files if "未命名" not in path.name]
    rows = read_sheets(files)
    print(json.dumps({"rows": len(rows), "files": [f.name for f in files]}, ensure_ascii=False))

    entries = json.loads(GLOSSARY.read_text(encoding="utf-8"))
    index: dict[str, dict] = {}
    en_index: dict[str, dict] = {}
    for entry in entries:
        for value in variants(entry.get("zh-CN", "")):
            index.setdefault(norm(value), entry)
        if entry.get("en"):
            en_index.setdefault(norm(entry["en"]), entry)

    merged = conflicts = new = 0
    changes: list[dict] = []
    for row in rows:
        target = None
        for value in variants(row["zh"]):
            target = index.get(norm(value))
            if target:
                break
        if target is None and row["en"]:
            target = en_index.get(norm(row["en"]))
        if target is None:
            if not row["zh"]:
                continue
            target = {
                "key": norm(row["zh"]),
                "status": "needs_review",
                "zh-CN": row["zh"],
                "en": row["en"],
                "es": row["es"],
                "de": "",
                "variants": [],
                "source": "feishu",
            }
            entries.append(target)
            index[norm(row["zh"])] = target
            if row["en"]:
                en_index.setdefault(norm(row["en"]), target)
            new += 1
            changes.append({"kind": "new", "zh": row["zh"], "en": row["en"], "es": row["es"], "old": ""})
            continue

        # 飞书是业务表，空字段补上，冲突时以飞书为准。
        for lang, value in (("en", row["en"]), ("es", row["es"])):
            if not value:
                continue
            current = (target.get(lang) or "").strip()
            if not current:
                target[lang] = value
                target[f"{lang}_source"] = "feishu"
                merged += 1
            elif norm(current) != norm(value):
                changes.append({"kind": "conflict", "zh": target.get("zh-CN", ""), "en": value, "es": row["es"], "old": f"{lang}: {current}"})
                n = norm(current)
                if isinstance(target.get(f"{lang}_source"), str) and target[f"{lang}_source"] == "machine":
                    target[lang] = value
                    target[f"{lang}_source"] = "feishu"
                    merged += 1
                conflicts += 1

    print(json.dumps({"new": new, "filled": merged, "conflicts": conflicts}, ensure_ascii=False))
    out = PROJECT_ROOT / "resources" / "cleaned" / "glossary_feishu_changes.csv"
    with out.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["kind", "zh", "en", "es", "old"])
        writer.writeheader()
        writer.writerows(changes)
    print(json.dumps({"report": str(out)}, ensure_ascii=False))

    if args.apply:
        GLOSSARY.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"applied": len(entries)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
