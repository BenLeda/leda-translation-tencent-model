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
# 术语库里存的是词典形，塞进句子必须按目标语言改形态。这些是审出来的
# 高频错法，逐条写死比让模型自由发挥可靠。
_LANGUAGE_NOTES = {
    "de": (
        "German grammar:\n"
        "- An approved value that starts with an adjective is a dictionary form. "
        "Lowercase that adjective and give it the ending the article and case "
        "require: der freie Scheitel, für den tiefen Scheitel, "
        "aus hitzebeständiger Faser, diese eingenähte Tresse. Keep the words of "
        "that value as they are: change only the ending and the capitalisation, "
        "never reword it.\n"
        "- A compound noun takes the gender of its last element: "
        "das After-Sales-Protokoll, die Haarpflege.\n"
        "- After \"bei den anderen\" the noun is plural dative: "
        "bei den anderen Farben.\n"
        "- Subject and verb agree: die Mindestbestellmenge ist 200 Stück."
    ),
    "es": (
        "Spanish grammar:\n"
        "- Never put the object in front of the verb: write \"Ahora tenemos esta "
        "cortina en stock\", never \"Esta cortina ahora tenemos stock\".\n"
        "- Write a unit once: \"20 piezas\", never \"20 piezas unidades\".\n"
        "- \"the X you reported\" is \"el X que nos comentó\", never \"el X de sus "
        "comentarios\".\n"
        "- Determiner, noun and adjective agree in number and gender: "
        "los demás colores, el frontal de encaje."
    ),
    "en": (
        "English:\n"
        "- Minimum order: \"starting at 100 pieces of <product>\" or \"MOQ 100 "
        "pieces\". Never put the product between \"starting at\" and the "
        "quantity.\n"
        "- \"Custom-made\" is an adjective: custom-made wigs, custom-made orders. "
        "Never use it as a noun.\n"
        "- Nationality adjectives are capitalised: Indian, Korean, Brazilian.\n"
        "- Write \"the X you reported\", not \"your feedback for the X has an issue\"."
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

{notes}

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

{tone_block}"""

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
        # 语气对齐已停用：调用方不显式传 tone 就不往 prompt 里写 Tone baseline，
        # _TONE_RULES 保留，以后要重新启用时把 tone 传进来即可。
        tone_rules = _TONE_RULES.get(request.tone or "")
        tone_block = f"Tone baseline: {tone_rules}" if tone_rules else ""

        example = _ORDER_EXAMPLES.get(request.target_language, _ORDER_EXAMPLES["en"])
        note = _LANGUAGE_NOTES.get(request.target_language, "")
        system = SYSTEM_PROMPT.format(
            target=target, example=example, tone_block=tone_block, notes=note
        )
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

