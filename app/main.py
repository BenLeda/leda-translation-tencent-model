from __future__ import annotations

import hmac
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Body, Depends, FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse

from app.aliyun_mt import AliyunMTProvider
from app.assistant_agent import AssistantAgent
from app.assistant_service import AssistantService
from app.communication_agent import CommunicationAgent
from app.communication_service import CommunicationService
from app.compare_service import CompareService
from app.config import settings
from app.feedback_store import FeedbackStore
from app.glossary_service import GlossaryService
from app.hunyuan_provider import HUNYUAN_BASE_URL, HunyuanTranslationProvider
from app.language_detector import LanguageDetector
from app.llm_client import (
    OpenAICompatibleChatClient,
    build_chat_client,
    read_usage,
    reset_usage,
)
from app.polish_agent import PolishAgent
from app.protected_entities import load_protected_names
from app.review_agent import ReviewAgent
from app.schemas import (
    AssistantRequest,
    AssistantResponse,
    CommunicateRequest,
    CommunicateResponse,
    CompareRequest,
    FeedbackRequest,
    HealthResponse,
    SentRequest,
    TranslateRequest,
    TranslateResponse,
    WhatsAppContextResponse,
)
from app.translation_service import TranslationService, TranslationServiceError
from app.translation_provider import build_translation_provider
from app.whatsapp_context import (
    WhatsAppContextService,
    WhatsAppContextStore,
    WhatsAppHistoryClient,
    WhatsAppPayloadError,
)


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
communication_agent = CommunicationAgent(
    OpenAICompatibleChatClient(
        api_url=settings.communication_api_url,
        api_key=settings.communication_api_key,
        model=settings.communication_model,
        timeout_seconds=settings.communication_timeout_seconds,
        temperature=settings.communication_temperature,
        error_prefix="communication",
        reasoning_effort=settings.communication_reasoning_effort,
    ),
    timeout_seconds=settings.communication_timeout_seconds,
    temperature=settings.communication_temperature,
)
communication_service = CommunicationService(
    communication_agent, translation_service, glossary_service
)
assistant_agent = AssistantAgent(
    OpenAICompatibleChatClient(
        api_url=settings.assistant_api_url,
        api_key=settings.assistant_api_key,
        model=settings.assistant_model,
        timeout_seconds=settings.assistant_timeout_seconds,
        temperature=settings.assistant_temperature,
        error_prefix="assistant",
        reasoning_effort=settings.assistant_reasoning_effort,
    ),
    timeout_seconds=settings.assistant_timeout_seconds,
    temperature=settings.assistant_temperature,
)
assistant_service = AssistantService(assistant_agent)
feedback_store = FeedbackStore(settings.feedback_db_path)
whatsapp_context_store = WhatsAppContextStore(
    settings.whatsapp_context_db_path,
    retention_days=settings.whatsapp_context_retention_days,
    max_messages_per_chat=settings.whatsapp_context_max_messages,
)


def _build_whatsapp_history_client() -> WhatsAppHistoryClient | None:
    if settings.whatsapp_provider not in {"waha", "evolution"}:
        return None
    if not settings.whatsapp_api_url or not settings.whatsapp_api_key:
        return None
    return WhatsAppHistoryClient(
        provider=settings.whatsapp_provider,
        api_url=settings.whatsapp_api_url,
        api_key=settings.whatsapp_api_key,
        instance=settings.whatsapp_instance,
    )


