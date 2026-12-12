"""T-03 自测：单日日程 CRUD 与表单（FR-01 / TC-01.1~01.5）。

以临时数据目录跑真实服务层与真实控件操作，逐项输出 PASS/FAIL。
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

from PyQt5.QtCore import QDate, QTime
from PyQt5.QtWidgets import QApplication

from app.bootstrap import bootstrap
from app.services.color_service import ColorService
from app.services.schedule_service import ScheduleIn, SchedulePatch, ScheduleService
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


def main():
    workspace = Path(tempfile.mkdtemp(prefix="zheli-t03-"))
    os.environ["ZHELI_DATA_DIR"] = str(workspace / "data")
    context = bootstrap(workspace / "config.local.json")
    service = ScheduleService(context.conn)
    app = QApplication.instance() or QApplication([])
    ColorService(context.conn).update_meaning(1, "版本发布")

    # TC-01.1：完整表单保存（数据侧；月视图/列表渲染由 T-06、T-07 承接）
    dialog = ScheduleFormDialog(context, default_date=day(1))
    dialog.name_edit.setText("回归测试")
    dialog.content_edit.setPlainText("执行用例 100 条")
    dialog._color_buttons[1].setChecked(True)
    dialog._color_buttons[3].setChecked(True)
    dialog.reminder_check.setChecked(True)
    dialog.time_edit.setTime(QTime.fromString("10:30", "HH:mm"))
    saved = dialog.save()
    check("保存成功并回传日程", saved and dialog.saved_schedule is not None)
    views = service.list_by_date(day(1))
    check("当日可查询到该日程", len(views) == 1, str(len(views)))
    check(
        "名称/事项/颜色/提醒时刻正确落库",
        views
        and views[0].name == "回归测试"
        and views[0].content == "执行用例 100 条"
        and views[0].color_ids == (1, 3)
        and views[0].remind_at == "%s 10:30" % day(1),
        str(views[0]) if views else "",
    )
    dialog.close()

    # TC-08.2（表单侧）：选色提示显示颜色含义
    check("选色按钮提示显示颜色含义", dialog._color_buttons[1].toolTip() == "版本发布")

    # TC-01.2：历史日期提醒开关禁用置灰
    yesterday_dialog = ScheduleFormDialog(context, default_date=day(-1))
    check("历史日期提醒开关禁用", yesterday_dialog.reminder_check.isEnabled() is False)
    check("历史日期提醒开关未勾选", yesterday_dialog.reminder_check.isChecked() is False)
    check("历史日期提醒时刻禁用", yesterday_dialog.time_edit.isEnabled() is False)
    yesterday_dialog.close()

    # TC-01.3：名称留空提示且不落库
    blank_dialog = ScheduleFormDialog(context, default_date=day(2))
    blank_dialog.name_edit.setText("   ")
    blank_dialog._color_buttons[2].setChecked(True)
    blank_saved = blank_dialog.save()
    check("名称留空保存被拒绝", blank_saved is False)
    check("提示名称必填", blank_dialog.error_label.text() == "名称必填")
    check("名称留空未落库", service.list_by_date(day(2)) == [])
    blank_dialog.close()

    # 颜色未选被拒绝
    no_color_dialog = ScheduleFormDialog(context, default_date=day(2))
    no_color_dialog.name_edit.setText("无颜色")
    check("颜色未选被拒绝", no_color_dialog.save() is False)
    check(
        "提示至少选择一种颜色",
        no_color_dialog.error_label.text() == "至少选择一种颜色",
    )
    no_color_dialog.close()

    # TC-01.4：历史日程编辑，提醒与日期禁用，改名成功
    history_id = service.create(
        ScheduleIn(name="历史日程", start_date=day(-3), color_ids=(2,))
    ).value.id
    history_dialog = ScheduleFormDialog(context, schedule_id=history_id)
    check("历史日程编辑：提醒开关禁用", history_dialog.reminder_check.isEnabled() is False)
    check("历史日程编辑：日期不可改", history_dialog.date_edit.isEnabled() is False)
    history_dialog.name_edit.setText("历史日程改名")
    history_saved = history_dialog.save()
    check("历史日程改名保存成功", history_saved is True)
    check("历史日程名称已更新", service.get(history_id).name == "历史日程改名")
    blocked = service.update(history_id, SchedulePatch(reminder_enabled=True))
    check(
        "历史日程修改提醒被服务层拒绝",
        (not blocked.ok) and blocked.code == "REMINDER_IMMUTABLE",
    )
    history_dialog.close()

    # 边界：名称与事长度上限
    long_name = service.create(
        ScheduleIn(name="字" * 51, start_date=day(3), color_ids=(1,))
    )
    check("名称超 50 字被拒绝", (not long_name.ok) and long_name.code == "NAME_TOO_LONG")
    long_content = service.create(
        ScheduleIn(name="长事项", start_date=day(3), content="字" * 2001, color_ids=(1,))
    )
    check(
        "事项超 2000 字被拒绝",
        (not long_content.ok) and long_content.code == "CONTENT_TOO_LONG",
    )

    # TC-01.5：删除需二次确认
    delete_dialog = ScheduleFormDialog(context, schedule_id=views[0].id)
    delete_dialog._confirm_delete = lambda: False
    check("未确认时不删除", delete_dialog.delete() is False and service.get(views[0].id))
    delete_dialog._confirm_delete = lambda: True
    check("确认后删除成功", delete_dialog.delete() is True)
    check("删除后数据库中记录数为 0", service.get(views[0].id) is None)
    delete_dialog.close()

    context.close()

    print("")
    if failures:
        print("T-03 自测失败 %d 项：%s" % (len(failures), "、".join(failures)))
        return 1
    print("T-03 自测全部通过")
    del app
    return 0


if __name__ == "__main__":
    sys.exit(main())
