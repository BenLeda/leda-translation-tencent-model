import asyncio

from app.errors import ProviderError
from app.polish_agent import PolishAgent


SOURCE = "这款 13x4 的网帽报价 $199，SKU HD-613，不含运费。"
TRANSLATED = "This 13x4 wig cap is $199, SKU HD-613, shipping not included."
POLISHED = "This 13x4 wig cap would be $199 (SKU HD-613); shipping is not included."


class StubClient:
    is_configured = True

    def __init__(self, reply: str = "", error: Exception | None = None):
        self.reply = reply
        self.error = error
        self.calls: list[dict] = []

    async def complete(self, system_prompt: str, user_text: str, **kwargs) -> str:
        self.calls.append(
            {"system": system_prompt, "user": user_text, "kwargs": kwargs}
        )
        if self.error is not None:
            raise self.error
        return self.reply


def run(agent: PolishAgent, **overrides):
    payload = {
        "source_text": SOURCE,
        "translated_text": TRANSLATED,
        "source_language": "zh-CN",
        "target_language": "en",
    }
    payload.update(overrides)
    return asyncio.run(agent.polish(**payload))


def test_polish_is_off_by_default():
    client = StubClient(reply=POLISHED)
    result = run(PolishAgent(client))

    assert result.applied is False
    assert result.reason == "polish_disabled"
    assert result.text == TRANSLATED
    assert client.calls == []


def test_polish_only_applies_to_chinese_source_and_foreign_target():
    client = StubClient(reply=POLISHED)
    agent = PolishAgent(client, enabled=True)

    result = run(agent, source_language="en", target_language="zh-CN")

    assert result.reason == "direction_not_supported"
    assert client.calls == []


def test_long_source_skips_polish():
    client = StubClient(reply=POLISHED)
    agent = PolishAgent(client, enabled=True, max_chars=20)

    result = run(agent)

    assert result.reason == "text_too_long"
    assert client.calls == []


def test_successful_polish_keeps_tone_and_returns_rewrite():
    client = StubClient(reply=POLISHED)
    agent = PolishAgent(client, enabled=True)

    result = run(agent, tone="direct")

    assert result.applied is True
    assert result.tone == "direct"
    assert result.text == POLISHED
    assert "Tone baseline" in client.calls[0]["system"]
    assert client.calls[0]["kwargs"]["timeout_seconds"] == 0.8


def test_unknown_tone_falls_back_to_neutral_business():
    client = StubClient(reply=POLISHED)
    agent = PolishAgent(client, enabled=True)

    result = run(agent, tone="friendly")

    assert result.tone == "neutral-business"


def test_guard_rejects_dropped_entity():
    client = StubClient(
        reply="This wig cap would be perfect for you, shipping is not included."
    )
    agent = PolishAgent(client, enabled=True)

    result = run(agent)

    assert result.applied is False
    assert result.reason == "entity_changed"
    assert result.text == TRANSLATED


def test_guard_rejects_added_promise():
    client = StubClient(
        reply=(
            "This 13x4 wig cap is $199, SKU HD-613, and we guarantee free "
            "shipping; shipping is not included."
        )
    )
    agent = PolishAgent(client, enabled=True)

    result = run(agent)

    assert result.reason == "promise_added"


def test_guard_rejects_swapped_glossary_term():
    client = StubClient(
        reply="This 13x4 hat is $199, SKU HD-613, shipping not included."
    )
    agent = PolishAgent(client, enabled=True)

    result = run(
        agent,
        glossary_terms=[{"source": "网帽", "translation": "wig cap"}],
    )

    assert result.reason == "term_changed"


def test_guard_rejects_chinese_leak_into_english():
    client = StubClient(
        reply="这款 13x4 wig cap is $199, SKU HD-613, shipping not included."
    )
    agent = PolishAgent(client, enabled=True)

    result = run(agent)

    assert result.reason == "wrong_language"


def test_provider_error_degrades_to_machine_translation():
    client = StubClient(error=ProviderError("polish_timeout", "超时", 504))
    agent = PolishAgent(client, enabled=True)

    result = run(agent)

    assert result.applied is False
    assert result.reason == "polish_timeout"
    assert result.text == TRANSLATED


def test_unconfigured_client_skips_without_calling_it():
    class Unconfigured:
        is_configured = False

        async def complete(self, *args, **kwargs):  # pragma: no cover
            raise AssertionError("must not be called")

    result = run(PolishAgent(Unconfigured(), enabled=True))

    assert result.reason == "polish_not_configured"


def test_placeholder_left_in_machine_text_skips_polish():
    client = StubClient(reply=POLISHED)
    agent = PolishAgent(client, enabled=True)

    result = run(
        agent,
        translated_text="This [G1] is $199, SKU HD-613, shipping not included.",
    )

    assert result.applied is False
    assert result.reason == "placeholder_leak"
    assert client.calls == []


def test_placeholder_inside_rewrite_is_rejected():
    client = StubClient(
        reply="This [G0] wig cap would be $199, SKU HD-613; shipping is not included."
    )
    agent = PolishAgent(client, enabled=True)

    result = run(agent)

    assert result.applied is False
    assert result.reason == "placeholder_leak"
    assert result.text == TRANSLATED


def test_repeated_input_hits_cache_without_second_call():
    client = StubClient(reply=POLISHED)
    agent = PolishAgent(client, enabled=True)

    first = run(agent)
    second = run(agent)

    assert first.applied is True
    assert second.reason == "cache"
    assert second.text == POLISHED
    assert len(client.calls) == 1


def test_short_source_skips_polish():
    client = StubClient(reply=POLISHED)
    agent = PolishAgent(client, enabled=True, min_chars=12)

    result = run(agent, source_text="好的，马上安排")

    assert result.reason == "text_too_short"
    assert client.calls == []
