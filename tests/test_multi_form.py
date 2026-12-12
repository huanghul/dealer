"""多日日程表单与月视图画布测试（FR-02）。"""

from datetime import date, timedelta

import pytest
from PyQt5.QtCore import QDate, QTime

from app.bootstrap import bootstrap
from app.services.schedule_service import ScheduleIn, ScheduleService
from app.ui.month_canvas import MonthBandsCanvas
from app.ui.schedule_form_dialog import ScheduleFormDialog


def day(offset):
    return (date.today() + timedelta(days=offset)).strftime("%Y-%m-%d")


@pytest.fixture()
def context(isolated_data_dir, tmp_path):
    ctx = bootstrap(tmp_path / "config.local.json")
    yield ctx
    ctx.close()


def test_multi_mode_shows_end_date_and_end_reminder(qapp, context):
    dialog = ScheduleFormDialog(context, mode="multi")
    try:
        assert dialog._end_date_row.isVisibleTo(dialog) is True
        assert dialog._end_reminder_row.isVisibleTo(dialog) is True
    finally:
        dialog.close()


def test_single_mode_hides_end_fields(qapp, context):
    dialog = ScheduleFormDialog(context)
    try:
        assert dialog._end_date_row.isVisibleTo(dialog) is False
        assert dialog._end_reminder_row.isVisibleTo(dialog) is False
    finally:
        dialog.close()


def test_end_date_follows_start_date(qapp, context):
    dialog = ScheduleFormDialog(context, mode="multi")
    try:
        dialog.date_edit.setDate(QDate.currentDate().addDays(5))
        dialog.end_date_edit.setDate(QDate.currentDate().addDays(2))

        assert dialog.end_date_edit.date() >= dialog.date_edit.date()
    finally:
        dialog.close()


def test_saving_multi_day_schedule(qapp, context):
    dialog = ScheduleFormDialog(context, mode="multi")
    try:
        dialog.date_edit.setDate(QDate.currentDate().addDays(1))
        dialog.end_date_edit.setDate(QDate.currentDate().addDays(5))
        dialog.name_edit.setText("版本验证")
        dialog._color_buttons[1].setChecked(True)
        dialog.reminder_check.setChecked(True)
        dialog.time_edit.setTime(QTime.fromString("09:15", "HH:mm"))
        dialog.end_time_edit.setTime(QTime.fromString("18:45", "HH:mm"))

        assert dialog.save() is True

        view = ScheduleService(context.conn).get(dialog.saved_schedule.id)
        assert view.type == "multi"
        assert view.end_date == day(5)
        assert view.remind_at == "%s 09:15" % day(1)
        assert view.remind_end_at == "%s 18:45" % day(5)
    finally:
        dialog.close()


def test_editing_multi_day_schedule_restores_fields(qapp, context):
    service = ScheduleService(context.conn)
    schedule_id = service.create(
        ScheduleIn(
            name="跨月",
            start_date=day(1),
            end_date=day(4),
            color_ids=(2,),
            reminder_enabled=True,
            remind_time="08:30",
            remind_end_time="19:00",
        )
    ).value.id

    dialog = ScheduleFormDialog(context, schedule_id=schedule_id)
    try:
        assert dialog._is_multi is True
        assert dialog.selected_end_date() == day(4)
        assert dialog.end_time_edit.time().toString("HH:mm") == "19:00"
    finally:
        dialog.close()


def test_month_canvas_renders_segments(qapp, context):
    service = ScheduleService(context.conn)
    service.create(ScheduleIn(name="跨周", start_date=day(-1), end_date=day(3), color_ids=(1,)))

    today = date.today()
    canvas = MonthBandsCanvas(today.year, today.month)
    canvas.set_schedules(
        service.list_overlapping(day(-7), day(7)),
        {color_id: "#E53935" for color_id in range(1, 9)},
    )

    assert len(canvas.segments()) >= 1
