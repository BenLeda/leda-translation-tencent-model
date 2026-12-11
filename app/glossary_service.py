from __future__ import annotations

import json
import re
from pathlib import Path

from app.glossary_builder import normalize_term


class GlossaryService:
    def __init__(self, path: Path):
        self.path = path
        self.entries: list[dict] = []
        self._indexes: dict[str, dict[str, dict]] = {"zh-CN": {}, "en": {}, "es": {}, "de": {}}
        self.reload()

    def reload(self) -> None:
        self._indexes = {"zh-CN": {}, "en": {}, "es": {}, "de": {}}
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
        entry = self._indexes.get(source, {}).get(normalize_term(text))
        if not entry:
            return None
        return entry.get(target) or None

    def find_terms(self, text: str, source: str, target: str) -> list[dict]:
        normalized_text = normalize_term(text)
        matches: list[dict] = []
        for source_term, entry in sorted(
            self._indexes.get(source, {}).items(), key=lambda item: len(item[0]), reverse=True
        ):
            if len(source_term) < 2:
                continue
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
                matches.append({"source": entry[source], "translation": target_term})
        return matches[:20]

