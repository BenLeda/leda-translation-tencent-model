from __future__ import annotations

import json
import re
from pathlib import Path

from app.glossary_builder import normalize_term


_ALT_SPLIT = re.compile(r"\s*/\s*")
_BRACKETED = re.compile(r"[（(][^（）()]*[）)]")


def _match_forms(value: str) -> list[str]:
    """Return the ways one glossary cell can show up in a message.

    Cells often pack alternates: '掉发 / 脱发'. Matching the cell as a single
    string only works when the whole slash form appears, which never happens in
    a real message, so each alternate is a separate form. A slash inside
    brackets belongs to the phrase itself: '覆盖范围（小/中/大）'.
    """
    text = (value or "").strip()
    if not text:
        return []
    masked: list[str] = []

    def stash(match: re.Match[str]) -> str:
        masked.append(match.group(0))
        return f"\x00{len(masked) - 1}\x00"

    replaced = _BRACKETED.sub(stash, text)
    forms: list[str] = []
    parts = [piece.strip() for piece in _ALT_SPLIT.split(replaced) if piece.strip()]
    if len(parts) < 2 or not _splittable(parts, text):
        parts = [replaced]
    for part in parts:
        for index, original in enumerate(masked):
            part = part.replace(f"\x00{index}\x00", original)
        part = part.strip()
        if part and part not in forms:
            forms.append(part)
    return forms


def _entry_forms(entry: dict, language: str) -> list[str]:
    """词条在某一语言下可以被原文命中的写法。

    一个概念只该有一行。中文口语简称（蕾丝、中密）挂在 aliases 里，不能
    再单独建一行——那样会以同一个英文键覆盖主条目。atomic 用于
    "Light/Medium to Medium density (110%)" 这类规格串：里面的斜杠是区间，
    不是二选一，拆开会把 Light 单独变成术语。
    """
    value = str(entry.get(language) or "")
    if entry.get("atomic"):
        forms = [value] if value else []
    else:
        forms = _match_forms(value)
    aliases = entry.get("aliases")
    if isinstance(aliases, dict):
        for alias in aliases.get(language) or []:
            alias = str(alias).strip()
            if alias and alias not in forms:
                forms.append(alias)
    return forms


def _forbidden_translations(entry: dict, target_language: str) -> list[str]:
    """Read optional banned wording from a concept entry.

    Supervertaler keeps forbidden translations next to approved terms so a
    generated synonym can be blocked without creating a second concept. The
    project glossary is language-column oriented, so this accepts either a
    list for all targets or a dict keyed by target language.
    """
    raw = entry.get("forbidden_translations") or entry.get("forbidden") or []
    if isinstance(raw, dict):
        raw = raw.get(target_language) or []
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, (list, tuple, set)):
        return []
    result: list[str] = []
    for item in raw:
        value = str(item or "").strip()
        if value and value not in result:
            result.append(value)
    return result


_CJK = re.compile(r"[\u3400-\u9fff]")
_TIME_PARTS = {
    "year", "years", "jahr", "jahre", "año", "años", "ano", "anos",
    "month", "months", "monat", "monate", "tag", "tage", "día", "días",
}


def _splittable(parts: list[str], text: str) -> bool:
    """斜杠不是并列说法的时候，整格当成一个词。"""
    if any(part.casefold() in _TIME_PARTS for part in parts):
        return False
    if any(part.startswith("-") or part.endswith("-") for part in parts):
        return False
    if any(len(part) < 2 for part in parts):
        return False
    if not _CJK.search(text) and any(len(part) < 3 for part in parts):
        return False
    return True


