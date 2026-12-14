"""语种清单从术语库的列推出来，不写死在代码里。

以后加语种只做一件事：在 glossary.json 里给每条加一列（比如 "fr": "..."）。
列齐了，页面和接口自动多出这个语种；列不齐，就不会放出来——没有词库兜着的
语种翻出来就是裸翻。
"""

from __future__ import annotations

import re


# 只影响显示顺序和名字；没登记过的语种代码会排在后面，名字直接用代码。
LANGUAGE_NAMES: dict[str, str] = {
    "zh-CN": "中文（简体）",
    "en": "English",
    "es": "Español",
    "de": "Deutsch",
    "fr": "Français",
    "it": "Italiano",
    "pt": "Português",
    "nl": "Nederlands",
    "pl": "Polski",
    "ru": "Русский",
    "tr": "Türkçe",
    "ar": "العربية",
    "ja": "日本語",
    "ko": "한국어",
}

_CODE_RE = re.compile(r"^[a-z]{2}(-[A-Z]{2})?$")


def _is_language_key(key: str) -> bool:
    return bool(_CODE_RE.fullmatch(key)) and key not in {"key"}


def available_languages(entries: list[dict]) -> dict[str, str]:
    """返回每条术语都有译文的语种。空词库返回空，避免页面出现只能裸翻的语种。"""
    if not entries:
        return {}

    candidates: set[str] = set()
    for entry in entries:
        candidates.update(key for key in entry if _is_language_key(key))

    complete = [
        code
        for code in candidates
        if all(str(entry.get(code) or "").strip() for entry in entries)
    ]

    order = {code: index for index, code in enumerate(LANGUAGE_NAMES)}
    complete.sort(key=lambda code: (order.get(code, len(order)), code))
    return {code: LANGUAGE_NAMES.get(code, code) for code in complete}
