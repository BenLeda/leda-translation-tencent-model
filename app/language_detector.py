from __future__ import annotations

import re
from dataclasses import dataclass


_WORD_RE = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ']+")
_CJK_RE = re.compile(r"[\u3400-\u9fff]")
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


@dataclass(frozen=True)
class DetectionResult:
    language: str
    confidence: float


class LanguageDetector:
    """A conservative detector for the MVP's three supported languages."""

    def detect(self, text: str) -> DetectionResult:
        stripped = text.strip()
        if not stripped:
            return DetectionResult("unknown", 0.0)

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
        spanish_score += sum(char in "áéíóúüñ¿¡" for char in stripped) * 2

        if spanish_score == 0 and english_score == 0:
            # 聊天里的短回复（Ok、Thank you、Please pass to human）没有特征词，
            # 按英文交给模型；置信度低于存储阈值，调用方会收到警告，不会把它
            # 记成客户语种。直接拒绝对客服场景伤害更大。
            return DetectionResult("en", 0.45)
        if spanish_score == english_score:
            return DetectionResult("unknown", 0.50)

        language = "es" if spanish_score > english_score else "en"
        winning = max(spanish_score, english_score)
        losing = min(spanish_score, english_score)
        confidence = 0.62 + min(0.35, (winning - losing) * 0.08 + winning * 0.04)
        return DetectionResult(language, round(min(confidence, 0.99), 4))

