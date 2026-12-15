from __future__ import annotations

from dataclasses import dataclass, field

from app.glossary_service import GlossaryService
from app.language_detector import LanguageDetector
from app.polish_agent import DEFAULT_TONE, PolishAgent
from app.post_edit import collapse_stacked_values, tidy_german, tidy_spanish
from app.review_agent import ReviewAgent
from app.term_forms import (
    is_fixed,
    lowercase_german_adjectives,
    needs_free_inflection,
    term_present,
)
from app.text_protector import (
    ProtectedText,
    collapse_repeated_values,
    contains_placeholder,
    entity_present,
    match_sentence_case,
    primary_variant,
    protect_pipeline,
    text_contains_term,
    tighten_cjk_spacing,
)
from app.unit_normalizer import normalize_units, quantity_terms, strip_duplicate_quantifier
from app.translation_provider import (
    ProviderError,
    ProviderTranslationRequest,
    TranslationProvider,
)


class TranslationServiceError(Exception):
    def __init__(self, code: str, message: str, status_code: int):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class TranslationResult:
    translation: str
    detected_language: str
    language_confidence: float
    glossary_terms: list[dict]
    warnings: list[str] = field(default_factory=list)
    # tone is "plain" whenever no tone alignment was applied, which is the
    # honest label for a raw machine translation.
    tone: str = "plain"
    polish_applied: bool = False
    needs_human: bool = False
    review: dict | None = None


# Issues worth one automatic retranslation. Entity loss and invented promises
# are not retried: a second model call rarely recovers a dropped SKU, and a
# hallucinated promise must go to a human, not to another model.
RETRYABLE_REVIEW_TYPES = {"semantic", "language", "length", "echo"}

# Expected skips stay silent so inbound foreign messages do not fill every
# response with "polish_skipped". Guard hits and provider failures are worth
# surfacing because they mean the polish step wanted to run and could not.
REPORTABLE_POLISH_SKIPS = {
    "entity_changed",
    "term_changed",
    "promise_added",
    "wrong_language",
    "too_verbose",
    "polish_failed",
    "polish_not_configured",
    "polish_timeout",
    "polish_unavailable",
    "polish_http_error",
    "polish_empty_response",
    "polish_invalid_response",
}


