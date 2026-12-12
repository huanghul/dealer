"""列表视图与筛选测试（FR-05 / TC-05.1、TC-05.2）。"""

from datetime import date, timedelta

import pytest

from app.bootstrap import bootstrap
from app.db.database import Database
from app.services.schedule_service import ScheduleIn, ScheduleService
from app.ui.list_view import ListView


def day(offset):
    return (date.today() + timedelta(days=offset)).strftime("%Y-%m-%d")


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


def seed(service):
    for index in range(3):
        service.create(
            ScheduleIn(
                name="回归测试 %d" % index,
                start_date=day(1 + index),
                color_ids=(1,),
            )
        )
    for index in range(7):
        service.create(
            ScheduleIn(
                name="联调任务 %d" % index,
                start_date=day(10 + index),
                color_ids=(6,),
            )
        )


def test_keyword_matches_name(service):
    # TC-05.1
    seed(service)

    result = service.list(keyword="回归")

    assert len(result) == 3
    assert all("回归" in view.name for view in result)


def test_keyword_matches_content(service):
    service.create(
        ScheduleIn(name="联调", start_date=day(1), content="包含回归字样的说明", color_ids=(1,))
    )
    service.create(ScheduleIn(name="无关", start_date=day(2), color_ids=(1,)))

    assert [view.name for view in service.list(keyword="回归")] == ["联调"]


def test_color_filter(service):
    seed(service)

    assert len(service.list(color_ids=[6])) == 7
    assert len(service.list(color_ids=[1, 6])) == 10


def test_keyword_and_color_combined(service):
    # TC-05.2：交集
    seed(service)

    result = service.list(keyword="回归", color_ids=[6])

    assert result == []


def test_keyword_and_color_intersection(service):
    service.create(ScheduleIn(name="回归-红色", start_date=day(1), color_ids=(1,)))
    service.create(ScheduleIn(name="回归-蓝色", start_date=day(2), color_ids=(6,)))
    service.create(ScheduleIn(name="联调-红色", start_date=day(3), color_ids=(1,)))

    names = [view.name for view in service.list(keyword="回归", color_ids=[1])]

    assert names == ["回归-红色"]


def test_month_filter(service):
    today = date.today()
    service.create(ScheduleIn(name="本月", start_date=day(1), color_ids=(1,)))
    service.create(ScheduleIn(name="下月", start_date=day(40), color_ids=(1,)))
    service.create(
        ScheduleIn(name="跨月", start_date=day(1), end_date=day(40), color_ids=(1,))
    )

    names = [view.name for view in service.list(month=today.strftime("%Y-%m"))]

    assert "本月" in names
    assert "跨月" in names
    assert "下月" not in names


def test_list_includes_all_types(service):
    service.create(ScheduleIn(name="单日", start_date=day(1), color_ids=(1,)))
    service.create(
        ScheduleIn(name="多日", start_date=day(1), end_date=day(3), color_ids=(1,))
    )
    service.create(
        ScheduleIn(
            name="固定",
            start_date=day(1),
            color_ids=(1,),
            weekday=1,
            reminder_enabled=True,
            remind_time="09:00",
        )
    )

    types = sorted(view.type for view in service.list())

    assert types == ["multi", "single", "weekly"]


def test_empty_keyword_returns_all(service):
    seed(service)

    assert len(service.list(keyword="   ")) == 10


def test_list_view_filters_by_keyword(qapp, context):
    # TC-05.1 界面侧
    seed(ScheduleService(context.conn))
    widget = ListView(context)
    try:
        assert widget.row_count() == 10

        widget.keyword_edit.setText("回归")

        assert widget.row_count() == 3
        assert widget.visible_names() == ["回归测试 0", "回归测试 1", "回归测试 2"]
    finally:
        widget.close()


def test_list_view_filters_by_color(qapp, context):
    seed(ScheduleService(context.conn))
    widget = ListView(context)
    try:
        widget._color_buttons[6].setChecked(True)

        assert widget.row_count() == 7
    finally:
        widget.close()


def test_list_view_combines_keyword_and_color(qapp, context):
    # TC-05.2
    seed(ScheduleService(context.conn))
    widget = ListView(context)
    try:
        widget.keyword_edit.setText("回归")
        widget._color_buttons[1].setChecked(True)

        assert widget.row_count() == 3

        widget._color_buttons[6].setChecked(True)

        assert widget.row_count() == 3
    finally:
        widget.close()


def test_list_view_shows_type_and_reminder(qapp, context):
    service = ScheduleService(context.conn)
    service.create(
        ScheduleIn(
            name="带提醒",
            start_date=day(1),
            color_ids=(1,),
            reminder_enabled=True,
            remind_time="09:30",
        )
    )
    widget = ListView(context)
    try:
        assert widget.table.item(0, 2).text() == "单日"
        assert widget.table.item(0, 3).text() == "09:30"
        assert widget.count_label.text() == "共 1 条"
    finally:
        widget.close()
