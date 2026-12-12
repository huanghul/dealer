"""月视图色带画布（T-04 提供渲染；翻月、圆点折叠、今天高亮由 T-06 补齐）。"""

from PyQt5.QtCore import QRectF, Qt
from PyQt5.QtGui import QColor, QFont, QPainter, QPen
from PyQt5.QtWidgets import QWidget

from app.ui.band_painter import FALLBACK_HEX, band_rect, paint_band
from app.ui.calendar_layout import month_band_segments, month_grid

GRID_COLOR = "#e0e0e0"
DAY_LABEL_HEIGHT = 20
BAND_TOP_OFFSET = DAY_LABEL_HEIGHT + 2
DIM_DAY_COLOR = "#9e9e9e"


class MonthBandsCanvas(QWidget):
    def __init__(self, year, month, schedules=None, color_hex_by_id=None, parent=None):
        super().__init__(parent)
        self.setObjectName("monthBandsCanvas")
        self._year = year
        self._month = month
        self._schedules = list(schedules or [])
        self._hex_by_id = dict(color_hex_by_id or {})
        self.setMinimumHeight(420)

    @property
    def year(self):
        return self._year

    @property
    def month(self):
        return self._month

    def set_month(self, year, month):
        self._year = year
        self._month = month
        self.update()

    def set_schedules(self, schedules, color_hex_by_id=None):
        self._schedules = list(schedules or [])
        if color_hex_by_id is not None:
            self._hex_by_id = dict(color_hex_by_id)
        self.update()

    def segments(self):
        return month_band_segments(self._schedules, self._year, self._month)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        width = float(self.width())
        height = float(self.height())
        cell_width = width / 7.0
        week_height = height / 6.0

        painter.setPen(QPen(QColor(GRID_COLOR), 1))
        for column in range(8):
            x = column * cell_width
            painter.drawLine(int(x), 0, int(x), int(height))
        for week in range(7):
            y = week * week_height
            painter.drawLine(0, int(y), int(width), int(y))

        font = QFont()
        font.setPointSize(9)
        painter.setFont(font)
        grid = month_grid(self._year, self._month)
        for week_index, week in enumerate(grid):
            for column, day in enumerate(week):
                color = "#212121" if day.month == self._month else DIM_DAY_COLOR
                painter.setPen(QColor(color))
                painter.drawText(
                    QRectF(column * cell_width + 5, week_index * week_height + 3, cell_width - 10, 15),
                    Qt.AlignLeft | Qt.AlignVCenter,
                    str(day.day),
                )

        for segment in self.segments():
            base_y = segment.week * week_height + BAND_TOP_OFFSET
            rect = band_rect(
                segment.col_start, segment.col_end, cell_width, base_y, segment.lane
            )
            paint_band(
                painter,
                rect,
                self._hex_by_id.get(segment.color_id, FALLBACK_HEX),
                segment.opens_left,
                segment.opens_right,
            )
        painter.end()
