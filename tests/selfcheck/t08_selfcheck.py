"""T-08 自测：冲突检测（FR-06 / TC-06.1、TC-06.2）。"""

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

from PyQt5.QtCore import QDate, QTime
from PyQt5.QtWidgets import QApplication

from app.bootstrap import bootstrap
from app.services.conflict import ConflictChecker
from app.services.schedule_service import ScheduleIn, ScheduleService
from app.ui.schedule_form_dialog import ScheduleFormDialog

failures = []


def check(title, condition, detail=""):
    if condition:
        print("[PASS] %s" % title)
    else:
        print("[FAIL] %s %s" % (title, detail))
        failures.append(title)


def day(offset):
    return (date.today() + timedelta(days=offset)).strftime("%Y-%m-%d")


def next_monday():
    today = date.today()
    return today + timedelta(days=(1 - today.isoweekday()) % 7 or 7)


def main():
    workspace = Path(tempfile.mkdtemp(prefix="zheli-t08-"))
    os.environ["ZHELI_DATA_DIR"] = str(workspace / "data")
    context = bootstrap(workspace / "config.local.json")
    service = ScheduleService(context.conn)
    checker = ConflictChecker(service)
    app = QApplication.instance() or QApplication([])

    service.create(
        ScheduleIn(
            name="版本发布",
            start_date=day(3),
            color_ids=(1,),
            reminder_enabled=True,
            remind_time="10:00",
        )
    )

    # TC-06.1：同日同刻提示冲突，确认后两条均保存
    dialog = ScheduleFormDialog(context, default_date=day(3))
    dialog.name_edit.setText("冲突日程")
    dialog._color_buttons[1].setChecked(True)
    dialog.reminder_check.setChecked(True)
    dialog.time_edit.setTime(QTime.fromString("10:00", "HH:mm"))

    conflicts = dialog._check_conflicts()
    check("检测到同日同刻冲突", len(conflicts) == 1, str(len(conflicts)))
    check(
        "冲突详情含日期/时刻/名称",
        conflicts
        and conflicts[0].date == day(3)
        and conflicts[0].time == "10:00"
        and conflicts[0].name == "版本发布",
        conflicts[0].label() if conflicts else "",
    )

    asked = []
    dialog._ask_conflict_confirmation = lambda items: asked.append(items) or True
    saved = dialog.save()
    total = context.conn.execute("SELECT COUNT(*) AS c FROM schedule").fetchone()["c"]
    check("确认后仍保存成功", saved is True and total == 2, "%s / %d" % (saved, total))
    check("保存前弹出了冲突提示", len(asked) == 1)
    dialog.close()

    # 拒绝保存
    declined = ScheduleFormDialog(context, default_date=day(3))
    declined.name_edit.setText("取消的日程")
    declined._color_buttons[2].setChecked(True)
    declined.reminder_check.setChecked(True)
    declined.time_edit.setTime(QTime.fromString("10:00", "HH:mm"))
    declined._ask_conflict_confirmation = lambda items: False
    declined_saved = declined.save()
    still_two = context.conn.execute("SELECT COUNT(*) AS c FROM schedule").fetchone()["c"]
    check("取消后不保存", declined_saved is False and still_two == 2, str(still_two))
    check("取消后给出提示", declined.error_label.text() == "存在时间冲突，已取消保存")
    declined.close()

    # 不冲突的情形
    check(
        "不同时刻不冲突",
        checker.check_input("single", day(3), remind_start_time="11:00") == [],
    )
    check(
        "不同日期不冲突",
        checker.check_input("single", day(4), remind_start_time="10:00") == [],
    )
    own = service.list(keyword="版本发布")[0]
    own_conflicts = checker.check_input(
        "single", day(3), remind_start_time="10:00", exclude_id=own.id
    )
    check(
        "编辑自身不与自己冲突",
        own_conflicts and all(item.schedule_id != own.id for item in own_conflicts),
        str([item.label() for item in own_conflicts]),
    )

    # TC-06.2：固定工作日与单日互相检测
    monday = next_monday()
    service.create(
        ScheduleIn(
            name="每周例会",
            start_date=monday.strftime("%Y-%m-%d"),
            color_ids=(6,),
            reminder_enabled=True,
            remind_time="09:30",
            weekday=monday.isoweekday(),
        )
    )
    forward = checker.check_input(
        "single", monday.strftime("%Y-%m-%d"), remind_start_time="09:30"
    )
    check(
        "单日新建时命中固定日程",
        len(forward) == 1 and forward[0].name == "每周例会",
        str([c.label() for c in forward]),
    )
    service.create(
        ScheduleIn(
            name="周一单日",
            start_date=monday.strftime("%Y-%m-%d"),
            color_ids=(4,),
            reminder_enabled=True,
            remind_time="10:00",
        )
    )
    backward = checker.check_input(
        "weekly",
        monday.strftime("%Y-%m-%d"),
        weekday=monday.isoweekday(),
        remind_start_time="10:00",
    )
    check(
        "固定日程新建时命中单日日程",
        any(item.name == "周一单日" for item in backward),
        str([c.label() for c in backward]),
    )

    # 多日结束提醒冲突
    multi = checker.check_input(
        "multi",
        day(1),
        end_date=day(3),
        remind_start_time="08:00",
        remind_end_time="10:00",
    )
    check(
        "多日结束提醒参与检测",
        any(item.date == day(3) and item.time == "10:00" for item in multi),
        str([c.label() for c in multi]),
    )

    # 冲突对话框文案
    box_dialog = ScheduleFormDialog(context, default_date=day(3))
    box_dialog.name_edit.setText("冲突日程")
    box_dialog._color_buttons[1].setChecked(True)
    box_dialog.reminder_check.setChecked(True)
    box_dialog.time_edit.setTime(QTime.fromString("10:00", "HH:mm"))
    box = box_dialog._build_conflict_box(box_dialog._check_conflicts())
    check("对话框标题为日程冲突", box.windowTitle() == "日程冲突")
    check("对话框列出冲突日程名称", "版本发布" in box.informativeText())
    box.close()
    box_dialog.close()

    context.close()

    print("")
    if failures:
        print("T-08 自测失败 %d 项：%s" % (len(failures), "、".join(failures)))
        return 1
    print("T-08 自测全部通过")
    del app
    return 0


if __name__ == "__main__":
    sys.exit(main())
