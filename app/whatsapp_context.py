"""Read-only WhatsApp context adapter for WAHA and Evolution API.

The browser extension remains responsible for the salesperson's review and manual
send. This module only keeps recent one-to-one chat messages so the extension no
longer has to reconstruct context from WhatsApp Web's DOM.

The normalizers follow the public message contracts of WAHA and Evolution API:
WAHA message IDs carry ``{fromMe}_{chatId}_{id}[_{participant}]`` and WAHA / API
media messages keep their caption in ``body``. Evolution stores messages under
``key`` and ``message`` and has a separate ``captions`` field for media. We keep
only the minimum needed for translation: sender, text, timestamp and media type.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx


MAX_MESSAGE_CHARS = 10_000
MAX_MESSAGES_PER_CHAT = 500

_CHAT_ID_RE = re.compile(r"^[A-Za-z0-9@._:+\-]{2,200}$")
_MESSAGE_ID_RE = re.compile(r"^[A-Za-z0-9@._:+\-]{1,300}$")
_SESSION_RE = re.compile(r"^[A-Za-z0-9@._:\-]{1,100}$")
_GROUP_SUFFIXES = ("@g.us", "@broadcast", "@newsletter")


class WhatsAppPayloadError(ValueError):
    """Raised for a malformed provider webhook, without echoing its payload."""


class WhatsAppProviderError(RuntimeError):
    """Raised when an external WhatsApp provider cannot return history."""


@dataclass(frozen=True)
class WhatsAppMessage:
    provider: str
    session: str
    chat_id: str
    message_id: str
    sender: str
    text: str
    sent_at_ms: int | None
    media_type: str | None = None
    source: str = ""


def parse_whatsapp_message_id(raw: str) -> dict[str, Any] | None:
    """Parse the message-id format used by WHA/Baileys.

    The format is ``{fromMe}_{chatId}_{id}[_{participant}]``. The middle id can
    itself contain underscores, so only the first two and last fields are
    structural. A trailing JID is treated as a group participant.
    """

    text = str(raw or "").strip()
    parts = text.split("_")
    if len(parts) < 3 or parts[0] not in {"true", "false"}:
        return None
    from_me = parts[0] == "true"
    chat_id = parts[1]
    if not chat_id or any(chat_id.endswith(suffix) for suffix in ("@g.us", "@broadcast")):
        return None
    participant = ""
    id_parts = parts[2:]
    if len(id_parts) > 1 and "@" in id_parts[-1]:
        participant = id_parts[-1]
        id_parts = id_parts[:-1]
    message_id = "_".join(id_parts).strip()
    if not message_id:
        return None
    canonical = f"{parts[0]}_{chat_id}_{message_id}"
    if participant:
        canonical += f"_{participant}"
    return {
        "from_me": from_me,
        "chat_id": chat_id,
        "message_id": message_id,
        "participant": participant,
        "canonical_key": canonical,
    }


def _timestamp_ms(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, str):
        value = value.strip()
        if not value:
            return None
        try:
            value = float(value)
        except ValueError:
            try:
                parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError:
                return None
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return int(parsed.timestamp() * 1000)
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number <= 0:
        return None
    # WAHA/Evolution timestamps are normally seconds; some events use ms.
    if number < 10_000_000_000:
        number *= 1000
    return int(number)


def _clean_text(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    text = "\n".join(line.strip() for line in value.replace("\r\n", "\n").split("\n"))
    return text.strip()[:MAX_MESSAGE_CHARS]


def _media_type_from_name(value: Any) -> str | None:
    text = str(value or "").casefold()
    if any(part in text for part in ("image", "photo", "picture", "sticker")):
        return "image"
    if any(part in text for part in ("video", "gif")):
        return "video"
    if any(part in text for part in ("audio", "voice", "ptt")):
        return "audio"
    if any(part in text for part in ("document", "file")):
        return "document"
    return None


def _waha_media_type(payload: dict[str, Any]) -> str | None:
    media = payload.get("media")
    if isinstance(media, dict):
        for key in ("mimetype", "mimeType", "type", "filename", "filenameOriginal"):
            found = _media_type_from_name(media.get(key))
            if found:
                return found
        if media.get("url"):
            return "document"
    raw = payload.get("_data")
    if isinstance(raw, dict):
        message = raw.get("message")
        if isinstance(message, dict):
            for key in message:
                found = _media_type_from_name(key)
                if found:
                    return found
    return None


def _waha_chat_id(payload: dict[str, Any]) -> str:
    explicit = str(payload.get("chatId") or "").strip()
    if explicit:
        return explicit
    raw = payload.get("_data")
    raw_key = raw.get("key") if isinstance(raw, dict) else None
    raw_remote = str((raw_key or {}).get("remoteJid") or "").strip()
    if raw_remote:
        return raw_remote
    from_me = bool(payload.get("fromMe"))
    return str(payload.get("to" if from_me else "from") or "").strip()


def _validate_identity(
    *, provider: str, session: str, chat_id: str, message_id: str
) -> tuple[str, str, str] | None:
    provider = str(provider or "").strip().lower()[:30]
    session = str(session or "default").strip()
    chat_id = str(chat_id or "").strip()
    message_id = str(message_id or "").strip()
    if provider not in {"waha", "evolution", "generic"}:
        return None
    if not _SESSION_RE.fullmatch(session):
        return None
    if not _CHAT_ID_RE.fullmatch(chat_id):
        return None
    if chat_id.endswith(_GROUP_SUFFIXES):
        return None
    if not _MESSAGE_ID_RE.fullmatch(message_id):
        return None
    return provider, session, message_id


def _message_from_waha(
    payload: Any, *, session: str = "default"
) -> WhatsAppMessage | None:
    if not isinstance(payload, dict):
        return None
    from_me = bool(payload.get("fromMe"))
    chat_id = _waha_chat_id(payload)
    raw_id = str(payload.get("id") or "").strip()
    id_parts = raw_id.split("_")
    if len(id_parts) >= 2 and id_parts[1].endswith(_GROUP_SUFFIXES):
        return None
    parsed = parse_whatsapp_message_id(raw_id)
    if parsed:
        chat_id = chat_id or parsed["chat_id"]
        canonical_id = parsed["canonical_key"]
    else:
        raw_data = payload.get("_data") if isinstance(payload.get("_data"), dict) else {}
        raw_key = raw_data.get("key") if isinstance(raw_data.get("key"), dict) else {}
        canonical_id = str(raw_id or raw_key.get("id") or "").strip()
        if not canonical_id:
            canonical_id = stable_generic_message_id(
                "waha",
                session,
                chat_id,
                payload.get("timestamp"),
                payload.get("fromMe"),
                payload.get("body"),
            )
    identity = _validate_identity(
        provider="waha", session=session, chat_id=chat_id, message_id=canonical_id
    )
    if identity is None:
        return None
    media_type = _waha_media_type(payload) if payload.get("hasMedia") or payload.get("media") else None
    text = _clean_text(payload.get("body"))
    if not text and media_type:
        text = f"[{media_type}]"
    if not text:
        return None
    return WhatsAppMessage(
        provider=identity[0],
        session=identity[1],
        chat_id=chat_id,
        message_id=identity[2],
        sender="sales" if from_me else "customer",
        text=text,
        sent_at_ms=_timestamp_ms(payload.get("timestamp")),
        media_type=media_type,
        source=str(payload.get("source") or "").strip()[:30],
    )


def _evolution_text_and_media(message: Any) -> tuple[str, str | None]:
    if not isinstance(message, dict):
        return "", None
    media_type = None
    captions: list[str] = []
    volumes = list(message.values()) if message else []
    for value in volumes:
        if not isinstance(value, dict):
            continue
        found = _media_type_from_name(next(iter(value.keys()), ""))
        if found:
            media_type = media_type or found
        for key in ("caption", "fileName", "filename"):
            caption = _clean_text(value.get(key))
            if caption and key == "caption":
                captions.append(caption)
    # Evolution's normalized records can expose captions separately.
    for key in ("captions", "caption"):
        value = message.get(key)
        if isinstance(value, list):
            captions.extend(_clean_text(item) for item in value if isinstance(item, str))
        elif isinstance(value, str):
            captions.append(_clean_text(value))
    conversation = _clean_text(message.get("conversation"))
    if conversation:
        return conversation, media_type
    for key, value in message.items():
        if not isinstance(value, dict):
            continue
        for field in ("text", "caption"):
            candidate = _clean_text(value.get(field))
            if candidate:
                return candidate, media_type or _media_type_from_name(key)
    if captions:
        return captions[0], media_type
    return "", media_type


def _message_from_evolution(payload: Any, *, session: str) -> WhatsAppMessage | None:
    if not isinstance(payload, dict):
        return None
    key = payload.get("key")
    if not isinstance(key, dict):
        return None
    from_me = bool(key.get("fromMe"))
    chat_id = str(key.get("remoteJid") or payload.get("remoteJid") or "").strip()
    canonical_id = str(key.get("id") or payload.get("id") or "").strip()
    if not canonical_id:
        canonical_id = stable_generic_message_id(
            "evolution",
            session,
            chat_id,
            payload.get("messageTimestamp"),
            key.get("fromMe"),
        )
    identity = _validate_identity(
        provider="evolution", session=session, chat_id=chat_id, message_id=canonical_id
    )
    if identity is None:
        return None
    message = payload.get("message")
    text, media_type = _evolution_text_and_media(message)
    if not text and media_type:
        text = f"[{media_type}]"
    if not text:
        return None
    return WhatsAppMessage(
        provider="evolution",
        session=session,
        chat_id=chat_id,
        message_id=canonical_id,
        sender="sales" if from_me else "customer",
        text=text,
        sent_at_ms=_timestamp_ms(
            payload.get("messageTimestamp") or payload.get("timestamp")
        ),
        media_type=media_type,
        source=str(payload.get("source") or "").strip()[:30],
    )


def _message_from_generic(payload: Any, *, session: str) -> WhatsAppMessage | None:
    if not isinstance(payload, dict):
        return None
    chat_id = str(payload.get("chat_id") or payload.get("chatId") or "").strip()
    raw_id = str(
        payload.get("message_id") or payload.get("messageId") or payload.get("id") or ""
    ).strip()
    identity = _validate_identity(
        provider="generic", session=session, chat_id=chat_id, message_id=raw_id
    )
    if identity is None:
        return None
    sender_raw = str(payload.get("sender") or "").strip().casefold()
    from_me = bool(payload.get("from_me") or payload.get("fromMe"))
    sender = "sales" if from_me or sender_raw in {"sales", "agent", "me"} else "customer"
    media_type = _media_type_from_name(payload.get("media_type") or payload.get("mediaType"))
    text = _clean_text(payload.get("text") or payload.get("body"))
    if not text and media_type:
        text = f"[{media_type}]"
    if not text:
        return None
    return WhatsAppMessage(
        provider=identity[0],
        session=identity[1],
        chat_id=chat_id,
        message_id=identity[2],
        sender=sender,
        text=text,
        sent_at_ms=_timestamp_ms(payload.get("sent_at_ms") or payload.get("timestamp")),
        media_type=media_type,
        source=str(payload.get("source") or "").strip()[:30],
    )


def normalize_whatsapp_webhook(payload: Any) -> tuple[bool, list[WhatsAppMessage]]:
    """Return ``(recognized, messages)`` for WAHA/Evolution/webhook payloads.

    Non-message lifecycle events are recognized with an empty message list so a
    provider does not retry them. Raw payloads are never persisted or logged.
    """

    if not isinstance(payload, dict):
        raise WhatsAppPayloadError("webhook body must be a JSON object")
    event = str(payload.get("event") or payload.get("type") or "").strip().casefold()
    event_compact = event.replace(".", "_").replace("-", "_")

    # WAHA webhook envelope: {event, session, payload: WAMessage}.
    if "payload" in payload and (event_compact.startswith("message") or "session" in payload):
        if event_compact not in {"message", "message_any", "messages", "message_edited"}:
            return True, []
        session = str(payload.get("session") or "default")
        message = _message_from_waha(payload.get("payload"), session=session)
        return True, [message] if message else []

    # Evolution webhook envelope: {event/type, instance, data: message|messages}.
    if "data" in payload and (
        "instance" in payload
        or event_compact in {"messages_upsert", "message_upsert", "messages_set"}
    ):
        if event_compact not in {"messages_upsert", "message_upsert", "messages_set"}:
            return True, []
        session = str(payload.get("instance") or payload.get("session") or "default")
        data = payload.get("data")
        items = data if isinstance(data, list) else [data]
        messages = [
            item
            for item in (_message_from_evolution(entry, session=session) for entry in items)
            if item is not None
        ]
        return True, messages

    # A small provider-neutral envelope is useful for local integrations/tests.
    if isinstance(payload.get("messages"), list):
        session = str(payload.get("session") or "default")
        items = payload["messages"]
        messages = [
            item
            for item in (_message_from_generic(entry, session=session) for entry in items)
            if item is not None
        ]
        return True, messages

    raise WhatsAppPayloadError("unrecognized WhatsApp webhook payload")


class WhatsAppContextStore:
    """Small SQLite store for recent one-to-one WhatsApp context."""

    def __init__(
        self,
        path: Path | str,
        *,
        retention_days: int = 30,
        max_messages_per_chat: int = MAX_MESSAGES_PER_CHAT,
    ):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.retention_days = max(1, min(int(retention_days), 365))
        self.max_messages_per_chat = max(10, min(int(max_messages_per_chat), 2_000))
        self._lock = threading.Lock()
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS whatsapp_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    provider TEXT NOT NULL,
                    session TEXT NOT NULL,
                    chat_id TEXT NOT NULL,
                    message_id TEXT NOT NULL,
                    sender TEXT NOT NULL,
                    text TEXT NOT NULL,
                    sent_at_ms INTEGER,
                    media_type TEXT,
                    source TEXT NOT NULL DEFAULT '',
                    stored_at_ms INTEGER NOT NULL,
                    UNIQUE(provider, session, message_id)
                );
                CREATE INDEX IF NOT EXISTS idx_whatsapp_chat_time
                    ON whatsapp_messages(session, chat_id, sent_at_ms);
                """
            )
        self._cleanup()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    @staticmethod
    def _now_ms() -> int:
        return int(datetime.now(timezone.utc).timestamp() * 1000)

    def _cleanup(self) -> None:
        cutoff = datetime.now(timezone.utc) - timedelta(days=self.retention_days)
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM whatsapp_messages WHERE stored_at_ms < ?", (int(cutoff.timestamp() * 1000),)
            )

    def record(self, messages: list[WhatsAppMessage]) -> int:
        if not messages:
            return 0
        now_ms = self._now_ms()
        try:
            with self._lock, self._connect() as conn:
                for message in messages:
                    conn.execute(
                        """
                        INSERT INTO whatsapp_messages (
                            provider, session, chat_id, message_id, sender, text,
                            sent_at_ms, media_type, source, stored_at_ms
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(provider, session, message_id) DO UPDATE SET
                            chat_id=excluded.chat_id,
                            sender=excluded.sender,
                            text=excluded.text,
                            sent_at_ms=COALESCE(excluded.sent_at_ms, whatsapp_messages.sent_at_ms),
                            media_type=excluded.media_type,
                            source=excluded.source,
                            stored_at_ms=excluded.stored_at_ms
                        """,
                        (
                            message.provider,
                            message.session,
                            message.chat_id,
                            message.message_id,
                            message.sender,
                            message.text,
                            message.sent_at_ms,
                            message.media_type,
                            message.source,
                            now_ms,
                        ),
                    )
                pairs = {(message.session, message.chat_id) for message in messages}
                for session, chat_id in pairs:
                    conn.execute(
                        """
                        DELETE FROM whatsapp_messages
                        WHERE session = ? AND chat_id = ? AND id NOT IN (
                            SELECT id FROM whatsapp_messages
                            WHERE session = ? AND chat_id = ?
                            ORDER BY COALESCE(sent_at_ms, stored_at_ms) DESC, id DESC
                            LIMIT ?
                        )
                        """,
                        (session, chat_id, session, chat_id, self.max_messages_per_chat),
                    )
        except Exception:  # noqa: BLE001 - provider ingestion must not crash on transient storage errors
            return 0
        return len(messages)

    def get_context(self, *, session: str, chat_id: str, limit: int = 100) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 200))
        now_ms = self._now_ms()
        cutoff = now_ms - self.retention_days * 24 * 60 * 60 * 1000
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT sender, text, sent_at_ms, media_type, provider, source
                FROM whatsapp_messages
                WHERE session = ? AND chat_id = ? AND COALESCE(sent_at_ms, stored_at_ms) >= ?
                ORDER BY COALESCE(sent_at_ms, stored_at_ms) DESC, id DESC
                LIMIT ?
                """,
                (session, chat_id, cutoff, limit),
            ).fetchall()
        result: list[dict[str, Any]] = []
        for row in reversed(rows):
            item: dict[str, Any] = {"sender": row["sender"], "text": row["text"]}
            if row["sent_at_ms"] is not None:
                item["sent_at"] = datetime.fromtimestamp(
                    row["sent_at_ms"] / 1000, tz=timezone.utc
                ).isoformat(timespec="seconds")
            if row["media_type"]:
                item["media_type"] = row["media_type"]
            result.append(item)
        return result

    def count(self, *, session: str, chat_id: str) -> int:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS n FROM whatsapp_messages WHERE session = ? AND chat_id = ?",
                (session, chat_id),
            ).fetchone()
        return int(row["n"] or 0)


def _response_messages(raw: Any, *, provider: str, session: str) -> list[WhatsAppMessage]:
    if provider == "waha":
        if isinstance(raw, dict):
            raw = raw.get("messages") or raw.get("records") or raw.get("data") or []
        if not isinstance(raw, list):
            return []
        return [
            item
            for item in (_message_from_waha(entry, session=session) for entry in raw)
            if item is not None
        ]

    if provider == "evolution":
        records = raw
        if isinstance(raw, dict):
            nested = raw.get("messages")
            if isinstance(nested, dict):
                records = nested.get("records")
            elif isinstance(nested, list):
                records = nested
            else:
                records = raw.get("data") or raw.get("records") or []
        if isinstance(records, dict):
            records = records.get("records") or []
        if not isinstance(records, list):
            return []
        return [
            item
            for item in (_message_from_evolution(entry, session=session) for entry in records)
            if item is not None
        ]

    return []


class WhatsAppHistoryClient:
    """Minimal read-only client for WAHA or Evolution history endpoints."""

    def __init__(
        self,
        *,
        provider: str,
        api_url: str,
        api_key: str,
        instance: str = "default",
        timeout_seconds: float = 8.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        provider = provider.strip().lower()
        if provider not in {"waha", "evolution"}:
            raise ValueError("unsupported WhatsApp history provider")
        self.provider = provider
        self.api_url = api_url.rstrip("/")
        self.api_key = api_key.strip()
        self.instance = instance.strip() or "default"
        self.timeout_seconds = timeout_seconds
        self.transport = transport

    @property
    def configured(self) -> bool:
        return bool(self.api_url and self.api_key and self.instance)

    async def fetch(self, *, chat_id: str, limit: int = 100) -> list[WhatsAppMessage]:
        if not self.configured:
            return []
        limit = max(1, min(int(limit), 200))
        safe_session = quote(self.instance, safe="")
        safe_chat = quote(chat_id, safe="")
        headers: dict[str, str]
        if self.provider == "waha":
            url = f"{self.api_url}/api/{safe_session}/chats/{safe_chat}/messages"
            headers = {"X-Api-Key": self.api_key, "Accept": "application/json"}
            request_data: dict[str, Any] = {"method": "GET", "url": url, "params": {"limit": limit, "downloadMedia": "false"}}
        else:
            url = f"{self.api_url}/chat/findMessages/{safe_session}"
            headers = {"apikey": self.api_key, "Content-Type": "application/json"}
            request_data = {
                "method": "POST",
                "url": url,
                "json": {"where": {"key": {"remoteJid": chat_id}}, "page": 1, "offset": limit},
            }
        try:
            timeout = httpx.Timeout(self.timeout_seconds)
            client_kwargs: dict[str, Any] = {"timeout": timeout, "follow_redirects": False}
            if self.transport is not None:
                client_kwargs["transport"] = self.transport
            async with httpx.AsyncClient(**client_kwargs) as client:
                response = await client.request(headers=headers, **request_data)
                response.raise_for_status()
                raw = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise WhatsAppProviderError("WhatsApp provider history request failed") from exc
        return _response_messages(raw, provider=self.provider, session=self.instance)


class WhatsAppContextService:
    def __init__(
        self,
        store: WhatsAppContextStore,
        history_client: WhatsAppHistoryClient | None = None,
        *,
        default_session: str = "default",
    ):
        self.store = store
        self.history_client = history_client
        self.default_session = default_session or "default"

    def ingest_webhook(self, payload: dict[str, Any]) -> int:
        _, messages = normalize_whatsapp_webhook(payload)
        return self.store.record(messages)

    async def context(
        self,
        *,
        chat_id: str,
        session: str | None = None,
        limit: int = 100,
        refresh: bool = True,
    ) -> dict[str, Any]:
        session = (session or self.default_session).strip()
        limit = max(1, min(int(limit), 200))
        if not _CHAT_ID_RE.fullmatch(chat_id) or chat_id.endswith(_GROUP_SUFFIXES):
            raise WhatsAppPayloadError("invalid chat_id")
        source = "store"
        provider = ""
        if refresh and self.history_client is not None and self.history_client.configured:
            try:
                fetched = await self.history_client.fetch(chat_id=chat_id, limit=limit)
                provider = self.history_client.provider
                if fetched:
                    self.store.record(fetched)
                    source = "provider"
            except WhatsAppProviderError:
                # Cached webhook messages remain useful if the provider is down.
                source = "store"
        messages = self.store.get_context(session=session, chat_id=chat_id, limit=limit)
        return {
            "source": source,
            "provider": provider,
            "session": session,
            "chat_id": chat_id,
            "messages": messages,
        }


def stable_generic_message_id(*parts: Any) -> str:
    """Hash fallback for a provider message that omitted its external id."""

    raw = "|".join(str(part or "") for part in parts)
    return "msg_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]
