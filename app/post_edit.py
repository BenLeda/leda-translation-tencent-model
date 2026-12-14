"""机翻之后还能确定性修掉的西语句式。

中文「这款 X 我们现在有现货」是话题优先，模型常常照抄成
"Esta cortina ahora tenemos stock"。这种句子在西语里宾语不能跑在动词前面。
"""
from __future__ import annotations

import re


# 句子以「Esta/El/La + 名词」开头，紧跟 tenemos/tengo + stock。
_FRONTED_OBJECT = re.compile(
    r"^(?P<object>(?:Esta|Este|Estas|Estos|El|La|Los|Las)\s+[^,.;:!?]{1,60}?)\s+"
    r"(?:ahora\s+)?(?:tenemos|tengo)\s+"
    r"(?:stock|en stock|disponibles?|en existencia)\b"
)

# "20 piezas unidades" 是同一个单位写了两遍。
_DOUBLE_UNIT = re.compile(
    r"(\d[\d.,]*)\s+(?:piezas?|unidades?)\s+(?:piezas?|unidades?)\b",
    re.IGNORECASE,
)

# "Este castaño medio lo tenemos en stock" 本来就是对的：lo 是宾格代词，
# 再把宾语搬到动词后面就成了病句。
_CLITICS = {"lo", "la", "los", "las", "le", "les"}


def tidy_spanish(text: str) -> str:
    """把宾语前置的库存句改回正常语序，并去掉重复的单位词。"""
    if not text:
        return text
    cleaned = _DOUBLE_UNIT.sub(lambda match: f"{match.group(1)} piezas", text)
    match = _FRONTED_OBJECT.match(cleaned)
    if match:
        obj = match.group("object")
        words = obj.split()
        if words and words[-1].lower() not in _CLITICS:
            tail = re.sub(r"^\s*ahora\b", "", cleaned[match.end():])
            obj = obj[:1].lower() + obj[1:]
            cleaned = "Ahora tenemos " + obj + " en stock" + tail
    return cleaned


# 术语占位符有时会被模型拆成两半，还原后出现 "Flat-Tip-Extensions-Flat-Tip-Extensions"。


def collapse_stacked_values(text: str, values) -> str:
    """同一个术语值连着出现两遍（中间夹空格或连字符）时收成一个。"""
    result = text
    for value in values:
        value = (value or "").strip()
        if len(value) < 4:
            continue
        pattern = re.compile(
            r"(" + re.escape(value) + r")(?:[-\s]+" + re.escape(value) + r")+",
            re.IGNORECASE,
        )
        result = pattern.sub(lambda match: match.group(0)[: len(value)], result)
    return result


# 颜色是硬锁的单数（Farbe），「其他颜色」还原后就成了 den anderen Farbe。
_PLURAL_COLOR = re.compile(r"\banderen\s+Farbe\b")
# die Mindestbestellmenge 是单数主语。
_MOQ_VERB = re.compile(r"\bMindestbestellmenge\s+sind\b")


def tidy_german(text: str) -> str:
    """德语里能确定性修掉的两处：复数颜色、单数主语的动词。"""
    if not text:
        return text
    cleaned = _PLURAL_COLOR.sub("anderen Farben", text)
    return _MOQ_VERB.sub("Mindestbestellmenge ist", cleaned)


