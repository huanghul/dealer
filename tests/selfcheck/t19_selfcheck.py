"""T-19 自测：界面重构（iOS 浅色主题、月/周/年三视图、右侧当日面板）。

对应 SPEC v0.6.0：FR-04.1~FR-04.5 / TC-04.1~TC-04.4、NFR-07。
"""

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
from PyQt5.QtWidgets import QApplication

from app.bootstrap import bootstrap
from app.services.schedule_service import ScheduleIn, ScheduleService
from app.ui import theme
from app.ui.main_window import MainWindow
from app.ui.month_view import MonthView
from app.ui.week_view import WeekView
from app.ui.year_view import YearView

failures = []


def check(title, condition, detail=""):
    if condition:
        print("[PASS] %s" % title)
    else:
        print("[FAIL] %s %s" % (title, detail))
        failures.append(title)


def day(offset):
    return (date.today() + timedelta(days=offset)).strftime("%Y-%m-%d")


def text(day_value):
    return day_value.strftime("%Y-%m-%d")


def main():
    workspace = Path(tempfile.mkdtemp(prefix="zheli-t19-"))
    os.environ["ZHELI_DATA_DIR"] = str(workspace / "data")
    context = bootstrap(workspace / "config.local.json")
    service = ScheduleService(context.conn)
    app = QApplication.instance() or QApplication([])

    # NFR-07 主题令牌与全局 QSS
    sheet = theme.build_stylesheet()
    check("主题包含主色令牌", theme.PRIMARY == "#2563EB" and theme.PRIMARY in sheet)
    check("全局 QSS 已生成", len(sheet) > 5000, str(len(sheet)))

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
    service.create(ScheduleIn(name="季度结算", start_date=target, end_date=day(5), color_ids=(2,)))

    # FR-04.2 / TC-04.1 月视图右侧面板
    month = MonthView(context)
    month.refresh()
    panel = month.open_day(target)
    check(
        "点击日期后面板按时刻排序",
        panel.row_texts()[:3] == ["09:00 上午回归", "13:30 下午联调", "18:00 晚间复核"],
        str(panel.row_texts()),
    )
    check("同日同色显示冲突提示", panel.conflict_label.isVisibleTo(panel) is True)

    received = []
    month.canvas.dayClicked.connect(received.append)
    cell = month.canvas.cell_rect(day(2))
    QTest.mouseClick(
        month.canvas,
        Qt.LeftButton,
        pos=QPoint(int(cell.center().x()), int(cell.center().y())),
    )
    check("点击整格打开当日", received == [day(2)], str(received))
    check("网格外日期返回空矩形", month.canvas.cell_rect(day(400)).isNull() is True)

    # FR-04.3 / TC-04.3 周视图
    week = WeekView(context)
    week.start = date.today() + timedelta(days=3) - timedelta(
        days=(date.today() + timedelta(days=3)).weekday()
    )
    week.refresh()
    check("周视图标题非空", bool(week.title_label.text()))
    check(
        "有提醒日程落入时间轴",
        ("09:00", "上午回归") in week.canvas.events_for(target),
        str(week.canvas.events_for(target)),
    )
    check(
        "无提醒跨日日程进入全天区",
        "季度结算" in week.canvas.all_day_for(target),
        str(week.canvas.all_day_for(target)),
    )
    start = week.start
    week.go_next()
    check("周视图翻页为 7 天", week.start == start + timedelta(days=7))
    week.go_today()

    # FR-04.4 / TC-04.4 年视图
    year_view = YearView(context)
    marked = year_view.refresh()
    expected = {target, day(4), day(5)}
    check("年视图标记跨日日程的每一天", expected.issubset(marked), str(sorted(marked)))
    check(
        "年视图月份有日程标记",
        year_view.canvas.has_marks(date.today().year, date.today().month) is True,
    )
    received_month = []
    year_view.monthRequested.connect(lambda y, m: received_month.append((y, m)))
    year_view.canvas.monthClicked.emit(year_view.year, 5)
    check("点击月份发出定位请求", received_month == [(year_view.year, 5)], str(received_month))

    # 主窗口骨架与三视图入口
    window = MainWindow(context)
    check("主窗口含日历页签", window.tabs.indexOf(window.calendar_page) >= 0)
    check("主窗口保留列表/文件/台账页签", window.tabs.indexOf(window.list_view) >= 0 and window.tabs.indexOf(window.file_view) >= 0 and window.tabs.indexOf(window.ledger_view) >= 0)
    window.show_calendar("week")
    check("视图菜单可切到周视图", window.calendar_page.mode() == "week")
    window.show_calendar("year")
    check("视图菜单可切到年视图", window.calendar_page.mode() == "year")
    window.show_calendar("month")
    check("视图菜单可切回月视图", window.calendar_page.mode() == "month")

    window.close()
    week.close()
    year_view.close()
    month.close()
    context.close()

    print("")
    if failures:
        print("T-19 自测失败 %d 项：%s" % (len(failures), "、".join(failures)))
        return 1
    print("T-19 自测全部通过")
    del app
    return 0


if __name__ == "__main__":
    sys.exit(main())
