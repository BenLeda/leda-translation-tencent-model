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
        self.reload()

    def reload(self) -> None:
        self._indexes = {"zh-CN": {}, "en": {}, "es": {}, "de": {}}
        self._forms = {"zh-CN": {}, "en": {}, "es": {}, "de": {}}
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
                for form in _match_forms(value):
                    self._forms[language].setdefault(normalize_term(form), entry)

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
        return updated

    def exact_translation(self, text: str, source: str, target: str) -> str | None:
        key = normalize_term(text)
        entry = self._indexes.get(source, {}).get(key) or self._forms.get(source, {}).get(key)
        if not entry:
            return None
        return entry.get(target) or None

    def find_terms(self, text: str, source: str, target: str) -> list[dict]:
        normalized_text = normalize_term(text)
        # Keyed by the form itself: when two entries offer the same wording the
        # cell that is exactly that wording wins over one that merely lists it
        # among alternates ("脱发" beats "掉发 / 脱发" for 脱发).
        best: dict[str, tuple[str, dict, bool]] = {}
        for entry in self._indexes.get(source, {}).values():
            value = entry.get(source, "")
            whole = normalize_term(value)
            for form in _match_forms(value):
                key = normalize_term(form)
                exact = key == whole
                current = best.get(key)
                if current is None or (exact and not current[2]):
                    best[key] = (form, entry, exact)

        matches: list[dict] = []
        for form, entry, _ in sorted(
            best.values(), key=lambda item: (len(item[0]), item[2]), reverse=True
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
                matches.append({"source": form, "translation": target_term})
        return matches[:20]

