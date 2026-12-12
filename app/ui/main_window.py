"""主窗口（T-04：中央区为月视图色带画布，翻月与圆点折叠由 T-06 补齐）。"""

from datetime import date

from PyQt5.QtWidgets import QAction, QMainWindow, QMessageBox

from app.services.color_service import ColorService
from app.services.schedule_service import ScheduleService
from app.ui.calendar_layout import month_grid
from app.ui.month_canvas import MonthBandsCanvas
from app.ui.schedule_form_dialog import ScheduleFormDialog
from app.ui.settings_dialog import SettingsDialog

WINDOW_TITLE = "浙历"
DATE_FORMAT = "%Y-%m-%d"


class MainWindow(QMainWindow):
    def __init__(self, context, parent=None):
        super().__init__(parent)
        self.context = context
        self.setWindowTitle(WINDOW_TITLE)
        self.resize(1024, 700)
        self.setMinimumSize(800, 560)

        today = date.today()
        self.year = today.year
        self.month = today.month
        self.canvas = MonthBandsCanvas(self.year, self.month)
        self.canvas.setObjectName("monthBandsCanvas")
        self.setCentralWidget(self.canvas)

        self._build_menus()
        self.statusBar().showMessage("数据目录：%s" % context.config.data_dir)
        self.refresh_calendar()

    def _build_menus(self):
        file_menu = self.menuBar().addMenu("文件(&F)")

        new_action = QAction("新建单日日程(&N)...", self)
        new_action.setObjectName("newScheduleAction")
        new_action.setShortcut("Ctrl+N")
        new_action.triggered.connect(self.open_schedule_form)
        file_menu.addAction(new_action)

        new_multi_action = QAction("新建多日日程(&M)...", self)
        new_multi_action.setObjectName("newMultiScheduleAction")
        new_multi_action.setShortcut("Ctrl+Shift+N")
        new_multi_action.triggered.connect(self.open_multi_schedule_form)
        file_menu.addAction(new_multi_action)

        new_weekly_action = QAction("新建固定日程(&W)...", self)
        new_weekly_action.setObjectName("newWeeklyScheduleAction")
        new_weekly_action.triggered.connect(self.open_weekly_schedule_form)
        file_menu.addAction(new_weekly_action)

        file_menu.addSeparator()
        quit_action = QAction("退出(&Q)", self)
        quit_action.setShortcut("Ctrl+Q")
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)

        settings_menu = self.menuBar().addMenu("设置(&S)")
        color_action = QAction("颜色设置(&C)...", self)
        color_action.setObjectName("colorSettingsAction")
        color_action.triggered.connect(self.open_settings)
        settings_menu.addAction(color_action)

        help_menu = self.menuBar().addMenu("帮助(&H)")
        about_action = QAction("关于(&A)", self)
        about_action.triggered.connect(self._show_about)
        help_menu.addAction(about_action)

    # ---------- 日历 ----------

    def refresh_calendar(self):
        grid = month_grid(self.year, self.month)
        range_start = grid[0][0].strftime(DATE_FORMAT)
        range_end = grid[-1][-1].strftime(DATE_FORMAT)
        schedules = ScheduleService(self.context.conn).list_overlapping(
            range_start, range_end
        )
        hex_by_id = {
            color.id: color.hex_value
            for color in ColorService(self.context.conn).list_colors()
        }
        self.canvas.set_month(self.year, self.month)
        self.canvas.set_schedules(schedules, hex_by_id)
        return schedules

    # ---------- 对话框 ----------

    def open_schedule_form(self, schedule_id=None, default_date=None):
        return self._open_form("single", schedule_id, default_date)

    def open_multi_schedule_form(self, schedule_id=None, default_date=None):
        return self._open_form("multi", schedule_id, default_date)

    def open_weekly_schedule_form(self, schedule_id=None, default_date=None, occur_date=None):
        return self._open_form("weekly", schedule_id, default_date, occur_date)

    def _open_form(self, mode, schedule_id, default_date, occur_date=None):
        dialog = ScheduleFormDialog(
            self.context,
            schedule_id=schedule_id,
            default_date=default_date,
            parent=self,
            mode=mode,
            occur_date=occur_date,
        )
        dialog.exec_()
        if dialog.saved_schedule is not None:
            self.refresh_calendar()
            self.statusBar().showMessage(
                "已保存日程：%s" % dialog.saved_schedule.name, 5000
            )
        elif dialog.deleted:
            self.refresh_calendar()
            self.statusBar().showMessage("日程已删除", 5000)
        return dialog

    def open_settings(self):
        dialog = SettingsDialog(self.context, self)
        dialog.exec_()
        return dialog

    def _show_about(self):
        QMessageBox.about(self, "关于浙历", "浙历——日程管理工具")
