"""主窗口：顶部胶囊导航 + 日历（月/周/年）/列表/文件/台账（v0.6.0）。"""

from datetime import date

from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import (
    QAction,
    QApplication,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTabWidget,
)

from app.services.schedule_service import ScheduleService
from app.ui.calendar_page import CalendarPage
from app.ui.file_view import FileView
from app.ui.ledger_view import LedgerView
from app.ui.list_view import ListView
from app.ui.reminder_ui import ExpiredRemindersDialog
from app.ui.schedule_form_dialog import ScheduleFormDialog
from app.ui.settings_dialog import SettingsDialog

WINDOW_TITLE = "浙历"


class MainWindow(QMainWindow):
    def __init__(self, context, parent=None):
        super().__init__(parent)
        self.context = context
        self._service = ScheduleService(context.conn)
        self.setWindowTitle(WINDOW_TITLE)

        self.calendar_page = CalendarPage(context)
        self.month_view = self.calendar_page.month_view
        self.week_view = self.calendar_page.week_view
        self.year_view = self.calendar_page.year_view
        self.canvas = self.month_view.canvas
        self.list_view = ListView(context)
        self.file_view = FileView(context)
        self.ledger_view = LedgerView(context)

        self.calendar_page.addScheduleRequested.connect(self._add_on_day)
        self.calendar_page.scheduleActivated.connect(self.open_schedule_for_id)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("mainTabs")
        self.tabs.setDocumentMode(True)
        self.tabs.addTab(self.calendar_page, "日历")
        self.tabs.addTab(self.list_view, "列表")
        self.tabs.addTab(self.file_view, "文件")
        self.tabs.addTab(self.ledger_view, "台账")
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self.setCentralWidget(self.tabs)

        self._build_menus()
        self.statusBar().showMessage("数据目录：%s" % context.config.data_dir)

        self.reminder_engine = None
        self._tray = None
        self._tray_tip_shown = False
        self._expired_button = None

        # 常驻（托盘）运行时跨天检测：日期变化后刷新视图并重扫提醒，
        # 避免“今天”高亮、历史判定与提醒队列停留在前一天
        self._current_day = date.today()
        self._day_timer = QTimer(self)
        self._day_timer.setInterval(60000)
        self._day_timer.timeout.connect(self.check_day_rollover)
        self._day_timer.start()
        self._apply_initial_geometry()

    def _apply_initial_geometry(self):
        """按主屏可用区域一次性算出默认尺寸并居中（逻辑像素，无需再除 DPR）。"""
        screen = QApplication.primaryScreen()
        if screen is None:
            self.resize(1080, 700)
            self.setMinimumSize(900, 600)
            return
        area = screen.availableGeometry()
        width = min(1080, max(900, int(area.width() * 0.80)))
        height = min(700, max(600, int(area.height() * 0.85)))
        width = min(width, area.width())
        height = min(height, area.height())
        self.setMinimumSize(min(900, area.width()), min(600, area.height()))
        self.resize(width, height)
        self.move(
            area.x() + max(0, (area.width() - width) // 2),
            area.y() + max(0, (area.height() - height) // 2),
        )

    def check_day_rollover(self):
        today = date.today()
        if today == self._current_day:
            return False
        self._current_day = today
        if self.reminder_engine is not None:
            self.reminder_engine.startup_sweep()
        self.refresh_all()
        return True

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
        schedule_menu = self.menuBar().addMenu("日程(&R)")

        new_action = QAction("新建单日日程(&N)...", self)
        new_action.setObjectName("newScheduleAction")
        new_action.setShortcut("Ctrl+N")
        new_action.triggered.connect(lambda checked=False: self.open_schedule_form())
        schedule_menu.addAction(new_action)

        new_multi_action = QAction("新建多日日程(&M)...", self)
        new_multi_action.setObjectName("newMultiScheduleAction")
        new_multi_action.setShortcut("Ctrl+Shift+N")
        new_multi_action.triggered.connect(
            lambda checked=False: self.open_multi_schedule_form()
        )
        schedule_menu.addAction(new_multi_action)

        new_weekly_action = QAction("新建固定日程(&W)...", self)
        new_weekly_action.setObjectName("newWeeklyScheduleAction")
        new_weekly_action.triggered.connect(
            lambda checked=False: self.open_weekly_schedule_form()
        )
        schedule_menu.addAction(new_weekly_action)

        schedule_menu.addSeparator()
        quit_action = QAction("退出(&Q)", self)
        quit_action.setShortcut("Ctrl+Q")
        quit_action.triggered.connect(self.close)
        schedule_menu.addAction(quit_action)

        settings_menu = self.menuBar().addMenu("设置(&S)")
        color_action = QAction("颜色设置(&C)...", self)
        color_action.setObjectName("colorSettingsAction")
        color_action.triggered.connect(self.open_settings)
        settings_menu.addAction(color_action)

        view_menu = self.menuBar().addMenu("视图(&V)")
        month_action = QAction("月视图(&M)", self)
        month_action.setObjectName("showMonthViewAction")
        month_action.setShortcut("Ctrl+1")
        month_action.triggered.connect(lambda: self.show_calendar("month"))
        view_menu.addAction(month_action)

        week_action = QAction("周视图(&W)", self)
        week_action.setObjectName("showWeekViewAction")
        week_action.setShortcut("Ctrl+2")
        week_action.triggered.connect(lambda: self.show_calendar("week"))
        view_menu.addAction(week_action)

        year_action = QAction("年视图(&Y)", self)
        year_action.setObjectName("showYearViewAction")
        year_action.setShortcut("Ctrl+3")
        year_action.triggered.connect(lambda: self.show_calendar("year"))
        view_menu.addAction(year_action)

        view_menu.addSeparator()
        list_action = QAction("列表视图(&L)", self)
        list_action.setObjectName("showListViewAction")
        list_action.setShortcut("Ctrl+4")
        list_action.triggered.connect(lambda: self.tabs.setCurrentWidget(self.list_view))
        view_menu.addAction(list_action)

        help_menu = self.menuBar().addMenu("帮助(&H)")
        about_action = QAction("关于(&A)", self)
        about_action.triggered.connect(self._show_about)
        help_menu.addAction(about_action)

    # ---------- 视图刷新 ----------

    def show_calendar(self, mode):
        self.tabs.setCurrentWidget(self.calendar_page)
        return self.calendar_page.set_mode(mode)

    def _on_tab_changed(self, index):
        widget = self.tabs.widget(index)
        if widget is self.list_view:
            self.list_view.refresh()
        elif widget is self.calendar_page:
            self.calendar_page.refresh()
        elif widget is self.file_view:
            self.file_view.refresh()
        elif widget is self.ledger_view:
            self.ledger_view.reload()

    def refresh_all(self):
        self.calendar_page.refresh()
        self.list_view.refresh()
        self.file_view.refresh()
        self.ledger_view.reload()

    def refresh_calendar(self):
        return self.calendar_page.refresh()

    # ---------- 对话框 ----------

    def _add_on_day(self, day_text):
        return self.open_schedule_form(default_date=day_text)

    def open_schedule_for_id(self, schedule_id):
        view = self._service.get(schedule_id)
        if view is None:
            return None
        if view.type == "weekly":
            return self.open_weekly_schedule_form(
                schedule_id=schedule_id, occur_date=view.start_date
            )
        if view.type == "multi":
            return self.open_multi_schedule_form(schedule_id=schedule_id)
        return self.open_schedule_form(schedule_id=schedule_id)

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
