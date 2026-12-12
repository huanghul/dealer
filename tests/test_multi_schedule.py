"""多日日程服务测试（FR-02 / TC-02.1~02.3）。"""

from datetime import date, timedelta

import pytest

from app.db.database import Database
from app.services.schedule_service import ScheduleIn, SchedulePatch, ScheduleService


def day(offset):
    return (date.today() + timedelta(days=offset)).strftime("%Y-%m-%d")


@pytest.fixture()
def service(tmp_path):
    database = Database(tmp_path / "zheli.db")
    conn = database.initialize()
    yield ScheduleService(conn)
    conn.close()


def make_multi(service, **overrides):
    fields = {
        "name": "版本验证",
        "start_date": day(1),
        "end_date": day(5),
        "content": "验证范围",
        "color_ids": (1,),
        "reminder_enabled": False,
    }
    fields.update(overrides)
    return service.create(ScheduleIn(**fields))


def test_create_multi_day_schedule(service):
    result = make_multi(service)

    assert result.ok
    view = result.value
    assert view.type == "multi"
    assert view.start_date == day(1)
    assert view.end_date == day(5)
    assert view.color_ids == (1,)


def test_same_start_and_end_becomes_single(service):
    result = make_multi(service, start_date=day(2), end_date=day(2))

    assert result.ok
    assert result.value.type == "single"


def test_end_before_start_is_rejected(service):
    # TC-02.3
    result = make_multi(service, start_date=day(5), end_date=day(2))

    assert not result.ok
    assert result.code == "END_BEFORE_START"
    assert result.message == "结束日期不能早于开始日期"
    total = service._conn.execute("SELECT COUNT(*) AS c FROM schedule").fetchone()["c"]
    assert total == 0


def test_multi_day_reminders_are_stored_on_both_ends(service):
    result = make_multi(
        service,
        reminder_enabled=True,
        remind_time="09:15",
        remind_end_time="18:45",
    )

    assert result.ok
    assert result.value.remind_at == "%s 09:15" % day(1)
    assert result.value.remind_end_at == "%s 18:45" % day(5)


def test_start_reminder_must_be_a_time_of_day(service):
    # TC-02.2：开始提醒不能带其它日期
    result = make_multi(
        service,
        reminder_enabled=True,
        remind_time="%s 09:15" % day(9),
        remind_end_time="18:00",
    )

    assert not result.ok
    assert result.code == "REMIND_TIME_INVALID"


def test_history_multi_day_rejects_reminder(service):
    result = make_multi(
        service,
        start_date=day(-5),
        end_date=day(-2),
        reminder_enabled=True,
        remind_time="09:00",
        remind_end_time="18:00",
    )

    assert not result.ok
    assert result.code == "REMINDER_NOT_ALLOWED_FOR_HISTORY"


def test_history_multi_day_can_be_created_without_reminder(service):
    result = make_multi(service, start_date=day(-5), end_date=day(-2))

    assert result.ok
    assert result.value.is_history is True


def test_cross_past_to_future_only_keeps_end_reminder(service):
    result = make_multi(
        service,
        start_date=day(-2),
        end_date=day(4),
        reminder_enabled=True,
        remind_time="09:00",
        remind_end_time="17:30",
    )

    assert result.ok
    assert result.value.remind_at == ""
    assert result.value.remind_end_at == "%s 17:30" % day(4)


def test_cross_past_to_future_edit_rules(service):
    schedule_id = make_multi(service, start_date=day(-2), end_date=day(4)).value.id

    renamed = service.update(
        schedule_id, SchedulePatch(name="改名", color_ids=(2, 3))
    )
    assert renamed.ok
    assert renamed.value.name == "改名"
    assert renamed.value.color_ids == (2, 3)

    start_reminder = service.update(schedule_id, SchedulePatch(remind_time="08:00"))
    assert not start_reminder.ok
    assert start_reminder.code == "REMINDER_IMMUTABLE"

    end_reminder = service.update(
        schedule_id,
        SchedulePatch(reminder_enabled=True, remind_end_time="16:20"),
    )
    assert end_reminder.ok
    assert end_reminder.value.remind_end_at == "%s 16:20" % day(4)

    date_change = service.update(schedule_id, SchedulePatch(start_date=day(1)))
    assert not date_change.ok
    assert date_change.code == "DATE_IMMUTABLE"


def test_future_multi_day_all_fields_are_editable(service):
    schedule_id = make_multi(service).value.id

    result = service.update(
        schedule_id,
        SchedulePatch(
            name="改期",
            content="新范围",
            color_ids=(5,),
            start_date=day(2),
            end_date=day(9),
            reminder_enabled=True,
            remind_time="10:00",
            remind_end_time="20:00",
        ),
    )

    assert result.ok
    assert result.value.start_date == day(2)
    assert result.value.end_date == day(9)
    assert result.value.remind_at == "%s 10:00" % day(2)
    assert result.value.remind_end_at == "%s 20:00" % day(9)


def test_update_rejects_end_before_start(service):
    schedule_id = make_multi(service).value.id

    result = service.update(schedule_id, SchedulePatch(end_date=day(0)))

    assert not result.ok
    assert result.code == "END_BEFORE_START"


def test_delete_multi_day_schedule(service):
    schedule_id = make_multi(service).value.id

    assert service.delete(schedule_id).ok
    assert service.get(schedule_id) is None


def test_list_by_date_includes_covered_days(service):
    make_multi(service, start_date=day(1), end_date=day(4))

    assert len(service.list_by_date(day(1))) == 1
    assert len(service.list_by_date(day(3))) == 1
    assert service.list_by_date(day(5)) == []


def test_list_overlapping_returns_intersecting_schedules(service):
    make_multi(service, name="跨月", start_date=day(-3), end_date=day(2))
    make_multi(service, name="本月外", start_date=day(40), end_date=day(45))

    views = service.list_overlapping(day(-7), day(7))

    assert [view.name for view in views] == ["跨月"]
