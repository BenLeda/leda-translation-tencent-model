import dataclasses

from fastapi.testclient import TestClient

import app.main as main_module
from app.config import settings
from app.feedback_store import FeedbackStore
from app.main import app


client = TestClient(app)


class StubService:
    def __init__(self, reply="可以先把事实和问题分开说。"):
        self.reply_text = reply
        self.calls = []

    async def reply(self, payload):
        self.calls.append(payload)
        return self.reply_text


def _install(monkeypatch, tmp_path, reply="可以先把事实和问题分开说。"):
    patched = dataclasses.replace(
        settings,
        api_keys={"ops1": "key-ops1"},
        feedback_admin_callers=frozenset({"ops1"}),
    )
    monkeypatch.setattr(main_module, "settings", patched)
    store = FeedbackStore(tmp_path / "feedback.db")
    monkeypatch.setattr(main_module, "feedback_store", store)
    service = StubService(reply=reply)
    monkeypatch.setattr(main_module, "assistant_service", service)
    return service, store


def test_assistant_endpoint_answers_without_recording_translation(monkeypatch, tmp_path):
    service, store = _install(monkeypatch, tmp_path)
    response = client.post(
        "/v1/assistant",
        headers={"X-API-Key": "key-ops1", "X-Request-ID": "req-ai-0001"},
        json={
            "message": "你能看到聊天记录吗？",
            "conversation_context": [
                {"sender": "customer", "text": "Hi", "sent_at": "10:01"}
            ],
        },
    )

    assert response.status_code == 200
    assert response.json() == {"reply": "可以先把事实和问题分开说。"}
    assert service.calls[0].message == "你能看到聊天记录吗？"
    assert store.recent(limit=5) == []


def test_assistant_endpoint_accepts_general_question_without_context(
    monkeypatch, tmp_path
):
    service, _ = _install(monkeypatch, tmp_path, reply="可以这样问客户。")
    response = client.post(
        "/v1/assistant",
        headers={"X-API-Key": "key-ops1"},
        json={"message": "客户一直不回复，怎么跟进？"},
    )

    assert response.status_code == 200
    assert response.json()["reply"] == "可以这样问客户。"
    assert service.calls[0].conversation_context == []


def test_assistant_endpoint_requires_api_key(monkeypatch, tmp_path):
    service, _ = _install(monkeypatch, tmp_path)
    response = client.post("/v1/assistant", json={"message": "你好"})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "missing_api_key"
    assert service.calls == []


def test_assistant_endpoint_rejects_too_much_history(monkeypatch, tmp_path):
    _install(monkeypatch, tmp_path)
    response = client.post(
        "/v1/assistant",
        headers={"X-API-Key": "key-ops1"},
        json={
            "message": "继续",
            "history": [
                {"role": "user", "content": "a" * 2000} for _ in range(9)
            ],
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
