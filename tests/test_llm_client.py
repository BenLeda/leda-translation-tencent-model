import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app.errors import ProviderError
from app.llm_client import OpenAICompatibleChatClient


class _Handler(BaseHTTPRequestHandler):
    received: dict = {}
    status = 200
    reply = "  hello world  "

    def do_POST(self):  # noqa: N802 - http.server API
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length)
        type(self).received = {
            "path": self.path,
            "auth": self.headers.get("Authorization"),
            "body": json.loads(raw.decode("utf-8")),
        }
        if type(self).status != 200:
            self.send_response(type(self).status)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        payload = json.dumps(
            {"choices": [{"message": {"content": type(self).reply}}]}
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):  # keep pytest output clean
        return


@pytest.fixture()
def fake_gateway():
    _Handler.received = {}
    _Handler.status = 200
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_client_posts_openai_shaped_request_and_strips_reply(fake_gateway):
    client = OpenAICompatibleChatClient(
        api_url=fake_gateway,
        api_key="secret",
        model="test-model",
        timeout_seconds=5,
    )

    text = asyncio.run(client.complete("system prompt", "user text"))

    assert text == "hello world"
    assert _Handler.received["path"] == "/v1/chat/completions"
    assert _Handler.received["auth"] == "Bearer secret"
    body = _Handler.received["body"]
    assert body["model"] == "test-model"
    assert body["messages"] == [
        {"role": "system", "content": "system prompt"},
        {"role": "user", "content": "user text"},
    ]
    assert "temperature" not in body


def test_client_prefixes_error_codes_per_caller(fake_gateway):
    _Handler.status = 401
    client = OpenAICompatibleChatClient(
        api_url=fake_gateway,
        api_key="secret",
        model="test-model",
        timeout_seconds=5,
        error_prefix="polish",
    )

    with pytest.raises(ProviderError) as exc_info:
        asyncio.run(client.complete("system", "user"))

    assert exc_info.value.code == "polish_http_error"
    assert exc_info.value.status_code == 502


def test_unconfigured_client_fails_before_any_network_call():
    client = OpenAICompatibleChatClient("", "", "", 5)

    assert client.is_configured is False
    with pytest.raises(ProviderError) as exc_info:
        asyncio.run(client.complete("system", "user"))
    assert exc_info.value.code == "llm_not_configured"
