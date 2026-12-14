"""年视图测试（v0.6.0）：十二宫格与日程点阵。"""

from datetime import date, timedelta

import pytest

from app.bootstrap import bootstrap
from app.services.schedule_service import ScheduleIn, ScheduleService
from app.ui.year_view import YearView


@pytest.fixture()
def context(isolated_data_dir, tmp_path):
    ctx = bootstrap(tmp_path / "config.local.json")
    yield ctx
    ctx.close()


@pytest.fixture()
def view(qapp, context):
    widget = YearView(context)
    yield widget
    widget.close()


def test_year_title_and_navigation(qapp, view):
    current = view.year
    assert view.title_label.text() == "%d 年" % current

    view.go_next()
    assert view.year == current + 1
    assert view.title_label.text() == "%d 年" % (current + 1)

    view.go_today()
    assert view.year == date.today().year


def test_marks_cover_every_day_of_span(qapp, view, context):
    service = ScheduleService(context.conn)
    target = date.today() + timedelta(days=10)
    service.create(
        ScheduleIn(
            name="季度结算",
            start_date=target.strftime("%Y-%m-%d"),
            end_date=(target + timedelta(days=2)).strftime("%Y-%m-%d"),
            color_ids=(2,),
        )
    )
    marked = view.refresh()

    for offset in range(3):
        assert (target + timedelta(days=offset)).strftime("%Y-%m-%d") in marked
    assert (target + timedelta(days=3)).strftime("%Y-%m-%d") not in marked
    assert view.canvas.has_marks(target.year, target.month) is True


def test_clicking_month_requests_month_view(qapp, view):
    received = []
    view.monthRequested.connect(lambda year, month: received.append((year, month)))

    view.canvas.monthClicked.emit(view.year, 3)

    assert received == [(view.year, 3)]
