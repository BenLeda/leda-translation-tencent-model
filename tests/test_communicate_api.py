import dataclasses

import pytest
from fastapi.testclient import TestClient

import app.main as main_module
from app.communication_service import CommunicationOutcome
from app.config import settings
from app.feedback_store import FeedbackStore
from app.main import app
from app.translation_service import TranslationServiceError


client = TestClient(app)


@pytest.fixture
def store(monkeypatch, tmp_path):
    patched = dataclasses.replace(
        settings,
        api_keys={"ops1": "key-ops1", "ben": "key-ben"},
        feedback_admin_callers=frozenset({"ben"}),
    )
    monkeypatch.setattr(main_module, "settings", patched)
    feedback_store = FeedbackStore(tmp_path / "feedback.db")
    monkeypatch.setattr(main_module, "feedback_store", feedback_store)
    return feedback_store


class StubService:
    def __init__(self, outcome=None, error=None):
        self.outcome = outcome
        self.error = error
        self.calls = []

    async def communicate(self, payload):
        self.calls.append(payload)
        if self.error:
            raise self.error
        return self.outcome


def _install(monkeypatch, outcome=None, error=None):
    service = StubService(outcome=outcome, error=error)
    monkeypatch.setattr(main_module, "communication_service", service)
    return service


def _body(**overrides):
    body = {
        "sales_input": "跟她说黑色有现货",
        "target_language": "en",
        "conversation_context": [
            {"sender": "customer", "text": "Do you have black?", "sent_at": "10:01"}
        ],
    }
    body.update(overrides)
    return body


def _post(headers=None, **overrides):
    merged = {"X-API-Key": "key-ops1", "X-Request-ID": "req-comm-0001"}
    merged.update(headers or {})
    return client.post("/v1/communicate", json=_body(**overrides), headers=merged)


def test_communicate_ready_returns_draft_and_records_translation(monkeypatch, store):
    outcome = CommunicationOutcome(
        status="ready",
        canonical_zh="有的，黑色有现货。",
        translation="Yes, it is in stock.",
        target_language="en",
        glossary_terms=[{"source": "现货", "translation": "in stock"}],
        warnings=[],
        needs_human=False,
        review={"passed": True, "issues": []},
    )
    service = _install(monkeypatch, outcome=outcome)

    response = _post()

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "req-comm-0001"
    body = response.json()
    assert body["status"] == "ready"
    assert body["canonical_zh"] == "有的，黑色有现货。"
    assert body["translation"] == "Yes, it is in stock."
    assert body["glossary_terms"] == [{"source": "现货", "translation": "in stock"}]
    assert service.calls[0].sales_input == "跟她说黑色有现货"

    item = store.recent(limit=1)[0]
    assert item["request_id"] == "req-comm-0001"
    assert item["caller"] == "ops1"
    assert item["endpoint"] == "/v1/communicate"
    assert item["source_text"] == "有的，黑色有现货。"
    assert item["translated_text"] == "Yes, it is in stock."
    assert item["target_language"] == "en"


def test_communicate_need_sales_input_returns_questions_and_no_record(monkeypatch, store):
    outcome = CommunicationOutcome(
        status="need_sales_input",
        questions=["请问是哪一单？"],
        target_language="es",
    )
    _install(monkeypatch, outcome=outcome)

    response = _post(target_language="es")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "need_sales_input"
    assert body["questions"] == ["请问是哪一单？"]
    assert body["translation"] == ""
    assert store.recent(limit=5) == []


def test_communicate_requires_context_and_accepts_revision_fields():
    response = client.post(
        "/v1/communicate",
        json={
            "sales_input": "把第二句删掉",
            "target_language": "en",
            "conversation_context": [],
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"


def test_communicate_rejects_context_over_character_budget(monkeypatch, store):
    _install(
        monkeypatch,
        outcome=CommunicationOutcome(status="ready", canonical_zh="好的", translation="OK", target_language="en"),
    )
    response = _post(
        conversation_context=[
            {"sender": "customer", "text": "a" * 10_000} for _ in range(4)
        ]
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"


def test_communicate_requires_api_key_when_configured(monkeypatch, store):
    service = _install(
        monkeypatch,
        outcome=CommunicationOutcome(status="need_sales_input", questions=["？"], target_language="en"),
    )
    response = client.post(
        "/v1/communicate",
        json=_body(),
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "missing_api_key"
    assert service.calls == []


def test_communicate_surfaces_not_configured_as_503(monkeypatch, store):
    _install(
        monkeypatch,
        error=TranslationServiceError(
            "communication_provider_not_configured", "沟通翻译整理模型尚未配置。", 503
        ),
    )
    response = _post()
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "communication_provider_not_configured"
