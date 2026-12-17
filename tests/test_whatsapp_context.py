from __future__ import annotations

import asyncio
import dataclasses
import json
import time

import httpx
import pytest
from fastapi.testclient import TestClient

import app.main as main_module
from app.config import settings
from app.whatsapp_context import (
    WhatsAppContextService,
    WhatsAppContextStore,
    WhatsAppHistoryClient,
    WhatsAppPayloadError,
    WhatsAppProviderError,
    normalize_whatsapp_webhook,
    parse_whatsapp_message_id,
)


def test_parse_waha_message_id_keeps_underscores_and_participant():
    parsed = parse_whatsapp_message_id("true_12345@c.us_ABC_def_111@lid")

    assert parsed == {
        "from_me": True,
        "chat_id": "12345@c.us",
        "message_id": "ABC_def",
        "participant": "111@lid",
        "canonical_key": "true_12345@c.us_ABC_def_111@lid",
    }
    assert parse_whatsapp_message_id("false_12345@c.us_ABC")["from_me"] is False
    assert parse_whatsapp_message_id("not-an-id") is None


def test_normalize_waha_webhook_keeps_caption_media_type_and_skips_groups():
    payload = {
        "event": "message.any",
        "session": "default",
        "payload": {
            "id": "false_5511999999999@c.us_ABC",
            "from": "5511999999999@c.us",
            "to": "me@c.us",
            "fromMe": False,
            "timestamp": 1734300000,
            "body": "This is the black one",
            "hasMedia": True,
            "media": {"mimetype": "image/jpeg"},
        },
    }

    recognized, messages = normalize_whatsapp_webhook(payload)

    assert recognized is True
    assert len(messages) == 1
    message = messages[0]
    assert message.chat_id == "5511999999999@c.us"
    assert message.sender == "customer"
    assert message.text == "This is the black one"
    assert message.media_type == "image"
    assert message.sent_at_ms == 1734300000000

    group_payload = {
        **payload,
        "payload": {**payload["payload"], "id": "false_12345@g.us_ABC"},
    }
    assert normalize_whatsapp_webhook(group_payload) == (True, [])


def test_normalize_evolution_webhook_reads_records_and_media_caption():
    payload = {
        "event": "messages.upsert",
        "instance": "wig-sales",
        "data": {
            "key": {"id": "EVO-1", "remoteJid": "5215512345678@s.whatsapp.net", "fromMe": True},
            "messageTimestamp": "1734300000",
            "message": {"imageMessage": {"caption": "Here are the options"}},
        },
    }

    recognized, messages = normalize_whatsapp_webhook(payload)

    assert recognized is True
    assert len(messages) == 1
    assert messages[0].provider == "evolution"
    assert messages[0].session == "wig-sales"
    assert messages[0].sender == "sales"
    assert messages[0].text == "Here are the options"
    assert messages[0].media_type == "image"


def test_unknown_webhook_is_rejected_without_echoing_payload():
    with pytest.raises(WhatsAppPayloadError):
        normalize_whatsapp_webhook({"hello": "private customer text"})


def test_store_deduplicates_and_returns_recent_ascending_context(tmp_path):
    store = WhatsAppContextStore(tmp_path / "wa.db", retention_days=30)
    service = WhatsAppContextService(store)
    now_seconds = int(time.time())

    first = {
        "event": "messages.upsert",
        "instance": "default",
        "data": {
            "key": {"id": "M1", "remoteJid": "15550001@c.us", "fromMe": False},
            "messageTimestamp": now_seconds,
            "message": {"conversation": "First"},
        },
    }
    second = {
        "event": "messages.upsert",
        "instance": "default",
        "data": {
            "key": {"id": "M2", "remoteJid": "15550001@c.us", "fromMe": True},
            "messageTimestamp": now_seconds + 1,
            "message": {"conversation": "Second"},
        },
    }

    assert service.ingest_webhook(first) == 1
    assert service.ingest_webhook(first) == 1  # upsert, not a duplicate row
    assert service.ingest_webhook(second) == 1
    assert store.count(session="default", chat_id="15550001@c.us") == 2

    messages = store.get_context(session="default", chat_id="15550001@c.us", limit=10)
    assert [item["text"] for item in messages] == ["First", "Second"]
    assert [item["sender"] for item in messages] == ["customer", "sales"]


