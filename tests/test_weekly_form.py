"""固定日程表单测试（FR-03 / TC-03.1、TC-03.3）。"""

from datetime import date, timedelta

import pytest
from PyQt5.QtCore import QDate, QTime

from app.bootstrap import bootstrap
from app.services.schedule_service import ScheduleIn, ScheduleService
from app.ui.schedule_form_dialog import ScheduleFormDialog


def fmt(value):
    return value.strftime("%Y-%m-%d")


def next_weekday(weekday=1):
    today = date.today()
    delta = (weekday - today.isoweekday()) % 7 or 7
    return today + timedelta(days=delta)


@pytest.fixture()
def context(isolated_data_dir, tmp_path):
    ctx = bootstrap(tmp_path / "config.local.json")
    yield ctx
    ctx.close()


def test_weekly_mode_shows_repeat_rows(qapp, context):
    dialog = ScheduleFormDialog(context, mode="weekly")
    try:
        assert dialog._weekday_row.isVisibleTo(dialog) is True
        assert dialog._repeat_end_row.isVisibleTo(dialog) is True
        assert dialog._end_date_row.isVisibleTo(dialog) is False
    finally:
        dialog.close()


def test_start_date_cannot_be_today_or_past(qapp, context):
    # TC-03.1：今天及以前不可选
    dialog = ScheduleFormDialog(context, mode="weekly")
    try:
        minimum = dialog.date_edit.minimumDate()
        assert minimum > QDate.currentDate()
        assert minimum == QDate.currentDate().addDays(1)
    finally:
        dialog.close()


def test_reminder_is_enabled_by_default(qapp, context):
    dialog = ScheduleFormDialog(context, mode="weekly")
    try:
        assert dialog.reminder_check.isChecked() is True
    finally:
        dialog.close()


def test_saving_weekly_schedule(qapp, context):
    dialog = ScheduleFormDialog(context, mode="weekly")
    try:
        start = next_weekday(1)
        dialog.date_edit.setDate(QDate(start.year, start.month, start.day))
        dialog.weekday_combo.setCurrentIndex(0)
        dialog.name_edit.setText("每日站会")
        dialog._color_buttons[1].setChecked(True)
        dialog.time_edit.setTime(QTime.fromString("09:30", "HH:mm"))

        assert dialog.save() is True

        view = ScheduleService(context.conn).get(dialog.saved_schedule.id)
        assert view.type == "weekly"
        assert view.weekday == 1
        assert view.remind_at == "09:30"
    finally:
        dialog.close()


def test_modify_single_occurrence_from_form(qapp, context):
    # TC-03.3 界面侧
    service = ScheduleService(context.conn)
    start = next_weekday(1)
    schedule_id = service.create(
        ScheduleIn(
            name="每日站会",
            start_date=fmt(start),
            color_ids=(1,),
            reminder_enabled=True,
            remind_time="09:30",
            weekday=1,
        )
    ).value.id
    target = fmt(start + timedelta(days=7))

    dialog = ScheduleFormDialog(context, schedule_id=schedule_id, occur_date=target)
    try:
        assert dialog.scope_combo.currentData() == "once"
        dialog.name_edit.setText("本次改期")
        assert dialog.save() is True

        exceptions = context.conn.execute(
            "SELECT occur_date, action FROM schedule_exception WHERE schedule_id = ?",
            (schedule_id,),
        ).fetchall()
        assert len(exceptions) == 1
        assert exceptions[0]["occur_date"] == target
        assert exceptions[0]["action"] == "modify"

        views = service.occurrences(fmt(start), fmt(start + timedelta(days=14)))
        names = {view.start_date: view.name for view in views}
        assert names[fmt(start)] == "每日站会"
        assert names[target] == "本次改期"
    finally:
        dialog.close()
