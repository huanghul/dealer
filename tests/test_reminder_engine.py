"""提醒引擎测试（FR-07 / TC-07.1、TC-07.2）。"""

from datetime import datetime, timedelta

import pytest

from app.db.database import Database
from app.services.reminder_engine import GRACE_SECONDS, ReminderEngine
from app.services.rules import DATETIME_FORMAT
from app.services.schedule_service import ScheduleIn, SchedulePatch, ScheduleService


def moment(minutes=5):
    base = datetime.now().replace(second=0, microsecond=0)
    return base + timedelta(minutes=minutes)


def add_single(service, when, name="提醒日程"):
    return service.create(
        ScheduleIn(
            name=name,
            start_date=when.strftime("%Y-%m-%d"),
            color_ids=(1,),
            reminder_enabled=True,
            remind_time=when.strftime("%H:%M"),
        )
    ).value


@pytest.fixture()
def service(tmp_path):
    database = Database(tmp_path / "zheli.db")
    conn = database.initialize()
    yield ScheduleService(conn)
    conn.close()


@pytest.fixture()
def fired(service):
    events = []
    engine = ReminderEngine(
        service, notifier=lambda schedule_id, name, remind_at: events.append((schedule_id, name, remind_at))
    )
    engine.events = events
    return engine


def rows(engine):
    return engine._conn.execute("SELECT * FROM reminder_log").fetchall()


def test_materialize_single_reminder(fired, service):
    add_single(service, moment())
    engine = fired

    assert engine.materialize() == 1
    stored = rows(engine)
    assert len(stored) == 1
    assert stored[0]["status"] == "pending"


def test_materialize_is_idempotent(fired, service):
    add_single(service, moment())
    engine = fired

    engine.materialize()
    engine.materialize()

    assert len(rows(engine)) == 1


def test_materialize_multi_creates_two_reminders(fired, service):
    start = moment(60)
    end = moment(60 * 24 * 3)
    service.create(
        ScheduleIn(
            name="多日",
            start_date=start.strftime("%Y-%m-%d"),
            end_date=end.strftime("%Y-%m-%d"),
            color_ids=(1,),
            reminder_enabled=True,
            remind_time=start.strftime("%H:%M"),
            remind_end_time=end.strftime("%H:%M"),
        )
    )

    fired.materialize()

    assert len(rows(fired)) == 2


def test_materialize_weekly_occurrences(fired, service):
    start = datetime.now().date() + timedelta(days=2)
    service.create(
        ScheduleIn(
            name="每周例会",
            start_date=start.strftime("%Y-%m-%d"),
            color_ids=(1,),
            reminder_enabled=True,
            remind_time="09:30",
            weekday=start.isoweekday(),
        )
    )

    fired.materialize()

    # 7 天窗口内只会出现一次（下一次在 +9 天）
    assert len(rows(fired)) == 1


def test_materialize_horizon_is_seven_days(fired, service):
    far = datetime.now().replace(second=0, microsecond=0) + timedelta(days=10)
    add_single(service, far)

    fired.materialize()

    assert rows(fired) == []


def test_invalidate_requeues_after_change(fired, service):
    when = moment(5)
    created = add_single(service, when)
    engine = fired
    engine.materialize()
    old_count = len(rows(engine))

    new_time = (when + timedelta(minutes=30)).strftime("%H:%M")
    service.update(created.id, SchedulePatch(remind_time=new_time))
    engine.invalidate(created.id)

    stored = rows(engine)
    assert len(stored) == old_count
    assert stored[0]["remind_at"].endswith(new_time)


def test_expired_details_lists_name_and_time(fired, service):
    created = add_single(service, moment(60), name="历史提醒")
    engine = fired
    missed = datetime.now().replace(second=0, microsecond=0) - timedelta(hours=2)
    engine._conn.execute(
        "INSERT INTO reminder_log (schedule_id, remind_at, status) VALUES (?, ?, 'expired')",
        (created.id, missed.strftime(DATETIME_FORMAT)),
    )

    details = engine.expired_details()

    assert details == [(missed.strftime(DATETIME_FORMAT), "历史提醒")]


