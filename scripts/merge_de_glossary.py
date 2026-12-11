from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CJK = re.compile(r"[\u4e00-\u9fff]")

# 德语文件里少数行以行业通用词开头，没有中文字符，单独点名。
SPECIAL_PAIRS = {
    "mono mono-basis": ("Mono网底", "Mono-Basis"),
}

# 只在这份文件里出现、但三种语言都缺的概念，手工补全。
MANUAL = [
    {
        "key": "起订量",
        "zh-CN": "起订量",
        "en": "MOQ",
        "es": "Pedido mínimo",
        "de": "Mindestbestellmenge",
    },
    {
        "key": "mono网底",
        "zh-CN": "Mono网底 / 单丝网底",
        "en": "Mono base",
        "es": "Base mono",
        "de": "Mono-Basis",
    },
    {
        "key": "网底",
        "zh-CN": "网底",
        "en": "Base / Netting",
        "es": "Base",
        "de": "Basis",
    },
]


def split_pair(line: str) -> tuple[str, str] | None:
    """把「中文 德语」拆开；纯德语行返回 None。"""
    tokens = line.strip().lstrip("-").strip().split()
    if not tokens or not any(CJK.search(token) for token in tokens):
        return None
    for index, token in enumerate(tokens):
        if index and not CJK.search(token):
            zh = " ".join(tokens[:index]).strip()
            de = " ".join(tokens[index:]).strip()
            return (zh, de) if zh and de else None
    return None


def zh_variants(value: str) -> list[str]:
    parts = re.split(r"\s+/\s+|、|，", value)
    return [part.strip().casefold() for part in parts if part.strip()]


def parse_de_file(path: Path) -> list[dict]:
    rows: list[dict] = []
    parent: str | None = None
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        special = SPECIAL_PAIRS.get(line.strip().lstrip("-").strip().casefold())
        if special:
            rows.append({"zh": special[0], "de": special[1], "parent": None})
            parent = special[0]
            continue
        indented = line.startswith((" ", "\t"))
        pair = split_pair(line)
        if pair:
            zh, de = pair
            rows.append({"zh": zh, "de": de, "parent": parent if indented else None})
            if not indented:
                parent = zh
            continue
        if indented:
            # 只列了德语的分项（网底颜色、前头形状、发色代码等），挂到父概念下。
            text = line.strip().lstrip("-").strip()
            if text:
                rows.append({"zh": "", "de": text, "parent": parent})
            continue
        parent = None
        text = line.strip().lstrip("-").strip()
        if text and not any(CJK.search(token) for token in text.split()):
            rows.append({"zh": "", "de": text, "parent": None})
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="把德语产品术语并进主术语库")
    parser.add_argument("de_file", type=Path)
    parser.add_argument(
        "--glossary",
        type=Path,
        default=PROJECT_ROOT / "resources" / "cleaned" / "glossary.json",
    )
    args = parser.parse_args()

    entries: list[dict] = json.loads(args.glossary.read_text(encoding="utf-8"))
    by_zh: dict[str, dict] = {}
    for entry in entries:
        for variant in zh_variants(entry.get("zh-CN", "")):
            by_zh.setdefault(variant, entry)

    added = 0
    filled = 0
    attached = 0
    for row in parse_de_file(args.de_file):
        zh, de, parent = row["zh"], row["de"], row["parent"]
        if not zh:
            target = by_zh.get(parent.casefold()) if parent else None
            if target is not None:
                target.setdefault("variants", []).append(
                    {"de": de, "category": target.get("zh-CN", ""), "source": {"file": args.de_file.name}}
                )
                attached += 1
            else:
                entries.append(
                    {
                        "key": de.casefold(),
                        "status": "de_only",
                        "zh-CN": "",
                        "en": "",
                        "es": "",
                        "de": de,
                        "variants": [],
                    }
                )
                added += 1
            continue
        primary, _, rest = de.partition(",")
        options = [part.strip() for part in rest.split(",") if part.strip()]
        entry = by_zh.get(zh.casefold())
        if entry is None:
            entry = {
                "key": zh.casefold(),
                "status": "ready",
                "zh-CN": zh,
                "en": "",
                "es": "",
                "de": primary.strip(),
                "variants": [
                    {"zh-CN": zh, "de": primary.strip(), "source": {"file": args.de_file.name}}
                ],
            }
            entries.append(entry)
            by_zh[zh.casefold()] = entry
            added += 1
        elif not entry.get("de"):
            entry["de"] = primary.strip()
            entry.setdefault("variants", []).append(
                {"zh-CN": entry.get("zh-CN", zh), "de": primary.strip(), "source": {"file": args.de_file.name}}
            )
            filled += 1
        elif entry["de"] != primary.strip():
            continue
        if options:
            entry.setdefault("de_alt", [])
            for option in options:
                if option not in entry["de_alt"]:
                    entry["de_alt"].append(option)

    for entry in entries:
        entry.setdefault("de", "")
        # 德语原文把这一项写成「Basismaterial Farbe」（网底材料颜色），
        # 主词只留 Farbe，整段降级成备选。
        if entry.get("zh-CN") == "颜色" and entry.get("de") == "Basismaterial Farbe":
            entry["de"] = "Farbe"
            entry.setdefault("de_alt", []).append("Basismaterial Farbe")

    existing = {str(entry.get("key", "")).casefold() for entry in entries}
    for item in MANUAL:
        if item["key"].casefold() in existing:
            continue
        entries.append(
            {
                **item,
                "status": "ready",
                "variants": [
                    {k: item[k] for k in ("zh-CN", "en", "es", "de")},
                ],
            }
        )
        existing.add(item["key"].casefold())

    args.glossary.write_text(
        json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    with_de = sum(1 for entry in entries if entry.get("de") and entry.get("status") == "ready")
    print(
        json.dumps(
            {
                "entries": len(entries),
                "added": added,
                "filled_de": filled,
                "german_options_attached": attached,
                "ready_with_de": with_de,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
