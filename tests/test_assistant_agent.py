import asyncio
import json

import pytest

from app.assistant_agent import AssistantAgent
from app.errors import ProviderError


class StubClient:
    is_configured = True

    def __init__(self, content="可以先确认客户是否已经付款。"):
        self.content = content
        self.calls = []

    async def complete(self, system_prompt, user_text, **kwargs):
        self.calls.append((system_prompt, user_text, kwargs))
        return self.content


def test_assistant_answers_operator_instead_of_rewriting_as_translation():
    client = StubClient("能。我能看到当前打开的聊天最近 2 条消息，其他聊天看不到。")
    agent = AssistantAgent(client)

    reply = asyncio.run(
        agent.reply(
            message="你能不能看到聊天记录？",
            conversation_context=[
                {"sender": "customer", "text": "When will you pay?"},
                {"sender": "sales", "text": "We still have not received it."},
            ],
            history=[{"role": "user", "content": "帮我看一下客户态度"}],
            context_note="",
        )
    )

    assert reply.startswith("能。")
    system_prompt, user_text, kwargs = client.calls[0]
    assert "You answer the salesperson, not the customer" in system_prompt
    assert "Never silently rewrite" in system_prompt
    assert "currently opened" in system_prompt
    payload = json.loads(user_text)
    assert payload["operator_message"] == "你能不能看到聊天记录？"
    assert len(payload["conversation_context"]) == 2
    assert payload["discussion_history"] == [
        {"role": "user", "content": "帮我看一下客户态度"}
    ]
    assert kwargs["max_tokens"] == 1800


def test_assistant_accepts_empty_context_for_general_questions():
    client = StubClient("当前没有可读取的聊天记录；可以把消息贴给我。")
    agent = AssistantAgent(client)

    reply = asyncio.run(
        agent.reply(
            message="你能看见聊天记录吗？",
            conversation_context=[],
            history=[],
            context_note="当前对话没有可读取的消息",
        )
    )

    assert reply == "当前没有可读取的聊天记录；可以把消息贴给我。"
    payload = json.loads(client.calls[0][1])
    assert payload["conversation_context"] == []
    assert payload["context_note"] == "当前对话没有可读取的消息"


def test_assistant_not_configured_returns_503():
    class Unconfigured:
        is_configured = False

    agent = AssistantAgent(Unconfigured())
    with pytest.raises(ProviderError) as exc_info:
        asyncio.run(
            agent.reply(
                message="你好",
                conversation_context=[],
                history=[],
            )
        )

    assert exc_info.value.code == "assistant_not_configured"
    assert exc_info.value.status_code == 503


def test_assistant_rejects_empty_provider_reply():
    agent = AssistantAgent(StubClient("   "))
    with pytest.raises(ProviderError) as exc_info:
        asyncio.run(
            agent.reply(message="你好", conversation_context=[], history=[])
        )

    assert exc_info.value.code == "assistant_invalid_response"
    assert exc_info.value.status_code == 502