def test_whatsapp_api_webhook_and_context_round_trip(monkeypatch, tmp_path):
    store = WhatsAppContextStore(tmp_path / "wa-api.db")
    local_service = WhatsAppContextService(store, default_session="wig-sales")
    patched = dataclasses.replace(
        settings,
        api_keys={"ops": "key-ops"},
        whatsapp_webhook_token="hook-secret",
        whatsapp_provider="",
    )
    monkeypatch.setattr(main_module, "settings", patched)
    monkeypatch.setattr(main_module, "whatsapp_context_service", local_service)
    client = TestClient(main_module.app)

    webhook = {
        "event": "messages.upsert",
        "instance": "wig-sales",
        "data": {
            "key": {"id": "ROUND-1", "remoteJid": "15550002@c.us", "fromMe": False},
            "messageTimestamp": int(time.time()),
            "message": {"conversation": "Do you have stock?"},
        },
    }
    denied = client.post("/v1/whatsapp/webhook", json=webhook)
    assert denied.status_code == 401
    assert denied.json()["error"]["code"] == "invalid_webhook_token"

    accepted = client.post(
        "/v1/whatsapp/webhook",
        json=webhook,
        headers={"X-Webhook-Token": "hook-secret"},
    )
    assert accepted.status_code == 200
    assert accepted.json() == {"ok": True, "accepted": 1}

    response = client.get(
        "/v1/whatsapp/context",
        params={"chat_id": "15550002@c.us", "refresh": "false"},
        headers={"X-API-Key": "key-ops"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "store"
    assert body["session"] == "wig-sales"
    assert body["messages"][0]["text"] == "Do you have stock?"


def test_waha_history_client_uses_documented_endpoint_and_header():
    captured = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["api_key"] = request.headers.get("X-Api-Key")
        return httpx.Response(
            200,
            json=[
                {
                    "id": "false_15550003@c.us_HISTORY-1",
                    "from": "15550003@c.us",
                    "to": "me@c.us",
                    "fromMe": False,
                    "timestamp": 1734300000,
                    "body": "History message",
                }
            ],
        )

    client = WhatsAppHistoryClient(
        provider="waha",
        api_url="http://waha.test",
        api_key="wa-secret",
        instance="sales",
        transport=httpx.MockTransport(handler),
    )
    messages = asyncio.run(client.fetch(chat_id="15550003@c.us", limit=25))

    assert messages[0].text == "History message"
    assert captured["api_key"] == "wa-secret"
    assert "/api/sales/chats/15550003%40c.us/messages" in captured["url"]
    assert "downloadMedia=false" in captured["url"]
    assert "limit=25" in captured["url"]


def test_evolution_history_client_uses_apikey_header_not_query():
    captured = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["api_key"] = request.headers.get("apikey")
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "messages": {
                    "records": [
                        {
                            "key": {"id": "EVO-H1", "remoteJid": "15550004@c.us", "fromMe": False},
                            "messageTimestamp": 1734300000,
                            "message": {"conversation": "Evolution history"},
                        }
                    ]
                }
            },
        )

    client = WhatsAppHistoryClient(
        provider="evolution",
        api_url="http://evolution.test",
        api_key="evo-secret",
        instance="sales",
        transport=httpx.MockTransport(handler),
    )
    messages = asyncio.run(client.fetch(chat_id="15550004@c.us", limit=30))

    assert messages[0].text == "Evolution history"
    assert captured["api_key"] == "evo-secret"
    assert captured["url"].endswith("/chat/findMessages/sales")
    assert captured["body"]["where"]["key"]["remoteJid"] == "15550004@c.us"


def test_history_client_error_does_not_leak_response_body_or_key():
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"private": "do-not-log"})

    client = WhatsAppHistoryClient(
        provider="waha",
        api_url="http://waha.test",
        api_key="super-secret",
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(WhatsAppProviderError) as error:
        asyncio.run(client.fetch(chat_id="15550005@c.us"))
    assert "super-secret" not in str(error.value)
    assert "do-not-log" not in str(error.value)
