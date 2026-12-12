"""主窗口（T-06：中央区为完整月视图）。"""

from PyQt5.QtWidgets import QAction, QMainWindow, QMessageBox, QTabWidget

from app.ui.list_view import ListView
from app.ui.month_view import MonthView
from app.ui.schedule_form_dialog import ScheduleFormDialog
from app.ui.settings_dialog import SettingsDialog

WINDOW_TITLE = "浙历"


class MainWindow(QMainWindow):
    def __init__(self, context, parent=None):
        super().__init__(parent)
        self.context = context
        self.setWindowTitle(WINDOW_TITLE)
        self.resize(1024, 700)
        self.setMinimumSize(800, 560)

        self.month_view = MonthView(context)
        self.list_view = ListView(context)
        self.canvas = self.month_view.canvas

        self.tabs = QTabWidget()
        self.tabs.setObjectName("mainTabs")
        self.tabs.addTab(self.month_view, "月视图")
        self.tabs.addTab(self.list_view, "列表视图")
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self.setCentralWidget(self.tabs)

        self._build_menus()
        self.statusBar().showMessage("数据目录：%s" % context.config.data_dir)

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

        view_menu = self.menuBar().addMenu("视图(&V)")
        month_action = QAction("月视图(&M)", self)
        month_action.setObjectName("showMonthViewAction")
        month_action.setShortcut("Ctrl+1")
        month_action.triggered.connect(lambda: self.tabs.setCurrentWidget(self.month_view))
        view_menu.addAction(month_action)

        list_action = QAction("列表视图(&L)", self)
        list_action.setObjectName("showListViewAction")
        list_action.setShortcut("Ctrl+2")
        list_action.triggered.connect(lambda: self.tabs.setCurrentWidget(self.list_view))
        view_menu.addAction(list_action)

        help_menu = self.menuBar().addMenu("帮助(&H)")
        about_action = QAction("关于(&A)", self)
        about_action.triggered.connect(self._show_about)
        help_menu.addAction(about_action)

    # ---------- 视图刷新 ----------

    def _on_tab_changed(self, index):
        widget = self.tabs.widget(index)
        if widget is self.list_view:
            self.list_view.refresh()
        elif widget is self.month_view:
            self.month_view.refresh()

    def refresh_all(self):
        self.month_view.refresh()
        self.list_view.refresh()

    def refresh_calendar(self):
        return self.month_view.refresh()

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
            self.refresh_all()
            self.statusBar().showMessage(
                "已保存日程：%s" % dialog.saved_schedule.name, 5000
            )
        elif dialog.deleted:
            self.refresh_all()
            self.statusBar().showMessage("日程已删除", 5000)
        return dialog

    def open_settings(self):
        dialog = SettingsDialog(self.context, self)
        dialog.exec_()
        return dialog

    def _show_about(self):
        QMessageBox.about(self, "关于浙历", "浙历——日程管理工具")