def test_daily_materialize_point_is_next_0005(fired):
    target = ReminderEngine._next_daily_point(
        datetime(2026, 12, 12, 10, 30)
    )

    assert target == datetime(2026, 12, 13, 0, 5)


def test_scan_fires_when_due(fired, service):
    # TC-07.1 数据侧：到点即触发
    when = moment(5)
    created = add_single(service, when, name="回归验证")
    engine = fired
    engine.materialize()

    engine.scan_once(now=when)

    assert engine.events == [
        (created.id, "回归验证", when.strftime(DATETIME_FORMAT))
    ]
    assert rows(engine)[0]["status"] == "fired"
    assert rows(engine)[0]["fired_at"] == when.strftime(DATETIME_FORMAT)


def test_scan_does_not_fire_twice(fired, service):
    when = moment(5)
    add_single(service, when)
    engine = fired
    engine.materialize()

    engine.scan_once(now=when)
    engine.scan_once(now=when + timedelta(seconds=30))

    assert len(engine.events) == 1


def test_scan_before_due_does_not_fire(fired, service):
    when = moment(30)
    add_single(service, when)
    engine = fired
    engine.materialize()

    engine.scan_once(now=when - timedelta(minutes=10))

    assert engine.events == []


def test_missed_reminder_is_not_resent(fired, service):
    # TC-07.2 数据侧：错过不补发
    when = moment(-10)
    engine = fired
    engine._conn.execute(
        "INSERT INTO reminder_log (schedule_id, remind_at, status) VALUES (1, ?, 'pending')",
        (when.strftime(DATETIME_FORMAT),),
    )

    engine.scan_once(now=datetime.now())

    assert engine.events == []
    assert rows(engine)[0]["status"] == "expired"


def test_startup_sweep_counts_expired(fired, service):
    created = add_single(service, moment(60))
    engine = fired
    missed = datetime.now().replace(second=0, microsecond=0) - timedelta(days=1)
    engine._conn.execute(
        "INSERT INTO reminder_log (schedule_id, remind_at, status) VALUES (?, ?, 'pending')",
        (created.id, missed.strftime(DATETIME_FORMAT)),
    )

    expired = engine.startup_sweep()

    assert expired == 1
    statuses = {row["remind_at"]: row["status"] for row in rows(engine)}
    assert statuses[missed.strftime(DATETIME_FORMAT)] == "expired"
    assert engine.events == []
    engine.stop()


def test_startup_sweep_materializes_future(fired, service):
    add_single(service, moment(60))
    engine = fired

    engine.startup_sweep()

    assert len(rows(engine)) == 1
    engine.stop()


def test_history_reminder_never_queued(fired, service):
    past = datetime.now().replace(second=0, microsecond=0) - timedelta(days=3)
    service.create(
        ScheduleIn(
            name="历史",
            start_date=past.strftime("%Y-%m-%d"),
            color_ids=(1,),
            reminder_enabled=False,
        )
    )

    fired.materialize()

    assert rows(fired) == []


def test_weekly_deleted_occurrence_has_no_reminder(fired, service):
    start = datetime.now().date() + timedelta(days=8)
    created = service.create(
        ScheduleIn(
            name="每周例会",
            start_date=start.strftime("%Y-%m-%d"),
            color_ids=(1,),
            reminder_enabled=True,
            remind_time="09:30",
            weekday=start.isoweekday(),
        )
    ).value
    service.delete(created.id, scope="once", occur_date=start.strftime("%Y-%m-%d"))

    fired.materialize()

    remind_ats = [row["remind_at"] for row in rows(fired)]
    assert "%s 09:30" % start.strftime("%Y-%m-%d") not in remind_ats


def test_grace_window_boundary(fired, service):
    when = moment(-2)
    engine = fired
    engine._conn.execute(
        "INSERT INTO reminder_log (schedule_id, remind_at, status) VALUES (1, ?, 'pending')",
        (when.strftime(DATETIME_FORMAT),),
    )

    engine.scan_once(now=datetime.now())

    if (datetime.now() - when).total_seconds() > GRACE_SECONDS:
        assert rows(engine)[0]["status"] == "expired"
    else:
        assert rows(engine)[0]["status"] == "fired"
