"""T-09 自测：提醒引擎、过期处理与托盘通知（FR-07 / TC-07.1、TC-07.2）。"""

import os
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ZHELI_CONFIG", None)
os.environ.pop("ZHELI_DATA_DIR", None)

from PyQt5.QtWidgets import QApplication, QLabel

from app.bootstrap import bootstrap
from app.services.reminder_engine import ReminderEngine
from app.services.rules import DATETIME_FORMAT
from app.services.schedule_service import ScheduleIn, SchedulePatch, ScheduleService
from app.ui.list_view import ListView
from app.ui.reminder_ui import ExpiredRemindersDialog, ReminderPopup, TrayNotifier


def _patch_time(when):
    return SchedulePatch(remind_time=when.strftime("%H:%M"))

failures = []


def check(title, condition, detail=""):
    if condition:
        print("[PASS] %s" % title)
    else:
        print("[FAIL] %s %s" % (title, detail))
        failures.append(title)


def moment(minutes=5):
    base = datetime.now().replace(second=0, microsecond=0)
    return base + timedelta(minutes=minutes)


def main():
    workspace = Path(tempfile.mkdtemp(prefix="zheli-t09-"))
    os.environ["ZHELI_DATA_DIR"] = str(workspace / "data")
    context = bootstrap(workspace / "config.local.json")
    service = ScheduleService(context.conn)
    app = QApplication.instance() or QApplication([])
    events = []
    engine = ReminderEngine(
        service,
        notifier=lambda schedule_id, name, remind_at: events.append((schedule_id, name, remind_at)),
    )

    when = moment(5)
    created = service.create(
        ScheduleIn(
            name="回归验证",
            start_date=when.strftime("%Y-%m-%d"),
            color_ids=(1,),
            reminder_enabled=True,
            remind_time=when.strftime("%H:%M"),
        )
    ).value

    # 队列物化
    created_rows = engine.materialize()
    check("单日提醒入队", created_rows == 1, str(created_rows))
    check("重复物化不产生重复记录", engine.materialize() == 0)
    check("待触发数量可统计", engine.pending_count(now=when - timedelta(minutes=1)) == 1)

    # TC-07.1：到点触发（误差为 0，实际运行由 5 秒轮询保障 ≤5 秒）
    engine.scan_once(now=when)
    check(
        "到点触发通知且内容正确",
        events == [(created.id, "回归验证", when.strftime(DATETIME_FORMAT))],
        str(events),
    )
    status = context.conn.execute("SELECT status, fired_at FROM reminder_log").fetchone()
    check("提醒状态置为已触发", status["status"] == "fired", status["status"])
    check("记录触发时间", status["fired_at"] == when.strftime(DATETIME_FORMAT))

    # 不重复触发
    engine.scan_once(now=when + timedelta(seconds=15))
    check("同一条提醒不会重复弹出", len(events) == 1, str(len(events)))

    # TC-07.2：错过不补发
    events.clear()
    missed = datetime.now().replace(second=0, microsecond=0) - timedelta(days=1)
    engine._conn.execute(
        "INSERT INTO reminder_log (schedule_id, remind_at, status) VALUES (?, ?, 'pending')",
        (created.id, missed.strftime(DATETIME_FORMAT)),
    )
    expired = engine.startup_sweep()
    check("启动统计过期条数（已过期 1 条）", expired == 1, str(expired))
    check("过期提醒不补发通知", events == [], str(events))
    engine.scan_once(now=datetime.now())
    check("过期提醒依旧不触发", events == [], str(events))

    # 列表视图展示已过期标记
    widget = ListView(context)
    expired_text = widget.table.item(0, 3).text()
    check(
        "列表显示已过期标记",
        expired_text.endswith("（已过期）"),
        expired_text,
    )
    widget.close()

    # 历史日程不入队
    past = datetime.now().replace(second=0, microsecond=0) - timedelta(days=3)
    service.create(
        ScheduleIn(
            name="历史日程",
            start_date=past.strftime("%Y-%m-%d"),
            color_ids=(1,),
            reminder_enabled=False,
        )
    )
    before = context.conn.execute("SELECT COUNT(*) AS c FROM reminder_log").fetchone()["c"]
    engine.materialize()
    after = context.conn.execute("SELECT COUNT(*) AS c FROM reminder_log").fetchone()["c"]
    check("历史日程不进入提醒队列", before == after, "%s -> %s" % (before, after))

    # 固定日程按周次入队（7 天窗口）
    start = datetime.now().date() + timedelta(days=2)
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
    engine.materialize()
    weekly = context.conn.execute(
        "SELECT COUNT(*) AS c FROM reminder_log WHERE remind_at LIKE ?",
        ("% 09:30",),
    ).fetchone()["c"]
    check("固定日程在 7 天窗口内按周次入队", weekly == 1, str(weekly))

    # 编辑提醒后作废旧行并重新物化
    future = moment(30)
    edited = service.create(
        ScheduleIn(
            name="改时日程",
            start_date=future.strftime("%Y-%m-%d"),
            color_ids=(2,),
            reminder_enabled=True,
            remind_time=future.strftime("%H:%M"),
        )
    ).value
    engine.materialize()
    service.update(edited.id, _patch_time(future + timedelta(minutes=20)))
    engine.invalidate(edited.id)
    refreshed = context.conn.execute(
        "SELECT remind_at FROM reminder_log WHERE schedule_id = ?", (edited.id,)
    ).fetchall()
    check(
        "编辑提醒后仅保留新时刻",
        len(refreshed) == 1
        and refreshed[0]["remind_at"].endswith((future + timedelta(minutes=20)).strftime("%H:%M")),
        str([row["remind_at"] for row in refreshed]),
    )

    # 过期明细与"查看明细"对话框
    details = engine.expired_details()
    check(
        "过期明细含日程名称",
        any(name == "回归验证" for _, name in details),
        str(details),
    )
    expired_dialog = ExpiredRemindersDialog(details)
    check("查看明细对话框列出过期记录", expired_dialog.table.rowCount() == len(details))
    expired_dialog.close()

    # 通知 UI：应用内弹窗 + 托盘
    popup = ReminderPopup("回归验证", when.strftime(DATETIME_FORMAT))
    labels = [label.text() for label in popup.findChildren(QLabel)]
    check("应用内弹窗展示名称", "回归验证" in labels, str(labels))
    check("应用内弹窗展示提醒时刻", when.strftime(DATETIME_FORMAT) in labels)
    popup.close()

    notifier = TrayNotifier(app)
    tray_popup = notifier.notify(created.id, "回归验证", when.strftime(DATETIME_FORMAT))
    check(
        "托盘通知同时弹出应用内提示",
        tray_popup.isVisible() is True,
        str(tray_popup.isVisible()),
    )
    tray_popup.close()
    notifier.hide()

    # 定时器轮询路径：真实 QTimer 在 ≤5 秒内自动触发
    import time

    timer_events = []
    timer_engine = ReminderEngine(
        service,
        notifier=lambda schedule_id, name, remind_at: timer_events.append(remind_at),
        scan_interval_ms=200,
    )
    due = datetime.now() + timedelta(seconds=2)
    timer_engine._conn.execute(
        "INSERT INTO reminder_log (schedule_id, remind_at, status) VALUES (?, ?, 'pending')",
        (created.id, due.strftime(DATETIME_FORMAT)),
    )
    started_at = time.time()
    timer_engine.start()
    while time.time() - started_at < 6 and not timer_events:
        app.processEvents()
        time.sleep(0.05)
    elapsed = time.time() - started_at
    timer_engine.stop()
    check(
        "定时轮询在到期后 5 秒内自动触发提醒",
        bool(timer_events) and elapsed <= 7,
        "耗时 %.2fs" % elapsed,
    )

    engine.stop()
    check("引擎可停止", engine.is_running() is False)

    context.close()

    print("")
    if failures:
        print("T-09 自测失败 %d 项：%s" % (len(failures), "、".join(failures)))
        return 1
    print("T-09 自测全部通过")
    del app
    return 0


if __name__ == "__main__":
    sys.exit(main())
