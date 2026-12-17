from __future__ import annotations

import re
from dataclasses import dataclass

from app.language_detector import LanguageDetector
from app.term_forms import is_fixed, term_present
from app.text_protector import entity_present, protect_text


ISSUE_TERM = "term"
ISSUE_SEMANTIC = "semantic"
ISSUE_ENTITY = "entity"
ISSUE_LANGUAGE = "language"
ISSUE_LENGTH = "length"
ISSUE_PROMISE = "promise"
ISSUE_ECHO = "echo"
ISSUE_FABRICATION = "fabrication"

_EN_NEGATION_RE = re.compile(
    r"\b(?:\w+n['’]t|not|no|never|without|unless|except|none|nothing|nor|"
    r"cannot|neither|nobody|nowhere|hardly|seldom|barely)\b",
    re.IGNORECASE,
)
_ES_NEGATION_RE = re.compile(
    r"\b(no|nunca|sin|salvo|excepto|ningún|ninguna|nada|tampoco)\b",
    re.IGNORECASE,
)
_ZH_NEGATION_RE = re.compile(r"不|没|无法|未|别|勿")
# 德语否定靠 nicht / kein 家族，「别拧干」译成「wringen Sie nicht aus」原来会被
# 当成丢否定，因为只认英西两种写法。
_DE_NEGATION_RE = re.compile(
    r"\b(nicht|kein|keine|keinen|keiner|keinem|keines|nie|niemals|ohne|"
    r"außer|ausser|nichts)\b",
    re.IGNORECASE,
)
# Idioms that contain a negation character without negating anything.
_ZH_NEGATION_EXCEPTIONS = ("非常", "未来")

_PROMISE_PATTERNS = {
    "en": re.compile(
        r"\b(guarantee[sd]?|warranty|refund[esd]?|lifetime)\b|free of charge",
        re.IGNORECASE,
    ),
    "es": re.compile(
        r"\b(garant[ií]a|garantizado|reembolso|gratis)\b",
        re.IGNORECASE,
    ),
    "zh-CN": re.compile(r"保证|包退|退款|终身|免费"),
}

_PUNCT_RE = re.compile(r"[\s\W_]+", re.UNICODE)

# Character counts are not comparable across scripts: one Chinese character
# carries roughly two to three English words of content. A single 0.4-2.5 band
# would flag almost every Chinese-to-English translation, so the bounds are
# per direction. They only exist to catch gross truncation or padding.
_LENGTH_BOUNDS_BY_DIRECTION = {
    # 中文短句扩成西文本来就长，德语还有连字符复合词，一句 20 字的德语能到
    # 150 字。这里只拦「漏译成半句」和「翻了两遍」，别再误伤正常长译。
    ("zh-CN", "en"): (0.4, 7.0),
    ("zh-CN", "es"): (0.4, 8.0),
    ("zh-CN", "de"): (0.4, 9.0),
    ("en", "zh-CN"): (0.15, 2.5),
    ("es", "zh-CN"): (0.15, 2.5),
    ("de", "zh-CN"): (0.15, 2.5),
}


@dataclass(frozen=True)
class ReviewIssue:
    type: str
    code: str
    detail: str
    fix: dict | None = None
    # Adopted from claude-translation-skill / TransRubric so an offline rubric
    # can sort real errors by impact without reinterpreting issue codes.
    severity: str = "major"
    evidence: str = ""


@dataclass(frozen=True)
class ReviewResult:
    passed: bool
    issues: tuple[ReviewIssue, ...]
    needs_human: bool = False

    @property
    def issue_types(self) -> set[str]:
        return {issue.type for issue in self.issues}

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "needs_human": self.needs_human,
            "issues": [
                {
                    "type": issue.type,
                    "code": issue.code,
                    "detail": issue.detail,
                    "fix": issue.fix,
                    "severity": issue.severity,
                    "evidence": issue.evidence,
                }
                for issue in self.issues
            ],
        }


