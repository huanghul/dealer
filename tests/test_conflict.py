"""冲突检测测试（FR-06 / TC-06.1、TC-06.2）。"""

from datetime import date, timedelta

import pytest
from PyQt5.QtCore import QDate, QTime

from app.bootstrap import bootstrap
from app.db.database import Database
from app.services.conflict import ConflictChecker
from app.services.schedule_service import ScheduleIn, ScheduleService
from app.ui.schedule_form_dialog import ScheduleFormDialog


def day(offset):
    return (date.today() + timedelta(days=offset)).strftime("%Y-%m-%d")


def next_monday():
    today = date.today()
    return today + timedelta(days=(1 - today.isoweekday()) % 7 or 7)


@pytest.fixture()
def service(tmp_path):
    database = Database(tmp_path / "zheli.db")
    conn = database.initialize()
    yield ScheduleService(conn)
    conn.close()


@pytest.fixture()
def context(isolated_data_dir, tmp_path):
    ctx = bootstrap(tmp_path / "config.local.json")
    yield ctx
    ctx.close()


def add(service, **overrides):
    fields = {
        "name": "日程",
        "start_date": day(3),
        "color_ids": (1,),
        "reminder_enabled": True,
        "remind_time": "10:00",
    }
    fields.update(overrides)
    return service.create(ScheduleIn(**fields))


def test_same_day_same_time_conflicts(service):
    existing = add(service, name="版本发布").value
    checker = ConflictChecker(service)

    conflicts = checker.check_input("single", day(3), remind_start_time="10:00")

    assert len(conflicts) == 1
    assert conflicts[0].schedule_id == existing.id
    assert conflicts[0].name == "版本发布"
    assert conflicts[0].time == "10:00"


def test_different_time_does_not_conflict(service):
    add(service, remind_time="09:00")
    checker = ConflictChecker(service)

    assert checker.check_input("single", day(3), remind_start_time="10:00") == []


def test_different_day_does_not_conflict(service):
    add(service, start_date=day(4))
    checker = ConflictChecker(service)

    assert checker.check_input("single", day(3), remind_start_time="10:00") == []


def test_update_excludes_itself(service):
    existing = add(service).value
    checker = ConflictChecker(service)

    conflicts = checker.check_input(
        "single", day(3), remind_start_time="10:00", exclude_id=existing.id
    )

    assert conflicts == []


def test_multi_end_reminder_conflicts(service):
    add(service, start_date=day(5), remind_time="18:00")
    checker = ConflictChecker(service)

    conflicts = checker.check_input(
        "multi",
        day(1),
        end_date=day(5),
        remind_start_time="09:00",
        remind_end_time="18:00",
    )

    assert [(conflict.date, conflict.time) for conflict in conflicts] == [(day(5), "18:00")]


def test_weekly_conflicts_with_single(service):
    # TC-06.2：固定工作日与单日之间同样检测
    monday = next_monday()
    add(
        service,
        name="每周例会",
        start_date=monday.strftime("%Y-%m-%d"),
        weekday=monday.isoweekday(),
        remind_time="09:30",
    )
    checker = ConflictChecker(service)

    conflicts = checker.check_input(
        "single", monday.strftime("%Y-%m-%d"), remind_start_time="09:30"
    )

    assert len(conflicts) == 1
    assert conflicts[0].name == "每周例会"


def test_single_conflicts_with_weekly(service):
    monday = next_monday()
    add(
        service,
        name="单日",
        start_date=monday.strftime("%Y-%m-%d"),
        remind_time="09:30",
    )
    checker = ConflictChecker(service)

    conflicts = checker.check_input(
        "weekly",
        monday.strftime("%Y-%m-%d"),
        weekday=monday.isoweekday(),
        remind_start_time="09:30",
    )

    assert len(conflicts) == 1
    assert conflicts[0].name == "单日"


def test_weekly_respects_repeat_end(service):
    start = next_monday()
    add(
        service,
        name="单次",
        start_date=(start + timedelta(days=7)).strftime("%Y-%m-%d"),
        remind_time="09:30",
    )
    checker = ConflictChecker(service)

    conflicts = checker.check_input(
        "weekly",
        start.strftime("%Y-%m-%d"),
        weekday=start.isoweekday(),
        remind_start_time="09:30",
        end_of_repeat=start.strftime("%Y-%m-%d"),
    )

    assert conflicts == []


def test_no_reminder_means_no_conflict(service):
    add(service)
    checker = ConflictChecker(service)

    assert checker.check_input("single", day(3), remind_start_time="") == []


def test_form_warns_but_saves_on_confirm(qapp, context):
    # TC-06.1
    service = ScheduleService(context.conn)
    add(service)
    dialog = ScheduleFormDialog(context, default_date=day(3))
    try:
        dialog.name_edit.setText("冲突日程")
        dialog._color_buttons[1].setChecked(True)
        dialog.reminder_check.setChecked(True)
        dialog.time_edit.setTime(QTime.fromString("10:00", "HH:mm"))
        asked = []
        dialog._ask_conflict_confirmation = lambda conflicts: asked.append(conflicts) or True

        assert dialog.save() is True

        assert len(asked) == 1
        assert len(asked[0]) == 1
        total = context.conn.execute(
            "SELECT COUNT(*) AS c FROM schedule"
        ).fetchone()["c"]
        assert total == 2
    finally:
        dialog.close()


def test_form_aborts_when_conflict_declined(qapp, context):
    service = ScheduleService(context.conn)
    add(service)
    dialog = ScheduleFormDialog(context, default_date=day(3))
    try:
        dialog.name_edit.setText("冲突日程")
        dialog._color_buttons[1].setChecked(True)
        dialog.reminder_check.setChecked(True)
        dialog.time_edit.setTime(QTime.fromString("10:00", "HH:mm"))
        dialog._ask_conflict_confirmation = lambda conflicts: False

        assert dialog.save() is False

        assert dialog.error_label.text() == "存在时间冲突，已取消保存"
        total = context.conn.execute(
            "SELECT COUNT(*) AS c FROM schedule"
        ).fetchone()["c"]
        assert total == 1
    finally:
        dialog.close()


def test_form_update_does_not_conflict_with_itself(qapp, context):
    service = ScheduleService(context.conn)
    schedule_id = add(service).value.id
    dialog = ScheduleFormDialog(context, schedule_id=schedule_id)
    try:
        asked = []
        dialog._ask_conflict_confirmation = lambda conflicts: asked.append(conflicts) or True
        dialog.name_edit.setText("改名")

        assert dialog.save() is True
        assert asked == []
    finally:
        dialog.close()


def test_conflict_box_lists_details(qapp, context):
    service = ScheduleService(context.conn)
    add(service, name="版本发布")
    dialog = ScheduleFormDialog(context, default_date=day(3))
    try:
        dialog.name_edit.setText("冲突日程")
        dialog._color_buttons[1].setChecked(True)
        dialog.reminder_check.setChecked(True)
        dialog.time_edit.setTime(QTime.fromString("10:00", "HH:mm"))
        conflicts = dialog._check_conflicts()
        box = dialog._build_conflict_box(conflicts)

        assert box.windowTitle() == "日程冲突"
        assert "版本发布" in box.informativeText()
        assert day(3) in box.informativeText()
        box.close()
    finally:
        dialog.close()
