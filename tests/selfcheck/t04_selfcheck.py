"""T-04 自测：多日日程与连续色带（FR-02 / TC-02.1~02.3）。

以临时数据目录跑真实服务层、真实画布渲染，逐项输出 PASS/FAIL。
"""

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

from PyQt5.QtCore import QSize
from PyQt5.QtWidgets import QApplication

from app.bootstrap import bootstrap
from app.services.color_service import ColorService
from app.services.schedule_service import ScheduleIn, SchedulePatch, ScheduleService
from app.ui.calendar_layout import month_grid
from app.ui.month_canvas import MonthBandsCanvas

failures = []


def check(title, condition, detail=""):
    if condition:
        print("[PASS] %s" % title)
    else:
        print("[FAIL] %s %s" % (title, detail))
        failures.append(title)


def day(offset):
    return (date.today() + timedelta(days=offset)).strftime("%Y-%m-%d")


def main():
    workspace = Path(tempfile.mkdtemp(prefix="zheli-t04-"))
    os.environ["ZHELI_DATA_DIR"] = str(workspace / "data")
    context = bootstrap(workspace / "config.local.json")
    service = ScheduleService(context.conn)
    app = QApplication.instance() or QApplication([])

    # TC-02.3：结束日期早于开始日期
    invalid = service.create(
        ScheduleIn(name="倒序", start_date=day(5), end_date=day(2), color_ids=(1,))
    )
    check("结束早于开始被拒绝", (not invalid.ok) and invalid.code == "END_BEFORE_START")
    check("报错文案符合规格", invalid.message == "结束日期不能早于开始日期", invalid.message)

    # TC-02.2：开始提醒不能属于其它日期
    wrong_day = service.create(
        ScheduleIn(
            name="错日期",
            start_date=day(1),
            end_date=day(4),
            color_ids=(1,),
            reminder_enabled=True,
            remind_time="%s 09:00" % day(9),
            remind_end_time="18:00",
        )
    )
    check(
        "开始提醒带其它日期被拒绝",
        (not wrong_day.ok) and wrong_day.code == "REMIND_TIME_INVALID",
    )

    # TC-02.1：多日日程创建 + 两日提醒
    created = service.create(
        ScheduleIn(
            name="版本验证",
            start_date=day(1),
            end_date=day(5),
            color_ids=(1, 3),
            reminder_enabled=True,
            remind_time="09:15",
            remind_end_time="18:45",
        )
    )
    check("多日日程创建成功", created.ok)
    check("类型为多日", created.value.type == "multi", created.value.type)
    check(
        "开始与结束提醒分别落在首尾日",
        created.value.remind_at == "%s 09:15" % day(1)
        and created.value.remind_end_at == "%s 18:45" % day(5),
    )

    # 跨过去→未来：开始提醒失效、结束提醒可改
    crossed = service.create(
        ScheduleIn(
            name="跨周验证",
            start_date=day(-2),
            end_date=day(3),
            color_ids=(2,),
            reminder_enabled=True,
            remind_time="09:00",
            remind_end_time="17:00",
        )
    ).value
    check("跨过去→未来：开始提醒不落库", crossed.remind_at == "")
    check("跨过去→未来：结束提醒保留", crossed.remind_end_at == "%s 17:00" % day(3))

    blocked = service.update(crossed.id, SchedulePatch(remind_time="08:00"))
    check("跨过去→未来：开始提醒不可改", (not blocked.ok) and blocked.code == "REMINDER_IMMUTABLE")
    allowed = service.update(
        crossed.id, SchedulePatch(reminder_enabled=True, remind_end_time="16:20")
    )
    check(
        "跨过去→未来：结束提醒可改",
        allowed.ok and allowed.value.remind_end_at == "%s 16:20" % day(3),
    )

    # 色带渲染：同周跨格连续 + 多颜色多条
    today = date.today()
    grid = month_grid(today.year, today.month)
    schedules = service.list_overlapping(
        grid[0][0].strftime("%Y-%m-%d"), grid[-1][-1].strftime("%Y-%m-%d")
    )
    hex_by_id = {
        color.id: color.hex_value for color in ColorService(context.conn).list_colors()
    }
    canvas = MonthBandsCanvas(today.year, today.month)
    canvas.set_schedules(schedules, hex_by_id)
    segments = canvas.segments()
    check("月视图生成色带分段", len(segments) >= 3, str(len(segments)))

    multi_segments = [s for s in segments if s.schedule_id == created.value.id]
    check(
        "多颜色日程渲染为多条细色带",
        sorted({s.color_id for s in multi_segments}) == [1, 3],
        str([s.color_id for s in multi_segments]),
    )
    check(
        "同一条色带各周槽位相邻叠加",
        len({s.lane for s in multi_segments}) == 2,
        str([s.lane for s in multi_segments]),
    )

    spans = [(s.week, s.col_start, s.col_end) for s in multi_segments if s.color_id == 1]
    covered_days = sum(col_end - col_start + 1 for _week, col_start, col_end in spans)
    expected_days = (date.today() + timedelta(days=5) - (date.today() + timedelta(days=1))).days + 1
    check(
        "色带覆盖天数与日程跨度一致",
        covered_days == expected_days,
        "%s 覆盖 %d 天，应为 %d 天" % (spans, covered_days, expected_days),
    )
    week_borders_ok = all(
        nxt[0] == current[0] + 1 and (current[2] == 6 or nxt[1] == 0)
        for current, nxt in zip(spans, spans[1:])
    )
    check("跨周色带在周界处衔接", week_borders_ok, str(spans))

    # 画布真实渲染不报错
    canvas.resize(QSize(900, 560))
    pixmap = canvas.grab()
    check("月视图画布渲染成功", not pixmap.isNull() and pixmap.width() == 900)

    context.close()

    print("")
    if failures:
        print("T-04 自测失败 %d 项：%s" % (len(failures), "、".join(failures)))
        return 1
    print("T-04 自测全部通过")
    del app
    return 0


if __name__ == "__main__":
    sys.exit(main())
