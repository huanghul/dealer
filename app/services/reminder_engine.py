"""提醒引擎（FR-07）：物化提醒队列、分钟级扫描、过期不补发。"""

from datetime import datetime, timedelta

from PyQt5.QtCore import QObject, QTimer, pyqtSignal

from app.services.rules import DATETIME_FORMAT

GRACE_SECONDS = 60
SCAN_INTERVAL_MS = 60000
HORIZON_DAYS = 7
DAILY_MATERIALIZE_HOUR = 0
DAILY_MATERIALIZE_MINUTE = 5
# 过期提醒明细最多返回条数，避免长期运行后列表无界增长
EXPIRED_DETAIL_LIMIT = 200
# fired/expired 提醒日志保留天数，超出后启动时清理
PURGE_DAYS = 90


class ReminderEngine(QObject):
    reminderFired = pyqtSignal(int, str, str)

    def __init__(
        self,
        service,
        notifier=None,
        scan_interval_ms=SCAN_INTERVAL_MS,
        parent=None,
    ):
        super().__init__(parent)
        self._service = service
        self._conn = service._conn
        self._notifier = notifier
        self._timer = QTimer(self)
        self._timer.setInterval(scan_interval_ms)
        self._timer.timeout.connect(self.scan_once)
        self._next_daily = None

    # ---------- 队列 ----------

    def materialize(self, now=None, horizon_days=HORIZON_DAYS):
        """把未来提醒物化进 reminder_log（同一日程同一时刻只保留一条）。"""
        now_dt = now or datetime.now()
        range_start = now_dt.strftime("%Y-%m-%d")
        range_end = (now_dt + timedelta(days=horizon_days)).strftime("%Y-%m-%d")
        # 只需与物化区间内的既有行比对（唯一约束按 schedule_id+remind_at），
        # 避免随历史 fired/expired 行增长而逐分钟全表扫描
        existing = {
            (row["schedule_id"], row["remind_at"])
            for row in self._conn.execute(
                "SELECT schedule_id, remind_at FROM reminder_log"
                " WHERE remind_at >= ?",
                (range_start,),
            ).fetchall()
        }
        created = 0
        for schedule_id, remind_at in self._service.reminder_points(
            range_start, range_end
        ):
            if (schedule_id, remind_at) in existing:
                continue
            self._conn.execute(
                "INSERT INTO reminder_log (schedule_id, remind_at, status)"
                " VALUES (?, ?, 'pending')",
                (schedule_id, remind_at),
            )
            existing.add((schedule_id, remind_at))
            created += 1
        return created

    def invalidate(self, schedule_id, now=None):
        """日程提醒变更或删除后，作废其 pending 行并重新物化（FR-07.4）。"""
        self._conn.execute(
            "DELETE FROM reminder_log WHERE schedule_id = ? AND status = 'pending'",
            (schedule_id,),
        )
        return self.materialize(now)

    def expired_details(self, limit=EXPIRED_DETAIL_LIMIT):
        """过期提醒明细：[(remind_at, 名称)]，最近在前，最多 limit 条。"""
        rows = self._conn.execute(
            "SELECT schedule_id, remind_at FROM reminder_log"
            " WHERE status = 'expired' ORDER BY remind_at DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
        details = []
        for row in rows:
            view = self._service.get(row["schedule_id"])
            details.append((row["remind_at"], view.name if view else "已删除日程"))
        return details

    # ---------- 扫描 ----------

    def startup_sweep(self, now=None):
        """启动时把已错过的提醒标记为过期，返回过期条数（不补发）。"""
        now_dt = now or datetime.now()
        cutoff = self._cutoff(now_dt)
        cursor = self._conn.execute(
            "UPDATE reminder_log SET status = 'expired'"
            " WHERE status = 'pending' AND remind_at < ?",
            (cutoff,),
        )
        expired = cursor.rowcount if cursor.rowcount and cursor.rowcount > 0 else 0
        self.purge_old(now_dt)
        self.materialize(now_dt)
        return expired

    def purge_old(self, now=None, days=PURGE_DAYS):
        """清理 days 天前的 fired/expired 日志，防止 reminder_log 无界膨胀。"""
        now_dt = now or datetime.now()
        threshold = (now_dt - timedelta(days=days)).strftime(DATETIME_FORMAT)
        cursor = self._conn.execute(
            "DELETE FROM reminder_log WHERE status IN ('fired', 'expired')"
            " AND remind_at < ?",
            (threshold,),
        )
        return cursor.rowcount if cursor.rowcount and cursor.rowcount > 0 else 0

    def scan_once(self, now=None):
        """扫描到点提醒：到点触发通知，超出容差的记为过期。"""
        now_dt = now or datetime.now()
        self._maybe_daily_materialize(now_dt)
        self.materialize(now_dt)
        now_text = now_dt.strftime(DATETIME_FORMAT)
        fired = []
        rows = self._conn.execute(
            "SELECT id, schedule_id, remind_at FROM reminder_log"
            " WHERE status = 'pending' AND remind_at <= ?"
            " ORDER BY remind_at, id",
            (now_text,),
        ).fetchall()
        for row in rows:
            remind_dt = datetime.strptime(row["remind_at"], DATETIME_FORMAT)
            if (now_dt - remind_dt).total_seconds() > GRACE_SECONDS:
                self._conn.execute(
                    "UPDATE reminder_log SET status = 'expired' WHERE id = ?",
                    (row["id"],),
                )
                continue
            self._conn.execute(
                "UPDATE reminder_log SET status = 'fired', fired_at = ? WHERE id = ?",
                (now_text, row["id"]),
            )
            fired.append(row)
            self._dispatch(row)

    # ---------- 启停 ----------

    def start(self, now=None):
        now_dt = now or datetime.now()
        expired = self.startup_sweep(now_dt)
        self._next_daily = self._next_daily_point(now_dt)
        QTimer.singleShot(self._align_delay(), self._begin_ticking)
        return expired

    def stop(self):
        self._timer.stop()

    def is_running(self):
        return self._timer.isActive()

    # ---------- 内部 ----------

    def _begin_ticking(self):
        self.scan_once()
        self._timer.start()

    def _align_delay(self):
        """整分对齐，保证提醒误差 ≤5 秒；测试用短周期时不作对齐。"""
        interval = self._timer.interval()
        if interval < SCAN_INTERVAL_MS:
            return interval
        now_dt = datetime.now()
        return max(0, (60 - now_dt.second) * 1000 - now_dt.microsecond // 1000)

    def _maybe_daily_materialize(self, now_dt):
        if self._next_daily is None:
            self._next_daily = self._next_daily_point(now_dt)
            return
        if now_dt >= self._next_daily:
            self.materialize(now_dt)
            self._next_daily = self._next_daily_point(now_dt)

    @staticmethod
    def _next_daily_point(now_dt):
        target = now_dt.replace(
            hour=DAILY_MATERIALIZE_HOUR,
            minute=DAILY_MATERIALIZE_MINUTE,
            second=0,
            microsecond=0,
        )
        if target <= now_dt:
            target += timedelta(days=1)
        return target

    @staticmethod
    def _cutoff(now_dt):
        return (now_dt - timedelta(seconds=GRACE_SECONDS)).strftime(DATETIME_FORMAT)

    def _dispatch(self, row):
        view = self._service.get(row["schedule_id"])
        name = view.name if view else "日程提醒"
        self.reminderFired.emit(row["schedule_id"], name, row["remind_at"])
        if self._notifier is not None:
            self._notifier(row["schedule_id"], name, row["remind_at"])

    def pending_count(self, now=None):
        now_text = (now or datetime.now()).strftime(DATETIME_FORMAT)
        return self._conn.execute(
            "SELECT COUNT(*) AS c FROM reminder_log"
            " WHERE status = 'pending' AND remind_at >= ?",
            (now_text,),
        ).fetchone()["c"]

    def expired_count(self):
        return self._conn.execute(
            "SELECT COUNT(*) AS c FROM reminder_log WHERE status = 'expired'"
        ).fetchone()["c"]
