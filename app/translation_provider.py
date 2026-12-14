from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from app.errors import ProviderError
from app.llm_client import OpenAICompatibleChatClient
from app.term_forms import is_fixed


OPENAI_BASE_URL = "https://api.openai.com/v1"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

# Providers with a hosted, key-authenticated endpoint. "openai_compatible"
# stays available for company gateways and other OpenAI-shaped services.
KNOWN_PROVIDERS = {
    "glossary_only",
    "openai",
    "openrouter",
    "openai_compatible",
    "aliyun",
    "hunyuan",
}
HOSTED_PROVIDERS = {
    "openai": OPENAI_BASE_URL,
    "openrouter": OPENROUTER_BASE_URL,
}


@dataclass(frozen=True)
class ProviderTranslationRequest:
    text: str
    source_language: str
    target_language: str
    glossary_terms: list[dict]
    protected_placeholders: list[str]
    # Issues found by the review agent on a previous attempt. Empty on the
    # first pass; the retry path fills it so the model knows what to fix
    # without leaking instructions into the text being translated.
    feedback: tuple[str, ...] = field(default_factory=tuple)
    # One-shot providers (Hunyuan) put the tone inside the prompt, so the tone
    # has to travel with the request. Machine engines ignore it.
    tone: str = "neutral-business"


class TranslationProvider(Protocol):
    async def translate(self, request: ProviderTranslationRequest) -> str: ...


class OpenAICompatibleProvider:
    """Calls an OpenAI-shaped chat-completions endpoint.

    Works with the official OpenAI API, OpenRouter, and internal gateways.
    Transport and error handling live in OpenAICompatibleChatClient so the
    polish and review agents share exactly one HTTP code path.
    """

    def __init__(
        self,
        api_url: str,
        api_key: str,
        model: str,
        timeout_seconds: float,
        temperature: float | None = None,
        extra_headers: dict[str, str] | None = None,
    ):
        self._client = OpenAICompatibleChatClient(
            api_url=api_url,
            api_key=api_key,
            model=model,
            timeout_seconds=timeout_seconds,
            temperature=temperature,
            extra_headers=extra_headers,
            error_prefix="translation_provider",
        )

    @property
    def api_url(self) -> str:
        return self._client.api_url

    @property
    def api_key(self) -> str:
        return self._client.api_key

    @property
    def model(self) -> str:
        return self._client.model

    @property
    def timeout_seconds(self) -> float:
        return self._client.timeout_seconds

    @property
    def temperature(self) -> float | None:
        return self._client.temperature

    @property
    def extra_headers(self) -> dict[str, str]:
        return dict(self._client.extra_headers)

    @property
    def config_problem(self) -> str | None:
        """Human-readable reason the provider cannot be used, if any."""
        return self._client.config_problem

    @property
    def is_configured(self) -> bool:
        return self._client.is_configured

    @property
    def chat_completions_url(self) -> str:
        return self._client.chat_completions_url

    async def translate(self, request: ProviderTranslationRequest) -> str:
        if not self.is_configured:
            raise ProviderError(
                "translation_provider_not_configured",
                self.config_problem or "翻译模型尚未配置。",
                503,
            )

        glossary_lines = [
            "- {source} => {translation} [{kind}]".format(
                source=item["source"],
                translation=item["translation"],
                kind="fixed" if is_fixed(str(item["translation"])) else "inflectable",
            )
            for item in request.glossary_terms
        ]
        placeholder_lines = [f"- {item}" for item in request.protected_placeholders]
        instructions = [
            "You are a translation engine for the wig and hair-product export business.",
            "Return only the translated text, without explanations or markdown.",
            f"Translate from {request.source_language} to {request.target_language}.",
            "Preserve every protected placeholder exactly as written.",
            "Use the supplied glossary translations whenever the matching source term appears.",
            "Terms tagged [fixed] are copied byte for byte. Terms tagged [inflectable] keep their head word but take the articles, prepositions and endings the sentence needs.",
        ]
        if glossary_lines:
            instructions.append("Required glossary:\n" + "\n".join(glossary_lines))
        if placeholder_lines:
            instructions.append(
                "Protected placeholders:\n" + "\n".join(placeholder_lines)
            )
        if request.feedback:
            instructions.append(
                "A previous attempt failed these checks. Fix all of them:"
            )
            instructions.extend(f"- {item}" for item in request.feedback)

        return await self._client.complete(
            "\n\n".join(instructions),
            request.text,
            timeout_seconds=self.timeout_seconds,
        )


class MissingApiKeyProvider:
    """Placeholder for hosted providers that still need a real API key."""

    def __init__(self, provider_name: str):
        self.provider_name = provider_name

    @property
    def is_configured(self) -> bool:
        return False

    async def translate(self, request: ProviderTranslationRequest) -> str:
        raise ProviderError(
            "translation_provider_not_configured",
            f"{self.provider_name} 的 API Key（TRANSLATION_API_KEY）尚未配置。",
            503,
        )


def build_translation_provider(settings) -> TranslationProvider | None:
    provider_name = (settings.translation_provider or "glossary_only").strip().lower()

    if provider_name == "glossary_only":
        return None

    if provider_name not in KNOWN_PROVIDERS:
        raise ValueError(
            "Unknown TRANSLATION_PROVIDER "
            f"{settings.translation_provider!r}. Expected one of: "
            "glossary_only, openai, openrouter, openai_compatible, aliyun."
        )

    if provider_name == "aliyun":
        # Imported lazily so app.aliyun_mt can reference the request dataclass
        # defined here without a module-level circular import.
        from app.aliyun_mt import AliyunMTProvider

        return AliyunMTProvider(
            access_key_id=settings.aliyun_access_key_id,
            access_key_secret=settings.aliyun_access_key_secret,
            endpoint=settings.aliyun_mt_endpoint,
            scene=settings.aliyun_mt_scene,
            timeout_seconds=settings.translation_timeout_seconds,
        )

    if provider_name == "hunyuan":
        # 一次出译文：翻译和语气合并在一个 prompt 里，不需要再跑润色 Agent。
        from app.hunyuan_provider import HUNYUAN_BASE_URL, HunyuanTranslationProvider

        api_key = settings.translation_api_key.strip()
        if not api_key:
            return MissingApiKeyProvider("hunyuan")
        return HunyuanTranslationProvider(
            api_url=settings.translation_api_url.strip() or HUNYUAN_BASE_URL,
            api_key=api_key,
            model=settings.translation_model or "hy-mt3-pro",
            timeout_seconds=settings.translation_timeout_seconds,
            temperature=settings.translation_temperature,
        )

    default_url = HOSTED_PROVIDERS.get(provider_name, "")
    api_url = settings.translation_api_url.strip() or default_url
    api_key = settings.translation_api_key.strip()

    if provider_name in HOSTED_PROVIDERS and not api_key:
        return MissingApiKeyProvider(provider_name)

    extra_headers: dict[str, str] = {}
    if provider_name == "openrouter":
        # Optional attribution headers recommended by OpenRouter.
        if settings.openrouter_site_url.strip():
            extra_headers["HTTP-Referer"] = settings.openrouter_site_url.strip()
        if settings.openrouter_app_name.strip():
            extra_headers["X-Title"] = settings.openrouter_app_name.strip()

    return OpenAICompatibleProvider(
        api_url=api_url,
        api_key=api_key,
        model=settings.translation_model,
        timeout_seconds=settings.translation_timeout_seconds,
        temperature=settings.translation_temperature,
        extra_headers=extra_headers,
    )
