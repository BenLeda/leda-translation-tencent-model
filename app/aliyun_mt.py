from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING
from urllib.parse import quote

import httpx

from app.errors import ProviderError

if TYPE_CHECKING:  # pragma: no cover - typing only, keeps imports acyclic
    from app.translation_provider import ProviderTranslationRequest


DEFAULT_ENDPOINT = "https://mt.aliyuncs.com/"
API_VERSION = "2018-10-12"

# TranslateGeneral rejects a single request longer than 5000 characters, so we
# split well below that and translate piece by piece.
MAX_TEXT_PER_REQUEST = 4500

_LANGUAGE_MAP = {
    "zh": "zh",
    "zh-cn": "zh",
    "zh-hans": "zh",
    "zh-sg": "zh",
    "zh-tw": "zh-tw",
    "zh-hant": "zh-tw",
    "zh-hk": "zh-tw",
    "en": "en",
    "en-us": "en",
    "en-gb": "en",
    "es": "es",
    "es-es": "es",
    "es-mx": "es",
}

_SENTENCE_END = re.compile(r"(?<=[。！？；.!?;\n])")


def percent_encode(value: str) -> str:
    """RFC 3986 encoding used by the Aliyun RPC signature.

    Differs from urlencode in two ways that matter for signature validity:
    space becomes %20 rather than +, and `~` stays literal.
    """
    return quote(str(value), safe="~")


def rpc_signature(params: dict[str, str], secret: str, method: str = "POST") -> str:
    canonical = "&".join(
        f"{percent_encode(key)}={percent_encode(value)}"
        for key, value in sorted(params.items())
    )
    string_to_sign = f"{method}&{percent_encode('/')}&{percent_encode(canonical)}"
    digest = hmac.new(
        (secret + "&").encode("utf-8"),
        string_to_sign.encode("utf-8"),
        hashlib.sha1,
    ).digest()
    return base64.b64encode(digest).decode("ascii")


def to_aliyun_language(code: str) -> str:
    normalized = (code or "").strip().lower().replace("_", "-")
    if normalized in _LANGUAGE_MAP:
        return _LANGUAGE_MAP[normalized]
    return normalized.split("-", 1)[0] or "en"


def split_for_api(text: str, limit: int = MAX_TEXT_PER_REQUEST) -> list[str]:
    """Split on sentence boundaries, keeping every character of the input.

    Rejoining the result always reproduces the original text, so a caller can
    concatenate the translated pieces without losing content.
    """
    if len(text) <= limit:
        return [text]

    chunks: list[str] = []
    buffer = ""
    for piece in _SENTENCE_END.split(text):
        if not piece:
            continue
        while len(piece) > limit:
            if buffer:
                chunks.append(buffer)
                buffer = ""
            chunks.append(piece[:limit])
            piece = piece[limit:]
        if len(buffer) + len(piece) <= limit:
            buffer += piece
        else:
            chunks.append(buffer)
            buffer = piece
    if buffer:
        chunks.append(buffer)
    return chunks


def extract_translation(payload: dict) -> str:
    data = payload.get("Data") or {}
    translated = data.get("Translated")
    if isinstance(translated, str) and translated.strip():
        return translated
    raise ProviderError(
        "translation_provider_empty_result",
        "阿里云机器翻译返回了空结果。",
        502,
    )


def error_from_payload(payload: dict, status_code: int) -> ProviderError:
    code = str(payload.get("Code") or status_code)
    message = str(payload.get("Message") or "阿里云机器翻译请求失败。")
    detail = payload.get("AccessDeniedDetail") or {}
    auth_action = detail.get("AuthAction")

    if code == "NoPermission" or auth_action:
        return ProviderError(
            "translation_provider_forbidden",
            "阿里云 RAM 子账号缺少机器翻译权限（需要 alimt:TranslateGeneral）。"
            f" 原始信息：{message}",
            502,
        )
    if code in {"SignatureDoesNotMatch", "InvalidAccessKeyId.NotFound"}:
        return ProviderError(
            "translation_provider_unauthorized",
            f"阿里云 AccessKey 无效或签名不匹配：{message}",
            502,
        )
    if code in {"UserNotOpenService", "Forbidden.UserNotOpenService"} or "not open" in message.lower():
        return ProviderError(
            "translation_provider_not_configured",
            f"阿里云机器翻译服务尚未开通：{message}",
            503,
        )
    return ProviderError(
        "translation_provider_request_failed",
        f"阿里云机器翻译错误 {code}：{message}",
        502,
    )


