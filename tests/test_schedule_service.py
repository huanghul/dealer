"""单日日程服务测试（FR-01 / TC-01.1~01.5 数据侧）。"""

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


def make(service, **overrides):
    fields = {
        "name": "回归测试",
        "start_date": day(1),
        "content": "执行用例",
        "color_ids": (1,),
        "reminder_enabled": False,
        "remind_time": "",
    }
    fields.update(overrides)
    return service.create(ScheduleIn(**fields))


def count(service):
    return service._conn.execute("SELECT COUNT(*) AS c FROM schedule").fetchone()["c"]


def test_create_single_day_schedule(service):
    result = make(service, color_ids=(1,))

    assert result.ok
    view = result.value
    assert view.type == "single"
    assert view.start_date == day(1)
    assert view.end_date == day(1)
    assert view.color_ids == (1,)
    assert view.is_history is False
    assert count(service) == 1


def test_name_is_required_and_nothing_is_saved(service):
    result = make(service, name="   ")

    assert not result.ok
    assert result.code == "NAME_REQUIRED"
    assert count(service) == 0


def test_name_length_limit(service):
    assert make(service, name="字" * 50).ok
    too_long = make(service, name="字" * 51)
    assert not too_long.ok
    assert too_long.code == "NAME_TOO_LONG"


def test_name_is_trimmed(service):
    assert make(service, name="  版本验证  ").value.name == "版本验证"


def test_content_length_limit(service):
    assert make(service, content="字" * 2000).ok
    too_long = make(service, content="字" * 2001)
    assert not too_long.ok
    assert too_long.code == "CONTENT_TOO_LONG"


def test_at_least_one_color_is_required(service):
    result = make(service, color_ids=())

    assert not result.ok
    assert result.code == "COLOR_REQUIRED"


def test_unknown_color_is_rejected(service):
    result = make(service, color_ids=(1, 99))

    assert not result.ok
    assert result.code == "COLOR_NOT_FOUND"
    assert count(service) == 0


def test_duplicate_colors_are_deduplicated(service):
    assert make(service, color_ids=(2, 2)).value.color_ids == (2,)


def test_multiple_colors_are_rejected(service):
    result = make(service, color_ids=(1, 3))

    assert not result.ok
    assert result.code == "COLOR_MULTIPLE"
    assert count(service) == 0


def test_invalid_date_format(service):
    result = make(service, start_date="2026/12/12")

    assert not result.ok
    assert result.code == "DATE_INVALID"


def test_history_date_can_be_created_without_reminder(service):
    result = make(service, start_date=day(-1))

    assert result.ok
    assert result.value.is_history is True
    assert result.value.reminder_enabled is False


def test_history_date_rejects_reminder(service):
    result = make(
        service, start_date=day(-1), reminder_enabled=True, remind_time="09:00"
    )

    assert not result.ok
    assert result.code == "REMINDER_NOT_ALLOWED_FOR_HISTORY"
    assert count(service) == 0


def test_invalid_reminder_time(service):
    result = make(service, reminder_enabled=True, remind_time="25:99")

    assert not result.ok
    assert result.code == "REMIND_TIME_INVALID"


def test_reminder_is_stored_with_date_and_minute(service):
    result = make(service, reminder_enabled=True, remind_time="09:30")

    assert result.ok
    assert result.value.remind_at == "%s 09:30" % day(1)


def test_past_moment_today_is_rejected(service):
    result = make(
        service, start_date=day(0), reminder_enabled=True, remind_time="00:01"
    )

    assert not result.ok
    assert result.code == "REMIND_TIME_PASSED"


def test_future_schedule_all_fields_are_editable(service):
    schedule_id = make(service).value.id

    result = service.update(
        schedule_id,
        SchedulePatch(
            name="改期",
            content="新事项",
            color_ids=(4,),
            reminder_enabled=True,
            remind_time="14:15",
            start_date=day(3),
        ),
    )

    assert result.ok
    view = result.value
    assert view.name == "改期"
    assert view.content == "新事项"
    assert view.color_ids == (4,)
    assert view.start_date == day(3)
    assert view.end_date == day(3)
    assert view.remind_at == "%s 14:15" % day(3)


def test_history_schedule_allows_text_and_color_changes(service):
    schedule_id = make(service, start_date=day(-2)).value.id

    result = service.update(
        schedule_id, SchedulePatch(name="补记", content="补充说明", color_ids=(2,))
    )

    assert result.ok
    assert result.value.name == "补记"
    assert result.value.color_ids == (2,)


def test_history_schedule_rejects_reminder_change(service):
    schedule_id = make(service, start_date=day(-2)).value.id

    result = service.update(schedule_id, SchedulePatch(reminder_enabled=True))

    assert not result.ok
    assert result.code == "REMINDER_IMMUTABLE"


def test_history_schedule_rejects_date_change(service):
    schedule_id = make(service, start_date=day(-2)).value.id

    result = service.update(schedule_id, SchedulePatch(start_date=day(5)))

    assert not result.ok
    assert result.code == "DATE_IMMUTABLE_FOR_HISTORY"


def test_delete_removes_schedule_and_colors(service):
    schedule_id = make(service, color_ids=(1,)).value.id

    assert service.delete(schedule_id).ok

    assert service.get(schedule_id) is None
    assert count(service) == 0
    remaining = service._conn.execute(
        "SELECT COUNT(*) AS c FROM schedule_color WHERE schedule_id = ?", (schedule_id,)
    ).fetchone()["c"]
    assert remaining == 0


def test_delete_missing_schedule(service):
    result = service.delete(9999)

    assert not result.ok
    assert result.code == "SCHEDULE_NOT_FOUND"


def test_update_missing_schedule(service):
    result = service.update(9999, SchedulePatch(name="不存在"))

    assert not result.ok
    assert result.code == "SCHEDULE_NOT_FOUND"


def test_list_by_date_orders_by_reminder_time(service):
    target = day(2)
    make(service, name="晚间", start_date=target, reminder_enabled=True, remind_time="18:00")
    make(service, name="上午", start_date=target, reminder_enabled=True, remind_time="09:00")
    make(service, name="无提醒", start_date=target)
    make(service, name="别的日子", start_date=day(4))

    names = [view.name for view in service.list_by_date(target)]

    assert names == ["上午", "晚间", "无提醒"]


def test_colors_are_replaced_on_update(service):
    schedule_id = make(service, color_ids=(1,)).value.id

    service.update(schedule_id, SchedulePatch(color_ids=(5,)))

    assert service.get(schedule_id).color_ids == (5,)
