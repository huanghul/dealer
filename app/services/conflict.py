"""冲突检测（FR-06）：同日同一提醒时刻，单日/多日/固定三类两两检测。"""

from dataclasses import dataclass
from datetime import timedelta

from app.services.rules import parse_date, today_str

MAX_WEEKLY_SCAN = 60


@dataclass
class Conflict:
    date: str
    time: str
    schedule_id: int
    name: str
    type: str

    def label(self):
        return "%s %s %s" % (self.date, self.time, self.name)


class ConflictChecker:
    def __init__(self, schedule_service):
        self._service = schedule_service
        # 最近一次 weekly 扫描是否因 MAX_WEEKLY_SCAN 上限被截断（供界面提示）
        self.last_scan_truncated = False

    def check_points(self, points, exclude_id=None):
        """points: [(YYYY-MM-DD, HH:MM)]，返回与之冲突的既有日程。"""
        conflicts = []
        seen = set()
        for day_text, time_text in points:
            for view in self._service.list_by_date(day_text):
                if view.id == exclude_id:
                    continue
                if not view.remind_at:
                    continue
                if view.remind_at[-5:] != time_text:
                    continue
                key = (day_text, time_text, view.id)
                if key in seen:
                    continue
                seen.add(key)
                conflicts.append(
                    Conflict(day_text, time_text, view.id, view.name, view.type)
                )
        return conflicts

    def check_input(
        self,
        schedule_type,
        start_date,
        end_date=None,
        weekday=None,
        remind_start_time="",
        remind_end_time="",
        end_of_repeat=None,
        exclude_id=None,
    ):
        points = self.build_points(
            schedule_type,
            start_date,
            end_date=end_date,
            weekday=weekday,
            remind_start_time=remind_start_time,
            remind_end_time=remind_end_time,
            end_of_repeat=end_of_repeat,
        )
        return self.check_points(points, exclude_id=exclude_id)

    def build_points(
        self,
        schedule_type,
        start_date,
        end_date=None,
        weekday=None,
        remind_start_time="",
        remind_end_time="",
        end_of_repeat=None,
    ):
        self.last_scan_truncated = False
        if schedule_type == "weekly":
            return self._weekly_points(
                start_date, weekday, remind_start_time, end_of_repeat
            )
        points = []
        if remind_start_time:
            points.append((start_date, remind_start_time))
        if schedule_type == "multi" and remind_end_time:
            points.append((end_date or start_date, remind_end_time))
        return points

    def _weekly_points(self, start_date, weekday, time_text, end_of_repeat):
        if not time_text or not weekday:
            return []
        start = parse_date(start_date)
        if start is None:
            return []
        limit = parse_date(end_of_repeat) if end_of_repeat else None
        today = parse_date(today_str())
        current = max(start, today)
        current += timedelta(days=(weekday - current.isoweekday()) % 7)

        points = []
        for _ in range(MAX_WEEKLY_SCAN):
            if limit is not None and current > limit:
                break
            points.append((current.strftime("%Y-%m-%d"), time_text))
            current += timedelta(days=7)
        else:
            # 扫满上限仍未到结束日：更远的出现次数未参与冲突检测
            if limit is None or current <= limit:
                self.last_scan_truncated = True
        return points
