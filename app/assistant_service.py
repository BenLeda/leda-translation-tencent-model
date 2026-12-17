"""兼容旧版插件的独立问答接口 `/v1/assistant` 编排。"""
from __future__ import annotations

from app.assistant_agent import AssistantAgent
from app.errors import ProviderError
from app.schemas import AssistantRequest
from app.translation_service import TranslationServiceError


class AssistantService:
    def __init__(self, agent: AssistantAgent):
        self.agent = agent

    @property
    def ready(self) -> bool:
        return self.agent.ready

    async def reply(self, payload: AssistantRequest) -> str:
        if not self.ready:
            raise TranslationServiceError(
                "assistant_not_configured",
                "问 AI 模型尚未配置。",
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
            {"role": turn.role, "content": turn.content} for turn in payload.history
        ]
        try:
            return await self.agent.reply(
                message=payload.message,
                conversation_context=context,
                history=history,
                context_note=payload.context_note,
            )
        except ProviderError as exc:
            raise TranslationServiceError(
                exc.code, exc.message, exc.status_code
            ) from exc
