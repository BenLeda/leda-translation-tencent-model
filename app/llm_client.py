from __future__ import annotations

import asyncio
from contextvars import ContextVar
from typing import Protocol

import httpx

from app.errors import ProviderError


# 每次调用模型的 token 用量记在 contextvar 里：asyncio 下每个任务有独立上下文，
# 两条链路并发跑也不会互相覆盖。页面靠它算单次花费。
USAGE: ContextVar[dict] = ContextVar("llm_usage", default={"in": 0, "out": 0})


def reset_usage() -> None:
    USAGE.set({"in": 0, "out": 0})


def read_usage() -> dict:
    return dict(USAGE.get())


def _record_usage(usage: object) -> None:
    if not isinstance(usage, dict):
        return
    current = USAGE.get()
    USAGE.set(
        {
            "in": current["in"] + int(usage.get("prompt_tokens") or 0),
            "out": current["out"] + int(usage.get("completion_tokens") or 0),
        }
    )


class ChatClient(Protocol):
    """Minimal chat-completions surface shared by the polish and review agents."""

    @property
    def is_configured(self) -> bool: ...

    async def complete(
        self,
        system_prompt: str,
        user_text: str,
        *,
        timeout_seconds: float | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str: ...


class OpenAICompatibleChatClient:
    """Calls any OpenAI-shaped chat-completions endpoint.

    error_prefix keeps error codes readable per caller, so a translation
    timeout reports translation_provider_timeout while a polish timeout
    reports polish_timeout on the same underlying transport.
    """

    def __init__(
        self,
        api_url: str,
        api_key: str,
        model: str,
        timeout_seconds: float,
        temperature: float | None = None,
        extra_headers: dict[str, str] | None = None,
        error_prefix: str = "llm",
        reasoning_effort: str | None = None,
    ):
        self.api_url = api_url.strip()
        self.api_key = api_key.strip()
        self.model = model.strip()
        self.timeout_seconds = timeout_seconds
        self.temperature = temperature
        self.extra_headers = dict(extra_headers or {})
        self.error_prefix = error_prefix
        # Reasoning tokens are billed as output tokens and add seconds of
        # latency. Benchmarks showed "none" keeps quality on short
        # customer-service edits while cutting cost by roughly 8x.
        self.reasoning_effort = (reasoning_effort or "").strip() or None
        # A fresh AsyncClient per call pays a TLS handshake every time (~0.3s
        # to the gateway). Keep one connection pool per event loop instead.
        self._client: httpx.AsyncClient | None = None
        self._client_loop: asyncio.AbstractEventLoop | None = None

    def _client_for(self, timeout: float) -> httpx.AsyncClient:
        loop = asyncio.get_running_loop()
        if self._client is None or self._client.is_closed or self._client_loop is not loop:
            self._client = httpx.AsyncClient(
                timeout=timeout,
                limits=httpx.Limits(
                    max_keepalive_connections=10, max_connections=20
                ),
            )
            self._client_loop = loop
        return self._client

    async def aclose(self) -> None:
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
        self._client = None
        self._client_loop = None

    @property
    def config_problem(self) -> str | None:
        if not self.api_url:
            return "模型地址（TRANSLATION_API_URL）尚未配置。"
        if not self.model:
            return "模型名称（TRANSLATION_MODEL）尚未配置。"
        return None

    @property
    def is_configured(self) -> bool:
        return self.config_problem is None

    @property
    def chat_completions_url(self) -> str:
        url = self.api_url.rstrip("/")
        if url.endswith("/chat/completions"):
            return url
        return f"{url}/chat/completions"

    async def complete(
        self,
        system_prompt: str,
        user_text: str,
        *,
        timeout_seconds: float | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        if not self.is_configured:
            raise ProviderError(
                f"{self.error_prefix}_not_configured",
                self.config_problem or "模型尚未配置。",
                503,
            )

        messages: list[dict[str, str]] = []
        if system_prompt.strip():
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": user_text})

        payload: dict = {"model": self.model, "messages": messages}
        effective_temperature = (
            self.temperature if temperature is None else temperature
        )
        if effective_temperature is not None:
            payload["temperature"] = effective_temperature
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        if self.reasoning_effort:
            payload["reasoning_effort"] = self.reasoning_effort

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        headers.update(self.extra_headers)

        effective_timeout = timeout_seconds or self.timeout_seconds
        try:
            client = self._client_for(effective_timeout)
            response = await client.post(
                self.chat_completions_url,
                headers=headers,
                json=payload,
                timeout=effective_timeout,
            )
            response.raise_for_status()
        except httpx.TimeoutException as exc:
            raise ProviderError(
                f"{self.error_prefix}_timeout", "模型请求超时。", 504
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise ProviderError(
                f"{self.error_prefix}_http_error",
                f"模型返回 HTTP {exc.response.status_code}。",
                502,
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(
                f"{self.error_prefix}_unavailable", "无法连接模型服务。", 502
            ) from exc

        try:
            data = response.json()
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise ProviderError(
                f"{self.error_prefix}_invalid_response",
                "模型返回了无法识别的数据结构。",
                502,
            ) from exc
        if not isinstance(content, str) or not content.strip():
            raise ProviderError(
                f"{self.error_prefix}_empty_response",
                "模型没有返回有效文本。",
                502,
            )
        _record_usage(data.get("usage"))
        return content.strip()


def build_chat_client(
    settings,
    *,
    model: str = "",
    error_prefix: str = "llm",
    reasoning_effort: str | None = None,
):
    """Builds a chat client from the shared model gateway settings."""
    from app.translation_provider import HOSTED_PROVIDERS

    provider_name = (settings.translation_provider or "glossary_only").strip().lower()
    api_url = settings.translation_api_url.strip() or HOSTED_PROVIDERS.get(
        provider_name, ""
    )
    resolved_model = (model or settings.translation_model).strip()
    return OpenAICompatibleChatClient(
        api_url=api_url,
        api_key=settings.translation_api_key,
        model=resolved_model,
        timeout_seconds=settings.translation_timeout_seconds,
        temperature=settings.translation_temperature,
        error_prefix=error_prefix,
        reasoning_effort=reasoning_effort,
    )
