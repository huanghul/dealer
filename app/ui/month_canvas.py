"""月视图画布：iOS 风格网格、今日圆点、色点与圆角跨日色带（FR-04）。"""

from PyQt5.QtCore import QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import QWidget

from app.services.rules import today_str
from app.ui import theme
from app.ui.band_painter import (
    FALLBACK_HEX,
    LANE_GAP,
    LANE_HEIGHT,
    band_rect,
    paint_band,
)
from app.ui.calendar_layout import (
    has_color_conflict,
    month_band_segments,
    month_grid,
    unique_colors_for_day,
)

HEADER_HEIGHT = 30
WEEKS = 6
COLS = 7
WEEKDAY_NAMES = ("一", "二", "三", "四", "五", "六", "日")

NUMBER_TOP = 20
NUMBER_RADIUS = 12
DOT_RADIUS = 2.5
DOT_GAP = 4
MAX_DOTS = 4
DOTS_STRIP_HEIGHT = 16
BAND_TOP_OFFSET = NUMBER_TOP + 34
CONFLICT_RADIUS = 3


class MonthBandsCanvas(QWidget):
    dayClicked = pyqtSignal(str)

    def __init__(self, year, month, schedules=None, color_hex_by_id=None, parent=None):
        super().__init__(parent)
        self.setObjectName("monthBandsCanvas")
        self._year = year
        self._month = month
        self._schedules = list(schedules or [])
        self._hex_by_id = dict(color_hex_by_id or {})
        self._selected = today_str()
        self._hover = None
        self.setMinimumHeight(430)
        self.setMouseTracking(True)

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

    def set_selected(self, day_text):
        self._selected = day_text
        self.update()

    def selected(self):
        return self._selected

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

    def hex_for(self, color_id):
        return self._hex_by_id.get(color_id, FALLBACK_HEX)

    # ---------- 几何 ----------

    def _metrics(self):
        return (
            float(self.width()) / COLS,
            float(self.height() - HEADER_HEIGHT) / WEEKS,
        )

    def _cell_top(self, week_index):
        return HEADER_HEIGHT + week_index * self._metrics()[1]

    def cell_rect(self, day_text):
        for week_index, week in enumerate(self.grid()):
            for column, day in enumerate(week):
                if day.strftime("%Y-%m-%d") == day_text:
                    cell_width, cell_height = self._metrics()
                    return QRectF(
                        column * cell_width,
                        self._cell_top(week_index),
                        cell_width,
                        cell_height,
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
        cell_width, cell_height = self._metrics()
        if cell_width <= 0 or cell_height <= 0:
            return None
        if pos.y() < HEADER_HEIGHT:
            return None
        column = int(pos.x() // cell_width)
        week_index = int((pos.y() - HEADER_HEIGHT) // cell_height)
        if not (0 <= column < COLS and 0 <= week_index < WEEKS):
            return None
        return self.grid()[week_index][column].strftime("%Y-%m-%d")

    # ---------- 交互 ----------

    def mouseMoveEvent(self, event):
        day_text = self.day_at(event.pos())
        if day_text != self._hover:
            self._hover = day_text
            self.setCursor(Qt.PointingHandCursor if day_text else Qt.ArrowCursor)
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        if self._hover is not None:
            self._hover = None
            self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        day_text = self.day_at(event.pos())
        if day_text:
            self.dayClicked.emit(day_text)
            return
        super().mouseReleaseEvent(event)

    # ---------- 绘制 ----------

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.fillRect(self.rect(), QColor(theme.SURFACE))

        cell_width, cell_height = self._metrics()
        if cell_width <= 0 or cell_height <= 0:
            painter.end()
            return
        grid = self.grid()

        self._paint_week_header(painter, cell_width)

        for week_index, week in enumerate(grid):
            for column, day in enumerate(week):
                day_text = day.strftime("%Y-%m-%d")
                cell = QRectF(
                    column * cell_width,
                    self._cell_top(week_index),
                    cell_width,
                    cell_height,
                )
                if day_text == self._selected:
                    painter.setPen(Qt.NoPen)
                    painter.setBrush(QColor(theme.SURFACE_MUTED))
                    painter.drawRoundedRect(cell.adjusted(4, 4, -4, -4), 10, 10)
                elif day_text == self._hover:
                    painter.setPen(Qt.NoPen)
                    painter.setBrush(QColor(theme.SURFACE_HOVER))
                    painter.drawRoundedRect(cell.adjusted(4, 4, -4, -4), 10, 10)

        self._paint_separators(painter, cell_width, cell_height)

        for week_index, week in enumerate(grid):
            for column, day in enumerate(week):
                self._paint_day(painter, day, column, week_index, cell_width, cell_height)

        self._paint_bands(painter, cell_width, cell_height)
        painter.end()

    def _paint_week_header(self, painter, cell_width):
        painter.setFont(theme.app_font(theme.FONT_PT_SMALL))
        painter.setPen(QColor(theme.TEXT_SECONDARY))
        for column, name in enumerate(WEEKDAY_NAMES):
            painter.drawText(
                QRectF(column * cell_width, 0, cell_width, HEADER_HEIGHT - 4),
                Qt.AlignCenter,
                name,
            )

    def _paint_separators(self, painter, cell_width, cell_height):
        painter.setPen(QPen(QColor(theme.DIVIDER), 1))
        painter.drawLine(
            0, int(HEADER_HEIGHT - 1), int(self.width()), int(HEADER_HEIGHT - 1)
        )
        for week_index in range(WEEKS - 1):
            y = int(self._cell_top(week_index) + cell_height)
            painter.drawLine(0, y, int(self.width()), y)

    def _paint_day(self, painter, day, column, week_index, cell_width, cell_height):
        day_text = day.strftime("%Y-%m-%d")
        in_month = day.month == self._month
        cell = QRectF(
            column * cell_width,
            self._cell_top(week_index),
            cell_width,
            cell_height,
        )
        center = cell.center().x()
        number_y = cell.top() + NUMBER_TOP
        is_today = self.is_today(day_text)

        if is_today:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(theme.PRIMARY))
            painter.drawEllipse(
                QRectF(
                    center - NUMBER_RADIUS,
                    number_y - NUMBER_RADIUS,
                    NUMBER_RADIUS * 2,
                    NUMBER_RADIUS * 2,
                )
            )
            painter.setFont(theme.app_font(theme.FONT_PT_LABEL, bold=True))
            painter.setPen(QColor("#FFFFFF"))
        elif day_text == self._selected:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(theme.PRIMARY_SOFT))
            painter.drawEllipse(
                QRectF(
                    center - NUMBER_RADIUS,
                    number_y - NUMBER_RADIUS,
                    NUMBER_RADIUS * 2,
                    NUMBER_RADIUS * 2,
                )
            )
            painter.setFont(theme.app_font(theme.FONT_PT_LABEL, bold=True))
            painter.setPen(QColor(theme.PRIMARY_TEXT))
        else:
            painter.setFont(theme.app_font(theme.FONT_PT_LABEL))
            painter.setPen(
                QColor(theme.TEXT if in_month else theme.TEXT_TERTIARY)
            )

        painter.drawText(
            QRectF(center - NUMBER_RADIUS, number_y - NUMBER_RADIUS,
                   NUMBER_RADIUS * 2, NUMBER_RADIUS * 2),
            Qt.AlignCenter,
            str(day.day),
        )

        if not in_month:
            return
        self._paint_dots(painter, day_text, center, cell.top() + NUMBER_TOP + 18)
        self._paint_conflict(painter, day_text, cell)

    def _paint_dots(self, painter, day_text, center_x, center_y):
        color_ids = self.day_color_ids(day_text)
        if not color_ids:
            return
        shown = color_ids[:MAX_DOTS]
        step = DOT_RADIUS * 2 + DOT_GAP
        total = len(shown) * step - DOT_GAP
        start_x = center_x - total / 2.0
        painter.setPen(Qt.NoPen)
        for index, color_id in enumerate(shown):
            painter.setBrush(QColor(self.hex_for(color_id)))
            painter.drawEllipse(
                QRectF(
                    start_x + index * step,
                    center_y - DOT_RADIUS,
                    DOT_RADIUS * 2,
                    DOT_RADIUS * 2,
                )
            )
        if len(color_ids) > MAX_DOTS:
            painter.setFont(theme.app_font(theme.FONT_PT_CAPTION))
            painter.setPen(QColor(theme.TEXT_SECONDARY))
            painter.drawText(
                QRectF(start_x + total + 3, center_y - 7, 18, 14),
                Qt.AlignLeft | Qt.AlignVCenter,
                "+%d" % (len(color_ids) - MAX_DOTS),
            )

    def _paint_conflict(self, painter, day_text, cell):
        if not self.day_has_conflict(day_text):
            return
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(theme.WARNING_DOT))
        painter.drawEllipse(
            QRectF(
                cell.right() - 13,
                cell.top() + 7,
                CONFLICT_RADIUS * 2,
                CONFLICT_RADIUS * 2,
            )
        )

    def _band_segments(self):
        """只为跨日日程铺色带；单日日程用圆点表达，避免挤占色带泳道。"""
        multi_day = [
            view
            for view in self._schedules
            if view.start_date != view.end_date
        ]
        return month_band_segments(multi_day, self._year, self._month)

    def _paint_bands(self, painter, cell_width, cell_height):
        segments = self._band_segments()
        limit = int((cell_height - BAND_TOP_OFFSET - 6) // (LANE_HEIGHT + LANE_GAP))
        for segment in segments:
            if limit <= 0 or segment.lane >= limit:
                continue
            base_y = self._cell_top(segment.week) + BAND_TOP_OFFSET
            rect = band_rect(
                segment.col_start,
                segment.col_end,
                cell_width,
                base_y,
                segment.lane,
                opens_left=segment.opens_left,
                opens_right=segment.opens_right,
            )
            paint_band(
                painter,
                rect,
                self.hex_for(segment.color_id),
                segment.opens_left,
                segment.opens_right,
            )
