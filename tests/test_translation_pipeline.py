import asyncio

from app.polish_agent import PolishAgent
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


class StubChat:
    is_configured = True

    def __init__(self, reply):
        self.reply = reply
        self.calls = 0

    async def complete(self, system_prompt, user_text, **kwargs):
        self.calls += 1
        return self.reply


def build(provider, *, glossary=None, polish=None, reviewer=None):
    return TranslationService(
        glossary or StubGlossary(),
        provider=provider,
        polish=polish,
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
    provider = QueueProvider(["This 网帽 density is high."])
    service = build(
        provider,
        glossary=StubGlossary([{"source": "网帽", "translation": "wig cap"}]),
    )

    result = asyncio.run(service.translate("这款网帽的密度是多少", "zh-CN", "en"))

    assert len(provider.requests) == 1
    assert result.translation == "This wig cap density is high."
    assert result.review["passed"] is True


def test_polish_runs_when_enabled_but_no_tone_is_reported():
    provider = QueueProvider(["This one is in stock, we can ship today."])
    polished = "This one is in stock; we can ship it today."
    polish = PolishAgent(StubChat(polished), enabled=True)
    service = build(provider, polish=polish)

    result = asyncio.run(
        service.translate("这款有现货，今天可以发", "zh-CN", "en")
    )

    assert result.polish_applied is True
    # 语气对齐已停用：没有任何语气被推断或上报，润色代码本身仍保留可启用。
    assert result.tone == "plain"
    assert result.translation == polished


def test_polish_guard_failure_keeps_machine_translation():
    provider = QueueProvider(["This one is in stock, we can ship today."])
    polish = PolishAgent(
        StubChat(
            "This one is in stock and we guarantee free shipping, we can ship today."
        ),
        enabled=True,
    )
    service = build(provider, polish=polish)

    result = asyncio.run(service.translate("这款有现货，今天可以发", "zh-CN", "en"))

    assert result.polish_applied is False
    assert result.tone == "plain"
    assert "polish_skipped:promise_added" in result.warnings
    assert result.translation == "This one is in stock, we can ship today."


def test_incoming_foreign_message_is_never_polished():
    provider = QueueProvider(["这款有高清蕾丝。"])
    chat = StubChat("polished")
    service = build(provider, polish=PolishAgent(chat, enabled=True))

    result = asyncio.run(
        service.translate("Does this have HD lace?", "en", "zh-CN")
    )

    assert chat.calls == 0
    assert result.polish_applied is False
    # Expected skips stay quiet: inbound messages should not spam warnings.
    assert not [w for w in result.warnings if w.startswith("polish_skipped:")]


def test_disabled_reviewer_never_blocks_a_response():
    provider = QueueProvider(["This one is in stock and we guarantee free shipping."])
    service = build(provider, reviewer=ReviewAgent(enabled=False))

    result = asyncio.run(
        service.translate("这款有现货，今天下单今天可以发出", "zh-CN", "en")
    )

    assert result.review == {"passed": True, "needs_human": False, "issues": []}
    assert result.needs_human is False
