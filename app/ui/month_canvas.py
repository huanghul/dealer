"""月视图画布：今天高亮、色带、圆点与冲突角标（FR-04）。"""

from PyQt5.QtCore import QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QPainter, QPen
from PyQt5.QtWidgets import QWidget

from app.services.rules import today_str
from app.ui.band_painter import FALLBACK_HEX, band_rect, lanes_height, paint_band
from app.ui.calendar_layout import (
    has_color_conflict,
    month_band_segments,
    month_grid,
    unique_colors_for_day,
)

GRID_COLOR = "#e0e0e0"
TODAY_BACKGROUND = "#FFF8E1"
TODAY_TEXT_COLOR = "#c62828"
DIM_DAY_COLOR = "#9e9e9e"
DAY_LABEL_HEIGHT = 20
BAND_TOP_OFFSET = DAY_LABEL_HEIGHT + 2
DOTS_STRIP_HEIGHT = 16
DOT_RADIUS = 3
MAX_DOTS = 5
CONFLICT_COLOR = "#ef6c00"

WEEKS = 6
COLS = 7


class MonthBandsCanvas(QWidget):
    dayClicked = pyqtSignal(str)

    def __init__(self, year, month, schedules=None, color_hex_by_id=None, parent=None):
        super().__init__(parent)
        self.setObjectName("monthBandsCanvas")
        self._year = year
        self._month = month
        self._schedules = list(schedules or [])
        self._hex_by_id = dict(color_hex_by_id or {})
        self.setMinimumHeight(430)

    # ---------- 数据 ----------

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

    def schedules(self):
        return list(self._schedules)

    def segments(self):
        return month_band_segments(self._schedules, self._year, self._month)

    def grid(self):
        return month_grid(self._year, self._month)

    def day_color_ids(self, day_text):
        return unique_colors_for_day(self._schedules, day_text)

    def day_has_conflict(self, day_text):
        return has_color_conflict(self._schedules, day_text)

    def is_today(self, day_text):
        return day_text == today_str()

    # ---------- 几何 ----------

    def _metrics(self):
        return (
            float(self.width()) / COLS,
            float(self.height()) / WEEKS,
        )

    def cell_rect(self, day_text):
        for week_index, week in enumerate(self.grid()):
            for column, day in enumerate(week):
                if day.strftime("%Y-%m-%d") == day_text:
                    cell_width, week_height = self._metrics()
                    return QRectF(
                        column * cell_width,
                        week_index * week_height,
                        cell_width,
                        week_height,
                    )
        return QRectF()

    def dots_rect(self, day_text):
        cell = self.cell_rect(day_text)
        if cell.isNull():
            return QRectF()
        return QRectF(
            cell.left(),
            cell.bottom() - DOTS_STRIP_HEIGHT,
            cell.width(),
            DOTS_STRIP_HEIGHT,
        )

    def day_at(self, pos):
        cell_width, week_height = self._metrics()
        if cell_width <= 0 or week_height <= 0:
            return None
        column = int(pos.x() // cell_width)
        week_index = int(pos.y() // week_height)
        if not (0 <= column < COLS and 0 <= week_index < WEEKS):
            return None
        return self.grid()[week_index][column].strftime("%Y-%m-%d")

    # ---------- 交互 ----------

    def mouseReleaseEvent(self, event):
        day_text = self.day_at(event.pos())
        if day_text and self.dots_rect(day_text).contains(event.pos().x(), event.pos().y()):
            self.dayClicked.emit(day_text)
            return
        super().mouseReleaseEvent(event)

    # ---------- 绘制 ----------

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        width = float(self.width())
        height = float(self.height())
        cell_width, week_height = self._metrics()
        grid = self.grid()

        for week_index, week in enumerate(grid):
            for column, day in enumerate(week):
                day_text = day.strftime("%Y-%m-%d")
                if self.is_today(day_text):
                    painter.fillRect(
                        QRectF(
                            column * cell_width,
                            week_index * week_height,
                            cell_width,
                            week_height,
                        ),
                        QColor(TODAY_BACKGROUND),
                    )

        painter.setPen(QPen(QColor(GRID_COLOR), 1))
        for column in range(COLS + 1):
            x = column * cell_width
            painter.drawLine(int(x), 0, int(x), int(height))
        for week_index in range(WEEKS + 1):
            y = week_index * week_height
            painter.drawLine(0, int(y), int(width), int(y))

        font = QFont()
        font.setPointSize(9)
        painter.setFont(font)
        for week_index, week in enumerate(grid):
            for column, day in enumerate(week):
                day_text = day.strftime("%Y-%m-%d")
                in_month = day.month == self._month
                day_font = QFont(font)
                if self.is_today(day_text):
                    day_font.setBold(True)
                    painter.setFont(day_font)
                    painter.setPen(QColor(TODAY_TEXT_COLOR))
                else:
                    painter.setPen(QColor("#212121" if in_month else DIM_DAY_COLOR))
                painter.drawText(
                    QRectF(
                        column * cell_width + 5,
                        week_index * week_height + 3,
                        cell_width - 10,
                        15,
                    ),
                    Qt.AlignLeft | Qt.AlignVCenter,
                    str(day.day),
                )
                painter.setFont(font)
                self._paint_day_marks(painter, day_text, column, week_index, cell_width, week_height)

        segments = self.segments()
        lanes_per_week = {}
        for segment in segments:
            lanes_per_week[segment.week] = max(
                lanes_per_week.get(segment.week, 0), segment.lane + 1
            )
        for segment in segments:
            lanes = lanes_per_week.get(segment.week, 1)
            base_y = (
                segment.week * week_height
                + week_height
                - DOTS_STRIP_HEIGHT
                - lanes_height(lanes)
                - 2
            )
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

    def _paint_day_marks(self, painter, day_text, column, week_index, cell_width, week_height):
        color_ids = self.day_color_ids(day_text)
        if not color_ids:
            return
        strip = self.dots_rect(day_text)
        painter.setPen(Qt.NoPen)
        shown = color_ids[:MAX_DOTS]
        total_width = len(shown) * (DOT_RADIUS * 2 + 3)
        start_x = strip.left() + 6
        center_y = strip.center().y()
        for index, color_id in enumerate(shown):
            painter.setBrush(QColor(self._hex_by_id.get(color_id, FALLBACK_HEX)))
            painter.drawEllipse(
                QRectF(
                    start_x + index * (DOT_RADIUS * 2 + 3),
                    center_y - DOT_RADIUS,
                    DOT_RADIUS * 2,
                    DOT_RADIUS * 2,
                )
            )
        if len(color_ids) > MAX_DOTS:
            painter.setPen(QColor("#616161"))
            painter.drawText(
                QRectF(start_x + total_width, center_y - 7, 20, 14),
                Qt.AlignLeft | Qt.AlignVCenter,
                "+%d" % (len(color_ids) - MAX_DOTS),
            )
            painter.setPen(Qt.NoPen)

        if self.day_has_conflict(day_text):
            badge = QRectF(
                column * cell_width + cell_width - 16,
                week_index * week_height + 3,
                12,
                12,
            )
            painter.setBrush(QColor(CONFLICT_COLOR))
            painter.drawEllipse(badge)
            painter.setPen(QColor("#ffffff"))
            small = QFont(painter.font())
            small.setPointSize(7)
            painter.setFont(small)
            painter.drawText(badge, Qt.AlignCenter, "!")
            painter.setPen(Qt.NoPen)
