"""月视图：左侧月网格 + 右侧当日日程面板（FR-04）。"""

from datetime import date

from PyQt5.QtCore import pyqtSignal
from PyQt5.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QWidget

from app.services.color_service import ColorService
from app.services.rules import today_str
from app.services.schedule_service import ScheduleService
from app.ui.calendar_header import CalendarHeader
from app.ui.calendar_layout import (
    has_color_conflict,
    month_grid,
    views_for_day,
)
from app.ui.day_panel import DayPanel
from app.ui.month_canvas import MonthBandsCanvas

DATE_FORMAT = "%Y-%m-%d"


class MonthView(QWidget):
    addScheduleRequested = pyqtSignal(str)
    scheduleActivated = pyqtSignal(int)
    modeRequested = pyqtSignal(str)

    def __init__(self, context, parent=None):
        super().__init__(parent)
        self.setObjectName("monthView")
        self._context = context
        self._service = ScheduleService(context.conn)
        self._color_service = ColorService(context.conn)
        today = date.today()
        self.year = today.year
        self.month = today.month
        self._views = []
        self._selected = today_str()

        self.header = CalendarHeader("month")
        self.title_label = self.header.title_label
        self.prev_button = self.header.prev_button
        self.next_button = self.header.next_button
        self.today_button = self.header.today_button
        self.header.prevClicked.connect(self.go_prev)
        self.header.nextClicked.connect(self.go_next)
        self.header.todayClicked.connect(self.go_today)
        self.header.modeChanged.connect(self.modeRequested.emit)

        self.canvas = MonthBandsCanvas(self.year, self.month)
        self.canvas.dayClicked.connect(self.open_day)

        self.day_panel = DayPanel()
        self.day_panel.addRequested.connect(self.addScheduleRequested.emit)
        self.day_panel.scheduleActivated.connect(self.scheduleActivated.emit)

        card = QFrame()
        card.setObjectName("calendarCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(10, 8, 10, 10)
        card_layout.addWidget(self.canvas)

        body = QHBoxLayout()
        body.setSpacing(16)
        body.addWidget(card, 1)
        body.addWidget(self.day_panel)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)
        layout.addWidget(self.header)
        layout.addLayout(body, 1)

        self.refresh()

    # ---------- 数据 ----------

    def _hex_map(self):
        return {
            color.id: color.hex_value
            for color in self._color_service.list_colors()
        }

    def refresh(self):
        grid = month_grid(self.year, self.month)
        self._views = self._service.list_overlapping(
            grid[0][0].strftime(DATE_FORMAT),
            grid[-1][-1].strftime(DATE_FORMAT),
        )
        self.canvas.set_month(self.year, self.month)
        self.canvas.set_schedules(self._views, self._hex_map())
        self.header.set_title("%d 年 %d 月" % (self.year, self.month))
        self._sync_selection(grid)
        self._refresh_panel()
        return self._views

    def _sync_selection(self, grid):
        days = {
            day.strftime(DATE_FORMAT) for week in grid for day in week
        }
        if self._selected not in days:
            self._selected = date(self.year, self.month, 1).strftime(DATE_FORMAT)
        self.canvas.set_selected(self._selected)

    def _refresh_panel(self):
        views = views_for_day(self._views, self._selected)
        self.day_panel.set_day(
            self._selected,
            views,
            self._hex_map(),
            conflict=has_color_conflict(self._views, self._selected),
            is_today=self._selected == today_str(),
        )
        return views

    def day_views(self, day_text):
        if any(
            day.strftime(DATE_FORMAT) == day_text
            for week in month_grid(self.year, self.month)
            for day in week
        ):
            return views_for_day(self._views, day_text)
        return self._service.list_by_date(day_text)

    # ---------- 导航 ----------

    def go_prev(self):
        if self.month == 1:
            self.year -= 1
            self.month = 12
        else:
            self.month -= 1
        self._selected = self._first_day_text()
        self.refresh()

    def go_next(self):
        if self.month == 12:
            self.year += 1
            self.month = 1
        else:
            self.month += 1
        self._selected = self._first_day_text()
        self.refresh()

    def go_today(self):
        today = date.today()
        self.year, self.month = today.year, today.month
        self._selected = today_str()
        self.refresh()

    def go_month(self, year, month):
        self.year, self.month = year, month
        self._selected = self._first_day_text()
        self.refresh()

    def _first_day_text(self):
        if (self.year, self.month) == (date.today().year, date.today().month):
            return today_str()
        return date(self.year, self.month, 1).strftime(DATE_FORMAT)

    def select_day(self, day_text):
        return self.open_day(day_text)

    # ---------- 选中日 ----------

    def open_day(self, day_text):
        self._selected = day_text
        self.canvas.set_selected(day_text)
        views = self.day_views(day_text)
        self.day_panel.set_day(
            day_text,
            views,
            self._hex_map(),
            conflict=has_color_conflict(self._views, day_text),
            is_today=day_text == today_str(),
        )
        return self.day_panel

    def selected_day(self):
        return self._selected
