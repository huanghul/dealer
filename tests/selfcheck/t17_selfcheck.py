"""T-17 自测：缺陷修复（新建日程误判为编辑、日程颜色唯一）。

以临时数据目录跑真实控件与服务层流程，逐项输出 PASS/FAIL。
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

from PyQt5.QtWidgets import QAction, QApplication

from app.bootstrap import bootstrap
from app.services.schedule_service import ScheduleIn, ScheduleService
from app.ui import main_window as main_window_module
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


class _FakeFormDialog:
    instances = []

    def __init__(
        self,
        context,
        schedule_id=None,
        default_date=None,
        parent=None,
        mode="single",
        occur_date=None,
    ):
        self.schedule_id = schedule_id
        self.mode = mode
        self.saved_schedule = None
        self.deleted = False
        _FakeFormDialog.instances.append(self)

    def exec_(self):
        return 0


def main():
    workspace = Path(tempfile.mkdtemp(prefix="zheli-t17-"))
    os.environ["ZHELI_DATA_DIR"] = str(workspace / "data")
    context = bootstrap(workspace / "config.local.json")
    service = ScheduleService(context.conn)
    app = QApplication.instance() or QApplication([])

    # 缺陷 1：菜单动作触发新建时必须进入创建模式（schedule_id=None）
    original_dialog = main_window_module.ScheduleFormDialog
    main_window_module.ScheduleFormDialog = _FakeFormDialog
    _FakeFormDialog.instances = []
    window = main_window_module.MainWindow(context)
    try:
        for object_name in (
            "newScheduleAction",
            "newMultiScheduleAction",
            "newWeeklyScheduleAction",
        ):
            window.findChild(QAction, object_name).trigger()
        opened = [(dialog.schedule_id, dialog.mode) for dialog in _FakeFormDialog.instances]
        check(
            "三类新建菜单均以创建模式打开表单",
            opened == [(None, "single"), (None, "multi"), (None, "weekly")],
            str(opened),
        )
    finally:
        window.close()
        main_window_module.ScheduleFormDialog = original_dialog

    # 缺陷 1（端到端）：默认构造的表单保存成功，不再提示“日程不存在”
    create_dialog = ScheduleFormDialog(context, default_date=day(1))
    create_dialog.name_edit.setText("新建回归")
    create_dialog._color_buttons[1].setChecked(True)
    saved = create_dialog.save()
    check("新建日程保存成功", saved is True and create_dialog.saved_schedule is not None)
    check(
        "未出现“日程不存在”提示",
        create_dialog.error_label.text() != "日程不存在",
        create_dialog.error_label.text(),
    )
    create_dialog.close()

    # 缺陷 2：表单色块互斥单选
    dialog = ScheduleFormDialog(context, default_date=day(2))
    dialog._color_buttons[1].setChecked(True)
    dialog._color_buttons[3].setChecked(True)
    check("后选颜色自动取消先选颜色", dialog.selected_color_ids() == (3,), str(dialog.selected_color_ids()))
    check(
        "同一时刻仅一个色块被选中",
        sum(1 for button in dialog._color_buttons.values() if button.isChecked()) == 1,
    )
    dialog.close()

    # 缺陷 2：服务层拒绝多颜色写入
    rejected = service.create(
        ScheduleIn(name="多色日程", start_date=day(3), color_ids=(1, 3))
    )
    check(
        "服务层拒绝多颜色写入",
        (not rejected.ok) and rejected.code == "COLOR_MULTIPLE",
        rejected.code if not rejected.ok else "ok",
    )
    single = service.create(
        ScheduleIn(name="单色日程", start_date=day(3), color_ids=(3,))
    )
    check("单颜色写入成功", single.ok and single.value.color_ids == (3,))

    # 历史多色数据：编辑时收敛为首个颜色
    legacy = service.create(
        ScheduleIn(name="旧多色数据", start_date=day(4), color_ids=(1,))
    ).value
    context.conn.execute(
        "INSERT INTO schedule_color (schedule_id, color_id) VALUES (?, ?)",
        (legacy.id, 6),
    )
    legacy_dialog = ScheduleFormDialog(context, schedule_id=legacy.id)
    check(
        "历史多色数据加载为首个颜色",
        legacy_dialog.selected_color_ids() == (1,),
        str(legacy_dialog.selected_color_ids()),
    )
    legacy_dialog.close()

    context.close()

    print("")
    if failures:
        print("T-17 自测失败 %d 项：%s" % (len(failures), "、".join(failures)))
        return 1
    print("T-17 自测全部通过")
    del app
    return 0


if __name__ == "__main__":
    sys.exit(main())
