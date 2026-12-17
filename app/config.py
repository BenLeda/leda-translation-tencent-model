from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _load_local_env() -> None:
    """Load the project's .env file without overriding real process variables."""
    if os.getenv("SKIP_DOTENV", "").casefold() in {"1", "true", "yes"}:
        return

    env_path = Path(os.getenv("ENV_FILE", str(PROJECT_ROOT / ".env")))
    if not env_path.is_absolute():
        env_path = PROJECT_ROOT / env_path
    if env_path.is_file():
        load_dotenv(env_path, override=False)


_load_local_env()


def _as_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        return default


def _as_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def _as_optional_float(name: str) -> float | None:
    raw = os.getenv(name, "").strip()
    if not raw:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def _as_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name, "").strip().casefold()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "on"}


def _parse_api_keys() -> dict[str, str]:
    """Map caller name to key.

    API_KEYS holds one `name:key` pair per caller, so one integration can be
    revoked without disturbing the rest. API_KEY stays supported as a single
    unnamed key for older deployments.
    """
    pairs: dict[str, str] = {}
    for item in re.split(r"[,\n;]", os.getenv("API_KEYS", "")):
        item = item.strip()
        if not item:
            continue
        name, _, key = item.partition(":")
        name, key = name.strip(), key.strip()
        if not name or not key:
            continue
        pairs[name] = key
    single = os.getenv("API_KEY", "").strip()
    if single:
        pairs.setdefault("default", single)
    return pairs


def _parse_feedback_admins() -> frozenset[str]:
    raw = os.getenv("FEEDBACK_ADMIN_CALLERS", "ben,admin")
    return frozenset(item.strip() for item in re.split(r"[,;\n]", raw) if item.strip())


