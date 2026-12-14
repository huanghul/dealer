"""周视图测试（v0.6.0）：时间轴落位与全天区。"""

from datetime import date, timedelta

import pytest

from app.bootstrap import bootstrap
from app.services.schedule_service import ScheduleIn, ScheduleService
from app.ui.week_view import WeekView


@pytest.fixture()
def context(isolated_data_dir, tmp_path):
    ctx = bootstrap(tmp_path / "config.local.json")
    yield ctx
    ctx.close()


@pytest.fixture()
def view(qapp, context):
    widget = WeekView(context)
    yield widget
    widget.close()


def day_text(day):
    return day.strftime("%Y-%m-%d")


def test_week_starts_on_monday_and_has_seven_days(qapp, view):
    days = view.days()

    assert len(days) == 7
    assert days[0].weekday() == 0
    assert days[0] <= date.today() <= days[0] + timedelta(days=6)
    assert view.title_label.text()


def test_timed_event_falls_into_hour_column(qapp, view, context):
    service = ScheduleService(context.conn)
    target = view.start + timedelta(days=1)
    service.create(
        ScheduleIn(
            name="部门例会",
            start_date=day_text(target),
            color_ids=(1,),
            reminder_enabled=True,
            remind_time="09:00",
        )
    )
    view.refresh()

    assert view.canvas.events_for(day_text(target)) == [("09:00", "部门例会")]
    assert view.canvas.all_day_for(day_text(target)) == []


def test_event_without_reminder_goes_to_all_day_zone(qapp, view, context):
    service = ScheduleService(context.conn)
    target = view.start + timedelta(days=2)
    service.create(
        ScheduleIn(
            name="季度结算",
            start_date=day_text(target),
            end_date=day_text(target + timedelta(days=3)),
            color_ids=(2,),
        )
    )
    view.refresh()

    assert view.canvas.all_day_for(day_text(target)) == ["季度结算"]
    assert view.canvas.events_for(day_text(target)) == []


def test_weekly_occurrence_appears_in_week(qapp, view, context):
    service = ScheduleService(context.conn)
    start = date.today() + timedelta(days=30)
    service.create(
        ScheduleIn(
            name="周例会",
            start_date=day_text(start),
            color_ids=(4,),
            reminder_enabled=True,
            remind_time="10:00",
            weekday=start.isoweekday(),
        )
    )
    view.start = start - timedelta(days=start.weekday())
    view.refresh()

    assert ("10:00", "周例会") in view.canvas.events_for(day_text(start))


def test_week_navigation_moves_seven_days(qapp, view):
    start = view.start
    view.go_next()
    assert view.start == start + timedelta(days=7)
    view.go_prev()
    assert view.start == start
    view.go_next()
    view.go_today()
    assert view.start.weekday() == 0
    assert view.start <= date.today() <= view.start + timedelta(days=6)
