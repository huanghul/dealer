"""月视图交互测试（FR-04 / TC-04.1、TC-04.2）。"""

from datetime import date, timedelta

import pytest
from PyQt5.QtCore import QPoint, Qt
from PyQt5.QtTest import QTest

from app.bootstrap import bootstrap
from app.services.schedule_service import ScheduleIn, ScheduleService
from app.ui.month_view import MonthView


def day(offset):
    return (date.today() + timedelta(days=offset)).strftime("%Y-%m-%d")


@pytest.fixture()
def context(isolated_data_dir, tmp_path):
    ctx = bootstrap(tmp_path / "config.local.json")
    yield ctx
    ctx.close()


@pytest.fixture()
def view(qapp, context):
    widget = MonthView(context)
    yield widget
    if widget.popup is not None:
        widget.popup.close()
    widget.close()


def create(service, **overrides):
    fields = {
        "name": "日程",
        "start_date": day(3),
        "color_ids": (1,),
    }
    fields.update(overrides)
    return service.create(ScheduleIn(**fields))


def test_today_is_highlighted(qapp, view):
    today = date.today().strftime("%Y-%m-%d")

    assert view.canvas.is_today(today) is True
    assert view.canvas.is_today(day(1)) is False


def test_month_navigation(qapp, view):
    today = date.today()
    view.go_next()
    expected_year = today.year + (1 if today.month == 12 else 0)
    expected_month = 1 if today.month == 12 else today.month + 1
    assert (view.year, view.month) == (expected_year, expected_month)
    assert view.title_label.text() == "%d 年 %d 月" % (expected_year, expected_month)

    view.go_prev()
    assert (view.year, view.month) == (today.year, today.month)

    view.go_next()
    view.go_today()
    assert (view.year, view.month) == (today.year, today.month)


def test_dots_show_each_color(qapp, view, context):
    service = ScheduleService(context.conn)
    create(service, name="红色", start_date=day(3), color_ids=(1,))
    create(service, name="黄色", start_date=day(3), color_ids=(3,))
    view.refresh()

    assert view.canvas.day_color_ids(day(3)) == [1, 3]


def test_color_conflict_shows_badge_without_modal(qapp, view, context):
    # TC-04.2：同日同色仅弱提示，不弹阻断对话框
    service = ScheduleService(context.conn)
    create(service, name="A", start_date=day(3), color_ids=(1,))
    create(service, name="B", start_date=day(3), color_ids=(1,))
    view.refresh()

    assert view.canvas.day_has_conflict(day(3)) is True
    assert view.canvas.day_has_conflict(day(4)) is False


def test_no_conflict_for_different_colors(qapp, view, context):
    service = ScheduleService(context.conn)
    create(service, name="A", start_date=day(3), color_ids=(1,))
    create(service, name="B", start_date=day(3), color_ids=(2,))
    view.refresh()

    assert view.canvas.day_has_conflict(day(3)) is False


def test_day_popup_lists_schedules_by_time(qapp, view, context):
    # TC-04.1
    target = day(3)
    service = ScheduleService(context.conn)
    create(service, name="晚间", start_date=target, reminder_enabled=True, remind_time="18:00")
    create(service, name="上午", start_date=target, reminder_enabled=True, remind_time="09:00")
    create(service, name="下午", start_date=target, reminder_enabled=True, remind_time="13:30")
    view.refresh()

    popup = view.open_day(target)

    assert popup.row_texts() == ["09:00 上午", "13:30 下午", "18:00 晚间"]


def test_popup_on_empty_day(qapp, view):
    popup = view.open_day(day(5))

    assert popup.row_texts() == []


def test_clicking_dots_emits_day(qapp, view):
    received = []
    view.canvas.dayClicked.connect(received.append)
    target = day(2)

    strip = view.canvas.dots_rect(target)
    QTest.mouseClick(
        view.canvas, Qt.LeftButton, pos=QPoint(int(strip.center().x()), int(strip.center().y()))
    )

    assert received == [target]


def test_clicking_outside_dots_does_not_open(qapp, view):
    received = []
    view.canvas.dayClicked.connect(received.append)
    cell = view.canvas.cell_rect(day(2))

    QTest.mouseClick(
        view.canvas, Qt.LeftButton, pos=QPoint(int(cell.center().x()), int(cell.top() + 10))
    )

    assert received == []


def test_weekday_schedule_dots_appear(qapp, view, context):
    service = ScheduleService(context.conn)
    start = date.today() + timedelta(days=8)
    service.create(
        ScheduleIn(
            name="每周例会",
            start_date=start.strftime("%Y-%m-%d"),
            color_ids=(4,),
            reminder_enabled=True,
            remind_time="09:30",
            weekday=start.isoweekday(),
        )
    )
    view.refresh()

    assert view.canvas.day_color_ids(start.strftime("%Y-%m-%d")) == [4]
