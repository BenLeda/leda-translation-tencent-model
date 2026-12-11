import asyncio
from dataclasses import replace

import pytest

from app.aliyun_mt import (
    MAX_TEXT_PER_REQUEST,
    AliyunMTProvider,
    error_from_payload,
    extract_translation,
    percent_encode,
    rpc_signature,
    split_for_api,
    to_aliyun_language,
)
from app.config import settings
from app.errors import ProviderError
from app.translation_provider import ProviderTranslationRequest, build_translation_provider


def make_settings(**overrides):
    base = replace(
        settings,
        translation_provider="aliyun",
        aliyun_access_key_id="LTAI-test",
        aliyun_access_key_secret="secret-test",
        aliyun_mt_endpoint="https://mt.aliyuncs.com/",
        aliyun_mt_scene="general",
    )
    return replace(base, **overrides)


def make_request(text="Hello", source="en", target="zh-CN"):
    return ProviderTranslationRequest(
        text=text,
        source_language=source,
        target_language=target,
        glossary_terms=[],
        protected_placeholders=[],
    )


# --- signature -------------------------------------------------------------


def test_percent_encode_uses_rfc3986_rules():
    assert percent_encode("a b") == "a%20b"
    assert percent_encode("a+b") == "a%2Bb"
    assert percent_encode("a/b") == "a%2Fb"
    assert percent_encode("a~b") == "a~b"
    assert percent_encode("A-Z.a_b") == "A-Z.a_b"
    assert percent_encode("中文") == "%E4%B8%AD%E6%96%87"


def test_signature_ignores_parameter_order():
    params = {"Action": "TranslateGeneral", "Version": "2018-10-12", "SourceText": "hi"}
    reordered = {"SourceText": "hi", "Version": "2018-10-12", "Action": "TranslateGeneral"}
    assert rpc_signature(params, "secret") == rpc_signature(reordered, "secret")


def test_signature_depends_on_secret_and_method():
    params = {"Action": "TranslateGeneral"}
    assert rpc_signature(params, "a") != rpc_signature(params, "b")
    assert rpc_signature(params, "a", "GET") != rpc_signature(params, "a", "POST")


def test_signature_is_stable_for_known_inputs():
    # Regression lock. The live API already accepted a signature produced by
    # this code path: an unsigned/invalid signature returns
    # SignatureDoesNotMatch, while ours came back as an authorization decision.
    params = {
        "AccessKeyId": "testid",
        "Action": "DescribeRegions",
        "Format": "XML",
        "SignatureMethod": "HMAC-SHA1",
        "SignatureNonce": "3ee8c1b8-83d3-44af-a94f-4e0ad82fd6cf",
        "SignatureVersion": "1.0",
        "Timestamp": "2016-02-23T12:46:24Z",
        "Version": "2014-05-26",
    }
    assert rpc_signature(params, "testsecret", "POST") == "MxbnVAM4w6sft9xjVpe/GCKueuk="


# --- language + chunking ---------------------------------------------------


@pytest.mark.parametrize(
    "code,expected",
    [
        ("zh-CN", "zh"),
        ("zh", "zh"),
        ("zh-TW", "zh-tw"),
        ("en", "en"),
        ("en-US", "en"),
        ("es", "es"),
        ("ES_mx", "es"),
        ("pt-BR", "pt"),
        ("", "en"),
    ],
)
def test_language_mapping(code, expected):
    assert to_aliyun_language(code) == expected


def test_short_text_is_not_split():
    assert split_for_api("你好。") == ["你好。"]


def test_long_text_splits_on_sentences_and_rejoins_exactly():
    sentence = "这款13x4的网帽我们有现货，今天下单今天可以发出。"
    text = sentence * 400
    chunks = split_for_api(text)
    assert "".join(chunks) == text
    assert len(chunks) > 1
    assert all(len(chunk) <= MAX_TEXT_PER_REQUEST for chunk in chunks)


def test_single_huge_sentence_is_hard_split():
    text = "a" * (MAX_TEXT_PER_REQUEST * 2 + 10)
    chunks = split_for_api(text)
    assert "".join(chunks) == text
    assert all(len(chunk) <= MAX_TEXT_PER_REQUEST for chunk in chunks)


# --- response handling -----------------------------------------------------


def test_extract_translation_reads_data_field():
    assert extract_translation({"Code": "200", "Data": {"Translated": "你好"}}) == "你好"


def test_extract_translation_rejects_empty_result():
    with pytest.raises(ProviderError) as excinfo:
        extract_translation({"Code": "200", "Data": {"Translated": "  "}})
    assert excinfo.value.code == "translation_provider_empty_result"


def test_no_permission_error_points_at_ram_policy():
    error = error_from_payload(
        {
            "Code": "NoPermission",
            "Message": "You are not authorized to perform this action.",
            "AccessDeniedDetail": {"AuthAction": "alimt:TranslateGeneral"},
        },
        403,
    )
    assert error.code == "translation_provider_forbidden"
    assert error.status_code == 502
    assert "alimt:TranslateGeneral" in error.message


def test_bad_signature_maps_to_unauthorized():
    error = error_from_payload({"Code": "SignatureDoesNotMatch", "Message": "bad"}, 400)
    assert error.code == "translation_provider_unauthorized"


def test_unopened_service_maps_to_not_configured():
    error = error_from_payload({"Code": "UserNotOpenService", "Message": "open it"}, 400)
    assert error.code == "translation_provider_not_configured"
    assert error.status_code == 503


# --- provider --------------------------------------------------------------


def test_provider_is_not_configured_without_credentials():
    assert AliyunMTProvider().is_configured is False
    assert "ALIYUN_ACCESS_KEY_ID" in (AliyunMTProvider().config_problem or "")


def test_repr_masks_credentials():
    provider = AliyunMTProvider(access_key_id="AKIDTESTSAMPLE", access_key_secret="topsecret")
    text = repr(provider)
    assert "AKIDTE" in text
    assert "AKIDTESTSAMPLE" not in text
    assert "topsecret" not in text


def test_same_language_short_circuits_without_a_call():
    provider = AliyunMTProvider(access_key_id="id", access_key_secret="secret")
    request = make_request("Hello", source="en-US", target="en")
    assert asyncio.run(provider.translate(request)) == "Hello"


def test_translate_joins_chunk_results(monkeypatch):
    provider = AliyunMTProvider(access_key_id="id", access_key_secret="secret")
    text = "第一句。" * 2000
    calls = []

    async def fake(chunk, source, target):
        calls.append((chunk, source, target))
        return "[" + chunk + "]"

    monkeypatch.setattr(provider, "_translate_chunk", fake)
    result = asyncio.run(provider.translate(make_request(text, "zh-CN", "es")))

    assert len(calls) > 1
    assert all(source == "zh" and target == "es" for _, source, target in calls)
    assert result == "".join("[" + chunk + "]" for chunk in split_for_api(text))


def test_builder_returns_aliyun_provider():
    provider = build_translation_provider(make_settings())
    assert isinstance(provider, AliyunMTProvider)
    assert provider.is_configured is True
    assert provider.scene == "general"


def test_builder_keeps_aliyun_unconfigured_instead_of_failing():
    provider = build_translation_provider(
        make_settings(aliyun_access_key_id="", aliyun_access_key_secret="")
    )
    assert isinstance(provider, AliyunMTProvider)
    assert provider.is_configured is False
