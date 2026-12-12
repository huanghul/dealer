"""OpenAI 兼容大模型客户端（FR-11）：配置读取与连接测试。"""

import json
import socket
import urllib.error
import urllib.request
from dataclasses import dataclass

from app.core.result import Err, Ok

DEFAULT_TIMEOUT = 30
DEFAULT_MAX_TOKENS = 2048
TEST_PROMPT = "ping"
BODY_SNIPPET_LENGTH = 200


@dataclass
class LLMConfig:
    base_url: str = ""
    api_key: str = ""
    model: str = ""
    timeout: int = DEFAULT_TIMEOUT
    max_tokens: int = DEFAULT_MAX_TOKENS

    @classmethod
    def from_app_config(cls, config):
        return cls(
            base_url=str(config.get("llm.base_url", "") or ""),
            api_key=str(config.get("llm.api_key", "") or ""),
            model=str(config.get("llm.model", "") or ""),
            timeout=_positive_int(
                config.get("llm.timeout", DEFAULT_TIMEOUT), DEFAULT_TIMEOUT
            ),
            max_tokens=_positive_int(
                config.get("llm.max_tokens", DEFAULT_MAX_TOKENS), DEFAULT_MAX_TOKENS
            ),
        )

    def save_to(self, config):
        config.set("llm.base_url", self.base_url.strip())
        config.set("llm.api_key", self.api_key.strip())
        config.set("llm.model", self.model.strip())
        config.set("llm.timeout", int(self.timeout))
        config.set("llm.max_tokens", int(self.max_tokens))
        config.save()

    def is_configured(self):
        return bool(self.base_url.strip() and self.model.strip())

    def endpoint(self):
        base = self.base_url.strip().rstrip("/")
        if base.endswith("/chat/completions"):
            return base
        return base + "/chat/completions"


class LLMClient:
    def __init__(self, config, opener=None):
        self._config = config
        self._opener = opener or urllib.request.urlopen

    # ---------- 连接测试 ----------

    def test_connection(self):
        if not self._config.is_configured():
            return Err("LLM_NOT_CONFIGURED", "请先填写 API 地址与模型名称")
        payload = {
            "model": self._config.model,
            "messages": [{"role": "user", "content": TEST_PROMPT}],
            "max_tokens": 1,
            "stream": False,
        }
        result = self._post(payload)
        if not result.ok:
            return result
        data = result.value
        model_name = ""
        if isinstance(data, dict):
            model_name = str(data.get("model") or "")
        return Ok(model_name or self._config.model)

    # ---------- 对话 ----------

    def chat(self, messages, max_tokens=None):
        if not self._config.is_configured():
            return Err("LLM_NOT_CONFIGURED", "请先在设置中填写大模型配置")
        payload = {
            "model": self._config.model,
            "messages": messages,
            "max_tokens": int(max_tokens or self._config.max_tokens),
            "stream": False,
        }
        result = self._post(payload)
        if not result.ok:
            return result
        data = result.value
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            return Err("LLM_BAD_RESPONSE", "响应缺少 choices/message 内容")
        if not isinstance(content, str):
            return Err("LLM_BAD_RESPONSE", "响应内容不是文本")
        return Ok(content)

    # ---------- 内部 ----------

    def _post(self, payload):
        request = urllib.request.Request(
            self._config.endpoint(),
            data=json.dumps(payload).encode("utf-8"),
            headers=self._headers(),
            method="POST",
        )
        timeout = self._config.timeout
        try:
            with self._opener(request, timeout=timeout) as response:
                body = response.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            detail = _snippet(exc.read().decode("utf-8", "replace"))
            return Err(
                "LLM_HTTP_ERROR", "HTTP %d：%s" % (exc.code, detail or exc.reason)
            )
        except socket.timeout:
            return Err("LLM_TIMEOUT", "连接超时（超过 %d 秒）" % timeout)
        except urllib.error.URLError as exc:
            reason = getattr(exc, "reason", exc)
            if isinstance(reason, socket.timeout):
                return Err("LLM_TIMEOUT", "连接超时（超过 %d 秒）" % timeout)
            return Err("LLM_UNREACHABLE", "无法连接：%s" % reason)
        except OSError as exc:
            return Err("LLM_UNREACHABLE", "无法连接：%s" % exc)

        try:
            return Ok(json.loads(body))
        except ValueError:
            return Err(
                "LLM_BAD_RESPONSE", "返回内容不是合法 JSON：%s" % _snippet(body)
            )

    def _headers(self):
        headers = {"Content-Type": "application/json"}
        if self._config.api_key:
            headers["Authorization"] = "Bearer %s" % self._config.api_key
        return headers


def _positive_int(value, fallback):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return fallback
    return number if number > 0 else fallback


def _snippet(text):
    text = (text or "").strip().replace("\n", " ")
    return text[:BODY_SNIPPET_LENGTH]
