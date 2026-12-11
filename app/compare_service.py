"""对照页的后端：同一句话同时走两条链路，结果并排返回。

A 阿里云：机翻 -> 术语占位符还原 -> 润色模型（两次调用）
B 腾讯：Hy-MT 一次出译文，语气和术语都写在 prompt 里（一次调用）
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import asdict, dataclass, field

from app.glossary_service import GlossaryService
from app.polish_agent import PolishAgent
from app.review_agent import ReviewAgent
from app.translation_provider import TranslationProvider
from app.translation_service import TranslationService, TranslationServiceError

# 对照页是给人看的，宁可早报错也别让人干等。
ARM_TIMEOUT_SECONDS = 25.0

# 页面下拉框和后端校验共用这一份清单，避免前端能选、后端却报不支持。
LANGUAGES: dict[str, str] = {
    "zh-CN": "中文（简体）",
    "zh-TW": "中文（繁體）",
    "en": "English",
    "es": "Español",
    "pt": "Português",
    "fr": "Français",
    "de": "Deutsch",
    "it": "Italiano",
    "ru": "Русский",
    "ja": "日本語",
    "ko": "한국어",
    "ar": "العربية",
    "tr": "Türkçe",
    "vi": "Tiếng Việt",
    "th": "ไทย",
    "id": "Bahasa Indonesia",
    "ms": "Bahasa Melayu",
    "nl": "Nederlands",
    "pl": "Polski",
}

# 语气不该让人选：客服打那句话的时候，心里想的是「我在道歉」还是「我在报价」，
# 文字里本来就有信号。这里只做粗判，判不准就按常规商务。
_APOLOGETIC_MARKERS = (
    "抱歉", "对不起", "不好意思", "道歉", "延误", "延迟", "退款", "退货",
    "投诉", "破损", "损坏", "漏发", "错发", "缺货", "补发", "色差",
    "sorry", "apolog", "refund", "delay", "damaged", "broken", "wrong item",
    "missing", "compensat", "disculpa", "perdón", "perdon", "lamentamos",
    "retraso", "reembolso", "dañado", "faltante",
)
_DIRECT_MARKERS = (
    "单价", "报价", "价格", "多少钱", "库存", "现货", "起订量", "交期",
    "工期", "折扣", "运费",
    "price", "quote", "quotation", "stock", "moq", "lead time", "discount",
    "shipping cost", "how much",
    "precio", "cotización", "cotizacion", "descuento", "envío", "envio",
)


def infer_tone(text: str) -> str:
    """按文本内容猜语气，判不出来就按常规商务。"""
    lowered = text.casefold()
    if any(marker in lowered for marker in _APOLOGETIC_MARKERS):
        return "apologetic"
    if any(marker in lowered for marker in _DIRECT_MARKERS):
        return "direct"
    return "neutral-business"


@dataclass(frozen=True)
class ArmResult:
    arm: str
    ok: bool
    text: str
    latency_ms: int
    error: str = ""
    polished: bool = False
    detected_language: str = ""
    terms: list[dict] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


class CompareService:
    def __init__(
        self,
        glossary: GlossaryService,
        aliyun_provider: TranslationProvider | None,
        hunyuan_provider: TranslationProvider | None,
        polish: PolishAgent,
        reviewer: ReviewAgent,
        protected_names: list[str] | None = None,
    ):
        self._services = {
            "aliyun": TranslationService(
                glossary,
                0.80,
                aliyun_provider,
                polish=polish,
                reviewer=reviewer,
                protected_names=protected_names,
            ),
            # 腾讯这条没有第二段润色，语气由 provider 的 prompt 负责。
            "tencent": TranslationService(
                glossary,
                0.80,
                hunyuan_provider,
                polish=PolishAgent(None, enabled=False),
                reviewer=reviewer,
                protected_names=protected_names,
            ),
        }

    def readiness(self) -> dict[str, bool]:
        return {name: service.provider_ready for name, service in self._services.items()}

    @property
    def polish_ready(self) -> bool:
        return self._services["aliyun"].polish_ready

    async def compare(
        self,
        text: str,
        source_language: str,
        target_language: str,
        tone: str | None = None,
    ) -> dict:
        # 页面不传语气时按原文自动判断，两条链路用同一个判断结果，对比才公平。
        resolved_tone = tone or infer_tone(text)
        results = await asyncio.gather(
            *(self._run(name, service, text, source_language, target_language, resolved_tone)
              for name, service in self._services.items())
        )
        detected = next(
            (result.detected_language for result in results if result.detected_language),
            "",
        )
        return {
            "arms": [result.as_dict() for result in results],
            "detected_language": detected,
            "tone": resolved_tone,
        }

    async def _run(
        self,
        arm: str,
        service: TranslationService,
        text: str,
        source_language: str,
        target_language: str,
        tone: str | None,
    ) -> ArmResult:
        started = time.perf_counter()

        def elapsed() -> int:
            return int((time.perf_counter() - started) * 1000)

        if not service.provider_ready:
            return ArmResult(arm, False, "", elapsed(), "这条链路还没配好接口凭据。")
        try:
            result = await asyncio.wait_for(
                service.translate(text, source_language, target_language, tone=tone),
                timeout=ARM_TIMEOUT_SECONDS,
            )
        except asyncio.TimeoutError:
            return ArmResult(arm, False, "", elapsed(), "超过 25 秒没有返回，已放弃。")
        except TranslationServiceError as exc:
            return ArmResult(arm, False, "", elapsed(), exc.message)
        except Exception:  # noqa: BLE001 - 页面只展示一句人话
            return ArmResult(arm, False, "", elapsed(), "翻译失败，请稍后重试。")
        return ArmResult(
            arm,
            True,
            result.translation,
            elapsed(),
            polished=result.polish_applied,
            detected_language=result.detected_language,
            terms=result.glossary_terms,
        )
