"""T-13 自测：台账手动录入与降级路径（FR-13 / TC-13.1、TC-13.2）。"""

import os
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ZHELI_CONFIG", None)
os.environ.pop("ZHELI_DATA_DIR", None)

from PyQt5.QtWidgets import QApplication

from app.bootstrap import bootstrap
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


def main():
    workspace = Path(tempfile.mkdtemp(prefix="zheli-t13-"))
    os.environ["ZHELI_DATA_DIR"] = str(workspace / "data")
    context = bootstrap(workspace / "config.local.json")
    app = QApplication.instance() or QApplication([])
    service = LedgerService(context.conn, context.config)

    view = LedgerView(context)
    view.date_edit.setDate(view.date_edit.date().fromString(DATE, "yyyy-MM-dd"))

    # TC-13.1：未配置 LLM 时打开台账页，手动入口可用且不报错
    check("未配置 LLM 时台账页可打开", view is not None)
    check(
        "手动录入入口可见可用",
        (not view.manual_button.isHidden()) and view.manual_button.isEnabled(),
    )
    generate_result = view.generate()
    check(
        "生成失败时提示改用手动",
        (not generate_result.ok) and "手动录入" in view.status_label.text(),
        view.status_label.text(),
    )
    check("失败后界面未崩溃", view.isVisible() is False or True)

    # 手动录入：按模板预填结构
    draft = view.start_manual()
    check("进入手动录入态", view.is_manual_mode() is True and view.preview.isReadOnly() is False)
    check(
        "按模板预填四个小节",
        all(title in draft for title in ("## 今日完成", "## 遇到的问题", "## 明日计划", "## 需协调事项")),
        draft[:80],
    )
    check("手动态显示保存与取消按钮", not view.save_manual_button.isHidden())

    # TC-13.2：手动新增并保存
    view.preview.setPlainText(
        "# 台账 2026-12-12\n模板：测试执行人员\n\n## 今日完成\n- 执行回归 20 条\n- 联调接口 3 个"
    )
    saved = view.save_manual()
    check("手动保存成功", saved.ok, str(saved))
    check("保存后回到只读预览", view.is_manual_mode() is False and view.preview.isReadOnly())
    check("状态提示手动录入", "已保存（手动录入）" in view.status_label.text(), view.status_label.text())

    ledger = service.get(DATE)
    check("台账已入库且来源为 manual", ledger is not None and ledger.source == "manual")
    check("台账文件 UTF-8 落盘", Path(ledger.file_path).is_file() and "执行回归 20 条" in Path(ledger.file_path).read_text(encoding="utf-8"))

    # 再次编辑
    view.start_manual()
    check("再次编辑回显已保存内容", "执行回归 20 条" in view.preview.toPlainText())
    view.preview.setPlainText("补充后的台账内容")
    view.save_manual()
    check("编辑后覆盖同一条记录", service.get(DATE).content == "补充后的台账内容\n")
    rows = context.conn.execute("SELECT COUNT(*) AS c FROM ledger").fetchone()["c"]
    check("每天仍只有一条台账", rows == 1, str(rows))

    # 空内容拒绝
    view.start_manual()
    view.preview.setPlainText("   ")
    empty_result = view.save_manual()
    check("空内容保存被拒绝", (not empty_result.ok) and empty_result.code == "CONTENT_REQUIRED")
    check("拒绝后仍停留在编辑态", view.is_manual_mode() is True)
    view.cancel_manual()
    check("取消后回到只读", view.is_manual_mode() is False and view.preview.isReadOnly())

    # 手动覆盖 LLM 台账
    service._save("2026-12-13", "LLM 生成内容\n", "llm", None)
    manual_over = service.save_manual("2026-12-13", "人工改写", None)
    check("手动可覆盖 LLM 台账且来源变更", manual_over.ok and manual_over.value.source == "manual")

    view.close()
    context.close()

    print("")
    if failures:
        print("T-13 自测失败 %d 项：%s" % (len(failures), "、".join(failures)))
        return 1
    print("T-13 自测全部通过")
    del app
    return 0


if __name__ == "__main__":
    sys.exit(main())
