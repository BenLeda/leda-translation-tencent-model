import asyncio

import pytest

from app.assistant_service import AssistantService
from app.errors import ProviderError
from app.schemas import AssistantRequest, ConversationMessage
from app.translation_service import TranslationServiceError


class StubAgent:
    ready = True

    def __init__(self, reply="建议先确认付款状态。", error=None):
        self.reply_text = reply
        self.error = error
        self.calls = []

    async def reply(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.reply_text


def _request():
    return AssistantRequest.model_validate(
        {
            "message": "结合聊天记录给我一个建议",
            "conversation_context": [
                {"sender": "customer", "text": "When can I get it?"}
            ],
            "history": [
                {"role": "user", "content": "客户在问什么？"},
                {"role": "assistant", "content": "客户在催时间。"},
            ],
        }
    )


def test_assistant_service_passes_only_question_context_and_history():
    agent = StubAgent()
    service = AssistantService(agent)

    reply = asyncio.run(service.reply(_request()))

    assert reply == "建议先确认付款状态。"
    assert agent.calls[0]["message"] == "结合聊天记录给我一个建议"
    assert agent.calls[0]["conversation_context"] == [
        {"sender": "customer", "text": "When can I get it?"}
    ]
    assert agent.calls[0]["history"] == [
        {"role": "user", "content": "客户在问什么？"},
        {"role": "assistant", "content": "客户在催时间。"},
    ]


def test_assistant_service_maps_provider_error():
    service = AssistantService(
        StubAgent(error=ProviderError("assistant_timeout", "超时", 504))
    )
    with pytest.raises(TranslationServiceError) as exc_info:
        asyncio.run(service.reply(_request()))

    assert exc_info.value.code == "assistant_timeout"
    assert exc_info.value.status_code == 504


def test_assistant_service_not_configured_is_503():
    class Unconfigured:
        ready = False

    service = AssistantService(Unconfigured())
    with pytest.raises(TranslationServiceError) as exc_info:
        asyncio.run(service.reply(_request()))

    assert exc_info.value.code == "assistant_not_configured"
    assert exc_info.value.status_code == 503