whatsapp_context_service = WhatsAppContextService(
    whatsapp_context_store,
    _build_whatsapp_history_client(),
    default_session=settings.whatsapp_instance,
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

    return CompareService(
        glossary_service,
        aliyun_provider,
        hunyuan_provider,
        review_agent,
        load_protected_names(settings.protected_entities_path),
    )


compare_service = _build_compare_service()
DEMO_PAGE = Path(__file__).resolve().parent / "static" / "index.html"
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


async def require_feedback_admin(request: Request) -> None:
    """反馈明细含原文和客户信息，只给管理员账号看。"""
    if not settings.api_keys:
        return
    caller = _caller(request)
    if caller not in settings.feedback_admin_callers:
        raise TranslationServiceError("forbidden", "当前 API Key 无权查看反馈明细。", 403)


async def require_whatsapp_webhook_token(
    x_webhook_token: str | None = Header(default=None),
) -> None:
    """Authenticate provider webhooks with a dedicated token, never an API key."""
    expected = settings.whatsapp_webhook_token
    if not expected:
        raise TranslationServiceError(
            "whatsapp_webhook_not_configured", "WhatsApp webhook 尚未配置。", 503
        )
    if not x_webhook_token or not hmac.compare_digest(x_webhook_token, expected):
        raise TranslationServiceError("invalid_webhook_token", "Webhook 口令无效。", 401)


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
        communication_provider_ready=communication_service.ready,
        communication_ready=communication_service.ready and translation_ready,
        assistant_provider_ready=assistant_agent.ready,
        assistant_ready=assistant_service.ready,
        whatsapp_context_ready=bool(whatsapp_context_service.history_client),
        whatsapp_history_provider=settings.whatsapp_provider,
    )


def _caller(request: Request) -> str:
    return str(getattr(request.state, "caller", "") or "")


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "") or uuid.uuid4())


