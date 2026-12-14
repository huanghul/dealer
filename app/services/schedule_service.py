"""日程服务：单日、多日与固定每周工作日（FR-01~FR-03）。"""

import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta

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
WEEKDAY_MIN = 1
WEEKDAY_MAX = 7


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
    weekday: int = None
    end_of_repeat: str = None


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
    weekday: int = None
    end_of_repeat: str = None
    occur_date: str = None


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
    weekday: int = None
    end_of_repeat: str = None


class ScheduleService:
    def __init__(self, conn):
        self._conn = conn

    # ---------- 查询 ----------

    def get(self, schedule_id):
        row = self._conn.execute(
            "SELECT * FROM schedule WHERE id = ?", (schedule_id,)
        ).fetchone()
        return self._to_view(row) if row else None

    def list(self, keyword=None, color_ids=None, month=None):
        """列表视图查询：关键词（名称/事项）+ 颜色（任一命中）+ 月份，可组合。"""
        sql = "SELECT * FROM schedule WHERE 1 = 1"
        params = []

        text = (keyword or "").strip()
        if text:
            sql += " AND (name LIKE ? OR content LIKE ?)"
            params.extend(["%" + text + "%", "%" + text + "%"])

        if color_ids:
            ordered = list(dict.fromkeys(color_ids))
            placeholders = ",".join("?" * len(ordered))
            sql += (
                " AND id IN (SELECT schedule_id FROM schedule_color"
                " WHERE color_id IN (%s))" % placeholders
            )
            params.extend(ordered)

        if month:
            month_start = "%s-01" % month
            year, month_number = int(month[:4]), int(month[5:7])
            if month_number == 12:
                next_month_start = "%d-01-01" % (year + 1)
            else:
                next_month_start = "%04d-%02d-01" % (year, month_number + 1)
            sql += (
                " AND start_date < ?"
                " AND (CASE WHEN type = 'weekly' THEN"
                "   COALESCE(end_of_repeat, '9999-12-31') ELSE end_date END) >= ?"
            )
            params.extend([next_month_start, month_start])

        sql += " ORDER BY start_date, id"
        rows = self._conn.execute(sql, params).fetchall()
        return [self._to_view(row) for row in rows]

    def list_by_date(self, day):
        """某日全部日程：单日当天 + 多日覆盖该日 + weekly 该日出现次。"""
        rows = self._conn.execute(
            "SELECT * FROM schedule"
            " WHERE (type = 'single' AND start_date = ?)"
            "    OR (type = 'multi' AND start_date <= ? AND end_date >= ?)"
            " ORDER BY COALESCE(remind_start, start_date || ' 23:59'), id",
            (day, day, day),
        ).fetchall()
        views = [self._to_view(row) for row in rows]
        views.extend(self.occurrences(day, day))
        return sorted(
            views,
            key=lambda view: (
                view.remind_at[-5:] if view.remind_at else "99:99",
                view.id,
            ),
        )

    def reminder_points(self, range_start, range_end):
        """区间内的提醒时刻：[(schedule_id, 'YYYY-MM-DD HH:MM')]，weekly 已应用例外。"""
        points = []
        rows = self._conn.execute(
            "SELECT id, remind_start, remind_end FROM schedule"
            " WHERE reminder_enabled = 1 AND type IN ('single', 'multi')"
        ).fetchall()
        for row in rows:
            for text in (row["remind_start"], row["remind_end"]):
                if text and range_start <= text[:10] <= range_end:
                    points.append((row["id"], text))
        for view in self.occurrences(range_start, range_end):
            if view.remind_at:
                points.append((view.id, view.remind_at))
        return points

    def expired_reminder_schedule_ids(self):
        rows = self._conn.execute(
            "SELECT DISTINCT schedule_id FROM reminder_log WHERE status = 'expired'"
        ).fetchall()
        return {row["schedule_id"] for row in rows}

    def list_overlapping(self, range_start, range_end):
        """与区间有交集的日程；weekly 展开为逐次出现（月视图色带渲染用）。"""
        rows = self._conn.execute(
            "SELECT * FROM schedule"
            " WHERE type IN ('single', 'multi') AND start_date <= ? AND end_date >= ?"
            " ORDER BY start_date, id",
            (range_end, range_start),
        ).fetchall()
        views = [self._to_view(row) for row in rows]
        views.extend(self.occurrences(range_start, range_end))
        return sorted(views, key=lambda view: (view.start_date, view.id))

    def occurrences(self, range_start, range_end):
        """展开区间内 weekly 的逐次出现，并应用"仅本次"例外。"""
        rows = self._conn.execute(
            "SELECT * FROM schedule WHERE type = 'weekly'"
            " AND start_date <= ?"
            " AND (end_of_repeat IS NULL OR end_of_repeat >= ?)"
            " ORDER BY start_date, id",
            (range_end, range_start),
        ).fetchall()
        range_start_date = parse_date(range_start)
        range_end_date = parse_date(range_end)
        if range_start_date is None or range_end_date is None:
            return []

        results = []
        seen = set()
        for row in rows:
            base = self._to_view(row)
            exceptions = self._exceptions(row["id"])
            generated_keys = set()
            for occur in self._occurrence_dates(row, range_start_date, range_end_date):
                key = occur.strftime("%Y-%m-%d")
                generated_keys.add(key)
                exception = exceptions.get(key)
                if exception and exception["action"] == "delete":
                    continue
                patch = exception["patch"] if exception else {}
                final_date = parse_date(patch.get("occur_date") or key)
                if final_date is None or not (
                    range_start_date <= final_date <= range_end_date
                ):
                    continue
                if (base.id, final_date) in seen:
                    continue
                seen.add((base.id, final_date))
                results.append(
                    self._occurrence_view(base, final_date, patch)
                )
            # 原出现日在区间外、但"仅本次"改期落入区间内的例外，也需呈现与提醒
            for key, exception in exceptions.items():
                if key in generated_keys or exception["action"] != "modify":
                    continue
                patch = exception["patch"]
                final_date = parse_date(patch.get("occur_date") or "")
                if final_date is None or not (
                    range_start_date <= final_date <= range_end_date
                ):
                    continue
                if (base.id, final_date) in seen:
                    continue
                seen.add((base.id, final_date))
                results.append(
                    self._occurrence_view(base, final_date, patch)
                )
        return results

    def _occurrence_view(self, base, occur_date, patch):
        day_text = occur_date.strftime("%Y-%m-%d")
        remind_at = ""
        if base.reminder_enabled:
            time_text = patch.get("remind_time") or base.remind_at or ""
            if time_text:
                remind_at = "%s %s" % (day_text, time_text[-5:])
        return ScheduleView(
            id=base.id,
            type="weekly",
            name=patch.get("name") or base.name,
            content=patch.get("content", base.content),
            start_date=day_text,
            end_date=day_text,
            reminder_enabled=base.reminder_enabled,
            remind_at=remind_at,
            remind_end_at="",
            color_ids=tuple(patch.get("color_ids") or base.color_ids),
            is_history=is_history_end_date(day_text),
            weekday=base.weekday,
            end_of_repeat=base.end_of_repeat,
        )

    def _occurrence_dates(self, row, range_start, range_end):
        start = parse_date(row["start_date"])
        if start is None:
            return []
        limit = parse_date(row["end_of_repeat"]) if row["end_of_repeat"] else None
        weekday = row["weekday"] or 1
        first = max(start, range_start)
        offset = (weekday - first.isoweekday()) % 7
        current = first + timedelta(days=offset)
        dates = []
        while current <= range_end and (limit is None or current <= limit):
            dates.append(current)
            current += timedelta(days=7)
        return dates

    def _exceptions(self, schedule_id):
        rows = self._conn.execute(
            "SELECT occur_date, action, patch_json FROM schedule_exception"
            " WHERE schedule_id = ?",
            (schedule_id,),
        ).fetchall()
        return {
            row["occur_date"]: {
                "action": row["action"],
                "patch": json.loads(row["patch_json"]) if row["patch_json"] else {},
            }
            for row in rows
        }

    def _to_view(self, row):
        if row["type"] == "weekly":
            history = bool(row["end_of_repeat"]) and is_history_end_date(
                row["end_of_repeat"]
            )
        else:
            history = is_history_end_date(row["end_date"])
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
            is_history=history,
            weekday=row["weekday"],
            end_of_repeat=row["end_of_repeat"],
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

        colors = self._validate_colors(data.color_ids)
        if not colors.ok:
            return colors

        if data.weekday is not None:
            return self._create_weekly(data, name, content, colors.value)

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

    def update(self, schedule_id, patch, scope="all_future", occur_date=None):
        current = self.get(schedule_id)
        if current is None:
            return Err("SCHEDULE_NOT_FOUND", "日程不存在")
        if current.type == "weekly":
            return self._update_weekly(current, patch, scope, occur_date)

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

    def delete(self, schedule_id, scope="all_future", occur_date=None):
        current = self.get(schedule_id)
        if current is None:
            return Err("SCHEDULE_NOT_FOUND", "日程不存在")
        if current.type == "weekly" and scope == "once":
            return self._delete_occurrence(current, occur_date)
        self._conn.execute("DELETE FROM schedule WHERE id = ?", (schedule_id,))
        return Ok(True)

    # ---------- weekly ----------

    def _create_weekly(self, data, name, content, color_ids):
        start = parse_date(data.start_date)
        if start is None:
            return Err("DATE_INVALID", "日期格式应为 YYYY-MM-DD")
        if start <= date.today():
            return Err("START_DATE_TOO_EARLY", "生效起始日必须晚于今天")
        weekday = data.weekday
        if not isinstance(weekday, int) or not (
            WEEKDAY_MIN <= weekday <= WEEKDAY_MAX
        ):
            return Err("WEEKDAY_INVALID", "星期取值应为 1~7")

        repeat_end = None
        if data.end_of_repeat:
            parsed = parse_date(data.end_of_repeat)
            if parsed is None:
                return Err("DATE_INVALID", "结束日期格式应为 YYYY-MM-DD")
            if parsed < start:
                return Err("END_BEFORE_START", "结束日期不能早于开始日期")
            repeat_end = data.end_of_repeat

        remind = None
        if data.reminder_enabled:
            remind = parse_time(data.remind_time)
            if remind is None:
                return Err("REMIND_TIME_INVALID", "提醒时刻格式应为 HH:MM")

        now = datetime.now().strftime(NOW_FORMAT)
        self._conn.execute("BEGIN")
        try:
            cursor = self._conn.execute(
                "INSERT INTO schedule"
                " (type, name, content, start_date, end_date, end_of_repeat, weekday,"
                "  reminder_enabled, remind_start, created_at, updated_at)"
                " VALUES ('weekly', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    name,
                    content,
                    data.start_date,
                    data.start_date,
                    repeat_end,
                    weekday,
                    1 if remind else 0,
                    remind,
                    now,
                    now,
                ),
            )
            schedule_id = cursor.lastrowid
            self._replace_colors(schedule_id, color_ids)
            self._conn.execute("COMMIT")
        except Exception:
            self._conn.execute("ROLLBACK")
            raise
        return Ok(self.get(schedule_id))

    def _update_weekly(self, current, patch, scope, occur_date):
        if scope == "once":
            return self._update_occurrence(current, patch, occur_date)

        started = current.start_date <= today_str()
        reminder_touched = (
            patch.reminder_enabled is not None or patch.remind_time is not None
        )
        if current.is_history and reminder_touched:
            return Err("REMINDER_IMMUTABLE", "历史日程不能修改提醒设置")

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
        remind = patch.remind_time if patch.remind_time is not None else current.remind_at
        if patch.remind_time is not None:
            remind = parse_time(patch.remind_time)
            if remind is None:
                return Err("REMIND_TIME_INVALID", "提醒时刻格式应为 HH:MM")
        if enabled and not remind:
            return Err("REMIND_TIME_INVALID", "提醒时刻格式应为 HH:MM")

        weekday = current.weekday
        start_date = current.start_date
        if patch.weekday is not None and patch.weekday != current.weekday:
            if started:
                return Err("DATE_IMMUTABLE", "已生效的固定日程不能修改星期")
            if not (WEEKDAY_MIN <= patch.weekday <= WEEKDAY_MAX):
                return Err("WEEKDAY_INVALID", "星期取值应为 1~7")
            weekday = patch.weekday
        if patch.start_date is not None and patch.start_date != current.start_date:
            if started:
                return Err("DATE_IMMUTABLE", "已生效的固定日程不能修改生效起始日")
            parsed = parse_date(patch.start_date)
            if parsed is None:
                return Err("DATE_INVALID", "日期格式应为 YYYY-MM-DD")
            if parsed <= date.today():
                return Err("START_DATE_TOO_EARLY", "生效起始日必须晚于今天")
            start_date = patch.start_date

        repeat_end = current.end_of_repeat
        if patch.end_of_repeat is not None:
            if patch.end_of_repeat == "":
                repeat_end = None
            else:
                parsed_end = parse_date(patch.end_of_repeat)
                if parsed_end is None:
                    return Err("DATE_INVALID", "结束日期格式应为 YYYY-MM-DD")
                if parsed_end < parse_date(start_date):
                    return Err("END_BEFORE_START", "结束日期不能早于开始日期")
                repeat_end = patch.end_of_repeat

        now = datetime.now().strftime(NOW_FORMAT)
        self._conn.execute("BEGIN")
        try:
            self._conn.execute(
                "UPDATE schedule SET name = ?, content = ?, start_date = ?,"
                " end_date = ?, end_of_repeat = ?, weekday = ?,"
                " reminder_enabled = ?, remind_start = ?, updated_at = ?"
                " WHERE id = ?",
                (
                    name,
                    content,
                    start_date,
                    start_date,
                    repeat_end,
                    weekday,
                    1 if enabled else 0,
                    remind if enabled else None,
                    now,
                    current.id,
                ),
            )
            if colors is not None:
                self._replace_colors(current.id, colors.value)
            self._conn.execute("COMMIT")
        except Exception:
            self._conn.execute("ROLLBACK")
            raise
        return Ok(self.get(current.id))

    def _update_occurrence(self, current, patch, occur_date):
        if not occur_date:
            return Err("OCCURRENCE_REQUIRED", "请指定要修改的那一次日期")
        if not self._is_occurrence(current, occur_date):
            return Err("OCCURRENCE_NOT_FOUND", "该日期不是该固定日程的出现日")

        data = {}
        if patch.name is not None:
            name = patch.name.strip()
            if not name:
                return Err("NAME_REQUIRED", "名称必填")
            if len(name) > NAME_MAX_LENGTH:
                return Err(
                    "NAME_TOO_LONG", "名称不能超过 %d 字" % NAME_MAX_LENGTH
                )
            data["name"] = name
        if patch.content is not None:
            if len(patch.content) > CONTENT_MAX_LENGTH:
                return Err(
                    "CONTENT_TOO_LONG", "事项不能超过 %d 字" % CONTENT_MAX_LENGTH
                )
            data["content"] = patch.content
        if patch.color_ids is not None:
            colors = self._validate_colors(patch.color_ids)
            if not colors.ok:
                return colors
            data["color_ids"] = list(colors.value)
        if patch.remind_time is not None:
            normalized = parse_time(patch.remind_time)
            if normalized is None:
                return Err("REMIND_TIME_INVALID", "提醒时刻格式应为 HH:MM")
            data["remind_time"] = normalized
        if patch.occur_date is not None:
            parsed = parse_date(patch.occur_date)
            if parsed is None:
                return Err("DATE_INVALID", "日期格式应为 YYYY-MM-DD")
            if parsed < date.today():
                return Err("DATE_INVALID", "改期后的日期不能早于今天")
            data["occur_date"] = patch.occur_date

        if not data:
            return Ok(current)
        self._upsert_exception(current.id, occur_date, "modify", data)
        return Ok(current)

    def _delete_occurrence(self, current, occur_date):
        if not occur_date:
            return Err("OCCURRENCE_REQUIRED", "请指定要删除的那一次日期")
        if not self._is_occurrence(current, occur_date):
            return Err("OCCURRENCE_NOT_FOUND", "该日期不是该固定日程的出现日")
        self._upsert_exception(current.id, occur_date, "delete", None)
        return Ok(True)

    def _is_occurrence(self, current, occur_date):
        parsed = parse_date(occur_date)
        if parsed is None:
            return False
        start = parse_date(current.start_date)
        if start is None or parsed < start:
            return False
        if current.end_of_repeat and parsed > parse_date(current.end_of_repeat):
            return False
        return parsed.isoweekday() == (current.weekday or 0)

    def _upsert_exception(self, schedule_id, occur_date, action, patch):
        payload = json.dumps(patch, ensure_ascii=False) if patch else None
        row = self._conn.execute(
            "SELECT id FROM schedule_exception WHERE schedule_id = ? AND occur_date = ?",
            (schedule_id, occur_date),
        ).fetchone()
        if row:
            self._conn.execute(
                "UPDATE schedule_exception SET action = ?, patch_json = ? WHERE id = ?",
                (action, payload, row["id"]),
            )
        else:
            self._conn.execute(
                "INSERT INTO schedule_exception (schedule_id, occur_date, action, patch_json)"
                " VALUES (?, ?, ?, ?)",
                (schedule_id, occur_date, action, payload),
            )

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
        if len(ordered) > 1:
            return Err("COLOR_MULTIPLE", "一次只能选择一种颜色")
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
