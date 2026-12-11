from __future__ import annotations

import json
import re
import unicodedata
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable


LANGUAGES = ("zh-CN", "en", "es")


def normalize_header(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold().strip()
    value = re.sub(r"[()（）\[\]【】:_-]+", " ", value)
    return " ".join(value.split())


HEADER_ALIASES = {
    # Explicit full-header aliases only. No substring matching such as "es" in "Chinese".
    "西班牙语": "es",
    "西班牙语 original": "es",
    "西语": "es",
    "spanish": "es",
    "español": "es",
    "espanol": "es",
    "英语": "en",
    "英文": "en",
    "英文翻译": "en",
    "英文翻译 english": "en",
    "english": "en",
    "中文": "zh-CN",
    "简体中文": "zh-CN",
    "中文翻译": "zh-CN",
    "中文翻译 chinese": "zh-CN",
    "chinese": "zh-CN",
    "类别": "category",
    "分类": "category",
    "category": "category",
}


def normalize_term(value: str) -> str:
    value = unicodedata.normalize("NFKC", value)
    value = value.replace("\u200b", "").replace("\ufeff", "")
    value = re.sub(r"\s+", " ", value.strip())
    return value.casefold()


@dataclass(frozen=True)
class GlossaryRow:
    zh_CN: str
    en: str
    es: str
    category: str
    source_file: str
    source_line: int
    section: str

    def language_value(self, language: str) -> str:
        return {"zh-CN": self.zh_CN, "en": self.en, "es": self.es}[language]

    def to_dict(self) -> dict:
        data = asdict(self)
        data["zh-CN"] = data.pop("zh_CN")
        return data


def _split_markdown_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _is_separator(cells: list[str]) -> bool:
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", cell.replace(" ", "")) for cell in cells)


def _header_map(cells: list[str]) -> dict[str, int]:
    mapping: dict[str, int] = {}
    for index, cell in enumerate(cells):
        language = HEADER_ALIASES.get(normalize_header(cell))
        if language:
            mapping[language] = index
    return mapping


def parse_markdown_tables(path: Path) -> list[GlossaryRow]:
    rows: list[GlossaryRow] = []
    current_map: dict[str, int] = {}
    section = ""
    table_number = 0

    for line_number, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw_line.strip()
        if line.startswith("#"):
            section = line.lstrip("#").strip()
            current_map = {}
            continue
        if not line.startswith("|"):
            current_map = {}
            continue

        cells = _split_markdown_row(line)
        if _is_separator(cells):
            continue

        candidate_map = _header_map(cells)
        if len(set(candidate_map) & set(LANGUAGES)) >= 2:
            current_map = candidate_map
            table_number += 1
            continue
        if not current_map:
            continue

        def cell(name: str) -> str:
            index = current_map.get(name)
            return cells[index].strip() if index is not None and index < len(cells) else ""

        values = {language: cell(language) for language in LANGUAGES}
        if not any(values.values()):
            continue
        rows.append(
            GlossaryRow(
                zh_CN=values["zh-CN"],
                en=values["en"],
                es=values["es"],
                category=cell("category"),
                source_file=path.name,
                source_line=line_number,
                section=section or f"table-{table_number}",
            )
        )
    return rows


def load_rows(paths: Iterable[Path]) -> list[GlossaryRow]:
    rows: list[GlossaryRow] = []
    for path in sorted(paths, key=lambda item: item.name.casefold()):
        rows.extend(parse_markdown_tables(path))
    return rows


def _source(row: GlossaryRow) -> dict:
    return {"file": row.source_file, "line": row.source_line, "section": row.section}


def audit_rows(rows: list[GlossaryRow]) -> dict:
    missing = []
    exact_groups: dict[tuple[str, str, str], list[GlossaryRow]] = defaultdict(list)
    english_groups: dict[str, list[GlossaryRow]] = defaultdict(list)
    suspicious = []

    for row in rows:
        missing_languages = [lang for lang in LANGUAGES if not row.language_value(lang)]
        if missing_languages:
            missing.append({
                "missing_languages": missing_languages,
                "entry": row.to_dict(),
            })

        triple = tuple(normalize_term(row.language_value(lang)) for lang in LANGUAGES)
        exact_groups[triple].append(row)
        if row.en:
            english_groups[normalize_term(row.en)].append(row)

        english = normalize_term(row.en)
        chinese = row.zh_CN
        if "prodessional" in english:
            suspicious.append({"type": "spelling", "message": "prodessional may be professional", "entry": row.to_dict()})
        if "conditioner" in english and "洗发水" in chinese:
            suspicious.append({"type": "semantic_mismatch", "message": "Conditioner is mapped to 洗发水", "entry": row.to_dict()})
        if "shampoo" in english and "护发素" in chinese:
            suspicious.append({"type": "semantic_mismatch", "message": "Shampoo is mapped to 护发素", "entry": row.to_dict()})

    duplicates = []
    for _, group in exact_groups.items():
        if len(group) > 1 and any(group[0].language_value(lang) for lang in LANGUAGES):
            duplicates.append({
                "entry": {lang: group[0].language_value(lang) for lang in LANGUAGES},
                "occurrences": [_source(row) for row in group],
            })

    conflicts = []
    for normalized_english, group in english_groups.items():
        variants = {
            (normalize_term(row.zh_CN), normalize_term(row.es))
            for row in group
        }
        if len(variants) > 1:
            conflicts.append({
                "normalized_english": normalized_english,
                "english": group[0].en,
                "variants": [row.to_dict() for row in group],
            })

    return {
        "summary": {
            "raw_rows": len(rows),
            "rows_missing_languages": len(missing),
            "exact_duplicate_groups": len(duplicates),
            "english_conflict_groups": len(conflicts),
            "suspicious_entries": len(suspicious),
        },
        "missing": missing,
        "duplicates": duplicates,
        "conflicts": conflicts,
        "suspicious": suspicious,
    }


def build_glossary(rows: list[GlossaryRow]) -> list[dict]:
    groups: dict[str, list[GlossaryRow]] = defaultdict(list)
    for row in rows:
        key = normalize_term(row.en) if row.en else f"es:{normalize_term(row.es)}|zh:{normalize_term(row.zh_CN)}"
        groups[key].append(row)

    glossary = []
    for key, group in sorted(groups.items()):
        variants = []
        seen = set()
        for row in group:
            signature = tuple(row.language_value(lang) for lang in LANGUAGES)
            if signature in seen:
                continue
            seen.add(signature)
            variants.append({
                **{lang: row.language_value(lang) for lang in LANGUAGES},
                "category": row.category,
                "source": _source(row),
            })
        translations = {(normalize_term(item["zh-CN"]), normalize_term(item["es"])) for item in variants}
        first = variants[0]
        glossary.append({
            "key": key,
            "status": "needs_review" if len(translations) > 1 else "ready",
            "zh-CN": first["zh-CN"],
            "en": first["en"],
            "es": first["es"],
            "variants": variants,
        })
    return glossary


def write_outputs(rows: list[GlossaryRow], output_dir: Path, report_dir: Path) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    report_dir.mkdir(parents=True, exist_ok=True)
    audit = audit_rows(rows)
    glossary = build_glossary(rows)
    audit["summary"]["canonical_entries"] = len(glossary)
    audit["summary"]["ready_entries"] = sum(item["status"] == "ready" for item in glossary)
    audit["summary"]["needs_review_entries"] = sum(item["status"] == "needs_review" for item in glossary)

    (output_dir / "glossary.json").write_text(
        json.dumps(glossary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (report_dir / "glossary_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    summary = audit["summary"]
    markdown = [
        "# 术语清洗报告",
        "",
        "## 摘要",
        "",
        f"- 原始记录：{summary['raw_rows']}",
        f"- 合并主术语：{summary['canonical_entries']}",
        f"- 可直接使用：{summary['ready_entries']}",
        f"- 需要业务确认：{summary['needs_review_entries']}",
        f"- 缺失语言记录：{summary['rows_missing_languages']}",
        f"- 完全重复组：{summary['exact_duplicate_groups']}",
        f"- 英文相同但译法冲突组：{summary['english_conflict_groups']}",
        f"- 疑似错误：{summary['suspicious_entries']}",
        "",
        "## 处理建议",
        "",
        "1. 先由业务人员确认 `needs_review` 项的标准中西译法。",
        "2. 补齐缺失语言后再将对应条目标记为可用。",
        "3. 对疑似错译和拼写错误逐项复核，不自动覆盖原始数据。",
        "4. API 默认只使用状态为 `ready` 的主译法。",
    ]
    (report_dir / "glossary_audit.md").write_text("\n".join(markdown) + "\n", encoding="utf-8")
    return audit

