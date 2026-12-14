"""日历页容器：月 / 周 / 年三视图切换（v0.6.0）。"""

from PyQt5.QtCore import pyqtSignal
from PyQt5.QtWidgets import QStackedWidget, QVBoxLayout, QWidget

from app.ui.month_view import MonthView
from app.ui.week_view import WeekView
from app.ui.year_view import YearView


class CalendarPage(QWidget):
    addScheduleRequested = pyqtSignal(str)
    scheduleActivated = pyqtSignal(int)

    def __init__(self, context, parent=None):
        super().__init__(parent)
        self.setObjectName("calendarView")
        self._mode = "month"

        self.month_view = MonthView(context)
        self.week_view = WeekView(context)
        self.year_view = YearView(context)

        self.stack = QStackedWidget()
        for view in (self.month_view, self.week_view, self.year_view):
            self.stack.addWidget(view)
            view.modeRequested.connect(self.set_mode)

        self.month_view.addScheduleRequested.connect(self.addScheduleRequested.emit)
        self.month_view.scheduleActivated.connect(self.scheduleActivated.emit)
        self.week_view.addScheduleRequested.connect(self.addScheduleRequested.emit)
        self.week_view.dayClicked.connect(self._open_in_month)
        self.year_view.monthRequested.connect(self._open_month)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.stack)

    # ---------- 视图切换 ----------

    def mode(self):
        return self._mode

    def current_view(self):
        return self.stack.currentWidget()

    def set_mode(self, mode):
        targets = {
            "month": self.month_view,
            "week": self.week_view,
            "year": self.year_view,
        }
        target = targets.get(mode)
        if target is None:
            return None
        self._mode = mode
        for view in targets.values():
            view.header.set_mode(mode)
        self.stack.setCurrentWidget(target)
        target.refresh()
        return target

    def refresh(self):
        return self.current_view().refresh()

    def refresh_all_views(self):
        for view in (self.month_view, self.week_view, self.year_view):
            view.refresh()

    def _open_month(self, year, month):
        self.set_mode("month")
        self.month_view.go_month(year, month)

    def _open_in_month(self, day_text):
        self.set_mode("month")
        self.month_view.open_day(day_text)
