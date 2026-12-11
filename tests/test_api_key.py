import dataclasses

import pytest
from fastapi.testclient import TestClient

import app.main as main_module
from app.config import settings
from app.main import app


client = TestClient(app)


@pytest.fixture
def keyed(monkeypatch):
    patched = dataclasses.replace(
        settings, api_keys={"ben": "key-ben-111", "libra": "key-libra-222"}
    )
    monkeypatch.setattr(main_module, "settings", patched)
    return patched


def _translate(headers=None):
    return client.post(
        "/v1/translate",
        json={"text": "Wig", "source_language": "en", "target_language": "zh-CN"},
        headers=headers or {},
    )


def test_keyless_mode_still_accepts_calls(monkeypatch):
    monkeypatch.setattr(
        main_module, "settings", dataclasses.replace(settings, api_keys={})
    )
    assert _translate().status_code == 200


def test_missing_key_is_rejected(keyed):
    response = _translate()
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "missing_api_key"


def test_wrong_key_is_rejected(keyed):
    response = _translate({"X-API-Key": "nope"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_api_key"


def test_each_caller_key_is_accepted(keyed):
    for key in ("key-ben-111", "key-libra-222"):
        assert _translate({"X-API-Key": key}).status_code == 200


def test_bearer_header_is_accepted(keyed):
    response = _translate({"Authorization": "Bearer key-libra-222"})
    assert response.status_code == 200


def test_agent_endpoint_is_guarded_too(keyed):
    response = client.post(
        "/v1/agent/translate",
        json={"text": "Wig", "source_language": "en", "target_language": "zh-CN"},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "missing_api_key"

