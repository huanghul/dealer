"""日程服务：单日与多日（FR-01、FR-02；weekly 由 T-05 扩展）。"""

from dataclasses import dataclass
from datetime import datetime

from app.core.result import Err, Ok
from app.services.rules import (
    CONTENT_MAX_LENGTH,
    NAME_MAX_LENGTH,
    is_history_end_date,
    is_past_moment,
    parse_date,
    parse_time,
    today_str,
)

NOW_FORMAT = "%Y-%m-%d %H:%M:%S"


@dataclass
class ScheduleIn:
    name: str
    start_date: str
    end_date: str = None
    content: str = ""
    color_ids: tuple = ()
    reminder_enabled: bool = False
    remind_time: str = ""
    remind_end_time: str = ""


@dataclass
class SchedulePatch:
    """None 表示该字段不变。"""

    name: str = None
    content: str = None
    color_ids: tuple = None
    reminder_enabled: bool = None
    remind_time: str = None
    remind_end_time: str = None
    start_date: str = None
    end_date: str = None


@dataclass
class ScheduleView:
    id: int
    type: str
    name: str
    content: str
    start_date: str
    end_date: str
    reminder_enabled: bool
    remind_at: str
    remind_end_at: str
    color_ids: tuple
    is_history: bool


class ScheduleService:
    def __init__(self, conn):
        self._conn = conn

    # ---------- 查询 ----------

    def get(self, schedule_id):
        row = self._conn.execute(
            "SELECT * FROM schedule WHERE id = ?", (schedule_id,)
        ).fetchone()
        return self._to_view(row) if row else None

    def list_by_date(self, day):
        """某日全部日程：单日当天 + 多日覆盖该日。"""
        rows = self._conn.execute(
            "SELECT * FROM schedule"
            " WHERE (type = 'single' AND start_date = ?)"
            "    OR (type = 'multi' AND start_date <= ? AND end_date >= ?)"
            " ORDER BY COALESCE(remind_start, start_date || ' 23:59'), id",
            (day, day, day),
        ).fetchall()
        return [self._to_view(row) for row in rows]

    def list_overlapping(self, range_start, range_end):
        """与区间有交集的日程（月视图色带渲染用）。"""
        rows = self._conn.execute(
            "SELECT * FROM schedule"
            " WHERE start_date <= ? AND end_date >= ?"
            " ORDER BY start_date, id",
            (range_end, range_start),
        ).fetchall()
        return [self._to_view(row) for row in rows]

    def _to_view(self, row):
        return ScheduleView(
            id=row["id"],
            type=row["type"],
            name=row["name"],
            content=row["content"] or "",
            start_date=row["start_date"],
            end_date=row["end_date"],
            reminder_enabled=bool(row["reminder_enabled"]),
            remind_at=row["remind_start"] or "",
            remind_end_at=row["remind_end"] or "",
            color_ids=self._color_ids(row["id"]),
            is_history=is_history_end_date(row["end_date"]),
        )

    def _color_ids(self, schedule_id):
        rows = self._conn.execute(
            "SELECT color_id FROM schedule_color WHERE schedule_id = ? ORDER BY color_id",
            (schedule_id,),
        ).fetchall()
        return tuple(row["color_id"] for row in rows)

    # ---------- 写入 ----------

    def create(self, data):
        text = self._validate_text(data.name, data.content)
        if not text.ok:
            return text
        name, content = text.value

        start = parse_date(data.start_date)
        if start is None:
            return Err("DATE_INVALID", "日期格式应为 YYYY-MM-DD")
        end_text = data.end_date or data.start_date
        end = parse_date(end_text)
        if end is None:
            return Err("DATE_INVALID", "结束日期格式应为 YYYY-MM-DD")
        if end < start:
            return Err("END_BEFORE_START", "结束日期不能早于开始日期")
        schedule_type = "multi" if end > start else "single"

        colors = self._validate_colors(data.color_ids)
        if not colors.ok:
            return colors

        reminder = self._validate_reminders(
            schedule_type,
            data.start_date,
            end_text,
            data.reminder_enabled,
            data.remind_time,
            data.remind_end_time,
        )
        if not reminder.ok:
            return reminder
        remind_start, remind_end = reminder.value

        now = datetime.now().strftime(NOW_FORMAT)
        self._conn.execute("BEGIN")
        try:
            cursor = self._conn.execute(
                "INSERT INTO schedule"
                " (type, name, content, start_date, end_date, reminder_enabled,"
                "  remind_start, remind_end, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    schedule_type,
                    name,
                    content,
                    data.start_date,
                    end_text,
                    1 if (remind_start or remind_end) else 0,
                    remind_start,
                    remind_end,
                    now,
                    now,
                ),
            )
            schedule_id = cursor.lastrowid
            self._replace_colors(schedule_id, colors.value)
            self._conn.execute("COMMIT")
        except Exception:
            self._conn.execute("ROLLBACK")
            raise
        return Ok(self.get(schedule_id))

    def update(self, schedule_id, patch):
        current = self.get(schedule_id)
        if current is None:
            return Err("SCHEDULE_NOT_FOUND", "日程不存在")

        is_multi = current.type == "multi"
        started = current.start_date < today_str()
        reminder_touched = (
            patch.reminder_enabled is not None or patch.remind_time is not None
        )

        if current.is_history and (
            reminder_touched or patch.remind_end_time is not None
        ):
            return Err("REMINDER_IMMUTABLE", "历史日程不能修改提醒设置")
        if started and not current.is_history and patch.remind_time is not None:
            return Err("REMINDER_IMMUTABLE", "已开始的日程不能修改开始提醒")

        start_date = current.start_date
        end_date = current.end_date
        was_single_day = current.start_date == current.end_date
        if patch.start_date is not None and patch.start_date != start_date:
            if current.is_history:
                return Err("DATE_IMMUTABLE_FOR_HISTORY", "历史日程不能修改日期")
            if started:
                return Err("DATE_IMMUTABLE", "已开始的日程不能修改日期")
            if parse_date(patch.start_date) is None:
                return Err("DATE_INVALID", "日期格式应为 YYYY-MM-DD")
            start_date = patch.start_date
            if was_single_day and patch.end_date is None:
                end_date = patch.start_date
        if patch.end_date is not None and patch.end_date != end_date:
            if current.is_history:
                return Err("DATE_IMMUTABLE_FOR_HISTORY", "历史日程不能修改日期")
            if started:
                return Err("DATE_IMMUTABLE", "已开始的日程不能修改日期")
            if parse_date(patch.end_date) is None:
                return Err("DATE_INVALID", "结束日期格式应为 YYYY-MM-DD")
            end_date = patch.end_date

        start_value = parse_date(start_date)
        end_value = parse_date(end_date)
        if end_value < start_value:
            return Err("END_BEFORE_START", "结束日期不能早于开始日期")
        schedule_type = "multi" if end_value > start_value else "single"

        name = current.name if patch.name is None else patch.name
        content = current.content if patch.content is None else patch.content
        text = self._validate_text(name, content)
        if not text.ok:
            return text
        name, content = text.value

        colors = None
        if patch.color_ids is not None:
            colors = self._validate_colors(patch.color_ids)
            if not colors.ok:
                return colors

        enabled = (
            current.reminder_enabled
            if patch.reminder_enabled is None
            else patch.reminder_enabled
        )
        start_time = patch.remind_time
        if start_time is None and current.remind_at:
            start_time = current.remind_at[-5:]
        end_time = patch.remind_end_time
        if end_time is None and current.remind_end_at:
            end_time = current.remind_end_at[-5:]

        reminder = self._validate_reminders(
            schedule_type, start_date, end_date, enabled, start_time, end_time
        )
        if not reminder.ok:
            return reminder
        remind_start, remind_end = reminder.value

        now = datetime.now().strftime(NOW_FORMAT)
        self._conn.execute("BEGIN")
        try:
            self._conn.execute(
                "UPDATE schedule SET type = ?, name = ?, content = ?,"
                " start_date = ?, end_date = ?, reminder_enabled = ?,"
                " remind_start = ?, remind_end = ?, updated_at = ?"
                " WHERE id = ?",
                (
                    schedule_type,
                    name,
                    content,
                    start_date,
                    end_date,
                    1 if (remind_start or remind_end) else 0,
                    remind_start,
                    remind_end,
                    now,
                    schedule_id,
                ),
            )
            if colors is not None:
                self._replace_colors(schedule_id, colors.value)
            self._conn.execute("COMMIT")
        except Exception:
            self._conn.execute("ROLLBACK")
            raise
        return Ok(self.get(schedule_id))

    def delete(self, schedule_id):
        if self.get(schedule_id) is None:
            return Err("SCHEDULE_NOT_FOUND", "日程不存在")
        self._conn.execute("DELETE FROM schedule WHERE id = ?", (schedule_id,))
        return Ok(True)

    # ---------- 校验 ----------

    def _validate_text(self, name, content):
        name = (name or "").strip()
        if not name:
            return Err("NAME_REQUIRED", "名称必填")
        if len(name) > NAME_MAX_LENGTH:
            return Err("NAME_TOO_LONG", "名称不能超过 %d 字" % NAME_MAX_LENGTH)
        content = content or ""
        if len(content) > CONTENT_MAX_LENGTH:
            return Err(
                "CONTENT_TOO_LONG", "事项不能超过 %d 字" % CONTENT_MAX_LENGTH
            )
        return Ok((name, content))

    def _validate_colors(self, color_ids):
        ordered = []
        for color_id in color_ids or ():
            if color_id not in ordered:
                ordered.append(color_id)
        if not ordered:
            return Err("COLOR_REQUIRED", "至少选择一种颜色")
        existing = {
            row["id"] for row in self._conn.execute("SELECT id FROM color").fetchall()
        }
        unknown = [color_id for color_id in ordered if color_id not in existing]
        if unknown:
            return Err("COLOR_NOT_FOUND", "颜色不存在：%s" % unknown)
        return Ok(tuple(ordered))

    def _validate_reminders(
        self, schedule_type, start_date, end_date, enabled, start_time, end_time
    ):
        """返回 Ok((remind_start, remind_end))；时刻为 'YYYY-MM-DD HH:MM' 或 None。"""
        if not enabled:
            return Ok((None, None))
        if is_history_end_date(end_date):
            return Err("REMINDER_NOT_ALLOWED_FOR_HISTORY", "历史日程不能设置提醒")

        today = today_str()
        remind_start = None
        if start_date >= today:
            normalized = parse_time(start_time)
            if normalized is None:
                return Err("REMIND_TIME_INVALID", "开始提醒时刻格式应为 HH:MM")
            remind_start = "%s %s" % (start_date, normalized)
            if start_date == today and is_past_moment(remind_start):
                return Err("REMIND_TIME_PASSED", "开始提醒时刻已过")

        remind_end = None
        if schedule_type == "multi":
            normalized_end = parse_time(end_time)
            if normalized_end is None:
                return Err("REMIND_TIME_INVALID", "结束提醒时刻格式应为 HH:MM")
            remind_end = "%s %s" % (end_date, normalized_end)
            if end_date == today and is_past_moment(remind_end):
                return Err("REMIND_TIME_PASSED", "结束提醒时刻已过")

        if remind_start is None and remind_end is None:
            return Err("REMIND_TIME_PASSED", "提醒时刻已过")
        return Ok((remind_start, remind_end))

    def _replace_colors(self, schedule_id, color_ids):
        self._conn.execute(
            "DELETE FROM schedule_color WHERE schedule_id = ?", (schedule_id,)
        )
        for color_id in color_ids:
            self._conn.execute(
                "INSERT INTO schedule_color (schedule_id, color_id) VALUES (?, ?)",
                (schedule_id, color_id),
            )
