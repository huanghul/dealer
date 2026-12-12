"""T-07 自测：列表视图与筛选（FR-05 / TC-05.1、TC-05.2）。"""

import os
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ZHELI_CONFIG", None)
os.environ.pop("ZHELI_DATA_DIR", None)

from PyQt5.QtWidgets import QApplication

from app.bootstrap import bootstrap
from app.services.schedule_service import ScheduleIn, ScheduleService
from app.ui.list_view import ListView
from app.ui.main_window import MainWindow

failures = []


def check(title, condition, detail=""):
    if condition:
        print("[PASS] %s" % title)
    else:
        print("[FAIL] %s %s" % (title, detail))
        failures.append(title)


def day(offset):
    return (date.today() + timedelta(days=offset)).strftime("%Y-%m-%d")


def main():
    workspace = Path(tempfile.mkdtemp(prefix="zheli-t07-"))
    os.environ["ZHELI_DATA_DIR"] = str(workspace / "data")
    context = bootstrap(workspace / "config.local.json")
    service = ScheduleService(context.conn)
    app = QApplication.instance() or QApplication([])

    for index in range(3):
        service.create(
            ScheduleIn(
                name="回归测试 %d" % index,
                start_date=day(1 + index),
                color_ids=(1,),
                reminder_enabled=True,
                remind_time="09:00",
            )
        )
    for index in range(7):
        service.create(
            ScheduleIn(name="联调任务 %d" % index, start_date=day(10 + index), color_ids=(6,))
        )

    widget = ListView(context)

    # TC-05.1：关键词筛选
    check("初始展示全部 10 条", widget.row_count() == 10, str(widget.row_count()))
    widget.keyword_edit.setText("回归")
    check("关键词命中 3 条", widget.row_count() == 3, str(widget.row_count()))
    check(
        "命中的均为含关键词日程",
        all("回归" in name for name in widget.visible_names()),
        str(widget.visible_names()),
    )

    # 颜色筛选
    widget.keyword_edit.setText("")
    widget._color_buttons[1].setChecked(True)
    check("按颜色筛选命中 3 条", widget.row_count() == 3, str(widget.row_count()))

    # TC-05.2：组合为交集
    widget.keyword_edit.setText("回归")
    check("关键词+颜色为交集（3 条）", widget.row_count() == 3, str(widget.row_count()))
    widget._color_buttons[1].setChecked(True)
    widget._color_buttons[6].setChecked(True)
    check(
        "多选颜色为任一命中（3 条）",
        widget.row_count() == 3,
        str(widget.row_count()),
    )
    widget._color_buttons[1].setChecked(False)
    widget.keyword_edit.setText("联调")
    check(
        "仅选蓝色时命中 7 条",
        widget.row_count() == 7,
        str(widget.row_count()),
    )
    widget._color_buttons[6].setChecked(False)

    # 关键词匹配事项
    service.create(
        ScheduleIn(name="文档整理", start_date=day(20), content="回归结论归档", color_ids=(4,))
    )
    widget.keyword_edit.setText("回归结论")
    check("关键词可匹配事项内容", widget.row_count() == 1, str(widget.row_count()))
    widget.keyword_edit.setText("回归")
    check("名称与事项均可命中", widget.row_count() == 4, str(widget.row_count()))

    # 展示列
    widget.keyword_edit.setText("")
    widget.refresh()
    check("统计文案", widget.count_label.text() == "共 11 条")
    check("类型列展示中文分类", widget.table.item(0, 2).text() == "单日")
    check("提醒列展示时刻", widget.table.item(0, 3).text() == "09:00")
    check("颜色列渲染色点", widget.table.item(0, 4).icon().isNull() is False)
    widget.close()

    # 主窗口集成：列表视图作为独立页签
    window = MainWindow(context)
    try:
        window.tabs.setCurrentWidget(window.list_view)
        check("主窗口存在列表视图页签", window.tabs.indexOf(window.list_view) >= 0)
        check("切换到列表视图后展示数据", window.list_view.row_count() == 11, str(window.list_view.row_count()))
    finally:
        window.close()

    context.close()

    print("")
    if failures:
        print("T-07 自测失败 %d 项：%s" % (len(failures), "、".join(failures)))
        return 1
    print("T-07 自测全部通过")
    del app
    return 0


if __name__ == "__main__":
    sys.exit(main())
