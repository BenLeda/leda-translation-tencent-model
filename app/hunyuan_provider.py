"""腾讯混元（Hy-MT）一次出译文：翻译和语气合并在一个 prompt 里。

和阿里那条链路的区别：阿里是「机翻 -> 术语占位符还原 -> 润色模型」三段，
这里没有中间步骤，模型直接读中文、写出目标语言，语气要求写在 prompt 里。
"""
from __future__ import annotations

from app.errors import ProviderError
from app.llm_client import OpenAICompatibleChatClient
from app.term_forms import is_fixed
from app.translation_provider import ProviderTranslationRequest

# TokenHub 官方文档（cloud.tencent.com/document/product/1823/132252）给出的地址。
# 老的 api.hunyuan.cloud.tencent.com 是旧控制台入口，2026-12-21 停服。
HUNYUAN_BASE_URL = "https://tokenhub.tencentmaas.com/v1"

_LANGUAGE_NAMES = {
    "en": "English",
    "es": "Spanish",
    "zh-CN": "Simplified Chinese",
}

_TONE_RULES = {
    "direct": (
        "Quote, spec, stock or lead-time reply. Lead with the answer and the "
        "number. No small talk. Say only what the source says."
    ),
    "neutral-business": (
        "Default business reply. State it plainly and stop. Courteous but not "
        "chatty. Do not append a follow-up question or a suggested next step "
        "unless the source already contains one."
    ),
    "apologetic": (
        "Complaint, delay, wrong item or refund. If the source apologizes, keep "
        "the apology first, then the facts, then whatever next step the source "
        "states. Never invent a compensation, refund, delivery date or offer."
    ),
}

SYSTEM_PROMPT = """You are a customer-service translator for a wig and hair-product export company.

Translate the message into {target}. Write it the way a native {target} service agent would send it: natural, concise, business-appropriate.

Hard rules:
- Keep every number, price, size, SKU, link, email, placeholder like [T0] and product code exactly as written.
- Use the approved terms below when the source uses their Chinese equivalent.
- A term tagged [fixed] is a code or brand: copy it byte for byte, never add an article and never change its ending.
- A term tagged [inflectable] is ordinary vocabulary: keep its head word exactly as given, but adapt articles, prepositions and singular/plural/gender endings so the sentence is grammatically correct {target}. Never swap the head word for a synonym and never leave it stacked without the preposition or article the sentence needs.
- Do not add facts, promises, discounts, lead times, apologies or guarantees that are not in the source.
- Do not add sentences, closing lines, offers or follow-up questions the source does not contain. A one-sentence source stays one sentence.
- Do not drop information.
- Return only the translation: no quotes, no notes, no explanations.

Tone baseline: {tone}"""


class HunyuanTranslationProvider:
    """One-shot provider: translation plus tone, no separate polish step."""

    def __init__(
        self,
        api_url: str,
        api_key: str,
        model: str,
        timeout_seconds: float,
        temperature: float | None = 0.2,
        reasoning_effort: str = "none",
    ):
        self._client = OpenAICompatibleChatClient(
            api_url=api_url or HUNYUAN_BASE_URL,
            api_key=api_key,
            model=model,
            timeout_seconds=timeout_seconds,
            temperature=temperature,
            error_prefix="translation_provider",
            reasoning_effort=reasoning_effort,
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
    def is_configured(self) -> bool:
        return self._client.is_configured

    async def translate(self, request: ProviderTranslationRequest) -> str:
        target = _LANGUAGE_NAMES.get(request.target_language, request.target_language)
        tone = _TONE_RULES.get(request.tone, _TONE_RULES["neutral-business"])

        system = SYSTEM_PROMPT.format(target=target, tone=tone)
        terms = [t for t in request.glossary_terms if t.get("translation")]
        if terms:
            lines = "\n".join(
                "- {source} => {translation} [{kind}]".format(
                    source=t.get("source"),
                    translation=t.get("translation"),
                    kind="fixed" if is_fixed(str(t.get("translation") or "")) else "inflectable",
                )
                for t in terms[:40]
            )
            system += "\n\nApproved terms:\n" + lines
        if request.feedback:
            system += "\n\nFix these problems from the previous attempt:\n" + "\n".join(
                f"- {item}" for item in request.feedback
            )

        try:
            return await self._client.complete(system, request.text)
        except ProviderError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(
                "translation_provider_unavailable", "无法连接腾讯混元接口。", 502
            ) from exc