def _estimate_cost_cny(tokens_in: int, tokens_out: int) -> float:
    """腾讯混元按 token 计费：输入 ¥0.5/百万、输出 ¥2/百万。"""
    if settings.translation_provider == "hunyuan":
        return round(tokens_in * 0.5 / 1_000_000 + tokens_out * 2.0 / 1_000_000, 6)
    return 0.0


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
async def translate(payload: TranslateRequest, request: Request) -> TranslateResponse:
    if len(payload.text) > settings.max_text_length:
        raise TranslationServiceError("text_too_long", "文本超过长度限制。", 413)
    started = time.perf_counter()
    reset_usage()
    result = await translation_service.translate(
        payload.text,
        payload.source_language,
        payload.target_language,
    )
    latency_ms = int((time.perf_counter() - started) * 1000)
    usage = read_usage()
    feedback_store.record_translation(
        request_id=_request_id(request),
        caller=_caller(request),
        endpoint=request.url.path,
        source_language=payload.source_language,
        target_language=payload.target_language,
        source_text=payload.text,
        translated_text=result.translation,
        detected_language=result.detected_language,
        glossary_terms=result.glossary_terms,
        warnings=result.warnings,
        review=result.review,
        needs_human=result.needs_human,
        model=settings.translation_model,
        latency_ms=latency_ms,
        cost_cny=_estimate_cost_cny(usage["in"], usage["out"]),
        tokens_in=usage["in"],
        tokens_out=usage["out"],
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


@app.post(
    "/v1/communicate",
    response_model=CommunicateResponse,
    dependencies=[Depends(require_api_key)],
)
async def communicate(
    payload: CommunicateRequest, request: Request
) -> CommunicateResponse:
    """沟通模式统一对话：回答/建议，或整理中文定稿后走 Hy 翻译与 review。"""
    started = time.perf_counter()
    reset_usage()
    outcome = await communication_service.communicate(payload)
    if outcome.status == "ready":
        latency_ms = int((time.perf_counter() - started) * 1000)
        usage = read_usage()
        feedback_store.record_translation(
            request_id=_request_id(request),
            caller=_caller(request),
            endpoint="/v1/communicate",
            source_language="zh-CN",
            target_language=payload.target_language,
            source_text=outcome.canonical_zh,
            translated_text=outcome.translation,
            detected_language="zh-CN",
            glossary_terms=outcome.glossary_terms,
            warnings=outcome.warnings,
            review=outcome.review,
            needs_human=outcome.needs_human,
            model=f"{settings.communication_model}+{settings.translation_model}",
            latency_ms=latency_ms,
            # 通用整理模型和 Hy 的 token 混在一次用量快照里，不能拿 Hy
            # 单价冒充总花费；先只保存原始 token 数，成本另接价目后再算。
            cost_cny=0.0,
            tokens_in=usage["in"],
            tokens_out=usage["out"],
        )
    return CommunicateResponse(
        status=outcome.status,
        questions=outcome.questions,
        canonical_zh=outcome.canonical_zh,
        translation=outcome.translation,
        answer=outcome.answer,
        target_language=outcome.target_language,
        glossary_terms=outcome.glossary_terms,
        warnings=outcome.warnings,
        needs_human=outcome.needs_human,
        review=outcome.review,
    )


@app.post(
    "/v1/assistant",
    response_model=AssistantResponse,
    dependencies=[Depends(require_api_key)],
)
async def assistant(payload: AssistantRequest) -> AssistantResponse:
    """回答业务人员关于当前聊天的问题；不自动改写，也不调用翻译链路。

    对话内容与上下文只用于本次模型请求，不写入反馈库或翻译日志。
    """
    reply = await assistant_service.reply(payload)
    return AssistantResponse(reply=reply)


@app.get("/", include_in_schema=False)
async def demo_page() -> HTMLResponse:
    """对外只有这一个页面：输入一句话，出译文、耗时、花费和 review。"""
    return HTMLResponse(DEMO_PAGE.read_text(encoding="utf-8"))


@app.get("/v1/compare/languages", include_in_schema=False)
async def compare_languages() -> dict:
    return {"languages": compare_service.languages}


@app.get("/v1/compare/auth", dependencies=[Depends(require_api_key)])
async def compare_auth() -> dict:
    """页面拿来校验口令对不对，只回一句话，不调用任何模型。"""
    return {"ok": True}


def _check_demo_request(payload: CompareRequest, request: Request) -> None:
    """口令归 require_api_key 管，这里只管语种和频率。"""
    languages = compare_service.languages
    if payload.source_language != "auto" and payload.source_language not in languages:
        raise TranslationServiceError("unsupported_language", "不支持的源语言。", 422)
    if payload.target_language not in languages:
        raise TranslationServiceError("unsupported_language", "不支持的目标语言。", 422)
    if payload.source_language == payload.target_language:
        raise TranslationServiceError("same_language", "源语言和目标语言不能相同。", 422)
    if payload.source_language == "auto":
        detected = LanguageDetector().detect(payload.text)
        if detected.language not in languages:
            message = (
                "无法可靠识别这段话的语种，请手动选择源语言。"
                if detected.language == "unknown"
                else "这个语种还没有术语库，先不开放；请手动选择源语言。"
            )
            raise TranslationServiceError("language_not_supported", message, 422)
    caller_ip = request.client.host if request.client else "unknown"
    if not _demo_allowed(caller_ip):
        raise TranslationServiceError(
            "demo_rate_limited", "试用次数已达上限，请一小时后再试。", 429
        )


@app.post("/v1/quick", dependencies=[Depends(require_api_key)])
async def quick_translate(payload: CompareRequest, request: Request) -> JSONResponse:
    """页面用：只跑生产链路一条，返回译文、耗时、花费、命中的术语和 review。"""
    _check_demo_request(payload, request)
    result = await compare_service.translate_one(
        payload.text, payload.source_language, payload.target_language
    )
    feedback_store.record_translation(
        request_id=_request_id(request),
        caller=_caller(request),
        endpoint="/v1/quick",
        source_language=payload.source_language,
        target_language=payload.target_language,
        source_text=payload.text,
        translated_text=result.text,
        detected_language=result.detected_language,
        glossary_terms=result.terms,
        review_passed=result.review_passed,
        review_issues=result.review_issues,
        needs_human=not result.review_passed,
        model=settings.translation_model,
        latency_ms=result.latency_ms,
        cost_cny=result.cost_cny,
        tokens_in=result.tokens_in,
        tokens_out=result.tokens_out,
    )
    return JSONResponse(content=result.as_dict())


@app.post("/v1/feedback", dependencies=[Depends(require_api_key)])
async def submit_feedback(payload: FeedbackRequest, request: Request) -> dict:
    """运营在扩展里点的 👍/👎 与原因标签。"""
    feedback_store.record_feedback(
        request_id=payload.request_id,
        verdict=payload.verdict,
        reasons=payload.reasons,
        comment=payload.comment,
        corrected_text=payload.corrected_text,
        caller=_caller(request),
        diagnostic=(
            payload.diagnostic.model_dump()
            if payload.diagnostic is not None
            else None
        ),
    )
    return {"ok": True, "request_id": payload.request_id}


@app.post("/v1/sent", dependencies=[Depends(require_api_key)])
async def submit_sent(payload: SentRequest, request: Request) -> dict:
    """扩展从聊天窗口抓到的实际发送文本，和模型输出比对是否被改过。"""
    outcome = feedback_store.record_sent(
        request_id=payload.request_id,
        sent_text=payload.sent_text,
        caller=_caller(request),
    )
    return {"ok": True, **outcome}


@app.get(
    "/v1/feedback/stats",
    dependencies=[Depends(require_api_key), Depends(require_feedback_admin)],
)
async def feedback_stats(days: int = 7) -> dict:
    return feedback_store.stats(days)


@app.get(
    "/v1/feedback/items",
    dependencies=[Depends(require_api_key), Depends(require_feedback_admin)],
)
async def feedback_items(
    limit: int = 50,
    verdict: str | None = None,
    only_edited: bool = False,
) -> dict:
    if verdict not in (None, "", "good", "bad"):
        raise TranslationServiceError("invalid_request", "verdict 只能是 good 或 bad。", 422)
    items = feedback_store.recent(
        limit=limit, verdict=verdict or None, only_edited=only_edited
    )
    return {"items": items, "count": len(items)}


@app.post(
    "/v1/whatsapp/webhook",
    dependencies=[Depends(require_whatsapp_webhook_token)],
)
async def whatsapp_webhook(
    payload: dict[str, Any] = Body(...),
) -> dict[str, Any]:
    """Receive WAHA / Evolution message events and retain only recent context.

    The payload is not logged. Non-message events are acknowledged with
    ``accepted=0`` so providers do not retry them.
    """
    try:
        accepted = whatsapp_context_service.ingest_webhook(payload)
    except WhatsAppPayloadError as exc:
        raise TranslationServiceError("invalid_whatsapp_payload", str(exc), 422) from exc
    return {"ok": True, "accepted": accepted}


@app.get(
    "/v1/whatsapp/context",
    response_model=WhatsAppContextResponse,
    dependencies=[Depends(require_api_key)],
)
async def whatsapp_context(
    chat_id: str,
    session: str | None = None,
    limit: int = 100,
    refresh: bool = True,
) -> WhatsAppContextResponse:
    try:
        result = await whatsapp_context_service.context(
            chat_id=chat_id,
            session=session,
            limit=limit,
            refresh=refresh,
        )
    except WhatsAppPayloadError as exc:
        raise TranslationServiceError("invalid_whatsapp_chat_id", str(exc), 422) from exc
    if not result["messages"]:
        raise TranslationServiceError(
            "whatsapp_context_unavailable",
            "没有读到该聊天的 WhatsApp 上下文。",
            404,
        )
    return WhatsAppContextResponse(**result)


@app.post("/v1/compare", dependencies=[Depends(require_api_key)])
async def compare_translate(payload: CompareRequest, request: Request) -> JSONResponse:
    _check_demo_request(payload, request)
    result = await compare_service.compare(
        payload.text, payload.source_language, payload.target_language
    )
    result["readiness"] = compare_service.readiness()
    return JSONResponse(content=result)

