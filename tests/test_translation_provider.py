import asyncio
from dataclasses import replace

import pytest

from app.config import settings
from app.translation_provider import (
    OPENAI_BASE_URL,
    OPENROUTER_BASE_URL,
    MissingApiKeyProvider,
    ProviderError,
    ProviderTranslationRequest,
    build_translation_provider,
)


REQUEST = ProviderTranslationRequest(
    text="Does this wig have HD lace?",
    source_language="en",
    target_language="zh-CN",
    glossary_terms=[],
    protected_placeholders=[],
)


def make_settings(**overrides):
    base = replace(
        settings,
        translation_api_url="",
        translation_api_key="test-key",
        translation_model="test-model",
        translation_temperature=None,
        openrouter_site_url="",
        openrouter_app_name="Wig Translation API",
    )
    return replace(base, **overrides)


def test_openai_provider_uses_official_base_url_by_default():
    provider = build_translation_provider(make_settings(translation_provider="openai"))

    assert provider is not None
    assert provider.is_configured is True
    assert provider.api_url == OPENAI_BASE_URL
    assert provider.chat_completions_url == f"{OPENAI_BASE_URL}/chat/completions"
    assert provider.api_key == "test-key"


def test_openrouter_provider_uses_openrouter_base_url_by_default():
    provider = build_translation_provider(
        make_settings(translation_provider="openrouter")
    )

    assert provider is not None
    assert provider.is_configured is True
    assert provider.api_url == OPENROUTER_BASE_URL
    assert provider.chat_completions_url == f"{OPENROUTER_BASE_URL}/chat/completions"


def test_openrouter_sends_optional_attribution_headers():
    provider = build_translation_provider(
        make_settings(
            translation_provider="openrouter",
            openrouter_site_url="https://example.test",
            openrouter_app_name="Wig Translator",
        )
    )

    assert provider.extra_headers == {
        "HTTP-Referer": "https://example.test",
        "X-Title": "Wig Translator",
    }


@pytest.mark.parametrize("provider_name", ["openai", "openrouter"])
def test_hosted_provider_without_key_is_not_ready(provider_name):
    provider = build_translation_provider(
        make_settings(translation_provider=provider_name, translation_api_key="")
    )

    assert isinstance(provider, MissingApiKeyProvider)
    assert provider.is_configured is False
    with pytest.raises(ProviderError) as exc_info:
        asyncio.run(provider.translate(REQUEST))
    assert exc_info.value.status_code == 503
    assert exc_info.value.code == "translation_provider_not_configured"


def test_custom_gateway_still_works_without_a_key():
    provider = build_translation_provider(
        make_settings(
            translation_provider="openai_compatible",
            translation_api_url="https://gateway.example/v1",
            translation_api_key="",
        )
    )

    assert provider is not None
    assert provider.is_configured is True
    assert provider.chat_completions_url == "https://gateway.example/v1/chat/completions"


def test_custom_api_url_overrides_hosted_default():
    provider = build_translation_provider(
        make_settings(
            translation_provider="openai",
            translation_api_url="https://proxy.example/v1/chat/completions",
        )
    )

    assert provider.chat_completions_url == "https://proxy.example/v1/chat/completions"


def test_glossary_only_has_no_provider():
    assert build_translation_provider(make_settings(translation_provider="glossary_only")) is None


def test_unknown_provider_is_rejected_loudly():
    with pytest.raises(ValueError, match="Unknown TRANSLATION_PROVIDER"):
        build_translation_provider(make_settings(translation_provider="OpenAI-ish"))
