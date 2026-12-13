"""单日日程表单测试（TC-01.1~01.5 界面侧、TC-08.2 表单选色提示）。"""

from datetime import date, timedelta

import pytest
from PyQt5.QtCore import QDate, QTime

from app.bootstrap import bootstrap
from app.services.color_service import ColorService
from app.services.schedule_service import ScheduleIn, ScheduleService
from app.ui.schedule_form_dialog import ScheduleFormDialog


def day(offset):
    return (date.today() + timedelta(days=offset)).strftime("%Y-%m-%d")


@pytest.fixture()
def context(isolated_data_dir, tmp_path):
    ctx = bootstrap(tmp_path / "config.local.json")
    yield ctx
    ctx.close()


@pytest.fixture()
def dialog(qapp, context):
    dlg = ScheduleFormDialog(context)
    yield dlg
    dlg.close()


def fill_valid(dlg, name="回归测试", color_ids=(1,)):
    dlg.name_edit.setText(name)
    dlg.content_edit.setPlainText("执行用例")
    for color_id, button in dlg._color_buttons.items():
        button.setChecked(color_id in color_ids)


def test_history_date_disables_reminder(qapp, dialog):
    # TC-01.2
    dialog.date_edit.setDate(QDate.currentDate().addDays(-1))

    assert dialog.reminder_check.isEnabled() is False
    assert dialog.reminder_check.isChecked() is False
    assert dialog.time_edit.isEnabled() is False


def test_today_keeps_reminder_enabled(qapp, dialog):
    dialog.date_edit.setDate(QDate.currentDate())

    assert dialog.reminder_check.isEnabled() is True


def test_blank_name_is_reported_and_not_saved(qapp, dialog, context):
    # TC-01.3
    fill_valid(dlg=dialog, name="   ")

    assert dialog.save() is False
    assert dialog.error_label.text() == "名称必填"
    assert ScheduleService(context.conn).list_by_date(day(0)) == []
    total = context.conn.execute("SELECT COUNT(*) AS c FROM schedule").fetchone()["c"]
    assert total == 0


def test_save_creates_schedule(qapp, dialog, context):
    # TC-01.1（数据侧；月视图渲染由 T-06 承接）
    fill_valid(dialog)
    dialog.date_edit.setDate(QDate.currentDate().addDays(1))
    dialog.reminder_check.setChecked(True)
    dialog.time_edit.setTime(QTime.fromString("10:30", "HH:mm"))

    assert dialog.save() is True

    views = ScheduleService(context.conn).list_by_date(day(1))
    assert len(views) == 1
    assert views[0].name == "回归测试"
    assert views[0].color_ids == (1,)
    assert views[0].remind_at.endswith("10:30")


def test_color_required_is_reported(qapp, dialog):
    dialog.name_edit.setText("无颜色日程")

    assert dialog.save() is False
    assert dialog.error_label.text() == "至少选择一种颜色"


def test_color_buttons_are_mutually_exclusive(qapp, dialog):
    dialog._color_buttons[1].setChecked(True)
    assert dialog.selected_color_ids() == (1,)

    dialog._color_buttons[3].setChecked(True)
    assert dialog.selected_color_ids() == (3,)
    assert dialog._color_buttons[1].isChecked() is False


def test_loaded_multi_color_schedule_uses_first_color(qapp, context):
    schedule_id = ScheduleService(context.conn).create(
        ScheduleIn(name="历史多色", start_date=day(2), color_ids=(1,))
    ).value.id
    # 模拟旧版本落库的多颜色数据
    context.conn.execute(
        "INSERT INTO schedule_color (schedule_id, color_id) VALUES (?, ?)",
        (schedule_id, 3),
    )

    dlg = ScheduleFormDialog(context, schedule_id=schedule_id)
    try:
        assert dlg.selected_color_ids() == (1,)
    finally:
        dlg.close()


def test_color_button_tooltip_shows_meaning(qapp, context):
    # TC-08.2（表单内选色提示）
    ColorService(context.conn).update_meaning(1, "版本发布")

    dlg = ScheduleFormDialog(context)
    try:
        assert dlg._color_buttons[1].toolTip() == "版本发布"
    finally:
        dlg.close()


def test_history_schedule_edit_locks_reminder_and_date(qapp, context):
    # TC-01.4
    service = ScheduleService(context.conn)
    schedule_id = service.create(
        ScheduleIn(name="历史日程", start_date=day(-3), color_ids=(2,))
    ).value.id

    dlg = ScheduleFormDialog(context, schedule_id=schedule_id)
    try:
        assert dlg.reminder_check.isEnabled() is False
        assert dlg.time_edit.isEnabled() is False
        assert dlg.date_edit.isEnabled() is False

        dlg.name_edit.setText("历史日程改名")
        assert dlg.save() is True

        assert service.get(schedule_id).name == "历史日程改名"
    finally:
        dlg.close()


def test_delete_requires_confirmation(qapp, context):
    # TC-01.5
    service = ScheduleService(context.conn)
    schedule_id = service.create(
        ScheduleIn(name="待删除", start_date=day(1), color_ids=(1,))
    ).value.id

    dlg = ScheduleFormDialog(context, schedule_id=schedule_id)
    try:
        dlg._confirm_delete = lambda: False
        assert dlg.delete() is False
        assert service.get(schedule_id) is not None

        dlg._confirm_delete = lambda: True
        assert dlg.delete() is True
        assert service.get(schedule_id) is None
    finally:
        dlg.close()


def test_content_length_is_capped_in_editor(qapp, dialog):
    dialog.content_edit.setPlainText("字" * 2100)

    assert len(dialog.content_edit.toPlainText()) == 2000
    assert dialog.content_counter.text() == "2000/2000"


def test_past_moment_offers_saving_without_reminder(qapp, context):
    dlg = ScheduleFormDialog(context)
    try:
        fill_valid(dlg)
        dlg.date_edit.setDate(QDate.currentDate())
        dlg.reminder_check.setChecked(True)
        dlg.time_edit.setTime(QTime.fromString("00:01", "HH:mm"))
        dlg._ask_save_without_reminder = lambda message: True

        assert dlg.save() is True

        views = ScheduleService(context.conn).list_by_date(day(0))
        assert views[0].reminder_enabled is False
    finally:
        dlg.close()
