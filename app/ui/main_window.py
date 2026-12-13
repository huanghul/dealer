"""主窗口（T-06：中央区为完整月视图）。"""

from PyQt5.QtWidgets import (
    QAction,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTabWidget,
)

from app.ui.file_view import FileView
from app.ui.ledger_view import LedgerView
from app.ui.list_view import ListView
from app.ui.month_view import MonthView
from app.ui.reminder_ui import ExpiredRemindersDialog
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
        self.file_view = FileView(context)
        self.ledger_view = LedgerView(context)
        self.canvas = self.month_view.canvas

        self.tabs = QTabWidget()
        self.tabs.setObjectName("mainTabs")
        self.tabs.addTab(self.month_view, "月视图")
        self.tabs.addTab(self.list_view, "列表视图")
        self.tabs.addTab(self.file_view, "文件管理")
        self.tabs.addTab(self.ledger_view, "台账")
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self.setCentralWidget(self.tabs)

        self._build_menus()
        self.statusBar().showMessage("数据目录：%s" % context.config.data_dir)

        self.reminder_engine = None
        self._tray = None
        self._tray_tip_shown = False
        self._expired_button = None

    def attach_reminder_engine(self, engine, tray):
        self.reminder_engine = engine
        self._tray = tray
        engine.reminderFired.connect(self._on_reminder_fired)

    def show_expired_notice(self, count):
        if not count:
            return None
        self._expired_button = QPushButton("已过期 %d 条 · 查看明细" % count)
        self._expired_button.setObjectName("expiredNoticeButton")
        self._expired_button.clicked.connect(self.show_expired_details)
        self.statusBar().addPermanentWidget(self._expired_button)
        self.statusBar().showMessage("启动时发现已过期 %d 条提醒，不再补发" % count, 15000)
        return self._expired_button

    def show_expired_details(self):
        details = (
            self.reminder_engine.expired_details() if self.reminder_engine else []
        )
        dialog = ExpiredRemindersDialog(details, self)
        dialog.exec_()
        return dialog

    def _on_reminder_fired(self, schedule_id, name, remind_at):
        self.statusBar().showMessage("提醒：%s %s" % (name, remind_at), 10000)

    def closeEvent(self, event):
        if self._tray is not None and self._tray.is_available():
            event.ignore()
            self.hide()
            if not self._tray_tip_shown:
                self._tray.tray.showMessage(
                    "浙历", "已最小化到系统托盘，提醒继续生效"
                )
                self._tray_tip_shown = True
            return
        super().closeEvent(event)

    def _build_menus(self):
        file_menu = self.menuBar().addMenu("文件(&F)")

        new_action = QAction("新建单日日程(&N)...", self)
        new_action.setObjectName("newScheduleAction")
        new_action.setShortcut("Ctrl+N")
        new_action.triggered.connect(lambda checked=False: self.open_schedule_form())
        file_menu.addAction(new_action)

        new_multi_action = QAction("新建多日日程(&M)...", self)
        new_multi_action.setObjectName("newMultiScheduleAction")
        new_multi_action.setShortcut("Ctrl+Shift+N")
        new_multi_action.triggered.connect(
            lambda checked=False: self.open_multi_schedule_form()
        )
        file_menu.addAction(new_multi_action)

        new_weekly_action = QAction("新建固定日程(&W)...", self)
        new_weekly_action.setObjectName("newWeeklyScheduleAction")
        new_weekly_action.triggered.connect(
            lambda checked=False: self.open_weekly_schedule_form()
        )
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
        elif widget is self.file_view:
            self.file_view.refresh()
        elif widget is self.ledger_view:
            self.ledger_view.reload()

    def refresh_all(self):
        self.month_view.refresh()
        self.list_view.refresh()
        self.file_view.refresh()
        self.ledger_view.reload()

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
            if self.reminder_engine is not None:
                self.reminder_engine.invalidate(dialog.saved_schedule.id)
            self.refresh_all()
            self.statusBar().showMessage(
                "已保存日程：%s" % dialog.saved_schedule.name, 5000
            )
        elif dialog.deleted:
            if self.reminder_engine is not None and schedule_id is not None:
                self.reminder_engine.invalidate(schedule_id)
            self.refresh_all()
            self.statusBar().showMessage("日程已删除", 5000)
        return dialog

    def open_settings(self):
        dialog = SettingsDialog(self.context, self)
        dialog.exec_()
        return dialog

    def _show_about(self):
        QMessageBox.about(self, "关于浙历", "浙历——日程管理工具")
