"""月视图色带布局测试（FR-02.2 / TC-02.1）。"""

from app.services.schedule_service import ScheduleView
from app.ui.calendar_layout import month_band_segments, month_grid


def view(schedule_id, start_date, end_date, color_ids=(1,), name="日程"):
    return ScheduleView(
        id=schedule_id,
        type="single" if start_date == end_date else "multi",
        name=name,
        content="",
        start_date=start_date,
        end_date=end_date,
        reminder_enabled=False,
        remind_at="",
        remind_end_at="",
        color_ids=color_ids,
        is_history=False,
    )


def test_month_grid_starts_on_monday_and_covers_month():
    grid = month_grid(2026, 12)

    assert len(grid) == 6
    assert all(len(week) == 7 for week in grid)
    assert grid[0][0].weekday() == 0
    assert grid[0][0].isoformat() == "2026-11-30"
    days = [day for week in grid for day in week if day.month == 12]
    assert len(days) == 31


def test_multi_day_band_is_split_by_week():
    # TC-02.1：2026-12-10 ~ 2026-12-15 跨两个周行，色带连续
    segments = month_band_segments([view(1, "2026-12-10", "2026-12-15")], 2026, 12)

    assert len(segments) == 2
    first, second = segments
    assert (first.week, first.col_start, first.col_end) == (1, 3, 6)
    assert (second.week, second.col_start, second.col_end) == (2, 0, 1)
    assert first.opens_left is False and first.opens_right is True
    assert second.opens_left is True and second.opens_right is False


def test_single_day_band_within_one_cell():
    segments = month_band_segments([view(1, "2026-12-12", "2026-12-12")], 2026, 12)

    assert len(segments) == 1
    assert (segments[0].week, segments[0].col_start, segments[0].col_end) == (1, 5, 5)


def test_cross_month_band_opens_left():
    segments = month_band_segments([view(1, "2026-11-28", "2026-12-03")], 2026, 12)

    assert len(segments) == 1
    assert (segments[0].week, segments[0].col_start, segments[0].col_end) == (0, 0, 3)
    assert segments[0].opens_left is True
    assert segments[0].opens_right is False


def test_multi_color_schedule_stacks_thin_bands():
    segments = month_band_segments(
        [view(1, "2026-12-12", "2026-12-12", color_ids=(1, 3, 5))], 2026, 12
    )

    assert [segment.color_id for segment in segments] == [1, 3, 5]
    assert [segment.lane for segment in segments] == [0, 1, 2]


def test_overlapping_schedules_use_different_lanes():
    segments = month_band_segments(
        [
            view(1, "2026-12-12", "2026-12-12", name="A"),
            view(2, "2026-12-12", "2026-12-14", name="B"),
        ],
        2026,
        12,
    )

    lanes = {segment.lane for segment in segments}
    assert len(lanes) == 2


def test_schedules_outside_month_are_ignored():
    segments = month_band_segments([view(1, "2026-10-01", "2026-10-03")], 2026, 12)

    assert segments == []
