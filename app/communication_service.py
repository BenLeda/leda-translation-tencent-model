"""沟通翻译编排：先整理中文定稿，再走现有 Hy 翻译链路。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.communication_agent import CommunicationAgent
from app.errors import ProviderError
from app.glossary_service import GlossaryService
from app.schemas import CommunicateRequest
from app.translation_service import TranslationService, TranslationServiceError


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

    @property
    def ready(self) -> bool:
        return self.agent.ready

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
                payload.sales_input,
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
                sales_input=payload.sales_input,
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

        # Hy only sees the finalized Chinese reply. The raw WhatsApp context and
        # the salesperson's working notes never enter the translation prompt.
        result = await self.translator.translate(
            plan.canonical_zh,
            "zh-CN",
            payload.target_language,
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
            target_language=payload.target_language,
            glossary_terms=list(result.glossary_terms),
            warnings=list(result.warnings),
            needs_human=bool(result.needs_human),
            review=result.review,
        )
