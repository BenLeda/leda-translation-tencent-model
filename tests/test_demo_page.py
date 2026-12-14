from fastapi.testclient import TestClient

import app.main as main_module
from app.compare_service import ArmResult
from app.main import app


client = TestClient(app)


def test_demo_page_serves_the_single_engine_ui():
    response = client.get("/")

    assert response.status_code == 200
    assert "腾讯 Hy-MT3" in response.text
    assert "/v1/quick" in response.text
    # 页面只留生产链路，不再并排展示阿里机翻。
    assert "阿里" not in response.text


def test_quick_runs_only_the_production_engine(monkeypatch):
    async def fake_translate_one(text, source_language, target_language, tone=None):
        return ArmResult(
            "tencent",
            True,
            "This lace front wig is in stock.",
            640,
            review_passed=True,
            review_issues=0,
            detected_language="zh-CN",
            tokens_in=120,
            tokens_out=18,
            cost_cny=0.000045,
            terms=[],
        )

    monkeypatch.setattr(main_module.compare_service, "translate_one", fake_translate_one)

    response = client.post(
        "/v1/quick",
        json={"text": "这款蕾丝前网有现货", "source_language": "zh-CN", "target_language": "en"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["arm"] == "tencent"
    assert body["latency_ms"] == 640
    assert body["cost_cny"] == 0.000045


def test_language_catalog_follows_the_glossary():
    response = client.get("/v1/compare/languages")

    assert response.status_code == 200
    languages = response.json()["languages"]
    # 有术语库的才放出来；模型能翻多少种不算数。
    assert set(languages) == {"zh-CN", "en", "es", "de"}

    entries = main_module.translation_service.glossary.entries
    for code in languages:
        missing = [entry["key"] for entry in entries if not entry.get(code)]
        assert not missing, f"{code} 缺 {len(missing)} 条术语"


def test_gate_check_endpoint_answers_without_calling_a_model():
    response = client.get("/v1/compare/auth")

    assert response.status_code == 200
    assert response.json() == {"ok": True}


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
                    "review_passed": True,
                    "review_issues": 0,
                    "cost_cny": 0.000123,
                    "detected_language": "zh-CN",
                    "terms": [],
                },
                {
                    "arm": "tencent",
                    "ok": True,
                    "text": "This lace front wig is in stock.",
                    "latency_ms": 640,
                    "error": "",
                    "review_passed": True,
                    "review_issues": 0,
                    "cost_cny": 0.000045,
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
    assert all(arm["cost_cny"] > 0 for arm in body["arms"])
    assert body["detected_language"] == "zh-CN"
