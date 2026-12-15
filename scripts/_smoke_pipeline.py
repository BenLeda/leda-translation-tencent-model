"""Throwaway smoke run: full pipeline against whatever gateway .env points at."""
import asyncio
import json
import time

from app.config import settings
from app.glossary_service import GlossaryService
from app.llm_client import build_chat_client
from app.polish_agent import PolishAgent
from app.review_agent import ReviewAgent
from app.translation_provider import build_translation_provider
from app.translation_service import TranslationService


CASES = [
    (
        "sales-quote",
        "这款13x4的网帽我们有现货，今天下单今天可以发出，运费另算。",
        "zh-CN",
        "en",
        "sales",
    ),
    (
        "complaint",
        "抱歉，这批货的发网确实偏紧，我们可以给你补发两顶，你看行吗？",
        "zh-CN",
        "en",
        "maintenance",
    ),
    (
        "inbound",
        "Do you have 13x4 HD lace in stock? How much for 20 pieces?",
        "en",
        "zh-CN",
        "sales",
    ),
]


async def main() -> None:
    polish = PolishAgent(
        build_chat_client(
            settings, model=settings.polish_model, error_prefix="polish"
        ),
        enabled=settings.polish_enabled,
        timeout_seconds=settings.polish_timeout_seconds,
        max_chars=settings.polish_max_chars,
        max_growth=settings.polish_max_growth,
    )
    service = TranslationService(
        GlossaryService(settings.glossary_path),
        settings.language_confidence_threshold,
        build_translation_provider(settings),
        polish=polish,
        reviewer=ReviewAgent(),
    )
    print(
        "provider:",
        settings.translation_provider,
        settings.translation_api_url,
        settings.translation_model,
    )
    for name, text, src, tgt, scene in CASES:
        started = time.perf_counter()
        try:
            result = await service.translate(text, src, tgt, scene=scene)
        except Exception as exc:  # noqa: BLE001 - smoke run prints everything
            print(name, "ERROR", type(exc).__name__, exc)
            continue
        elapsed = int((time.perf_counter() - started) * 1000)
        print(
            json.dumps(
                {
                    "case": name,
                    "ms": elapsed,
                    "translation": result.translation,
                    "tone": result.tone,
                    "polish_applied": result.polish_applied,
                    "needs_human": result.needs_human,
                    "warnings": result.warnings,
                    "review": result.review,
                },
                ensure_ascii=False,
                indent=1,
            )
        )


asyncio.run(main())
