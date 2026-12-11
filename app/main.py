from __future__ import annotations

import hmac
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse

from app.aliyun_mt import AliyunMTProvider
from app.compare_service import LANGUAGES, CompareService
from app.config import settings
from app.glossary_service import GlossaryService
from app.hunyuan_provider import HUNYUAN_BASE_URL, HunyuanTranslationProvider
from app.language_detector import LanguageDetector
from app.llm_client import OpenAICompatibleChatClient, build_chat_client
from app.polish_agent import PolishAgent
from app.protected_entities import load_protected_names
from app.review_agent import ReviewAgent
from app.schemas import CompareRequest, HealthResponse, TranslateRequest, TranslateResponse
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


def _build_compare_service() -> CompareService:
    """对照页固定同时接两条链路，和 TRANSLATION_PROVIDER 选哪条无关。"""

    aliyun_provider = None
    if settings.aliyun_access_key_id and settings.aliyun_access_key_secret:
        aliyun_provider = AliyunMTProvider(
            access_key_id=settings.aliyun_access_key_id,
            access_key_secret=settings.aliyun_access_key_secret,
            endpoint=settings.aliyun_mt_endpoint,
            scene=settings.aliyun_mt_scene,
            timeout_seconds=settings.translation_timeout_seconds,
        )

    hunyuan_provider = None
    if settings.translation_api_key:
        hunyuan_provider = HunyuanTranslationProvider(
            api_url=settings.translation_api_url or HUNYUAN_BASE_URL,
            api_key=settings.translation_api_key,
            model=settings.translation_model or "hy-mt3-pro",
            timeout_seconds=settings.translation_timeout_seconds,
        )

    # 润色走单独的网关：TRANSLATION_* 那组凭据属于腾讯 Hy-MT，不能共用。
    # 默认关闭：业务确认客服不会刻意措辞，润色反而会加上本人没说的话。
    # 要开就同时设 POLISH_ENABLED=1 和 POLISH_API_KEY。
    compare_polish = PolishAgent(None, enabled=False)
    if settings.polish_enabled and settings.polish_api_key:
        compare_polish = PolishAgent(
            OpenAICompatibleChatClient(
                api_url=settings.polish_api_url or "https://router.requesty.ai/v1",
                api_key=settings.polish_api_key,
                model=settings.polish_model,
                timeout_seconds=settings.polish_timeout_seconds,
                error_prefix="polish",
                reasoning_effort=settings.polish_reasoning_effort,
            ),
            enabled=True,
            timeout_seconds=settings.polish_timeout_seconds,
            max_chars=settings.polish_max_chars,
            max_growth=settings.polish_max_growth,
            min_chars=settings.polish_min_chars,
            cache_size=settings.polish_cache_size,
        )

    return CompareService(
        glossary_service,
        aliyun_provider,
        hunyuan_provider,
        compare_polish,
        review_agent,
        load_protected_names(settings.protected_entities_path),
    )


compare_service = _build_compare_service()
DEMO_PAGE = Path(__file__).resolve().parent / "static" / "compare.html"
DEMO_MAX_CHARS = 1500
DEMO_HOURLY_LIMIT = 60
_demo_hits: dict[str, list[float]] = {}


def _demo_allowed(caller_ip: str) -> bool:
    now = time.time()
    window = [hit for hit in _demo_hits.get(caller_ip, []) if now - hit < 3600]
    if len(window) >= DEMO_HOURLY_LIMIT:
        _demo_hits[caller_ip] = window
        return False
    window.append(now)
    _demo_hits[caller_ip] = window
    return True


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


@app.get("/", include_in_schema=False)
async def demo_page() -> HTMLResponse:
    """对外只有这一个页面：输入一句话，两条链路的译文并排给出。"""
    return HTMLResponse(DEMO_PAGE.read_text(encoding="utf-8"))


@app.get("/v1/compare/languages", include_in_schema=False)
async def compare_languages() -> dict:
    return {"languages": LANGUAGES}


@app.get("/v1/compare/auth", dependencies=[Depends(require_api_key)])
async def compare_auth() -> dict:
    """页面拿来校验口令对不对，只回一句话，不调用任何模型。"""
    return {"ok": True}


@app.post("/v1/compare", dependencies=[Depends(require_api_key)])
async def compare_translate(payload: CompareRequest, request: Request) -> JSONResponse:
    # 口令归 require_api_key 管，这里只管语种和频率。
    if payload.source_language != "auto" and payload.source_language not in LANGUAGES:
        raise TranslationServiceError("unsupported_language", "不支持的源语言。", 422)
    if payload.target_language not in LANGUAGES:
        raise TranslationServiceError("unsupported_language", "不支持的目标语言。", 422)
    if payload.source_language == payload.target_language:
        raise TranslationServiceError("same_language", "源语言和目标语言不能相同。", 422)
    if payload.source_language == "auto":
        detected = LanguageDetector().detect(payload.text)
        if detected.language not in LANGUAGES:
            message = (
                "无法可靠识别这段话的语种，请手动选择源语言。"
                if detected.language == "unknown"
                else "目前只维护中文、英语、西语三套术语库，其他语种先不开放。"
            )
            raise TranslationServiceError("language_not_supported", message, 422)
    caller_ip = request.client.host if request.client else "unknown"
    if not _demo_allowed(caller_ip):
        raise TranslationServiceError(
            "demo_rate_limited", "试用次数已达上限，请一小时后再试。", 429
        )
    result = await compare_service.compare(
        payload.text, payload.source_language, payload.target_language, payload.tone
    )
    result["readiness"] = compare_service.readiness()
    result["polish_ready"] = compare_service.polish_ready
    return JSONResponse(content=result)