class ReviewAgent:
    """Deterministic post-translation review.

    This runs on every request, so it may not call a model and must stay
    cheap. It answers one question per rule: would shipping this translation
    hurt the conversation? Anything it can repair without guessing, it
    reports as a fix instead of a failure.
    """

    def __init__(
        self,
        *,
        enabled: bool = True,
        length_min: float = 0.4,
        length_max: float = 2.5,
        detector: LanguageDetector | None = None,
    ):
        self.enabled = enabled
        self.length_min = length_min
        self.length_max = length_max
        self.detector = detector or LanguageDetector()

    def review(
        self,
        source_text: str,
        translated_text: str,
        source_language: str,
        target_language: str,
        glossary_terms=(),
    ) -> ReviewResult:
        if not self.enabled:
            return ReviewResult(passed=True, issues=())

        issues: list[ReviewIssue] = []
        issues.extend(self._check_entities(source_text, translated_text))
        issues.extend(self._check_added_entities(source_text, translated_text))
        issues.extend(
            self._check_terms(glossary_terms, translated_text, target_language)
        )
        language_issue = self._check_language(translated_text, target_language)
        if language_issue:
            issues.append(language_issue)
        length_issue = self._check_length(
            source_text, translated_text, source_language, target_language
        )
        if length_issue:
            issues.append(length_issue)
        negation_issue = self._check_negation(
            source_text, translated_text, source_language, target_language
        )
        if negation_issue:
            issues.append(negation_issue)
        promise_issue = self._check_promise(
            source_text, translated_text, source_language, target_language
        )
        if promise_issue:
            issues.append(promise_issue)
        echo_issue = self._check_echo(
            source_text, translated_text, source_language, target_language
        )
        if echo_issue:
            issues.append(echo_issue)

        needs_human = any(
            issue.type in {ISSUE_ENTITY, ISSUE_PROMISE, ISSUE_FABRICATION}
            or (issue.type == ISSUE_TERM and issue.fix is None)
            for issue in issues
        )
        return ReviewResult(
            passed=not issues,
            issues=tuple(issues),
            needs_human=needs_human,
        )

    def apply_term_fixes(
        self, translated_text: str, issues
    ) -> tuple[str, list[ReviewIssue]]:
        text = translated_text
        remaining: list[ReviewIssue] = []
        for issue in issues:
            if issue.type != ISSUE_TERM or not issue.fix:
                remaining.append(issue)
                continue
            find = str(issue.fix.get("find") or "")
            replace = str(issue.fix.get("replace") or "")
            if not find or not replace:
                remaining.append(issue)
                continue
            pattern = re.compile(re.escape(find), re.IGNORECASE)
            text, count = pattern.subn(replace, text, count=1)
            if count == 0:
                remaining.append(issue)
        return text, remaining

    def _check_entities(
        self, source_text: str, translated_text: str
    ) -> list[ReviewIssue]:
        issues: list[ReviewIssue] = []
        seen: set[str] = set()
        for entity in protect_text(source_text).tokens.values():
            if entity in seen:
                continue
            seen.add(entity)
            if not entity_present(entity, translated_text):
                issues.append(
                    ReviewIssue(
                        type=ISSUE_ENTITY,
                        code="entity_missing",
                        detail=f"「{entity}」在译文中丢失或被改动",
                        severity="critical",
                        evidence=entity,
                    )
                )
        return issues

    def _check_added_entities(
        self, source_text: str, translated_text: str
    ) -> list[ReviewIssue]:
        """Catch numbers/links/SKUs invented by the translation.

        This is the reverse direction of entity retention from the
        claude-translation-skill anti-fabrication checklist. It intentionally
        compares numeric groups rather than punctuation so ``$199`` -> ``199 USD``
        still passes while a new ``$20`` or year does not.
        """

        source_tokens = set(protect_text(source_text).tokens.values())
        source_digit_groups = set(re.findall(r"\d+", source_text))
        source_folded = source_text.casefold()
        issues: list[ReviewIssue] = []
        seen: set[str] = set()
        for entity in protect_text(translated_text).tokens.values():
            if not entity or entity in seen or entity in source_tokens:
                continue
            seen.add(entity)
            if entity.casefold() in source_folded:
                continue
            groups = re.findall(r"\d+", entity)
            if groups:
                if all(group in source_digit_groups for group in groups):
                    continue
            elif not ("@" in entity or re.match(r"^https?://", entity, re.IGNORECASE)):
                continue
            issues.append(
                ReviewIssue(
                    type=ISSUE_FABRICATION,
                    code="entity_added",
                    detail=f"译文新增了原文没有的数字或实体「{entity}」",
                    severity="critical",
                    evidence=entity,
                )
            )
        return issues

    def _check_terms(
        self, glossary_terms, translated_text: str, target_language: str
    ) -> list[ReviewIssue]:
        issues: list[ReviewIssue] = []
        if not glossary_terms:
            return issues
        for term in glossary_terms:
            source = str(term.get("source") or "").strip()
            translation = str(term.get("translation") or "").strip()
            if not source or not translation:
                continue
            candidates = [part.strip() for part in translation.split("/") if part.strip()]
            if not candidates:
                continue
            # 型号、品牌必须原样；名词短语允许跟着语法变形态，只认词头。
            fixed = bool(term.get("fixed")) or is_fixed(translation)
            if term_present(translation, translated_text, fixed):
                continue

            # 长短术语重叠：原文「蕾丝边的」里同时命中「蕾丝边」和「蕾丝」，
            # 译文用的是长术语的译法（Lace-Kante）时，短术语不该再被挑一次。
            # 英文靠子串碰巧躲过了这个坑，德语（Lace-Kante 不含 Lace-Basis）
            # 会天天误报，所以在比较之前先把被长术语覆盖的情况排除掉。
            longer_sources = [
                str(other.get("source") or "").strip()
                for other in glossary_terms
                if str(other.get("source") or "").strip()
                and str(other.get("source") or "").strip() != source
                and source in str(other.get("source") or "")
            ]
            if longer_sources and self._any_term_present(
                glossary_terms,
                longer_sources,
                translated_text,
            ):
                continue

            forbidden = self._forbidden_translations(term)
            forbidden_hit = next(
                (
                    candidate
                    for candidate in forbidden
                    if term_present(candidate, translated_text, is_fixed(candidate))
                ),
                "",
            )
            if forbidden_hit:
                issues.append(
                    ReviewIssue(
                        type=ISSUE_TERM,
                        code="term_forbidden",
                        detail=(
                            f"术语「{source}」用了禁用译法「{forbidden_hit}」，"
                            f"应改为「{candidates[0]}」"
                        ),
                        fix={"find": forbidden_hit, "replace": candidates[0]},
                        severity="major",
                        evidence=forbidden_hit,
                    )
                )
                continue

            leak = self._find_source_leak(source, translated_text, target_language)
            if leak:
                issues.append(
                    ReviewIssue(
                        type=ISSUE_TERM,
                        code="term_untranslated",
                        detail=f"术语「{source}」没有译成规范译法「{candidates[0]}」",
                        fix={"find": leak, "replace": candidates[0]},
                        severity="major",
                        evidence=leak,
                    )
                )
            else:
                issues.append(
                    ReviewIssue(
                        type=ISSUE_TERM,
                        code="term_missing",
                        detail=f"术语「{source}」未使用规范译法「{candidates[0]}」",
                        severity="major",
                        evidence=source,
                    )
                )
        return issues

    @staticmethod
    def _forbidden_translations(term: dict) -> list[str]:
        """Read optional blocked wording from Supervertaler-style metadata."""
        values: list[str] = []
        for key in ("forbidden_translations", "blocked_translations", "forbidden"):
            raw = term.get(key)
            items = raw if isinstance(raw, (list, tuple, set)) else [raw]
            for item in items:
                value = str(item or "").strip()
                if value and value not in values:
                    values.append(value)
        return values

    def _any_term_present(
        self,
        glossary_terms,
        sources: list[str],
        translated_text: str,
    ) -> bool:
        wanted = set(sources)
        for other in glossary_terms:
            if str(other.get("source") or "").strip() not in wanted:
                continue
            value = str(other.get("translation") or "")
            if value and term_present(
                value, translated_text, bool(other.get("fixed")) or is_fixed(value)
            ):
                return True
        return False

    @staticmethod
    def _find_source_leak(
        source: str, translated_text: str, target_language: str
    ) -> str | None:
        """Returns the source-language text still sitting in the translation."""
        if target_language == "zh-CN":
            variants = [part.strip() for part in source.split("/") if part.strip()]
            for variant in variants:
                if variant and variant in translated_text:
                    return variant
            return None

        for variant in [part.strip() for part in source.split("/") if part.strip()]:
            if not variant:
                continue
            if re.search(r"[\u3400-\u9fff]", variant) and variant in translated_text:
                return variant
        return None

    def _check_language(
        self, translated_text: str, target_language: str
    ) -> ReviewIssue | None:
        detected = self.detector.detect(translated_text)
        if detected.language == target_language:
            return None
        if detected.confidence < 0.6:
            return None
        return ReviewIssue(
            type=ISSUE_LANGUAGE,
            code="language_mismatch",
            detail=f"译文语种疑似 {detected.language}，与目标语 {target_language} 不一致",
            severity="critical",
            evidence=detected.language,
        )

    def _check_length(
        self,
        source_text: str,
        translated_text: str,
        source_language: str,
        target_language: str,
    ) -> ReviewIssue | None:
        if not source_text:
            return None
        low, high = _LENGTH_BOUNDS_BY_DIRECTION.get(
            (source_language, target_language),
            (self.length_min, self.length_max),
        )
        ratio = len(translated_text) / len(source_text)
        if low <= ratio <= high:
            return None
        return ReviewIssue(
            type=ISSUE_LENGTH,
            code="length_out_of_range",
            detail=f"译文长度比 {ratio:.2f} 超出 {low}-{high}",
            severity="major",
            evidence=f"{ratio:.2f}",
        )

    def _check_negation(
        self,
        source_text: str,
        translated_text: str,
        source_language: str,
        target_language: str,
    ) -> ReviewIssue | None:
        if self._count_negation(source_text, source_language) == 0:
            return None
        if self._count_negation(translated_text, target_language) == 0:
            return ReviewIssue(
                type=ISSUE_SEMANTIC,
                code="negation_lost",
                detail="原文有否定，译文里没有否定",
                severity="critical",
                evidence="negation",
            )
        return None

    @staticmethod
    def _count_negation(text: str, language: str) -> int:
        if language == "zh-CN":
            cleaned = text
            for exception in _ZH_NEGATION_EXCEPTIONS:
                cleaned = cleaned.replace(exception, "")
            return len(_ZH_NEGATION_RE.findall(cleaned))
        if language == "es":
            return len(_ES_NEGATION_RE.findall(text))
        if language == "de":
            return len(_DE_NEGATION_RE.findall(text))
        return len(_EN_NEGATION_RE.findall(text))

    def _check_promise(
        self,
        source_text: str,
        translated_text: str,
        source_language: str,
        target_language: str,
    ) -> ReviewIssue | None:
        target_pattern = _PROMISE_PATTERNS.get(target_language)
        if target_pattern is None or not target_pattern.search(translated_text):
            return None
        source_pattern = _PROMISE_PATTERNS.get(source_language)
        if source_pattern is not None and source_pattern.search(source_text):
            return None
        return ReviewIssue(
            type=ISSUE_PROMISE,
            code="promise_added",
            detail="译文里出现了原文没有的承诺（保证/退款/免费等）",
            severity="critical",
            evidence=target_pattern.search(translated_text).group(0),
        )

    def _check_echo(
        self,
        source_text: str,
        translated_text: str,
        source_language: str,
        target_language: str,
    ) -> ReviewIssue | None:
        if source_language == target_language:
            return None
        if _PUNCT_RE.sub("", source_text.casefold()) != _PUNCT_RE.sub(
            "", translated_text.casefold()
        ):
            return None
        return ReviewIssue(
            type=ISSUE_ECHO,
            code="echo_translation",
            detail="译文与原文完全相同，疑似没有翻译",
            severity="major",
            evidence=translated_text[:80],
        )