class GlossaryService:
    def __init__(self, path: Path):
        self.path = path
        self.entries: list[dict] = []
        self._indexes: dict[str, dict[str, dict]] = {"zh-CN": {}, "en": {}, "es": {}, "de": {}}
        self._forms: dict[str, dict[str, dict]] = {"zh-CN": {}, "en": {}, "es": {}, "de": {}}
        self._term_forms: dict[str, dict[str, tuple[str, dict, bool]]] = {
            "zh-CN": {},
            "en": {},
            "es": {},
            "de": {},
        }
        self.reload()

    def reload(self) -> None:
        self._indexes = {"zh-CN": {}, "en": {}, "es": {}, "de": {}}
        self._forms = {"zh-CN": {}, "en": {}, "es": {}, "de": {}}
        self._term_forms = {"zh-CN": {}, "en": {}, "es": {}, "de": {}}
        if not self.path.exists():
            self.entries = []
            return
        self.entries = json.loads(self.path.read_text(encoding="utf-8"))
        self.entries = self._apply_overrides(self.entries)
        for entry in self.entries:
            if entry.get("status") != "ready":
                continue
            for language in self._indexes:
                value = entry.get(language, "")
                if value:
                    self._indexes[language][normalize_term(value)] = entry
                for form in _entry_forms(entry, language):
                    self._forms[language].setdefault(normalize_term(form), entry)
                    key = normalize_term(form)
                    exact = key == normalize_term(value) if value else False
                    current = self._term_forms[language].get(key)
                    # 同写法仍按后加载覆盖（保持原索引行为）；但精确整格写法
                    # 优先于从「A / B」拆出来的其中一项。
                    if current is None or exact or not current[2]:
                        self._term_forms[language][key] = (form, entry, exact)

    def _apply_overrides(self, entries: list[dict]) -> list[dict]:
        """Apply hand corrections kept next to the generated glossary.

        The glossary itself is regenerated from the source markdown, so fixing
        wording in place would be lost on the next build. Overrides live in a
        sibling file and survive rebuilds.
        """
        overrides_path = self.path.with_name("glossary_overrides.json")
        if not overrides_path.exists():
            return entries
        try:
            overrides = json.loads(overrides_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return entries
        if not isinstance(overrides, dict):
            return entries

        by_key = {str(key).strip().lower(): value for key, value in overrides.items()}
        updated: list[dict] = []
        for entry in entries:
            patch = by_key.get(str(entry.get("key", "")).strip().lower())
            if patch:
                entry = {**entry, **{k: v for k, v in patch.items() if not k.startswith("_")}}
            updated.append(entry)
        additions = overrides.get("_additions") or []
        if isinstance(additions, list):
            existing = {str(entry.get("key", "")).strip().lower() for entry in updated}
            for addition in additions:
                if not isinstance(addition, dict) or not str(addition.get("key") or "").strip():
                    continue
                key = str(addition["key"]).strip().lower()
                if key in existing:
                    continue
                updated.append({k: v for k, v in addition.items() if not k.startswith("_")})
                existing.add(key)
        return updated

    def exact_translation(self, text: str, source: str, target: str) -> str | None:
        key = normalize_term(text)
        entry = self._indexes.get(source, {}).get(key) or self._forms.get(source, {}).get(key)
        if not entry:
            return None
        return entry.get(target) or None

    def find_concepts(self, text: str, limit: int = 24) -> list[dict[str, str]]:
        """Return relevant glossary concepts as one row per concept, all languages.

        The reply model needs concept-level hints instead of a flat term list:
        one row keeps the Chinese source term together with its approved
        English, Spanish and German wording so the model can choose the right
        concept before Hy-MT3 performs the terminology-locked translation.
        """
        if not text or limit <= 0:
            return []
        languages = ("zh-CN", "en", "es", "de")
        concepts: list[dict[str, str]] = []
        seen: set[str] = set()
        for language in languages:
            for match in self.find_terms(text, language, "zh-CN"):
                form = str(match.get("source") or "")
                found = self._term_forms.get(language, {}).get(normalize_term(form))
                if not found:
                    continue
                entry = found[1]
                key = str(
                    entry.get("key")
                    or normalize_term(
                        str(entry.get("zh-CN") or entry.get("en") or form)
                    )
                ).strip().lower()
                if not key or key in seen:
                    continue
                row = {
                    name: str(entry.get(name) or "").strip()
                    for name in languages
                    if str(entry.get(name) or "").strip()
                }
                if not row:
                    continue
                concepts.append(row)
                seen.add(key)
                if len(concepts) >= limit:
                    return concepts
        return concepts

    def find_terms(self, text: str, source: str, target: str) -> list[dict]:
        normalized_text = normalize_term(text)
        matches: list[dict] = []
        # _term_forms 在加载时已合并所有词条与别名（含那些与别的词条共用同一
        # 译文键的概念），这里只做原文命中判断。
        for form, entry, _ in sorted(
            self._term_forms.get(source, {}).values(),
            key=lambda item: (len(item[0]), item[2]),
            reverse=True,
        ):
            if len(form) < 2:
                continue
            source_term = normalize_term(form)
            if source == "zh-CN":
                found = source_term in normalized_text
            else:
                # ASCII-only boundaries: \w matches CJK too, which would miss
                # terms glued to Chinese text such as "这款cap很紧".
                found = bool(
                    re.search(
                        rf"(?<![A-Za-z0-9_]){re.escape(source_term)}(?![A-Za-z0-9_])",
                        normalized_text,
                    )
                )
            target_term = entry.get(target, "")
            if found and target_term:
                match = {"source": form, "translation": target_term}
                forbidden = _forbidden_translations(entry, target)
                if forbidden:
                    match["forbidden_translations"] = forbidden
                matches.append(match)
        return matches[:20]

