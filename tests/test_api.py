from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] in {"ok", "degraded"}
    assert response.json()["glossary_ready"] is True
    assert response.json()["general_translation_ready"] is False
    assert response.json()["translation_ready"] is True


def test_unknown_short_language_is_rejected():
    response = client.post(
        "/v1/translate",
        json={"text": "123", "source_language": "auto", "target_language": "zh-CN"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "language_not_confident"


def test_invalid_language_uses_the_unified_error_shape():
    response = client.post(
        "/v1/translate",
        json={"text": "Hello", "source_language": "fr", "target_language": "zh-CN"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert response.json()["error"]["request_id"]


def test_exact_glossary_term_can_be_translated_without_a_model():
    response = client.post(
        "/v1/translate",
        json={"text": "Wig", "source_language": "en", "target_language": "zh-CN"},
    )
    assert response.status_code == 200
    assert response.json()["translation"] == "假发"


def test_general_sentence_requires_a_configured_provider():
    response = client.post(
        "/v1/translate",
        json={
            "text": "Does this wig have HD lace?",
            "source_language": "en",
            "target_language": "zh-CN",
        },
    )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "translation_provider_not_configured"


def test_text_over_configured_limit_returns_413():
    from app.config import settings

    response = client.post(
        "/v1/translate",
        json={
            "text": "a" * (settings.max_text_length + 1),
            "source_language": "en",
            "target_language": "zh-CN",
        },
    )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "text_too_long"


def test_agent_alias_exposes_pipeline_fields():
    response = client.post(
        "/v1/agent/translate",
        json={"text": "Wig", "source_language": "en", "target_language": "zh-CN"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["translation"] == "假发"
    assert body["tone"] == "plain"
    assert body["polish_applied"] is False
    assert body["needs_human"] is False
    assert body["review"] is None


def test_health_reports_pipeline_switches():
    body = client.get("/health").json()

    assert body["polish_enabled"] is False
    assert body["review_enabled"] is True
    assert isinstance(body["communication_provider_ready"], bool)
    assert isinstance(body["communication_ready"], bool)
    assert isinstance(body["assistant_provider_ready"], bool)
    assert isinstance(body["assistant_ready"], bool)
