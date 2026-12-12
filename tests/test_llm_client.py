"""大模型连接测试（FR-11 / TC-11.1、TC-11.2、TC-11.3）。"""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.config import AppConfig
from app.services.llm_client import LLMClient, LLMConfig


class StubHandler(BaseHTTPRequestHandler):
    mode = "ok"
    delay = 0.0
    last_request = {}

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length)
        StubHandler.last_request = {
            "path": self.path,
            "body": json.loads(raw.decode("utf-8")),
            "auth": self.headers.get("Authorization"),
        }
        if StubHandler.delay:
            time.sleep(StubHandler.delay)
        if StubHandler.mode == "http_error":
            body = b'{"error": "invalid api key"}'
            self.send_response(401)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if StubHandler.mode == "bad_json":
            body = b"<html>gateway error</html>"
        else:
            body = json.dumps({"model": "stub-model", "choices": []}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture()
def server():
    StubHandler.mode = "ok"
    StubHandler.delay = 0.0
    StubHandler.last_request = {}
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield "http://127.0.0.1:%d/v1" % httpd.server_address[1]
    httpd.shutdown()
    httpd.server_close()


def config(base_url, **overrides):
    fields = {
        "base_url": base_url,
        "api_key": "YOUR_API_KEY",
        "model": "test-model",
        "timeout": 5,
        "max_tokens": 16,
    }
    fields.update(overrides)
    return LLMConfig(**fields)


def test_connection_success_returns_model(server):
    # TC-11.1
    result = LLMClient(config(server)).test_connection()

    assert result.ok
    assert result.value == "stub-model"
    assert StubHandler.last_request["path"] == "/v1/chat/completions"
    assert StubHandler.last_request["auth"] == "Bearer YOUR_API_KEY"
    assert StubHandler.last_request["body"]["model"] == "test-model"


def test_http_error_reports_reason(server):
    # TC-11.2：HTTP 错误透出原因且不崩溃
    StubHandler.mode = "http_error"

    result = LLMClient(config(server)).test_connection()

    assert result.code == "LLM_HTTP_ERROR"
    assert "401" in result.message
    assert "invalid api key" in result.message


def test_timeout_reports_reason(server):
    StubHandler.delay = 1.5

    result = LLMClient(config(server, timeout=1)).test_connection()

    assert result.code == "LLM_TIMEOUT"
    assert "超时" in result.message


def test_unreachable_host_reports_reason():
    result = LLMClient(
        config("http://no-such-host.invalid/v1", timeout=2)
    ).test_connection()

    assert result.code in ("LLM_UNREACHABLE", "LLM_TIMEOUT")
    assert result.message


def test_bad_json_is_reported(server):
    StubHandler.mode = "bad_json"

    result = LLMClient(config(server)).test_connection()

    assert result.code == "LLM_BAD_RESPONSE"
    assert "JSON" in result.message


def test_unconfigured_returns_error():
    result = LLMClient(LLMConfig()).test_connection()

    assert result.code == "LLM_NOT_CONFIGURED"


def test_endpoint_join():
    assert LLMConfig(base_url="http://h/v1/").endpoint() == "http://h/v1/chat/completions"
    assert (
        LLMConfig(base_url="http://h/v1/chat/completions").endpoint()
        == "http://h/v1/chat/completions"
    )


def test_config_roundtrip_and_gitignore(tmp_path, monkeypatch):
    # TC-11.3：配置落盘含密钥字段，且配置文件名在 .gitignore 内
    path = tmp_path / "config.local.json"
    app_config = AppConfig(path).load()

    LLMConfig(
        base_url="http://llm.local/v1",
        api_key="SECRET-TEST-KEY",
        model="m1",
        timeout=45,
        max_tokens=512,
    ).save_to(app_config)

    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["llm"]["api_key"] == "SECRET-TEST-KEY"
    assert saved["llm"]["timeout"] == 45

    reloaded = LLMConfig.from_app_config(AppConfig(path).load())
    assert reloaded.api_key == "SECRET-TEST-KEY"
    assert reloaded.model == "m1"
    assert reloaded.timeout == 45

    from pathlib import Path

    gitignore = Path(__file__).resolve().parents[1] / ".gitignore"
    assert "config.local.json" in gitignore.read_text(encoding="utf-8")
