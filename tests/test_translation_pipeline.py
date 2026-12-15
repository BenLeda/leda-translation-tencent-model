import asyncio

from app.review_agent import ReviewAgent
from app.translation_service import TranslationService


class StubGlossary:
    def __init__(self, terms=None):
        self.terms = terms or []

    def find_terms(self, text, source, target):
        return [dict(term) for term in self.terms]

    def exact_translation(self, text, source, target):
        return None


class QueueProvider:
    def __init__(self, replies):
        self.replies = list(replies)
        self.requests = []

    async def translate(self, request):
        self.requests.append(request)
        return self.replies.pop(0)


def build(provider, *, glossary=None, reviewer=None):
    return TranslationService(
        glossary or StubGlossary(),
        provider=provider,
        reviewer=reviewer,
    )


def test_lost_negation_triggers_one_retry_with_feedback():
    provider = QueueProvider(
        [
            "This wig cap includes shipping.",
            "This wig cap does not include shipping.",
        ]
    )
    service = build(provider)

    result = asyncio.run(service.translate("这款网帽不包含运费", "zh-CN", "en"))

    assert len(provider.requests) == 2
    assert provider.requests[1].feedback
    assert result.translation == "This wig cap does not include shipping."
    assert result.needs_human is False
    assert result.review["passed"] is True


def test_invented_promise_is_not_retried_and_ships_with_human_flag():
    reply = "This one is in stock and we guarantee free shipping."
    provider = QueueProvider([reply])
    service = build(provider)

    result = asyncio.run(
        service.translate("这款有现货，今天下单今天可以发出", "zh-CN", "en")
    )

    assert len(provider.requests) == 1
    assert result.needs_human is True
    assert "review_failed" in result.warnings
    assert result.translation == reply


def test_untranslated_term_is_repaired_without_a_second_model_call():
    provider = QueueProvider(["This 网帽 density is 130%."])
    service = build(
        provider,
        glossary=StubGlossary([{"source": "网帽", "translation": "wig cap"}]),
    )

    result = asyncio.run(service.translate("这款网帽的密度是多少", "zh-CN", "en"))

    assert len(provider.requests) == 1
    assert result.translation == "This wig cap density is 130%."
    assert result.review["passed"] is True


def test_disabled_reviewer_never_blocks_a_response():
    provider = QueueProvider(["This one is in stock and we guarantee free shipping."])
    service = build(provider, reviewer=ReviewAgent(enabled=False))

    result = asyncio.run(
        service.translate("这款有现货，今天下单今天可以发出", "zh-CN", "en")
    )

    assert result.review == {"passed": True, "needs_human": False, "issues": []}
    assert result.needs_human is False
