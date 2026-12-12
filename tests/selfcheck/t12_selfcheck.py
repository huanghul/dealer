"""T-12 自测：台账 LLM 生成（FR-12 / TC-12.1、TC-12.2）。"""

import json
import os
import re
import sys
import tempfile
import threading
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
from app.services.file_service import FileService
from app.services.ledger_service import LedgerService
from app.ui.ledger_view import LedgerView

failures = []

DATE = "2026-12-12"


def check(title, condition, detail=""):
    if condition:
        print("[PASS] %s" % title)
    else:
        print("[FAIL] %s %s" % (title, detail))
        failures.append(title)


LEDGER_JSON = ""


def _placeholder():
    return None


class Handler(BaseHTTPRequestHandler):
    mode = "ok"

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length)
        content = "今天完成了很多测试工作。"
        if Handler.mode == "ok":
            request = json.loads(raw.decode("utf-8"))
            user_prompt = request["messages"][-1]["content"]
            match = re.search(r"小节标题（只能使用这些标题）：(.+)", user_prompt)
            titles = [title.strip() for title in match.group(1).split("、")]
            content = json.dumps(
                {
                    "summary": "完成回归与联调，未发现阻塞问题",
                    "sections": [
                        {"title": title, "items": ["%s：条目一" % title]}
                        for title in titles
                    ],
                },
                ensure_ascii=False,
            )
        body = json.dumps(
            {"model": "intranet-model", "choices": [{"message": {"content": content}}]}
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def main():
    workspace = Path(tempfile.mkdtemp(prefix="zheli-t12-"))
    os.environ["ZHELI_DATA_DIR"] = str(workspace / "data")
    context = bootstrap(workspace / "config.local.json")
    app = QApplication.instance() or QApplication([])

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base_url = "http://127.0.0.1:%d/v1" % httpd.server_address[1]
    context.config.set("llm.base_url", base_url)
    context.config.set("llm.model", "intranet-model")
    context.config.set("llm.timeout", 10)
    context.config.set("llm.max_tokens", 1024)

    files = FileService(context.conn, context.config)
    service = LedgerService(context.conn, context.config)

    incoming = workspace / "incoming"
    incoming.mkdir()

    def make(name, text):
        path = incoming / name
        path.write_text(text, encoding="utf-8")
        return str(path)

    files.upload(DATE, "材料", [make("回归记录.txt", "回归用例 20 条，通过 19 条，失败 1 条")])
    files.upload(DATE, "材料", [make("截图.png", "非文本内容")])

    templates = service.list_templates()
    check("内置四种台账模板", [t.name for t in templates] == ["测试执行人员", "测试经理", "测试组长", "主管"], str([t.name for t in templates]))
    check("每个模板含四个小节", all(len(t.section_titles()) == 4 for t in templates))
    execution_template = [t for t in templates if t.name == "测试执行人员"][0]

    # TC-12.1：生成台账，四类计数与内容一致
    Handler.mode = "ok"
    result = service.generate_llm(DATE, execution_template.id)
    check("生成成功", result.ok, str(result))
    ledger = result.value
    ledger_path = Path(ledger.file_path)
    check("台账文件已落盘", ledger_path.is_file(), str(ledger_path))
    check(
        "台账为 UTF-8 文本且含日期与模板",
        "台账 2026-12-12" in ledger_path.read_text(encoding="utf-8")
        and "模板：测试执行人员" in ledger.content,
    )
    counts = ledger.counts()
    check(
        "四类计数与条目数一致",
        counts == {"今日完成": 1, "遇到的问题": 1, "明日计划": 1, "需协调事项": 1},
        str(counts),
    )
    check("台账来源标记为 llm", ledger.source == "llm")
    check("不可解析文件列入清单", "截图.png" in ledger.content and "未解析文件" in ledger.content)
    check(
        "prompt 内置不得虚构约束",
        "不得虚构" in service._build_messages(
            execution_template, execution_template.section_titles(), [("a.txt", "内容")]
        )[0]["content"],
    )

    # TC-12.2：结构不符时解析失败且不覆盖既有台账
    Handler.mode = "bad"
    bad = service.generate_llm(DATE, execution_template.id)
    check("结构不符时报错", (not bad.ok) and bad.code == "LEDGER_FORMAT_ERROR", str(bad))
    check(
        "失败时保留原台账不写残缺文件",
        service.get(DATE).content == ledger.content,
    )

    # 覆盖语义：同一天仍只有一条记录
    Handler.mode = "ok"
    service.generate_llm(DATE, [t for t in templates if t.name == "主管"][0].id)
    rows = context.conn.execute("SELECT COUNT(*) AS c FROM ledger").fetchone()["c"]
    check("重新生成只保留一条当日台账", rows == 1, str(rows))
    check("覆盖后模板切换为主管", "模板：主管" in service.get(DATE).content)

    # 无可解析内容
    empty = service.generate_llm("2026-12-13", execution_template.id)
    check("无文件时提示且不生成", (not empty.ok) and empty.code == "NO_PARSABLE_FILES", str(empty))
    check("空内容不产生台账", service.get("2026-12-13") is None)

    # 界面：生成与预览
    view = LedgerView(context)
    view.date_edit.setDate(view.date_edit.date().fromString(DATE, "yyyy-MM-dd"))
    view._confirm_overwrite = lambda ledger: True
    view_result = view.generate()
    check(
        "界面生成成功并显示计数",
        view_result.ok and "今日完成 1 条" in view.status_label.text(),
        view.status_label.text(),
    )
    check("界面预览显示台账正文", "台账 2026-12-12" in view.preview.toPlainText())
    view.close()

    httpd.shutdown()
    httpd.server_close()
    context.close()

    print("")
    if failures:
        print("T-12 自测失败 %d 项：%s" % (len(failures), "、".join(failures)))
        return 1
    print("T-12 自测全部通过")
    del app
    return 0


if __name__ == "__main__":
    sys.exit(main())
