import asyncio

from app.hunyuan_provider import HunyuanTranslationProvider
from app.translation_provider import ProviderTranslationRequest


class StubClient:
    is_configured = True

    def __init__(self):
        self.calls = []

    async def complete(self, system: str, user: str, **kwargs) -> str:
        self.calls.append((system, user))
        return "ok"


def build():
    provider = HunyuanTranslationProvider(
        api_url="https://api.hunyuan.cloud.tencent.com/v1",
        api_key="test",
        model="hunyuan-mt-7b",
        timeout_seconds=5,
    )
    stub = StubClient()
    provider._client = stub
    return provider, stub


def test_prompt_carries_tone_and_approved_terms():
    provider, stub = build()
    request = ProviderTranslationRequest(
        text="抱歉，这批货的发网偏紧，我们补发两顶。",
        source_language="zh-CN",
        target_language="en",
        glossary_terms=[{"source": "发网", "translation": "wig net"}],
        protected_placeholders=[],
        tone="apologetic",
    )

    out = asyncio.run(provider.translate(request))

    system, user = stub.calls[0]
    assert out == "ok"
    assert user == request.text
    assert "short apology" in system          # 语气进了 prompt
    assert "发网 => wig net" in system        # 术语进了 prompt
    assert "English" in system


def test_prompt_keeps_feedback_from_review():
    provider, stub = build()
    request = ProviderTranslationRequest(
        text="这款13x4有现货。",
        source_language="zh-CN",
        target_language="es",
        glossary_terms=[],
        protected_placeholders=[],
        feedback=("数字 13x4 被改写",),
        tone="direct",
    )

    asyncio.run(provider.translate(request))

    system, _ = stub.calls[0]
    assert "数字 13x4 被改写" in system
    assert "Spanish" in system