class AliyunMTProvider:
    """Aliyun machine translation via the TranslateGeneral RPC API.

    Term locking stays in our own pipeline: callers pass text that already has
    protected placeholders, and we never hand term control to the vendor. That
    keeps behaviour identical if the engine is swapped again later.
    """

    def __init__(
        self,
        access_key_id: str = "",
        access_key_secret: str = "",
        endpoint: str = DEFAULT_ENDPOINT,
        scene: str = "general",
        timeout_seconds: float = 30.0,
    ):
        self.access_key_id = (access_key_id or "").strip()
        self._access_key_secret = (access_key_secret or "").strip()
        self.endpoint = endpoint or DEFAULT_ENDPOINT
        self.scene = (scene or "general").strip() or "general"
        self.timeout_seconds = timeout_seconds

    def __repr__(self) -> str:  # never leak the secret into logs or tracebacks
        masked = (
            self.access_key_id[:6] + "***" if len(self.access_key_id) > 6 else "***"
        )
        return f"AliyunMTProvider(access_key_id={masked!r}, scene={self.scene!r})"

    @property
    def config_problem(self) -> str | None:
        missing = []
        if not self.access_key_id:
            missing.append("ALIYUN_ACCESS_KEY_ID")
        if not self._access_key_secret:
            missing.append("ALIYUN_ACCESS_KEY_SECRET")
        if not missing:
            return None
        return "阿里云机器翻译缺少配置：" + "、".join(missing) + "。"

    @property
    def is_configured(self) -> bool:
        return self.config_problem is None

    async def translate(self, request: "ProviderTranslationRequest") -> str:
        if not self.is_configured:
            raise ProviderError(
                "translation_provider_not_configured",
                self.config_problem or "阿里云机器翻译尚未配置。",
                503,
            )

        source = to_aliyun_language(request.source_language)
        target = to_aliyun_language(request.target_language)
        if source == target:
            return request.text

        translated_parts: list[str] = []
        for chunk in split_for_api(request.text):
            if not chunk.strip():
                translated_parts.append(chunk)
                continue
            translated_parts.append(await self._translate_chunk(chunk, source, target))
        return "".join(translated_parts)

    async def _translate_chunk(self, text: str, source: str, target: str) -> str:
        payload = await self._call(
            "TranslateGeneral",
            {
                "SourceLanguage": source,
                "TargetLanguage": target,
                "SourceText": text,
                "FormatType": "text",
                "Scene": self.scene,
            },
        )
        return extract_translation(payload)

    async def _call(self, action: str, biz_params: dict[str, str]) -> dict:
        params = {
            "Format": "JSON",
            "Version": API_VERSION,
            "AccessKeyId": self.access_key_id,
            "SignatureMethod": "HMAC-SHA1",
            "SignatureVersion": "1.0",
            "SignatureNonce": uuid.uuid4().hex,
            "Timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "Action": action,
            **biz_params,
        }
        params["Signature"] = rpc_signature(params, self._access_key_secret)

        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                response = await client.post(self.endpoint, data=params)
        except httpx.TimeoutException as exc:
            raise ProviderError(
                "translation_provider_timeout",
                f"阿里云机器翻译超时（{self.timeout_seconds:g}s）。",
                504,
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(
                "translation_provider_unreachable",
                f"无法连接阿里云机器翻译：{exc.__class__.__name__}",
                502,
            ) from exc

        try:
            payload = response.json()
        except (json.JSONDecodeError, ValueError):
            raise ProviderError(
                "translation_provider_bad_response",
                f"阿里云机器翻译返回了非 JSON 响应（HTTP {response.status_code}）。",
                502,
            )

        code = str(payload.get("Code") or "")
        if response.status_code >= 400 or code not in {"", "200", "0"}:
            raise error_from_payload(payload, response.status_code)
        return payload
