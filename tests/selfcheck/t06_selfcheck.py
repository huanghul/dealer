"""T-06 自测：月视图交互（FR-04 / TC-04.1、TC-04.2）。"""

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

from PyQt5.QtCore import QPoint, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QLabel

from app.bootstrap import bootstrap
from app.services.schedule_service import ScheduleIn, ScheduleService
from app.ui.month_view import MonthView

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
    workspace = Path(tempfile.mkdtemp(prefix="zheli-t06-"))
    os.environ["ZHELI_DATA_DIR"] = str(workspace / "data")
    context = bootstrap(workspace / "config.local.json")
    service = ScheduleService(context.conn)
    app = QApplication.instance() or QApplication([])

    target = day(3)
    for name, moment in (("晚间复核", "18:00"), ("上午回归", "09:00"), ("下午联调", "13:30")):
        service.create(
            ScheduleIn(
                name=name,
                start_date=target,
                color_ids=(1,),
                reminder_enabled=True,
                remind_time=moment,
            )
        )
    service.create(ScheduleIn(name="多色验证", start_date=target, color_ids=(6,)))

    view = MonthView(context)
    view.refresh()

    # FR-04.1 今天高亮与翻月
    check("今天高亮", view.canvas.is_today(day(0)) is True)
    this_year, this_month = view.year, view.month
    view.go_next()
    next_month_ok = (view.year, view.month) != (this_year, this_month)
    view.go_today()
    check("翻月后回到今天", next_month_ok and (view.year, view.month) == (this_year, this_month))
    check("月份标题正确", view.title_label.text() == "%d 年 %d 月" % (this_year, this_month))

    # FR-04.3 多日程各自色点与同色冲突弱提示
    check("当日各日程的色点均已呈现", view.canvas.day_color_ids(target) == [1, 6], str(view.canvas.day_color_ids(target)))
    check("同日同色显示冲突标记", view.canvas.day_has_conflict(target) is True)
    check("无冲突日期不显示标记", view.canvas.day_has_conflict(day(4)) is False)

    # TC-04.1 右侧当日面板按时间排序
    panel = view.open_day(target)
    rows = panel.row_texts()
    check(
        "按提醒时刻从上到下排列 3 条",
        rows[:3] == ["09:00 上午回归", "13:30 下午联调", "18:00 晚间复核"],
        str(rows),
    )
    hint_texts = [label.text() for label in panel.findChildren(QLabel)]
    check("面板提示同色冲突", "提示：当日存在同色日程" in hint_texts, str(hint_texts))
    check("冲突提示确实可见", panel.conflict_label.isVisibleTo(panel), "")

    # TC-04.2 不弹阻断式对话框（渲染与展开过程中无模态弹窗）
    check("冲突不阻断（无模态对话框）", QApplication.activeModalWidget() is None)

    # 点击整格触发展开
    received = []
    view.canvas.dayClicked.connect(received.append)
    cell = view.canvas.cell_rect(target)
    QTest.mouseClick(
        view.canvas,
        Qt.LeftButton,
        pos=QPoint(int(cell.center().x()), int(cell.center().y())),
    )
    check("点击日期格触发当日展开", received == [target], str(received))
    check("选中日期同步到画布", view.selected_day() == target, str(view.selected_day()))

    # 空日期
    view.open_day(day(20))
    check("空日期显示无日程", view.day_panel.row_texts() == [])

    view.close()
    context.close()

    print("")
    if failures:
        print("T-06 自测失败 %d 项：%s" % (len(failures), "、".join(failures)))
        return 1
    print("T-06 自测全部通过")
    del app
    return 0


if __name__ == "__main__":
    sys.exit(main())