class TranslationService:
    def __init__(
        self,
        glossary: GlossaryService,
        confidence_threshold: float = 0.80,
        provider: TranslationProvider | None = None,
        polish: PolishAgent | None = None,
        reviewer: ReviewAgent | None = None,
        protected_names: list[str] | None = None,
    ):
        self.glossary = glossary
        self.detector = LanguageDetector()
        self.confidence_threshold = confidence_threshold
        self.provider = provider
        self.protected_names = list(protected_names or [])
        self.polish = polish or PolishAgent(None, enabled=False)
        # Review is deterministic and cheap, so it is on unless a caller turns
        # it off explicitly. Polish costs a model call and stays opt-in.
        self.reviewer = reviewer or ReviewAgent()

    @property
    def provider_ready(self) -> bool:
        if self.provider is None:
            return False
        return bool(getattr(self.provider, "is_configured", True))

    @property
    def polish_ready(self) -> bool:
        return self.polish.ready

    @property
    def review_enabled(self) -> bool:
        return self.reviewer.enabled

    async def translate(
        self,
        text: str,
        source_language: str,
        target_language: str,
        *,
        tone: str | None = None,
        scene: str | None = None,
    ) -> TranslationResult:
        if source_language == "auto":
            detection = self.detector.detect(text)
            detected = detection.language
            confidence = detection.confidence
        else:
            detected = source_language
            confidence = 1.0

        warnings: list[str] = []
        if detected == "unknown":
            raise TranslationServiceError(
                "language_not_confident",
                "无法可靠识别文本语言，请传入明确的 source_language 或提供更完整文本。",
                422,
            )
        if source_language == "auto" and confidence < self.confidence_threshold:
            warnings.append("language_confidence_below_storage_threshold")
        if detected == target_language:
            return TranslationResult(text, detected, confidence, [], warnings)

        if detected == "zh-CN":
            text = normalize_units(text)
        terms = quantity_terms(text, target_language) + self.glossary.find_terms(
            text, detected, target_language
        )
        # 词库里「中密 = mitteldicht (140%)」，原文又写了 140%，别译成两遍。
        terms = [
            {
                **term,
                "translation": strip_duplicate_quantifier(text, term.get("translation", "")),
            }
            for term in terms
        ]
        exact = self.glossary.exact_translation(text, detected, target_language)
        if exact:
            # A dictionary hit is already the approved wording; polishing or
            # reviewing it would only add latency and second-guess the glossary.
            return TranslationResult(exact, detected, confidence, terms, warnings)

        if self.provider is None:
            raise TranslationServiceError(
                "translation_provider_not_configured",
                "术语库已可用，但通用句子翻译模型尚未配置。",
                503,
            )

        protected, locked_terms, remaining_terms = protect_pipeline(
            text, self.protected_names, terms
        )
        # A term whose source is already covered by a longer locked term (or by
        # a protected brand) is not something the model can still act on, so it
        # must not be handed to the reviewer as an unmet requirement.
        applicable_terms = [
            term
            for term in remaining_terms
            if text_contains_term(protected.text, term.get("source") or "")
        ]
        if locked_terms or len(applicable_terms) != len(remaining_terms):
            terms = locked_terms + applicable_terms
        protected_terms = self._protect_terms(
            applicable_terms, protected, target_language
        )
        # 硬锁的术语也要告诉模型：占位符里装的是名词还是型号、能不能变形。
        # 不给这份对照，模型只能把 [G2] 当哑变量塞进句子，语法一定是坏的
        # （「Encaje malla frontal densidad media-alta Línea de implantación」）。
        provider_terms = self._locked_prompt_terms(locked_terms)
        provider_terms += protected_terms
        raw_terms = self._locked_raw_terms(locked_terms)
        raw_terms += protected_terms
        # 语气对齐已停用：调用方不传就不带任何语气基线，prompt 里也不出现
        # Tone baseline。_resolve_tone / polish_agent 的代码保留，需要时接回。
        resolved_tone = tone or ""
        machine_text = await self._run_provider(
            protected,
            provider_terms,
            detected,
            target_language,
            raw_terms=raw_terms,
            warnings=warnings,
            original_text=text,
            tone=resolved_tone,
        )

        return await self._finish(
            source_text=text,
            machine_text=machine_text,
            protected=protected,
            provider_terms=provider_terms,
            raw_terms=raw_terms,
            detected=detected,
            target_language=target_language,
            terms=terms,
            confidence=confidence,
            warnings=warnings,
            tone=resolved_tone,
        )

    async def _finish(
        self,
        *,
        source_text: str,
        machine_text: str,
        protected: ProtectedText,
        provider_terms: list[dict],
        raw_terms: list[dict],
        detected: str,
        target_language: str,
        terms: list[dict],
        confidence: float,
        warnings: list[str],
        tone: str,
    ) -> TranslationResult:
        final_text = machine_text
        polish_applied = False

        polish_result = await self.polish.polish(
            source_text=source_text,
            translated_text=final_text,
            source_language=detected,
            target_language=target_language,
            tone=tone,
            glossary_terms=terms,
        )
        if polish_result.applied:
            final_text = polish_result.text
            polish_applied = True
        elif polish_result.reason in REPORTABLE_POLISH_SKIPS:
            warnings.append(f"polish_skipped:{polish_result.reason}")

        review = self.reviewer.review(
            source_text, final_text, detected, target_language, terms
        )

        if not review.passed:
            fixed_text, _ = self.reviewer.apply_term_fixes(
                final_text, list(review.issues)
            )
            if fixed_text != final_text:
                final_text = fixed_text
                review = self.reviewer.review(
                    source_text, final_text, detected, target_language, terms
                )

        if not review.passed and self._should_retranslate(review):
            feedback = tuple(issue.detail for issue in review.issues)
            retried = await self._run_provider(
                protected,
                provider_terms,
                detected,
                target_language,
                feedback,
                raw_terms=raw_terms,
                warnings=warnings,
                original_text=source_text,
                tone=tone,
            )
            if retried:
                final_text = retried
                # A retry returns fresh machine text, so any earlier polish is
                # gone. Reporting tone=plain keeps that visible to callers.
                polish_applied = False
                review = self.reviewer.review(
                    source_text, final_text, detected, target_language, terms
                )

        if not review.passed:
            # 修不回就退回第一版：宁可发原始机翻，也不发半修好的句子。退回以后
            # 必须重新评审，否则报出去的状态和真正发出去的文本对不上。
            final_text = machine_text
            polish_applied = False
            review = self.reviewer.review(
                source_text, final_text, detected, target_language, terms
            )
            warnings.append("review_reverted" if review.passed else "review_failed")

        if review.needs_human:
            warnings.append("needs_human")

        return TranslationResult(
            translation=final_text,
            detected_language=detected,
            language_confidence=confidence,
            glossary_terms=terms,
            warnings=warnings,
            tone=tone if (polish_applied and tone) else "plain",
            polish_applied=polish_applied,
            needs_human=review.needs_human or not review.passed,
            review=review.to_dict(),
        )

    def _should_retranslate(self, review) -> bool:
        for issue in review.issues:
            if issue.type in RETRYABLE_REVIEW_TYPES:
                return True
            if issue.type == "term" and issue.fix is None:
                return True
        return False

    async def _run_provider(
        self,
        protected: ProtectedText,
        provider_terms: list[dict],
        detected: str,
        target_language: str,
        feedback: tuple[str, ...] = (),
        raw_terms: list[dict] | None = None,
        warnings: list[str] | None = None,
        original_text: str = "",
        tone: str = "neutral-business",
    ) -> str:
        try:
            translated = await self.provider.translate(
                ProviderTranslationRequest(
                    text=protected.text,
                    source_language=detected,
                    target_language=target_language,
                    glossary_terms=provider_terms,
                    protected_placeholders=protected.placeholders,
                    feedback=feedback,
                    tone=tone,
                )
            )
        except ProviderError as exc:
            raise TranslationServiceError(exc.code, exc.message, exc.status_code) from exc

        restored, missing = protected.restore(translated)
        # 模型偶尔把术语拆成两个占位符或自己写一遍，还原后成了
        # "Flat-Tip-Extensions-Flat-Tip-Extensions"。
        restored = collapse_stacked_values(
            restored,
            [str(term.get("translation")) for term in provider_terms],
        )
        restored = collapse_repeated_values(
            restored,
            [
                str(term.get("translation"))
                for term in provider_terms
                if str(term.get("source", "")).startswith("[G")
            ],
        )
        restored = match_sentence_case(
            restored,
            [
                str(term.get("translation"))
                for term in provider_terms
                if str(term.get("source", "")).startswith("[G")
                and not is_fixed(str(term.get("translation") or ""))
            ],
            target_language,
        )
        if target_language == "de":
            restored = lowercase_german_adjectives(
                restored,
                [
                    str(term.get("translation"))
                    for term in provider_terms
                    if str(term.get("source", "")).startswith("[G")
                ],
            )
            restored = tidy_german(restored)
        if target_language == "es":
            restored = tidy_spanish(restored)
        if missing:
            # 模型有时不写占位符，而是自己把术语译对了（「de encaje」而不是
            # 「de [G2]」）。那不该算丢锁，否则会白重译一遍。
            locked_values = {
                str(term.get("source")): str(term.get("translation"))
                for term in provider_terms
                if str(term.get("source", "")).startswith("[G")
            }
            missing = [
                token
                for token in missing
                if not (
                    locked_values.get(token)
                    and term_present(
                        locked_values[token],
                        restored,
                        is_fixed(locked_values[token]),
                    )
                )
            ]
            if missing and warnings is not None:
                warnings.append("term_lock_dropped")

        if missing:
            # Engines occasionally rewrite placeholders: Aliyun turned [T0]
            # into [mm] inside a Chinese sentence. Retranslate the raw text so
            # the caller still gets an answer, then flag it when a protected
            # value did not survive.
            fallback_text = original_text or restored
            restored = await self.provider.translate(
                ProviderTranslationRequest(
                    text=fallback_text,
                    source_language=detected,
                    target_language=target_language,
                    glossary_terms=raw_terms if raw_terms is not None else provider_terms,
                    protected_placeholders=[],
                    feedback=feedback,
                    tone=tone,
                )
            )
            if warnings is not None:
                warnings.append("placeholder_fallback")
                lost = [
                    value
                    for placeholder, value in protected.tokens.items()
                    if placeholder in missing and not entity_present(value, restored)
                ]
                if lost:
                    warnings.append("needs_human")
        if contains_placeholder(restored):
            # 兜底重译后正文里还留着 [T0] 这类标记，说明引擎把它当成正文吞了。
            # 客户不能看到这种残留，标给人工处理。
            if warnings is not None and "needs_human" not in warnings:
                warnings.append("needs_human")
        if target_language.lower().startswith("zh"):
            # Engines pad restored tokens with spaces; in Chinese that reads
            # as a typo, so gaps between CJK characters are closed.
            restored = tighten_cjk_spacing(restored)
        return restored

    @staticmethod
    def _protect_terms(
        terms: list[dict], protected: ProtectedText, target_language: str = ""
    ) -> list[dict]:
        protected_terms: list[dict] = []
        for term in terms:
            # 词库里「库存 / 现货」这种备选写法只能给模型第一段，
            # 否则它会照抄整串，把斜杠带进客户看的句子里。
            value = primary_variant(term["translation"])
            # 德语的形容词要小写，词库存的是词典形（Eingenähte Tresse）。
            # 把大写塞给模型，它照抄出来就是 "Diese Eingenähte Tresse"。
            if needs_free_inflection(value, target_language):
                value = value[:1].lower() + value[1:]
            protected_terms.append(
                {
                    "source": protected.apply_to_glossary_value(term["source"]),
                    "translation": protected.apply_to_glossary_value(value),
                }
            )
        return protected_terms

    @staticmethod
    def _locked_prompt_terms(locked_terms: list[dict]) -> list[dict]:
        """占位符 -> 规范译法，让模型知道 [G0] 里装的是个什么词。"""
        return [
            {
                "source": term.get("placeholder") or term["source"],
                "translation": term["translation"],
            }
            for term in locked_terms
        ]

    @staticmethod
    def _locked_raw_terms(locked_terms: list[dict]) -> list[dict]:
        """占位符还原失败时要重译原文，那时得按中文词给对照。"""
        return [
            {
                "source": term["source"],
                "translation": term["translation"],
            }
            for term in locked_terms
        ]

    @staticmethod
    def _resolve_tone(tone: str | None, scene: str | None) -> str:
        if tone:
            return tone
        # Sales replies are quotes, specs and stock: lead with the number.
        if scene == "sales":
            return "direct"
        return DEFAULT_TONE
