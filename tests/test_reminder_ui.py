"""提醒通知与过期标记的界面测试（FR-07 / TC-07.2）。"""

from datetime import datetime, timedelta

import pytest
from PyQt5.QtWidgets import QApplication, QLabel

from app.bootstrap import bootstrap
from app.services.rules import DATETIME_FORMAT
from app.services.schedule_service import ScheduleIn, ScheduleService
from app.ui.list_view import ListView
from app.ui.reminder_ui import ReminderPopup, TrayNotifier


@pytest.fixture()
def context(isolated_data_dir, tmp_path):
    ctx = bootstrap(tmp_path / "config.local.json")
    yield ctx
    ctx.close()


def test_reminder_popup_shows_details(qapp):
    popup = ReminderPopup("回归验证", "2026-12-12 09:30")
    try:
        labels = [label.text() for label in popup.findChildren(QLabel)]
        assert popup.windowTitle() == "日程提醒"
        assert "回归验证" in labels
        assert "2026-12-12 09:30" in labels
    finally:
        popup.close()


def test_tray_notifier_emits_popup(qapp):
    app = QApplication.instance()
    notifier = TrayNotifier(app)
    try:
        popup = notifier.notify(1, "回归验证", "2026-12-12 09:30")
        assert popup.isVisible() is True
        labels = [label.text() for label in popup.findChildren(QLabel)]
        assert "回归验证" in labels
    finally:
        notifier.hide()
        notifier.tray.hide()


def test_list_view_marks_expired_reminder(qapp, context):
    # TC-07.2：列表显示"已过期"标记
    service = ScheduleService(context.conn)
    when = datetime.now().replace(second=0, microsecond=0) + timedelta(minutes=10)
    created = service.create(
        ScheduleIn(
            name="回归验证",
            start_date=when.strftime("%Y-%m-%d"),
            color_ids=(1,),
            reminder_enabled=True,
            remind_time=when.strftime("%H:%M"),
        )
    ).value
    context.conn.execute(
        "INSERT INTO reminder_log (schedule_id, remind_at, status)"
        " VALUES (?, ?, 'expired')",
        (created.id, (when - timedelta(days=1)).strftime(DATETIME_FORMAT)),
    )

    widget = ListView(context)
    try:
        assert widget.table.item(0, 3).text() == "%s（已过期）" % when.strftime("%H:%M")
    finally:
        widget.close()


def test_list_view_without_expired_has_plain_time(qapp, context):
    service = ScheduleService(context.conn)
    when = datetime.now().replace(second=0, microsecond=0) + timedelta(minutes=10)
    service.create(
        ScheduleIn(
            name="正常日程",
            start_date=when.strftime("%Y-%m-%d"),
            color_ids=(1,),
            reminder_enabled=True,
            remind_time=when.strftime("%H:%M"),
        )
    )

    widget = ListView(context)
    try:
        assert widget.table.item(0, 3).text() == when.strftime("%H:%M")
    finally:
        widget.close()
