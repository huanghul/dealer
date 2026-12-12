"""固定每周工作日测试（FR-03 / TC-03.1~03.4）。"""

from datetime import date, timedelta

import pytest

from app.db.database import Database
from app.services.schedule_service import ScheduleIn, SchedulePatch, ScheduleService


def fmt(value):
    return value.strftime("%Y-%m-%d")


def next_weekday(weekday=1):
    """下一个指定星期（严格晚于今天）。"""
    today = date.today()
    delta = (weekday - today.isoweekday()) % 7 or 7
    return today + timedelta(days=delta)


@pytest.fixture()
def service(tmp_path):
    database = Database(tmp_path / "zheli.db")
    conn = database.initialize()
    yield ScheduleService(conn)
    conn.close()


def make_weekly(service, **overrides):
    fields = {
        "name": "每日站会",
        "start_date": fmt(next_weekday(1)),
        "color_ids": (1,),
        "reminder_enabled": True,
        "remind_time": "09:30",
        "weekday": 1,
    }
    fields.update(overrides)
    return service.create(ScheduleIn(**fields))


def test_create_weekly_schedule(service):
    result = make_weekly(service)

    assert result.ok
    view = result.value
    assert view.type == "weekly"
    assert view.weekday == 1
    assert view.remind_at == "09:30"
    assert view.start_date == fmt(next_weekday(1))


def test_start_date_must_be_after_today(service):
    today = fmt(date.today())

    assert make_weekly(service, start_date=today).code == "START_DATE_TOO_EARLY"
    assert make_weekly(service, start_date=fmt(date.today() - timedelta(days=1))).code == "START_DATE_TOO_EARLY"


def test_invalid_weekday_is_rejected(service):
    assert make_weekly(service, weekday=0).code == "WEEKDAY_INVALID"
    assert make_weekly(service, weekday=8).code == "WEEKDAY_INVALID"


def test_repeat_end_before_start_is_rejected(service):
    start = next_weekday(1)
    result = make_weekly(
        service, start_date=fmt(start), end_of_repeat=fmt(start - timedelta(days=1))
    )

    assert result.code == "END_BEFORE_START"


def test_occurrences_repeat_every_week(service):
    # TC-03.2 数据侧：下月起每周一均出现
    start = next_weekday(1)
    make_weekly(service, start_date=fmt(start))

    views = service.occurrences(fmt(start), fmt(start + timedelta(days=27)))

    assert len(views) == 4
    assert [view.start_date for view in views] == [
        fmt(start + timedelta(days=7 * index)) for index in range(4)
    ]
    assert all(view.remind_at == "%s 09:30" % view.start_date for view in views)


def test_occurrences_respect_repeat_end(service):
    start = next_weekday(1)
    make_weekly(
        service, start_date=fmt(start), end_of_repeat=fmt(start + timedelta(days=7))
    )

    views = service.occurrences(fmt(start), fmt(start + timedelta(days=28)))

    assert len(views) == 2


def test_modify_single_occurrence_only_creates_exception(service):
    # TC-03.3
    start = next_weekday(1)
    schedule_id = make_weekly(service, start_date=fmt(start)).value.id
    target = fmt(start + timedelta(days=7))

    result = service.update(
        schedule_id,
        SchedulePatch(name="临时改期", occur_date=fmt(start + timedelta(days=8))),
        scope="once",
        occur_date=target,
    )

    assert result.ok
    exceptions = service._conn.execute(
        "SELECT occur_date, action FROM schedule_exception WHERE schedule_id = ?",
        (schedule_id,),
    ).fetchall()
    assert len(exceptions) == 1
    assert exceptions[0]["occur_date"] == target
    assert exceptions[0]["action"] == "modify"

    views = service.occurrences(fmt(start), fmt(start + timedelta(days=14)))
    by_date = {view.start_date: view.name for view in views}
    assert target not in by_date
    assert by_date[fmt(start + timedelta(days=8))] == "临时改期"
    assert by_date[fmt(start)] == "每日站会"


def test_delete_single_occurrence_keeps_others(service):
    start = next_weekday(1)
    schedule_id = make_weekly(service, start_date=fmt(start)).value.id
    target = fmt(start + timedelta(days=7))

    assert service.delete(schedule_id, scope="once", occur_date=target).ok

    views = service.occurrences(fmt(start), fmt(start + timedelta(days=14)))
    dates = [view.start_date for view in views]
    assert target not in dates
    assert fmt(start) in dates


def test_delete_all_future_removes_record(service):
    # TC-03.4
    schedule_id = make_weekly(service).value.id

    assert service.delete(schedule_id, scope="all_future").ok

    assert service.get(schedule_id) is None
    total = service._conn.execute("SELECT COUNT(*) AS c FROM schedule").fetchone()["c"]
    assert total == 0


def test_occurrence_must_exist(service):
    schedule_id = make_weekly(service).value.id

    result = service.update(
        schedule_id,
        SchedulePatch(name="x"),
        scope="once",
        occur_date=fmt(next_weekday(2)),
    )

    assert result.code == "OCCURRENCE_NOT_FOUND"
    assert service.delete(schedule_id, scope="once", occur_date=fmt(date.today())).code == "OCCURRENCE_NOT_FOUND"


def test_occurrence_requires_date(service):
    schedule_id = make_weekly(service).value.id

    assert service.update(schedule_id, SchedulePatch(name="x"), scope="once").code == "OCCURRENCE_REQUIRED"


def test_occurrence_cannot_move_into_past(service):
    start = next_weekday(1)
    schedule_id = make_weekly(service, start_date=fmt(start)).value.id

    result = service.update(
        schedule_id,
        SchedulePatch(occur_date=fmt(date.today() - timedelta(days=1))),
        scope="once",
        occur_date=fmt(start),
    )

    assert result.code == "DATE_INVALID"


def test_started_weekly_locks_schedule_date_and_weekday(service):
    schedule_id = make_weekly(service).value.id
    service._conn.execute(
        "UPDATE schedule SET start_date = ?, end_date = ? WHERE id = ?",
        (fmt(date.today()), fmt(date.today()), schedule_id),
    )

    assert service.update(schedule_id, SchedulePatch(name="改名")).ok
    assert service.update(schedule_id, SchedulePatch(weekday=3)).code == "DATE_IMMUTABLE"
    assert (
        service.update(schedule_id, SchedulePatch(start_date=fmt(next_weekday(2)))).code
        == "DATE_IMMUTABLE"
    )


def test_future_weekly_can_change_weekday_and_start(service):
    schedule_id = make_weekly(service).value.id
    new_start = fmt(next_weekday(3))

    result = service.update(
        schedule_id, SchedulePatch(weekday=3, start_date=new_start)
    )

    assert result.ok
    assert result.value.weekday == 3
    assert result.value.start_date == new_start


def test_list_overlapping_includes_weekly_occurrences(service):
    start = next_weekday(1)
    make_weekly(service, start_date=fmt(start))

    views = service.list_overlapping(fmt(start), fmt(start + timedelta(days=6)))

    assert [view.type for view in views] == ["weekly"]
    assert views[0].start_date == fmt(start)
