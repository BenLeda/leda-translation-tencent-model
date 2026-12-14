"""对照页的后端：同一句话同时走两条链路，结果并排返回。

A 阿里云：机翻 -> 术语占位符还原 -> 润色模型（两次调用）
B 腾讯：Hy-MT 一次出译文，语气和术语都写在 prompt 里（一次调用）
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import asdict, dataclass, field

from app.glossary_service import GlossaryService
from app.llm_client import read_usage, reset_usage
from app.review_agent import ReviewAgent
from app.translation_provider import TranslationProvider
from app.translation_service import TranslationService, TranslationServiceError
from app.language_catalog import available_languages

# 对照页是给人看的，宁可早报错也别让人干等。
ARM_TIMEOUT_SECONDS = 25.0

# 成本口径：阿里通用版 ¥58/百万字符；腾讯 Hy-MT3 输入 ¥0.5、输出 ¥2 每百万 token。
ALIYUN_CNY_PER_CHAR = 58 / 1_000_000
TENCENT_CNY_PER_TOKEN = (0.5 / 1_000_000, 2.0 / 1_000_000)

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
    review_passed: bool = True
    review_issues: int = 0
    detected_language: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    cost_cny: float = 0.0
    terms: list[dict] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


class CompareService:
    def __init__(
        self,
        glossary: GlossaryService,
        aliyun_provider: TranslationProvider | None,
        hunyuan_provider: TranslationProvider | None,
        reviewer: ReviewAgent,
        protected_names: list[str] | None = None,
    ):
        # 语种清单跟着术语库走，不跟着模型走：Hy-MT 能翻 30 多种，但词库里有多少列
        # 就只开多少语种，否则就是在给客户看裸翻。加列即加语种，不用改这里。
        self.languages: dict[str, str] = available_languages(glossary.entries)
        self._services = {
            "aliyun": TranslationService(
                glossary,
                0.80,
                aliyun_provider,
                reviewer=reviewer,
                protected_names=protected_names,
            ),
            # 腾讯这条没有第二段润色，语气由 provider 的 prompt 负责。
            "tencent": TranslationService(
                glossary,
                0.80,
                hunyuan_provider,
                reviewer=reviewer,
                protected_names=protected_names,
            ),
        }
        # 页面只跑这一条：配了混元就是混元，没配才退回阿里。
        self.primary_arm = "tencent" if hunyuan_provider is not None else "aliyun"

    def readiness(self) -> dict[str, bool]:
        return {name: service.provider_ready for name, service in self._services.items()}

    async def translate_one(
        self,
        text: str,
        source_language: str,
        target_language: str,
        tone: str | None = None,
    ) -> ArmResult:
        """只跑生产链路一条，页面用这个，不陪着对照链路付钱和等待。"""
        return await self._run(
            self.primary_arm,
            self._services[self.primary_arm],
            text,
            source_language,
            target_language,
            tone or infer_tone(text),
        )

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
        # 每个任务自己的用量计数器，先清零，跑完读回来算钱。
        reset_usage()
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
        usage = read_usage()
        return ArmResult(
            arm,
            True,
            result.translation,
            elapsed(),
            review_passed=bool((result.review or {}).get("passed", True)),
            review_issues=len((result.review or {}).get("issues") or []),
            detected_language=result.detected_language,
            tokens_in=usage["in"],
            tokens_out=usage["out"],
            cost_cny=round(self._cost(arm, len(text), usage), 6),
            terms=result.glossary_terms,
        )

    @staticmethod
    def _cost(arm: str, source_chars: int, usage: dict) -> float:
        if arm == "aliyun":
            return source_chars * ALIYUN_CNY_PER_CHAR
        return (
            usage["in"] * TENCENT_CNY_PER_TOKEN[0]
            + usage["out"] * TENCENT_CNY_PER_TOKEN[1]
        )
