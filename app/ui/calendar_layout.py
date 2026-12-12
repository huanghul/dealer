"""月视图色带布局计算（FR-02.2、FR-04；纯函数，便于测试）。"""

from dataclasses import dataclass
from datetime import date, timedelta

from app.services.rules import parse_date

WEEKS_IN_GRID = 6
DAYS_IN_WEEK = 7


@dataclass
class BandSegment:
    schedule_id: int
    name: str
    week: int
    lane: int
    col_start: int
    col_end: int
    color_id: int
    opens_left: bool
    opens_right: bool


def month_grid(year, month):
    """返回 6×7 日期矩阵，行列均以周一为起点。"""
    first = date(year, month, 1)
    grid_start = first - timedelta(days=first.weekday())
    return [
        [grid_start + timedelta(days=week * DAYS_IN_WEEK + col) for col in range(DAYS_IN_WEEK)]
        for week in range(WEEKS_IN_GRID)
    ]


def month_band_segments(schedules, year, month):
    """把与本月有交集的日程切成按周分段的色带。

    一条日程的每个颜色占一条细色带，纵向相邻堆叠。
    """
    grid = month_grid(year, month)
    occupancy = [[] for _ in range(WEEKS_IN_GRID)]
    segments = []

    for view in sorted(schedules, key=lambda item: (item.start_date, item.id)):
        start = parse_date(view.start_date)
        end = parse_date(view.end_date)
        if start is None or end is None:
            continue
        color_ids = tuple(view.color_ids) or (0,)

        for week_index, week in enumerate(grid):
            week_start, week_end = week[0], week[-1]
            if end < week_start or start > week_end:
                continue
            col_start = max(0, (max(start, week_start) - week_start).days)
            col_end = min(DAYS_IN_WEEK - 1, (min(end, week_end) - week_start).days)
            lane = _first_fit(occupancy[week_index], col_start, col_end, len(color_ids))
            for offset, color_id in enumerate(color_ids):
                segments.append(
                    BandSegment(
                        schedule_id=view.id,
                        name=view.name,
                        week=week_index,
                        lane=lane + offset,
                        col_start=col_start,
                        col_end=col_end,
                        color_id=color_id,
                        opens_left=start < week_start,
                        opens_right=end > week_end,
                    )
                )
    return segments


def _first_fit(occupied_lanes, col_start, col_end, block_size):
    """在每週内找到能横向排开 block_size 条色带的最小空闲槽位。"""
    columns = set(range(col_start, col_end + 1))
    lane = 0
    while True:
        while len(occupied_lanes) < lane + block_size:
            occupied_lanes.append(set())
        if all(
            not (occupied_lanes[index] & columns)
            for index in range(lane, lane + block_size)
        ):
            for index in range(lane, lane + block_size):
                occupied_lanes[index] |= columns
            return lane
        lane += 1
