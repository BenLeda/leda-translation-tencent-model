import asyncio

from app.review_agent import ReviewAgent
from app.text_protector import ProtectedText
from app.translation_service import TranslationService
from app.translation_provider import OpenAICompatibleProvider


class StubGlossary:
    def exact_translation(self, text: str, source: str, target: str):
        return None

    def find_terms(self, text: str, source: str, target: str):
        return [{"source": "HD lace", "translation": "高清蕾丝"}]


class EchoProvider:
    def __init__(self):
        self.request = None

    async def translate(self, request):
        self.request = request
        return request.text


def test_service_locks_glossary_terms_before_calling_the_engine():
    provider = EchoProvider()
    # Review is disabled here: this test covers locking and placeholder
    # restoration, and the reviewer would rewrite the echoed term.
    service = TranslationService(
        StubGlossary(), provider=provider, reviewer=ReviewAgent(enabled=False)
    )
    original = "This HD lace wig is $199, SKU HD-613, size 13x4."

    result = asyncio.run(service.translate(original, "en", "zh-CN"))

    # The engine never sees the locked term, so it cannot mistranslate it.
    assert "HD lace" not in provider.request.text.lower()
    assert "[G0]" in provider.request.text
    # 模型得知道 [G0] 里装的是什么词，否则只能把占位符当哑变量塞进句子，
    # 出来就是「Encaje malla frontal densidad media-alta」这种烂语法。
    assert provider.request.glossary_terms == [
        {"source": "[G0]", "translation": "高清蕾丝"}
    ]
    # Numbers and SKUs stay protected exactly as before.
    assert "$199" not in provider.request.text
    assert "HD-613" not in provider.request.text
    assert "13x4" not in provider.request.text
    # The approved glossary wording is restored verbatim.
    assert result.translation == "This 高清蕾丝 wig is $199, SKU HD-613, size 13x4."
    assert result.glossary_terms == [
        {
            "source": "HD lace",
            "translation": "高清蕾丝",
            "locked": True,
            "placeholder": "[G0]",
        }
    ]


def test_provider_accepts_base_or_full_chat_completions_url():
    base = OpenAICompatibleProvider("https://example.com/v1", "key", "model", 30)
    full = OpenAICompatibleProvider(
        "https://example.com/v1/chat/completions", "key", "model", 30
    )

    assert base.chat_completions_url == "https://example.com/v1/chat/completions"
    assert full.chat_completions_url == "https://example.com/v1/chat/completions"
def test_provider_terms_keep_only_the_primary_glossary_variant():
    protected = ProtectedText("库存还有 20 条", {})
    terms = TranslationService._protect_terms(
        [{"source": "库存", "translation": "Stock / Ready-made"}], protected
    )

    assert terms == [{"source": "库存", "translation": "Stock"}]


