"""单日日程服务（FR-01；多日/weekly 由 T-04、T-05 扩展同表）。"""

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
    content: str = ""
    color_ids: tuple = ()
    reminder_enabled: bool = False
    remind_time: str = ""


@dataclass
class SchedulePatch:
    """None 表示该字段不变。"""

    name: str = None
    content: str = None
    color_ids: tuple = None
    reminder_enabled: bool = None
    remind_time: str = None
    start_date: str = None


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
        rows = self._conn.execute(
            "SELECT * FROM schedule"
            " WHERE type = 'single' AND start_date = ?"
            " ORDER BY COALESCE(remind_start, start_date || ' 23:59') , id",
            (day,),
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

        if parse_date(data.start_date) is None:
            return Err("DATE_INVALID", "日期格式应为 YYYY-MM-DD")

        colors = self._validate_colors(data.color_ids)
        if not colors.ok:
            return colors

        reminder = self._validate_reminder(
            data.start_date, data.reminder_enabled, data.remind_time
        )
        if not reminder.ok:
            return reminder
        remind_at = reminder.value

        now = datetime.now().strftime(NOW_FORMAT)
        self._conn.execute("BEGIN")
        try:
            cursor = self._conn.execute(
                "INSERT INTO schedule"
                " (type, name, content, start_date, end_date, reminder_enabled,"
                "  remind_start, created_at, updated_at)"
                " VALUES ('single', ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    name,
                    content,
                    data.start_date,
                    data.start_date,
                    1 if remind_at else 0,
                    remind_at,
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

        if current.is_history and (
            patch.reminder_enabled is not None or patch.remind_time is not None
        ):
            return Err("REMINDER_IMMUTABLE", "历史日程不能修改提醒设置")

        start_date = current.start_date
        if patch.start_date is not None and patch.start_date != current.start_date:
            if current.is_history:
                return Err("DATE_IMMUTABLE_FOR_HISTORY", "历史日程不能修改日期")
            if parse_date(patch.start_date) is None:
                return Err("DATE_INVALID", "日期格式应为 YYYY-MM-DD")
            start_date = patch.start_date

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

        reminder_enabled = (
            current.reminder_enabled
            if patch.reminder_enabled is None
            else patch.reminder_enabled
        )
        remind_time = patch.remind_time
        if remind_time is None and current.remind_at:
            remind_time = current.remind_at[-5:]

        reminder = self._validate_reminder(
            start_date, reminder_enabled, remind_time
        )
        if not reminder.ok:
            return reminder
        remind_at = reminder.value

        now = datetime.now().strftime(NOW_FORMAT)
        self._conn.execute("BEGIN")
        try:
            self._conn.execute(
                "UPDATE schedule SET name = ?, content = ?, start_date = ?,"
                " end_date = ?, reminder_enabled = ?, remind_start = ?,"
                " updated_at = ? WHERE id = ?",
                (
                    name,
                    content,
                    start_date,
                    start_date,
                    1 if remind_at else 0,
                    remind_at,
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

    def _validate_reminder(self, start_date, enabled, remind_time):
        """返回 Ok(remind_at 或 None)。"""
        if not enabled:
            return Ok(None)
        if is_history_end_date(start_date):
            return Err("REMINDER_NOT_ALLOWED_FOR_HISTORY", "历史日期不能设置提醒")
        normalized = parse_time(remind_time)
        if normalized is None:
            return Err("REMIND_TIME_INVALID", "提醒时刻格式应为 HH:MM")
        remind_at = "%s %s" % (start_date, normalized)
        if start_date == today_str() and is_past_moment(remind_at):
            return Err("REMIND_TIME_PASSED", "提醒时刻已过")
        return Ok(remind_at)

    def _replace_colors(self, schedule_id, color_ids):
        self._conn.execute(
            "DELETE FROM schedule_color WHERE schedule_id = ?", (schedule_id,)
        )
        for color_id in color_ids:
            self._conn.execute(
                "INSERT INTO schedule_color (schedule_id, color_id) VALUES (?, ?)",
                (schedule_id, color_id),
            )