@dataclass(frozen=True)
class Settings:
    app_env: str = os.getenv("APP_ENV", "development")
    api_key: str = os.getenv("API_KEY", "").strip()
    api_keys: dict[str, str] = field(default_factory=_parse_api_keys)
    language_confidence_threshold: float = _as_float(
        "LANGUAGE_CONFIDENCE_THRESHOLD", 0.80
    )
    max_text_length: int = _as_int("MAX_TEXT_LENGTH", 10_000)
    translation_provider: str = os.getenv(
        "TRANSLATION_PROVIDER", "glossary_only"
    )
    translation_api_url: str = os.getenv("TRANSLATION_API_URL", "")
    translation_api_key: str = os.getenv("TRANSLATION_API_KEY", "")
    translation_model: str = os.getenv("TRANSLATION_MODEL", "")
    translation_timeout_seconds: float = _as_float(
        "TRANSLATION_TIMEOUT_SECONDS", 30.0
    )
    translation_temperature: float | None = _as_optional_float(
        "TRANSLATION_TEMPERATURE"
    )
    openrouter_site_url: str = os.getenv("OPENROUTER_SITE_URL", "")
    openrouter_app_name: str = os.getenv(
        "OPENROUTER_APP_NAME", "Wig Translation API"
    )
    # Aliyun machine translation (TranslateGeneral). Credentials live only in
    # .env / server secret store; they are never written to the repository.
    aliyun_access_key_id: str = os.getenv("ALIYUN_ACCESS_KEY_ID", "").strip()
    aliyun_access_key_secret: str = os.getenv("ALIYUN_ACCESS_KEY_SECRET", "").strip()
    aliyun_mt_endpoint: str = os.getenv(
        "ALIYUN_MT_ENDPOINT", "https://mt.aliyuncs.com/"
    )
    aliyun_mt_scene: str = os.getenv("ALIYUN_MT_SCENE", "general")
    glossary_path: Path = PROJECT_ROOT / os.getenv(
        "GLOSSARY_PATH", "resources/cleaned/glossary.json"
    )
    protected_entities_path: Path = PROJECT_ROOT / os.getenv(
        "PROTECTED_ENTITIES_PATH", "resources/protected_entities.json"
    )
    # Post-translation tone polish. Off by default: it costs one extra model
    # call, so it stays behind a switch until the glossary is stable.
    polish_enabled: bool = _as_bool("POLISH_ENABLED", False)
    # 同一个模型走 azure 直连区域比走网关上游快一倍（1.7s vs 3.4s）。
    polish_model: str = os.getenv("POLISH_MODEL", "azure/gpt-5.6-luna@eastus2")
    # Measured p50 through the gateway is ~2.5s, so a sub-second budget would
    # always fall back to the machine translation.
    polish_timeout_seconds: float = _as_float("POLISH_TIMEOUT_SECONDS", 3.5)
    polish_max_chars: int = _as_int("POLISH_MAX_CHARS", 200)
    # Apologetic rewrites legitimately run 40-50% longer than the machine
    # translation; anything past 1.6x points at invented content.
    polish_max_growth: float = _as_float("POLISH_MAX_GROWTH", 1.60)
    polish_reasoning_effort: str = os.getenv("POLISH_REASONING_EFFORT", "none")
    # 对照页要同时跑「机翻+润色」，润色模型走单独的网关，不能复用
    # TRANSLATION_*（那组是腾讯 Hy-MT 的凭据）。留空表示不启用润色。
    polish_api_url: str = os.getenv("POLISH_API_URL", "").strip()
    polish_api_key: str = os.getenv("POLISH_API_KEY", "").strip()
    # 沟通翻译整理模型只负责把销售要点和上下文整理成中文定稿，不负责翻译。
    # 与 Hy-MT 凭据分开；未单独配置时复用现有通用模型网关（POLISH_*）。
    communication_api_url: str = (
        os.getenv("COMMUNICATION_API_URL", "").strip()
        or os.getenv("POLISH_API_URL", "").strip()
    )
    communication_api_key: str = (
        os.getenv("COMMUNICATION_API_KEY", "").strip()
        or os.getenv("POLISH_API_KEY", "").strip()
    )
    communication_model: str = os.getenv(
        "COMMUNICATION_MODEL", "azure/gpt-5.6-luna@eastus2"
    ).strip()
    communication_timeout_seconds: float = _as_float(
        "COMMUNICATION_TIMEOUT_SECONDS", 12.0
    )
    communication_temperature: float | None = (
        _as_optional_float("COMMUNICATION_TEMPERATURE")
        if os.getenv("COMMUNICATION_TEMPERATURE", "").strip()
        else 0.2
    )
    communication_reasoning_effort: str = os.getenv(
        "COMMUNICATION_REASONING_EFFORT", "none"
    ).strip()
    # 兼容旧版插件的 /v1/assistant：可单独指向豆包/Codex 等模型网关；
    # 未单独配置时沿用沟通整理模型，不调用 Hy-MT 翻译。
    assistant_api_url: str = (
        os.getenv("ASSISTANT_API_URL", "").strip()
        or os.getenv("COMMUNICATION_API_URL", "").strip()
        or os.getenv("POLISH_API_URL", "").strip()
    )
    assistant_api_key: str = (
        os.getenv("ASSISTANT_API_KEY", "").strip()
        or os.getenv("COMMUNICATION_API_KEY", "").strip()
        or os.getenv("POLISH_API_KEY", "").strip()
    )
    assistant_model: str = (
        os.getenv("ASSISTANT_MODEL", "").strip()
        or os.getenv("COMMUNICATION_MODEL", "azure/gpt-5.6-luna@eastus2").strip()
    )
    assistant_timeout_seconds: float = _as_float(
        "ASSISTANT_TIMEOUT_SECONDS", communication_timeout_seconds
    )
    assistant_temperature: float | None = (
        _as_optional_float("ASSISTANT_TEMPERATURE")
        if os.getenv("ASSISTANT_TEMPERATURE", "").strip()
        else communication_temperature
    )
    assistant_reasoning_effort: str = os.getenv(
        "ASSISTANT_REASONING_EFFORT", communication_reasoning_effort
    ).strip()
    # 短句润色和机翻几乎一样，跳过它省一次调用。
    polish_min_chars: int = _as_int("POLISH_MIN_CHARS", 0)
    # 客服话术重复率高，同样的输入直接复用上次结果。
    polish_cache_size: int = _as_int("POLISH_CACHE_SIZE", 512)
    # Deterministic post-translation review. Cheap, so it is on by default.
    review_enabled: bool = _as_bool("REVIEW_ENABLED", True)
    review_length_min: float = _as_float("REVIEW_LENGTH_MIN", 0.40)
    review_length_max: float = _as_float("REVIEW_LENGTH_MAX", 2.50)
    # 运营翻译与反馈落库（SQLite）。服务器上指向挂载卷，本地默认 data/feedback.db。
    feedback_db_path: Path = PROJECT_ROOT / os.getenv(
        "FEEDBACK_DB_PATH", "data/feedback.db"
    )
    feedback_admin_callers: frozenset[str] = field(default_factory=_parse_feedback_admins)
    # WhatsApp API context ingestion. These credentials intentionally remain
    # separate from API_KEYS: webhook traffic is authenticated with its own
    # shared token, and history reads are server-to-server only.
    whatsapp_provider: str = os.getenv("WHATSAPP_PROVIDER", "").strip().casefold()
    whatsapp_api_url: str = os.getenv("WHATSAPP_API_URL", "").strip()
    whatsapp_api_key: str = os.getenv("WHATSAPP_API_KEY", "").strip()
    whatsapp_instance: str = os.getenv("WHATSAPP_INSTANCE", "default").strip() or "default"
    whatsapp_webhook_token: str = os.getenv("WHATSAPP_WEBHOOK_TOKEN", "").strip()
    whatsapp_context_db_path: Path = PROJECT_ROOT / os.getenv(
        "WHATSAPP_CONTEXT_DB_PATH", "data/whatsapp_context.db"
    )
    whatsapp_context_retention_days: int = _as_int(
        "WHATSAPP_CONTEXT_RETENTION_DAYS", 30
    )
    whatsapp_context_max_messages: int = _as_int(
        "WHATSAPP_CONTEXT_MAX_MESSAGES", 500
    )


settings = Settings()

