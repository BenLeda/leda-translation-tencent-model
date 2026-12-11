from __future__ import annotations

import re
from dataclasses import dataclass


_WORD_RE = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ']+")
_CJK_RE = re.compile(r"[\u3400-\u9fff]")
# 非拉丁文字只靠字符集就能定，不用猜词频。假名要在汉字之前判，
# 否则「こんにちは」里的汉字会把它错认成中文。
_KANA_RE = re.compile(r"[ぁ-んァ-ヶ]")
_HANGUL_RE = re.compile(r"[가-힣]")
_CYRILLIC_RE = re.compile(r"[Ѐ-ӿ]")
_ARABIC_RE = re.compile(r"[ؠ-ي]")
_THAI_RE = re.compile(r"[฀-๿]")
# 越南语在这几个字母上和西语、葡语都不重叠，可以直接认。
_VIETNAMESE_RE = re.compile(r"[ăâđêôơưĂÂĐÊÔƠƯ]")
_SPANISH_HINTS = {
    "el", "la", "los", "las", "un", "una", "de", "del", "para", "por",
    "con", "sin", "que", "es", "esta", "este", "tiene", "peluca", "cabello",
    "encaje", "precio", "cuanto", "cuánto", "gracias", "hola", "puede", "quiero",
}
_ENGLISH_HINTS = {
    "the", "a", "an", "of", "for", "with", "without", "is", "are", "this",
    "that", "has", "have", "wig", "hair", "lace", "price", "how", "much",
    "thanks", "hello", "can", "want", "need", "shipping", "color", "size",
}
# 德语靠三个信号：变音字母/ß、德语专属虚词、行业词。英语和西语几乎不会命中
# der/die/das/und/ist/nicht 这几个词，所以按词计分就够用。
_GERMAN_HINTS = {
    "der", "die", "das", "und", "ist", "nicht", "mit", "für", "wir", "sie",
    "haben", "hat", "ein", "eine", "einen", "einem", "von", "auf", "den",
    "dem", "des", "zu", "im", "gibt", "bitte", "danke", "wie", "viel",
    "kann", "sind", "möchte", "bestellen", "lieferung", "perücke", "haare",
    "preis", "farbe", "größe", "noch", "auch", "aber", "oder", "wenn",
}


@dataclass(frozen=True)
class DetectionResult:
    language: str
    confidence: float


class LanguageDetector:
    """A conservative detector for the languages the glossary covers."""

    def detect(self, text: str) -> DetectionResult:
        stripped = text.strip()
        if not stripped:
            return DetectionResult("unknown", 0.0)

        for pattern, language in (
            (_KANA_RE, "ja"),
            (_HANGUL_RE, "ko"),
            (_CYRILLIC_RE, "ru"),
            (_ARABIC_RE, "ar"),
            (_THAI_RE, "th"),
            (_VIETNAMESE_RE, "vi"),
        ):
            if pattern.search(stripped):
                return DetectionResult(language, 0.90)

        cjk_count = len(_CJK_RE.findall(stripped))
        letters = sum(char.isalpha() for char in stripped)
        if cjk_count:
            confidence = min(0.99, 0.80 + (cjk_count / max(letters, 1)) * 0.19)
            return DetectionResult("zh-CN", round(confidence, 4))

        words = [word.casefold() for word in _WORD_RE.findall(stripped)]
        if not words:
            return DetectionResult("unknown", 0.20)

        spanish_score = sum(word in _SPANISH_HINTS for word in words)
        english_score = sum(word in _ENGLISH_HINTS for word in words)
        german_score = sum(word in _GERMAN_HINTS for word in words)
        spanish_score += sum(char in "áéíóúüñ¿¡" for char in stripped) * 2
        german_score += sum(char in "äöüßÄÖÜ" for char in stripped) * 3

        if spanish_score == 0 and english_score == 0 and german_score == 0:
            # 聊天里的短回复（Ok、Thank you、Please pass to human）没有特征词，
            # 按英文交给模型；置信度低于存储阈值，调用方会收到警告，不会把它
            # 记成客户语种。直接拒绝对客服场景伤害更大。
            return DetectionResult("en", 0.45)

        scores = {"es": spanish_score, "en": english_score, "de": german_score}
        order = sorted(scores.values(), reverse=True)
        if order[0] == order[1]:
            return DetectionResult("unknown", 0.50)

        language = max(scores, key=lambda code: scores[code])
        winning = order[0]
        losing = order[1]
        confidence = 0.62 + min(0.35, (winning - losing) * 0.08 + winning * 0.04)
        return DetectionResult(language, round(min(confidence, 0.99), 4))

