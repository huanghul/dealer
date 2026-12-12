"""T-11 自测：大模型配置与连接测试（FR-11 / TC-11.1~TC-11.3）。"""

import json
import os
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ZHELI_CONFIG", None)
os.environ.pop("ZHELI_DATA_DIR", None)

from PyQt5.QtWidgets import QApplication

from app.bootstrap import bootstrap
from app.services.llm_client import LLMClient, LLMConfig
from app.ui.settings_dialog import LLMSettingsTab, SettingsDialog

failures = []


def check(title, condition, detail=""):
    if condition:
        print("[PASS] %s" % title)
    else:
        print("[FAIL] %s %s" % (title, detail))
        failures.append(title)


class Handler(BaseHTTPRequestHandler):
    mode = "ok"

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        self.rfile.read(length)
        if Handler.mode == "error":
            body = b'{"error": "invalid api key"}'
            self.send_response(401)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if Handler.mode == "slow":
            time.sleep(2)
        body = json.dumps({"model": "intranet-model"}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def main():
    workspace = Path(tempfile.mkdtemp(prefix="zheli-t11-"))
    os.environ["ZHELI_DATA_DIR"] = str(workspace / "data")
    context = bootstrap(workspace / "config.local.json")
    app = QApplication.instance() or QApplication([])

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base_url = "http://127.0.0.1:%d/v1" % httpd.server_address[1]

    # TC-11.1：连接成功返回模型名
    Handler.mode = "ok"
    ok_result = LLMClient(
        LLMConfig(base_url=base_url, api_key="YOUR_API_KEY", model="intranet-model", timeout=5)
    ).test_connection()
    check("连接成功并返回模型名", ok_result.ok and ok_result.value == "intranet-model", str(ok_result))

    # TC-11.2：HTTP 错误与超时都给出原因且不崩溃
    Handler.mode = "error"
    http_result = LLMClient(LLMConfig(base_url=base_url, model="m", timeout=5)).test_connection()
    check(
        "HTTP 错误透出状态码与原因",
        (not http_result.ok) and http_result.code == "LLM_HTTP_ERROR" and "401" in http_result.message,
        str(http_result),
    )

    Handler.mode = "slow"
    timeout_result = LLMClient(
        LLMConfig(base_url=base_url, model="m", timeout=1)
    ).test_connection()
    check(
        "超时透出超时原因",
        (not timeout_result.ok) and timeout_result.code == "LLM_TIMEOUT",
        str(timeout_result),
    )
    Handler.mode = "ok"

    # 未配置时明确提示
    check(
        "未配置时提示先填写",
        LLMClient(LLMConfig()).test_connection().code == "LLM_NOT_CONFIGURED",
    )

    # TC-11.3：配置持久化到外部文件，且文件名在 .gitignore 内
    tab = LLMSettingsTab(context.config)
    tab.base_url_edit.setText(base_url)
    tab.api_key_edit.setText("YOUR_API_KEY")
    tab.model_edit.setText("intranet-model")
    tab.timeout_spin.setValue(30)
    tab.max_tokens_spin.setValue(2048)
    saved = tab.save()
    tab.close()

    config_text = (workspace / "config.local.json").read_text(encoding="utf-8")
    saved_config = json.loads(config_text)
    check("保存成功", saved is True)
    check(
        "配置文件含地址/密钥/模型/超时/tokens",
        saved_config["llm"]["api_key"] == "YOUR_API_KEY"
        and saved_config["llm"]["base_url"] == base_url
        and saved_config["llm"]["timeout"] == 30
        and saved_config["llm"]["max_tokens"] == 2048,
        config_text,
    )
    gitignore = PROJECT_ROOT / ".gitignore"
    check(
        "配置文件已被 .gitignore 排除",
        "config.local.json" in gitignore.read_text(encoding="utf-8"),
    )

    # 重新打开读取已保存值
    reopened = LLMSettingsTab(context.config)
    check(
        "重新打开后回显已保存配置",
        reopened.model_edit.text() == "intranet-model" and reopened.api_key_edit.text() == "YOUR_API_KEY",
        reopened.model_edit.text(),
    )

    # 界面测试按钮：成功 / 失败文案
    reopened.client_factory = lambda cfg: LLMClient(cfg)
    success = reopened.test_connection()
    check(
        "测试连接按钮显示连接成功",
        success.ok and reopened.status_label.text() == "连接成功：intranet-model",
        reopened.status_label.text(),
    )
    reopened.close()

    Handler.mode = "error"
    failing = LLMSettingsTab(context.config)
    failing.base_url_edit.setText(base_url)
    failing.model_edit.setText("intranet-model")
    failing_result = failing.test_connection()
    check(
        "测试连接失败显示原因",
        (not failing_result.ok) and failing_result.code == "LLM_HTTP_ERROR"
        and failing.status_label.text().startswith("连接失败：HTTP 401"),
        failing.status_label.text(),
    )
    failing.close()
    Handler.mode = "ok"

    dialog = SettingsDialog(context)
    titles = [dialog.tabs.tabText(index) for index in range(dialog.tabs.count())]
    check("设置对话框含大模型页", titles[:2] == ["颜色", "大模型"], str(titles))
    dialog.close()

    httpd.shutdown()
    httpd.server_close()
    context.close()

    print("")
    if failures:
        print("T-11 自测失败 %d 项：%s" % (len(failures), "、".join(failures)))
        return 1
    print("T-11 自测全部通过")
    del app
    return 0


if __name__ == "__main__":
    sys.exit(main())
