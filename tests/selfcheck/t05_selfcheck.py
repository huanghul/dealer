"""T-05 自测：固定每周工作日与例外机制（FR-03 / TC-03.1~03.4）。"""

import os
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ZHELI_CONFIG", None)
os.environ.pop("ZHELI_DATA_DIR", None)

from PyQt5.QtCore import QDate
from PyQt5.QtWidgets import QApplication

from app.bootstrap import bootstrap
from app.services.color_service import ColorService
from app.services.schedule_service import ScheduleIn, SchedulePatch, ScheduleService
from app.ui.month_canvas import MonthBandsCanvas
from app.ui.schedule_form_dialog import ScheduleFormDialog

failures = []


def check(title, condition, detail=""):
    if condition:
        print("[PASS] %s" % title)
    else:
        print("[FAIL] %s %s" % (title, detail))
        failures.append(title)


def fmt(value):
    return value.strftime("%Y-%m-%d")


def next_weekday(weekday=1):
    today = date.today()
    delta = (weekday - today.isoweekday()) % 7 or 7
    return today + timedelta(days=delta)


def main():
    workspace = Path(tempfile.mkdtemp(prefix="zheli-t05-"))
    os.environ["ZHELI_DATA_DIR"] = str(workspace / "data")
    context = bootstrap(workspace / "config.local.json")
    service = ScheduleService(context.conn)
    app = QApplication.instance() or QApplication([])
    ColorService(context.conn).update_meaning(1, "例行")

    start = next_weekday(1)

    # TC-03.1：今天与过去不可作为生效起始日
    dialog = ScheduleFormDialog(context, mode="weekly")
    check("生效起始日最小值为明天", dialog.date_edit.minimumDate() == QDate.currentDate().addDays(1))
    check("固定日程提醒默认开启", dialog.reminder_check.isChecked() is True)
    dialog.close()

    too_early = service.create(
        ScheduleIn(
            name="今天生效",
            start_date=fmt(date.today()),
            color_ids=(1,),
            weekday=1,
            reminder_enabled=True,
            remind_time="09:00",
        )
    )
    check(
        "生效起始日为今天被拒绝",
        (not too_early.ok) and too_early.code == "START_DATE_TOO_EARLY",
    )

    # 创建固定日程
    created = service.create(
        ScheduleIn(
            name="每周例会",
            start_date=fmt(start),
            color_ids=(1,),
            reminder_enabled=True,
            remind_time="09:30",
            weekday=1,
        )
    )
    check("固定日程创建成功", created.ok and created.value.type == "weekly")
    check("提醒时刻按 HH:MM 存储", created.value.remind_at == "09:30")

    # TC-03.2：每周重复
    occurrences = service.occurrences(fmt(start), fmt(start + timedelta(days=27)))
    check("四周内出现 4 次", len(occurrences) == 4, str(len(occurrences)))
    check(
        "每次间隔 7 天且时刻一致",
        [view.start_date for view in occurrences]
        == [fmt(start + timedelta(days=7 * i)) for i in range(4)]
        and all(view.remind_at.endswith("09:30") for view in occurrences),
    )

    # TC-03.3：仅本次改期
    target = fmt(start + timedelta(days=7))
    moved = fmt(start + timedelta(days=8))
    result = service.update(
        created.value.id,
        SchedulePatch(name="本次改期", occur_date=moved),
        scope="once",
        occur_date=target,
    )
    check("仅本次修改成功", result.ok)
    exception_count = context.conn.execute(
        "SELECT COUNT(*) AS c FROM schedule_exception WHERE schedule_id = ?",
        (created.value.id,),
    ).fetchone()["c"]
    check("数据库仅新增一条例外记录", exception_count == 1, str(exception_count))
    after = {
        view.start_date: view.name
        for view in service.occurrences(fmt(start), fmt(start + timedelta(days=20)))
    }
    check(
        "仅所选那一次变化，其余周次不变",
        after.get(moved) == "本次改期"
        and target not in after
        and after.get(fmt(start)) == "每周例会",
        str(sorted(after.items())),
    )

    # 月视图渲染包含 weekly 出现次
    grid_start = fmt(date.today().replace(day=1) - timedelta(days=7))
    grid_end = fmt(date.today().replace(day=28) + timedelta(days=14))
    hex_by_id = {
        color.id: color.hex_value for color in ColorService(context.conn).list_colors()
    }
    canvas = MonthBandsCanvas(date.today().year, date.today().month)
    canvas.set_schedules(service.list_overlapping(grid_start, grid_end), hex_by_id)
    weekly_segments = [s for s in canvas.segments() if s.schedule_id == created.value.id]
    check("月视图渲染固定日程色带", len(weekly_segments) >= 1, str(len(weekly_segments)))

    # 仅本次删除
    second = fmt(start)
    check(
        "仅本次删除成功",
        service.delete(created.value.id, scope="once", occur_date=second).ok,
    )
    remaining = [
        view.start_date
        for view in service.occurrences(fmt(start), fmt(start + timedelta(days=20)))
    ]
    check("仅本次删除后该次消失", second not in remaining, str(remaining))

    # TC-03.4：所有未来删除
    check(
        "所有未来删除成功",
        service.delete(created.value.id, scope="all_future").ok,
    )
    total = context.conn.execute("SELECT COUNT(*) AS c FROM schedule").fetchone()["c"]
    check("数据库记录已删除", total == 0, str(total))
    check(
        "删除后不再有任何出现次",
        service.occurrences(fmt(start), fmt(start + timedelta(days=28))) == [],
    )

    context.close()

    print("")
    if failures:
        print("T-05 自测失败 %d 项：%s" % (len(failures), "、".join(failures)))
        return 1
    print("T-05 自测全部通过")
    del app
    return 0


if __name__ == "__main__":
    sys.exit(main())
