import asyncio
import json

import pytest

from app.communication_agent import CommunicationPlan
from app.communication_service import CommunicationService
from app.errors import ProviderError
from app.glossary_service import GlossaryService
from app.schemas import CommunicateRequest, ConversationMessage
from app.translation_service import TranslationResult, TranslationServiceError


class StubAgent:
    def __init__(self, plan=None, ready=True, error=None):
        self.ready = ready
        self.plan_result = plan
        self.error = error
        self.calls = []

    async def plan(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.plan_result


class StubTranslator:
    def __init__(self):
        self.calls = []

    async def translate(self, text, source_language, target_language):
        self.calls.append((text, source_language, target_language))
        return TranslationResult(
            translation="Yes, it is in stock.",
            detected_language="zh-CN",
            language_confidence=1.0,
            glossary_terms=[{"source": "现货", "translation": "in stock"}],
            warnings=["review_failed"],
            needs_human=True,
            review={"passed": False, "issues": []},
        )


def _request():
    return CommunicateRequest(
        sales_input="跟她说黑色有现货",
        target_language="en",
        conversation_context=[
            ConversationMessage(sender="customer", text="Do you have black?", sent_at="10:01")
        ],
    )


def test_ready_plan_runs_existing_translation_on_canonical_zh():
    agent = StubAgent(CommunicationPlan(status="ready", canonical_zh="有的，黑色有现货。"))
    translator = StubTranslator()
    service = CommunicationService(agent, translator)

    outcome = asyncio.run(service.communicate(_request()))

    assert translator.calls == [("有的，黑色有现货。", "zh-CN", "en")]
    assert outcome.status == "ready"
    assert outcome.canonical_zh == "有的，黑色有现货。"
    assert outcome.translation == "Yes, it is in stock."
    assert outcome.needs_human is True
    assert outcome.warnings == ["review_failed"]
    assert agent.calls[0]["conversation_context"] == [
        {"sender": "customer", "text": "Do you have black?", "sent_at": "10:01"}
    ]


def test_need_sales_input_never_calls_hy_translation():
    agent = StubAgent(
        CommunicationPlan(status="need_sales_input", questions=("请问是哪一单？",))
    )
    translator = StubTranslator()
    service = CommunicationService(agent, translator)

    outcome = asyncio.run(service.communicate(_request()))

    assert translator.calls == []
    assert outcome.status == "need_sales_input"
    assert outcome.questions == ["请问是哪一单？"]
    assert outcome.translation == ""


def test_agent_provider_error_is_mapped_to_service_error():
    agent = StubAgent(error=ProviderError("communication_timeout", "超时", 504))
    service = CommunicationService(agent, StubTranslator())

    with pytest.raises(TranslationServiceError) as exc_info:
        asyncio.run(service.communicate(_request()))

    assert exc_info.value.code == "communication_timeout"
    assert exc_info.value.status_code == 504


def test_unconfigured_agent_is_503():
    agent = StubAgent(ready=False)
    service = CommunicationService(agent, StubTranslator())

    with pytest.raises(TranslationServiceError) as exc_info:
        asyncio.run(service.communicate(_request()))

    assert exc_info.value.code == "communication_provider_not_configured"
    assert exc_info.value.status_code == 503


def test_media_type_survives_context_normalization():
    agent = StubAgent(CommunicationPlan(status="ready", canonical_zh="图片里是黑色。"))
    service = CommunicationService(agent, StubTranslator())
    request = CommunicateRequest(
        sales_input="确认图片颜色",
        target_language="en",
        conversation_context=[
            ConversationMessage(
                sender="customer",
                text="这个颜色有货吗？",
                media_type="image",
            )
        ],
    )

    asyncio.run(service.communicate(request))

    assert agent.calls[0]["conversation_context"] == [
        {"sender": "customer", "text": "这个颜色有货吗？", "media_type": "image"}
    ]


def test_service_passes_concept_level_glossary_hints(tmp_path):
    glossary_path = tmp_path / "glossary.json"
    glossary_path.write_text(
        json.dumps(
            [
                {
                    "key": "full_lace_wig",
                    "status": "ready",
                    "zh-CN": "全蕾丝假发",
                    "en": "Full Lace Wig",
                    "es": "Peluca de encaje completo",
                    "de": "Full-Lace-Perücke",
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    glossary = GlossaryService(glossary_path)
    agent = StubAgent(CommunicationPlan(status="ready", canonical_zh="有的。"))
    service = CommunicationService(agent, StubTranslator(), glossary)
    request = CommunicateRequest.model_validate(
        {
            "sales_input": "告诉客户全蕾丝假发有现货",
            "target_language": "es",
            "conversation_context": [
                {
                    "sender": "customer",
                    "text": "¿Tiene la peluca de encaje completo?",
                }
            ],
        }
    )

    asyncio.run(service.communicate(request))

    assert agent.calls[0]["glossary_hints"] == [
        {
            "zh-CN": "全蕾丝假发",
            "en": "Full Lace Wig",
            "es": "Peluca de encaje completo",
            "de": "Full-Lace-Perücke",
        }
    ]


def test_answer_plan_returns_answer_without_calling_hy_translation():
    agent = StubAgent(
        CommunicationPlan(
            status="answer",
            answer="客户在问是否有现货，建议先确认颜色再回答。",
        )
    )
    translator = StubTranslator()
    service = CommunicationService(agent, translator)

    outcome = asyncio.run(service.communicate(_request()))

    assert translator.calls == []
    assert outcome.status == "answer"
    assert outcome.answer == "客户在问是否有现货，建议先确认颜色再回答。"
    assert outcome.translation == ""
    assert outcome.canonical_zh == ""


def test_history_is_forwarded_to_agent_as_plain_turns():
    agent = StubAgent(
        CommunicationPlan(status="answer", answer="客户在催发货。")
    )
    service = CommunicationService(agent, StubTranslator())
    request = CommunicateRequest.model_validate(
        {
            "sales_input": "她刚才是什么意思？",
            "target_language": "en",
            "conversation_context": [
                {"sender": "customer", "text": "When will it ship?"}
            ],
            "history": [
                {"role": "user", "content": "她问了什么？"},
                {"role": "assistant", "content": "她在问什么时候发货。"},
            ],
        }
    )

    asyncio.run(service.communicate(request))

    assert agent.calls[0]["history"] == [
        {"role": "user", "content": "她问了什么？"},
        {"role": "assistant", "content": "她在问什么时候发货。"},
    ]


def test_ready_plan_note_is_returned_with_translation():
    agent = StubAgent(
        CommunicationPlan(
            status="ready",
            canonical_zh="亲，黑色目前是有现货的。",
            answer="已把语气调得更柔和，保留了“有现货”的原意。",
        )
    )
    service = CommunicationService(agent, StubTranslator())

    outcome = asyncio.run(service.communicate(_request()))

    assert outcome.status == "ready"
    assert outcome.translation == "Yes, it is in stock."
    assert outcome.answer == "已把语气调得更柔和，保留了“有现货”的原意。"


def test_unchanged_translation_after_revision_gets_explanation():
    agent = StubAgent(
        CommunicationPlan(
            status="ready",
            canonical_zh="亲，黑色目前是有现货的哦。",
        )
    )
    service = CommunicationService(agent, StubTranslator())
    request = CommunicateRequest.model_validate(
        {
            "sales_input": "语气温柔点",
            "target_language": "en",
            "conversation_context": [
                {"sender": "customer", "text": "Do you have black?"}
            ],
            "previous_canonical_zh": "有的，黑色有现货。",
            "previous_translation": "Yes, it is in stock.",
        }
    )

    outcome = asyncio.run(service.communicate(request))

    assert outcome.status == "ready"
    assert outcome.translation == "Yes, it is in stock."
    assert "和上一版相同" in outcome.answer


def test_unchanged_translation_keeps_model_note_unreplaced():
    agent = StubAgent(
        CommunicationPlan(
            status="ready",
            canonical_zh="有的，黑色有现货。",
            answer="这句已经足够客气，译文不会变。",
        )
    )
    service = CommunicationService(agent, StubTranslator())
    request = CommunicateRequest.model_validate(
        {
            "sales_input": "语气温柔点",
            "target_language": "en",
            "conversation_context": [
                {"sender": "customer", "text": "Do you have black?"}
            ],
            "previous_canonical_zh": "有的，黑色有现货。",
            "previous_translation": "Yes, it is in stock.",
        }
    )

    outcome = asyncio.run(service.communicate(request))

    assert outcome.answer == "这句已经足够客气，译文不会变。"
