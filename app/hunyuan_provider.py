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
    "de": "German",
    "zh-CN": "Simplified Chinese",
}

# 德语词库里存的是词典形（Freier Scheitel）。照着抄进 "der ..." 后面就是
# 语法错误，必须让模型按冠词和格变形容词词尾。
_LANGUAGE_NOTES = {
    "de": (
        "German grammar: approved values are dictionary forms with strong "
        "endings. Decline them to fit the article and case - der freie Scheitel, "
        "ein freier Scheitel, des freien Scheitels - otherwise the sentence reads "
        "as a grammar error."
    ),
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
- A term noted "code" is a code or a brand: copy it byte for byte, never add an article, never change its ending.
- A term noted "noun" is ordinary vocabulary: keep the word itself exactly as given, but add the article, preposition and singular/plural/gender ending the sentence needs.
- The note in parentheses after a term is an instruction for you. Never print it.
- Placeholders are movable. Put each one where a native {target} speaker would say it, even when that changes the order of the source. Never keep the source order just because the source uses it, and never chain several placeholders together with commas.
- Write each placeholder once, and never write its value yourself next to it.
- Do not add facts, promises, discounts, lead times, apologies or guarantees that are not in the source.
- Do not add sentences, closing lines, offers or follow-up questions the source does not contain. A one-sentence source stays one sentence.
- Do not drop information.
- Return only the translation: no quotes, no notes, no explanations.

Example
Source: 这款是[G9]前网[G8][G7]，[T0]，[G6]，下周一到货。
{target}: {example}

Tone baseline: {tone}"""

# 语序例子必须用目标语言写，否则模型会把例子里的词混进译文。
_ORDER_EXAMPLES = {
    "en": (
        "This model has a [G9] front lace with [G8] at the [G7], "
        "size [T0], made of [G6], and arrives next Monday."
    ),
    "es": (
        "Este modelo tiene malla frontal de [G9] con [G8] en la [G7], "
        "talla [T0], hecho de [G6], y llega el próximo lunes."
    ),
    "de": (
        "Dieses Modell hat ein [G9]-Vordernetz mit [G8] im [G7], "
        "Größe [T0], aus [G6], und kommt nächsten Montag an."
    ),
}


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

        example = _ORDER_EXAMPLES.get(request.target_language, _ORDER_EXAMPLES["en"])
        system = SYSTEM_PROMPT.format(target=target, example=example, tone=tone)
        note = _LANGUAGE_NOTES.get(request.target_language)
        if note:
            system += "\n\n" + note
        terms = [t for t in request.glossary_terms if t.get("translation")]
        if terms:
            lines = "\n".join(
                "- {source} => {translation}  ({kind})".format(
                    source=t.get("source"),
                    translation=t.get("translation"),
                    kind="code" if is_fixed(str(t.get("translation") or "")) else "noun",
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

