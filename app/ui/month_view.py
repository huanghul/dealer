"""月视图容器：翻月、回到今天、圆点展开（FR-04）。"""

from datetime import date

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from app.services.color_service import ColorService
from app.services.schedule_service import ScheduleService
from app.ui.calendar_layout import month_grid
from app.ui.day_popup import DaySchedulesPopup
from app.ui.month_canvas import MonthBandsCanvas

DATE_FORMAT = "%Y-%m-%d"


class MonthView(QWidget):
    def __init__(self, context, parent=None):
        super().__init__(parent)
        self.setObjectName("monthView")
        self._context = context
        self._service = ScheduleService(context.conn)
        self._color_service = ColorService(context.conn)
        today = date.today()
        self.year = today.year
        self.month = today.month
        self.popup = None

        self.prev_button = QPushButton("◀ 上月")
        self.prev_button.setObjectName("prevMonthButton")
        self.prev_button.clicked.connect(self.go_prev)

        self.title_label = QLabel("")
        self.title_label.setObjectName("monthTitleLabel")
        self.title_label.setStyleSheet("font-size: 16px; font-weight: bold;")
        self.title_label.setAlignment(Qt.AlignCenter)

        self.next_button = QPushButton("下月 ▶")
        self.next_button.setObjectName("nextMonthButton")
        self.next_button.clicked.connect(self.go_next)

        self.today_button = QPushButton("今天")
        self.today_button.setObjectName("todayButton")
        self.today_button.clicked.connect(self.go_today)

        header = QHBoxLayout()
        header.addWidget(self.prev_button)
        header.addStretch(1)
        header.addWidget(self.title_label)
        header.addStretch(1)
        header.addWidget(self.today_button)
        header.addWidget(self.next_button)

        self.canvas = MonthBandsCanvas(self.year, self.month)
        self.canvas.dayClicked.connect(self.open_day)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addLayout(header)
        layout.addWidget(self.canvas)
        self.refresh()

    # ---------- 数据 ----------

    def refresh(self):
        grid = month_grid(self.year, self.month)
        views = self._service.list_overlapping(
            grid[0][0].strftime(DATE_FORMAT), grid[-1][-1].strftime(DATE_FORMAT)
        )
        hex_by_id = {
            color.id: color.hex_value
            for color in self._color_service.list_colors()
        }
        self.canvas.set_month(self.year, self.month)
        self.canvas.set_schedules(views, hex_by_id)
        self.title_label.setText("%d 年 %d 月" % (self.year, self.month))
        return views

    # ---------- 导航 ----------

    def go_prev(self):
        if self.month == 1:
            self.year -= 1
            self.month = 12
        else:
            self.month -= 1
        self.refresh()

    def go_next(self):
        if self.month == 12:
            self.year += 1
            self.month = 1
        else:
            self.month += 1
        self.refresh()

    def go_today(self):
        today = date.today()
        self.year, self.month = today.year, today.month
        self.refresh()

    # ---------- 圆点展开 ----------

    def open_day(self, day_text):
        views = self._service.list_by_date(day_text)
        hex_by_id = {
            color.id: color.hex_value
            for color in self._color_service.list_colors()
        }
        if self.popup is not None:
            self.popup.close()
        self.popup = DaySchedulesPopup(
            day_text,
            views,
            hex_by_id,
            conflict=self.canvas.day_has_conflict(day_text),
            parent=self,
        )
        cell = self.canvas.cell_rect(day_text)
        anchor = self.canvas.mapToGlobal(cell.bottomLeft().toPoint())
        self.popup.move(anchor)
        self.popup.show()
        return self.popup
