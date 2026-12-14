from __future__ import annotations

import re


# 「50顶」的顶是假发的量词，直译会变成 50 tops（上衣/顶部）。
# 换成「件」之后两个引擎都能稳定输出 pieces / piezas / Stück。
_WIG_UNIT = re.compile(r"(\d[\d,，]*)\s*顶")


def normalize_units(text: str) -> str:
    return _WIG_UNIT.sub(r"\1件", text)


_QUANTITY = re.compile(r"(\d[\d,]*)\s*件")
_UNIT_WORDS = {"en": "pieces", "es": "piezas", "de": "Stück"}


def quantity_terms(text: str, target_language: str) -> list[dict]:
    """把「50件」整段锁死，避免引擎只留数字、把单位吞掉。"""
    word = _UNIT_WORDS.get(target_language)
    if not word:
        return []
    return [
        {"source": match.group(0), "translation": f"{match.group(1)} {word}"}
        for match in _QUANTITY.finditer(text)
    ]


# 词库里的密度译法写成「mitteldicht (140%)」，客户原话里常常也写了 140%，
# 两处都保留会变成「mitteldicht (140%) 140%」。原文已经带了就不重复。
_PAREN_QUANTITY = re.compile(r"\s*[（(](\d[\d.,]*\s*%?)[)）]")


def strip_duplicate_quantifier(text: str, translation: str) -> str:
    """去掉译文里与原文重复的括号数字，比如 (140%)。"""
    if not translation:
        return translation

    def replace(match: re.Match[str]) -> str:
        token = match.group(1).strip()
        return "" if token and token in text else match.group(0)

    return _PAREN_QUANTITY.sub(replace, translation).strip()
