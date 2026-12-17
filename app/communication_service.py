"""沟通模式编排：自然对话，明确出稿/翻译时才走现有 Hy 链路。"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.communication_agent import CommunicationAgent
from app.errors import ProviderError
from app.glossary_service import GlossaryService
from app.language_detector import LanguageDetector
from app.schemas import CommunicateRequest
from app.translation_service import TranslationService, TranslationServiceError


_TARGET_LANGUAGE_PATTERNS = (
    ("en", re.compile(r"(?:翻译|译|回复|翻|用|改)[^，,。！？；;：:\n]{0,12}(?:英语|英文|english)", re.I)),
    ("es", re.compile(r"(?:翻译|译|回复|翻|用|改)[^，,。！？；;：:\n]{0,12}(?:西班牙语|西语|español|spanish)", re.I)),
    ("de", re.compile(r"(?:翻译|译|回复|翻|用|改)[^，,。！？；;：:\n]{0,12}(?:德语|德文|deutsch|german)", re.I)),
)
_NEGATED_BEFORE = re.compile(r"(?:不要|别|不用|无需|不是|不想)[^，,。！？；;：:\n]{0,6}$")


@dataclass(frozen=True)
class CommunicationOutcome:
    status: str
    questions: list[str] = field(default_factory=list)
    canonical_zh: str = ""
    translation: str = ""
    answer: str = ""
    target_language: str = ""
    glossary_terms: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    needs_human: bool = False
    review: dict[str, Any] | None = None


class CommunicationService:
    def __init__(
        self,
        agent: CommunicationAgent,
        translator: TranslationService,
        glossary: GlossaryService | None = None,
    ):
        self.agent = agent
        self.translator = translator
        self.glossary = glossary
        self.detector = LanguageDetector()

    @property
    def ready(self) -> bool:
        return self.agent.ready

    @staticmethod
    def _join_answer(*parts: str) -> str:
        return "\n\n".join(part.strip() for part in parts if part and part.strip())

    def _infer_target_language(
        self,
        *,
        requested: str,
        plan_target: str,
        message: str,
        context: list[dict[str, Any]],
        previous_translation: str,
    ) -> str:
        supported = {"en", "es", "de"}
        if requested in supported:
            return requested
        if plan_target in supported:
            return plan_target
        explicit_matches: list[tuple[int, str]] = []
        for language, pattern in _TARGET_LANGUAGE_PATTERNS:
            for match in pattern.finditer(message):
                if _NEGATED_BEFORE.search(message[max(0, match.start() - 10) : match.start()]):
                    continue
                explicit_matches.append((match.start(), language))
        if explicit_matches:
            return max(explicit_matches)[1]
        candidates = [
            str(item.get("text") or "")
            for item in reversed(context)
            if item.get("sender") == "customer"
        ]
        candidates.append(previous_translation)
        for text in candidates:
            if not text.strip():
                continue
            detected = self.detector.detect(text)
            if detected.language in supported and detected.confidence >= 0.62:
                return detected.language
        return ""

    async def communicate(self, payload: CommunicateRequest) -> CommunicationOutcome:
        if not self.ready:
            raise TranslationServiceError(
                "communication_provider_not_configured",
                "沟通翻译整理模型尚未配置。",
                503,
            )

        context = [
            {
                "sender": message.sender,
                "text": message.text,
                **({"sent_at": message.sent_at} if message.sent_at else {}),
                **({"media_type": message.media_type} if message.media_type else {}),
            }
            for message in payload.conversation_context
        ]
        history = [
            {"role": turn.role, "content": turn.content}
            for turn in payload.history
        ]
        glossary_source = "\n".join(
            part
            for part in [
                payload.message,
                payload.previous_canonical_zh,
                *[str(item.get("text") or "") for item in context[-40:]],
                *[str(turn.get("content") or "") for turn in history[-4:]],
            ]
            if part
        )
        glossary_hints = (
            self.glossary.find_concepts(glossary_source, limit=24)
            if self.glossary is not None
            else []
        )

        try:
            plan = await self.agent.plan(
                message=payload.message,
                target_language=payload.target_language,
                conversation_context=context,
                glossary_hints=glossary_hints,
                previous_canonical_zh=payload.previous_canonical_zh,
                previous_translation=payload.previous_translation,
                history=history,
                context_note=payload.context_note,
            )
        except ProviderError as exc:
            raise TranslationServiceError(exc.code, exc.message, exc.status_code) from exc

        if plan.status == "need_sales_input":
            return CommunicationOutcome(
                status="need_sales_input",
                questions=list(plan.questions),
                answer=plan.answer,
                target_language=payload.target_language,
            )

        if plan.status == "answer":
            return CommunicationOutcome(
                status="answer",
                answer=plan.answer,
                target_language=payload.target_language,
            )

        target_language = self._infer_target_language(
            requested=payload.target_language,
            plan_target=plan.target_language,
            message=payload.message,
            context=context,
            previous_translation=payload.previous_translation,
        )
        if not target_language:
            notice = (
                "我还判断不出客户使用哪种语言，所以先不擅自翻成英语。"
                "请在下方选一下客户语言，或直接告诉我翻译成西班牙语、英语还是德语。"
            )
            return CommunicationOutcome(
                status="answer",
                answer=self._join_answer(plan.answer, notice),
                target_language="auto",
            )

        # Hy only sees the finalized Chinese reply. The raw WhatsApp context and
        # the salesperson's discussion never enter the translation prompt.
        result = await self.translator.translate(
            plan.canonical_zh,
            "zh-CN",
            target_language,
        )
        answer = plan.answer
        if (
            not answer
            and payload.previous_translation.strip()
            and result.translation.strip() == payload.previous_translation.strip()
        ):
            answer = (
                "这版外语译文和上一版相同，语气上的调整没有体现在译文中。"
                "可以把想改的地方说得更具体一些，再试一次。"
            )
        return CommunicationOutcome(
            status="ready",
            canonical_zh=plan.canonical_zh,
            translation=result.translation,
            answer=answer,
            target_language=target_language,
            glossary_terms=list(result.glossary_terms),
            warnings=list(result.warnings),
            needs_human=bool(result.needs_human),
            review=result.review,
        )
