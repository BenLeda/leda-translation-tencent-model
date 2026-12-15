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
    # Deterministic post-translation review. Cheap, so it is on by default.
    review_enabled: bool = _as_bool("REVIEW_ENABLED", True)
    review_length_min: float = _as_float("REVIEW_LENGTH_MIN", 0.40)
    review_length_max: float = _as_float("REVIEW_LENGTH_MAX", 2.50)
    # 运营翻译与反馈落库（SQLite）。服务器上指向挂载卷，本地默认 data/feedback.db。
    feedback_db_path: Path = PROJECT_ROOT / os.getenv(
        "FEEDBACK_DB_PATH", "data/feedback.db"
    )
    feedback_admin_callers: frozenset[str] = field(default_factory=_parse_feedback_admins)


settings = Settings()

