from fastapi.testclient import TestClient

import app.main as main_module
from app.main import app


client = TestClient(app)


def test_demo_page_serves_the_comparison_ui():
    response = client.get("/")

    assert response.status_code == 200
    assert "腾讯 Hy-MT3" in response.text
    assert "/v1/compare" in response.text


def test_language_catalog_covers_the_major_markets():
    response = client.get("/v1/compare/languages")

    assert response.status_code == 200
    languages = response.json()["languages"]
    for code in ("zh-CN", "en", "es", "pt", "fr", "de", "ja", "ko", "ru", "ar"):
        assert code in languages


def test_same_language_pair_is_rejected_before_calling_a_provider():
    response = client.post(
        "/v1/compare",
        json={"text": "你好", "source_language": "zh-CN", "target_language": "zh-CN"},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "same_language"


def test_unknown_target_language_is_rejected():
    response = client.post(
        "/v1/compare",
        json={"text": "hello", "source_language": "auto", "target_language": "xx"},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unsupported_language"


def test_compare_returns_both_engines_with_latency(monkeypatch):
    async def fake_compare(text, source_language, target_language, tone=None):
        return {
            "detected_language": "zh-CN",
            "arms": [
                {
                    "arm": "aliyun",
                    "ok": True,
                    "text": "This is a lace front.",
                    "latency_ms": 820,
                    "error": "",
                    "polished": True,
                    "detected_language": "zh-CN",
                    "terms": [],
                },
                {
                    "arm": "tencent",
                    "ok": True,
                    "text": "This lace front wig is in stock.",
                    "latency_ms": 640,
                    "error": "",
                    "polished": False,
                    "detected_language": "zh-CN",
                    "terms": [],
                },
            ],
        }

    monkeypatch.setattr(main_module.compare_service, "compare", fake_compare)

    response = client.post(
        "/v1/compare",
        json={"text": "这款蕾丝前网有现货", "source_language": "zh-CN", "target_language": "en"},
    )

    assert response.status_code == 200
    body = response.json()
    assert [arm["arm"] for arm in body["arms"]] == ["aliyun", "tencent"]
    assert all(arm["latency_ms"] > 0 for arm in body["arms"])
    assert body["detected_language"] == "zh-CN"
