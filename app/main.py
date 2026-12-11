from __future__ import annotations

import hmac
import uuid
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.config import settings
from app.glossary_service import GlossaryService
from app.llm_client import build_chat_client
from app.polish_agent import PolishAgent
from app.protected_entities import load_protected_names
from app.review_agent import ReviewAgent
from app.schemas import HealthResponse, TranslateRequest, TranslateResponse
from app.translation_service import TranslationService, TranslationServiceError
from app.translation_provider import build_translation_provider


glossary_service = GlossaryService(settings.glossary_path)
# 兜底防止超大请求体占满内存；正常上限仍由 MAX_TEXT_LENGTH 控制。
MAX_BODY_BYTES = 1_000_000
polish_agent = PolishAgent(
    build_chat_client(
        settings,
        model=settings.polish_model,
        error_prefix="polish",
        reasoning_effort=settings.polish_reasoning_effort,
    ),
    enabled=settings.polish_enabled,
    timeout_seconds=settings.polish_timeout_seconds,
    max_chars=settings.polish_max_chars,
    max_growth=settings.polish_max_growth,
    min_chars=settings.polish_min_chars,
    cache_size=settings.polish_cache_size,
)
review_agent = ReviewAgent(
    enabled=settings.review_enabled,
    length_min=settings.review_length_min,
    length_max=settings.review_length_max,
)
translation_service = TranslationService(
    glossary_service,
    settings.language_confidence_threshold,
    build_translation_provider(settings),
    polish=polish_agent,
    reviewer=review_agent,
    protected_names=load_protected_names(settings.protected_entities_path),
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    glossary_service.reload()
    yield


app = FastAPI(
    title="Wig Translation API",
    version="0.1.0",
    description="Stateless Chinese-English-Spanish translation API for wig export agents.",
    lifespan=lifespan,
)


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    request.state.request_id = request_id
    content_length = request.headers.get("content-length", "")
    if content_length.isdigit() and int(content_length) > MAX_BODY_BYTES:
        return JSONResponse(
            status_code=413,
            content={
                "error": {
                    "code": "request_too_large",
                    "message": "请求体超过 1 MB 限制。",
                    "request_id": request_id,
                }
            },
        )
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


def _presented_key(
    x_api_key: str | None, authorization: str | None
) -> str:
    if x_api_key and x_api_key.strip():
        return x_api_key.strip()
    if authorization:
        scheme, _, token = authorization.partition(" ")
        if scheme.casefold() == "bearer" and token.strip():
            return token.strip()
    return ""


async def require_api_key(
    request: Request,
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> None:
    keys = settings.api_keys
    if not keys:
        return
    presented = _presented_key(x_api_key, authorization)
    if not presented:
        raise TranslationServiceError(
            "missing_api_key",
            "缺少 API Key，请在 X-API-Key 请求头中携带。",
            401,
        )
    for caller, key in keys.items():
        if hmac.compare_digest(presented, key):
            request.state.caller = caller
            return
    raise TranslationServiceError("invalid_api_key", "API Key 无效。", 401)


@app.exception_handler(TranslationServiceError)
async def translation_error_handler(request: Request, exc: TranslationServiceError):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": exc.code,
                "message": exc.message,
                "request_id": getattr(request.state, "request_id", None),
            }
        },
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, _: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "invalid_request",
                "message": "请求参数无效，请检查文本和语言代码。",
                "request_id": getattr(request.state, "request_id", None),
            }
        },
    )


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    glossary_ready = bool(glossary_service.entries)
    general_translation_ready = translation_service.provider_ready
    translation_ready = general_translation_ready or (
        settings.translation_provider == "glossary_only" and glossary_ready
    )
    return HealthResponse(
        status="ok" if glossary_ready and translation_ready else "degraded",
        glossary_entries=len(glossary_service.entries),
        glossary_ready=glossary_ready,
        translation_provider=settings.translation_provider,
        general_translation_ready=general_translation_ready,
        translation_ready=translation_ready,
        polish_enabled=settings.polish_enabled,
        polish_ready=translation_service.polish_ready,
        review_enabled=translation_service.review_enabled,
    )


@app.post(
    "/v1/translate",
    response_model=TranslateResponse,
    dependencies=[Depends(require_api_key)],
)
@app.post(
    "/v1/agent/translate",
    response_model=TranslateResponse,
    dependencies=[Depends(require_api_key)],
)
async def translate(payload: TranslateRequest) -> TranslateResponse:
    if len(payload.text) > settings.max_text_length:
        raise TranslationServiceError("text_too_long", "文本超过长度限制。", 413)
    result = await translation_service.translate(
        payload.text,
        payload.source_language,
        payload.target_language,
        tone=payload.tone,
        scene=payload.scene,
    )
    return TranslateResponse(
        translation=result.translation,
        detected_language=result.detected_language,
        language_confidence=result.language_confidence,
        target_language=payload.target_language,
        glossary_terms=result.glossary_terms,
        warnings=result.warnings,
        tone=result.tone,
        polish_applied=result.polish_applied,
        needs_human=result.needs_human,
        review=result.review,
    )

