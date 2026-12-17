import dataclasses

import pytest
from fastapi.testclient import TestClient

import app.main as main_module
from app.config import settings
from app.feedback_store import FeedbackStore
from app.main import app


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


def _translate(request_id, headers=None, **overrides):
    body = {
        "text": "Wig",
        "source_language": "en",
        "target_language": "zh-CN",
        **overrides,
    }
    merged = {"X-API-Key": "key-ops1", "X-Request-ID": request_id}
    merged.update(headers or {})
    return client.post("/v1/translate", json=body, headers=merged)


def test_translation_is_logged_with_caller_and_request_id(store):
    response = _translate("req-log-0001")
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "req-log-0001"

    items = store.recent(limit=5)
    assert len(items) == 1
    item = items[0]
    assert item["request_id"] == "req-log-0001"
    assert item["caller"] == "ops1"
    assert item["source_text"] == "Wig"
    assert item["translated_text"] == "假发"
    assert item["target_language"] == "zh-CN"
    assert item["endpoint"] == "/v1/translate"


def test_german_target_is_accepted_and_logged(store):
    response = _translate("req-log-0002", target_language="de")
    assert response.status_code == 200
    assert response.json()["translation"] == "Perücke"
    assert store.recent(limit=5)[0]["target_language"] == "de"


def test_feedback_and_sent_update_the_same_record(store):
    _translate("req-log-0003")

    feedback = client.post(
        "/v1/feedback",
        json={
            "request_id": "req-log-0003",
            "verdict": "bad",
            "reasons": ["term", "bogus"],
            "comment": "术语不对",
            "corrected_text": "Wig",
        },
        headers={"X-API-Key": "key-ops1"},
    )
    assert feedback.status_code == 200
    assert feedback.json()["ok"] is True

    sent = client.post(
        "/v1/sent",
        json={"request_id": "req-log-0003", "sent_text": "Wigs"},
        headers={"X-API-Key": "key-ops1"},
    )
    assert sent.status_code == 200
    assert sent.json()["edited"] is True

    item = store.recent(limit=1)[0]
    assert item["feedback_verdict"] == "bad"
    assert item["feedback_reasons"] == ["term"]
    assert item["sent_text"] == "Wigs"
    assert item["edited"] == 1


def test_stats_endpoint_reports_recent_activity(store):
    _translate("req-log-0004")
    body = client.get("/v1/feedback/stats?days=7", headers={"X-API-Key": "key-ben"})
    assert body.status_code == 200
    data = body.json()
    assert data["translations"] == 1
    assert data["by_caller"] == {"ops1": 1}


def test_feedback_requires_api_key(store):
    response = client.post(
        "/v1/feedback",
        json={"request_id": "req-log-0005", "verdict": "good"},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "missing_api_key"


def test_feedback_items_rejects_unknown_verdict(store):
    response = client.get(
        "/v1/feedback/items?verdict=meh", headers={"X-API-Key": "key-ben"}
    )
    assert response.status_code == 422


def test_feedback_reader_requires_admin_caller(store):
    response = client.get("/v1/feedback/items", headers={"X-API-Key": "key-ops1"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


def test_feedback_accepts_and_returns_bad_diagnostic(store):
    _translate("req-diag-api-01")
    diagnostic = {
        "sales_input": "跟她说黑色有货",
        "canonical_zh": "黑色有现货。",
        "conversation_context": [
            {"sender": "customer", "text": "Do you have black?", "sent_at": "10:01"}
        ],
    }
    response = client.post(
        "/v1/feedback",
        json={
            "request_id": "req-diag-api-01",
            "verdict": "bad",
            "reasons": ["meaning"],
            "diagnostic": diagnostic,
        },
        headers={"X-API-Key": "key-ops1"},
    )
    assert response.status_code == 200
    item = store.recent(limit=1)[0]
    assert item["diagnostic"]["sales_input"] == "跟她说黑色有货"
    assert item["diagnostic"]["conversation_context"][0]["sender"] == "customer"
