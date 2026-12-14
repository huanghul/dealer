"""T-02 自测：颜色模块 + 颜色设置页（FR-08 / TC-08.1 / TC-08.2）。

以临时数据目录跑真实启动链路与真实控件操作，逐项输出 PASS/FAIL。
"""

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

from PyQt5.QtWidgets import QApplication, QLineEdit, QPushButton, QWidget

from app.bootstrap import bootstrap
from app.services.color_service import MAX_MEANING_LENGTH, ColorService
from app.ui.settings_dialog import SettingsDialog

failures = []


def check(title, condition, detail=""):
    if condition:
        print("[PASS] %s" % title)
    else:
        print("[FAIL] %s %s" % (title, detail))
        failures.append(title)


def main():
    workspace = Path(tempfile.mkdtemp(prefix="zheli-t02-"))
    os.environ["ZHELI_DATA_DIR"] = str(workspace / "data")
    context = bootstrap(workspace / "config.local.json")
    service = ColorService(context.conn)
    app = QApplication.instance() or QApplication([])

    initial = service.list_colors()

    # TC-08.1：8 个固定色块，无新增入口
    dialog = SettingsDialog(context)
    swatches = [
        dialog.findChild(QWidget, "colorSwatch%d" % color_id) for color_id in range(1, 9)
    ]
    check("设置页展示 8 个固定色块", all(swatches))
    editor_count = len(dialog.color_tab.findChildren(QLineEdit))
    check("颜色页提供 8 个含义输入框", editor_count == 8, str(editor_count))
    add_like = [
        button.text()
        for button in dialog.findChildren(QPushButton)
        if "新增" in button.text() or "添加" in button.text()
    ]
    check("设置页无新增/删除颜色入口", add_like == [], str(add_like))
    check(
        "颜色设置作为独立页签存在",
        dialog.tabs.indexOf(dialog.color_tab) >= 0
        and dialog.tabs.tabText(dialog.tabs.indexOf(dialog.color_tab)) == "颜色",
    )

    # TC-08.2：改红色含义为"版本发布"并保存
    dialog.findChild(QLineEdit, "meaningEdit1").setText("版本发布")
    dialog.findChild(QPushButton, "saveColorButton").click()
    check("保存后数据库记录新含义", service.get(1).meaning == "版本发布")
    check(
        "色块提示显示色值与新含义",
        dialog.findChild(QWidget, "colorSwatch1").toolTip() == "#E53935 · 版本发布",
    )

    dialog.close()

    # 重新打开设置页仍保留修改
    reopened = SettingsDialog(context)
    check(
        "重新打开设置页保留含义",
        reopened.findChild(QLineEdit, "meaningEdit1").text() == "版本发布",
    )
    reopened.close()

    # 色值不可修改
    check(
        "8 个色值均未被改动",
        [color.hex_value for color in service.list_colors()]
        == [color.hex_value for color in initial],
    )

    # 边界：超长拒绝且不落库
    too_long = service.update_meaning(2, "字" * (MAX_MEANING_LENGTH + 1))
    check("超长含义被拒绝", (not too_long.ok) and too_long.code == "MEANING_TOO_LONG")
    check("超长含义未写入数据库", service.get(2).meaning == "")

    # 边界：前后空格被去除
    service.update_meaning(3, "  回归测试  ")
    check("含义前后空格被去除", service.get(3).meaning == "回归测试")

    # 边界：未知颜色
    unknown = service.update_meaning(99, "不存在")
    check("未知颜色被拒绝", (not unknown.ok) and unknown.code == "COLOR_NOT_FOUND")

    # FR-08：不提供增删颜色的能力
    check(
        "颜色模块不提供新增/删除能力",
        not any(hasattr(service, name) for name in ("create", "delete", "add_color")),
    )

    context.close()

    print("")
    if failures:
        print("T-02 自测失败 %d 项：%s" % (len(failures), "、".join(failures)))
        return 1
    print("T-02 自测全部通过")
    del app
    return 0


if __name__ == "__main__":
    sys.exit(main())
