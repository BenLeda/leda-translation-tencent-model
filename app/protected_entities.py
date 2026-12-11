from __future__ import annotations

import json
from pathlib import Path


GROUPS = ("brands", "customer_domains", "platforms")


def load_protected_names(path: Path) -> list[str]:
    """Read the do-not-translate list.

    Brand names, customer domains and platform names must survive translation
    verbatim; see docs/glossary/13-不翻译名单.md for the reasoning behind each
    entry. A missing file simply disables the layer.
    """
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []

    names: list[str] = []
    if isinstance(data, list):
        names.extend(str(item) for item in data)
    elif isinstance(data, dict):
        for group in GROUPS:
            names.extend(str(item) for item in data.get(group, []) or [])

    seen: set[str] = set()
    unique: list[str] = []
    for name in names:
        cleaned = name.strip()
        if cleaned and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            unique.append(cleaned)
    return unique
