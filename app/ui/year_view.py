"""年视图：十二个迷你月，有日程的日期打点（v0.6.0 新增，不展示农历）。"""

from datetime import date, timedelta

from PyQt5.QtCore import QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import QFrame, QVBoxLayout, QWidget

from app.services.color_service import ColorService
from app.services.rules import parse_date, today_str
from app.services.schedule_service import ScheduleService
from app.ui import theme
from app.ui.calendar_header import CalendarHeader

DATE_FORMAT = "%Y-%m-%d"
COLS = 4
ROWS = 3
GAP = 16
MINI_COLS = 7
MINI_ROWS = 6
DOT_RADIUS = 2.5


class YearCanvas(QWidget):
    monthClicked = pyqtSignal(int, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("yearCanvas")
        self._year = date.today().year
        self._marked = set()
        self._hover = None
        self.setMinimumHeight(420)
        self.setMouseTracking(True)

    # ---------- 数据 ----------

    def set_year(self, year, marked_days):
        self._year = year
        self._marked = set(marked_days)
        self.update()

    def year(self):
        return self._year

    def marked_days(self):
        return set(self._marked)

    def has_marks(self, year, month):
        prefix = "%04d-%02d-" % (year, month)
        return any(day.startswith(prefix) for day in self._marked)

    # ---------- 几何 ----------

    def _card_rect(self, index):
        column = index % COLS
        row = index // COLS
        width = (self.width() - GAP * (COLS - 1)) / float(COLS)
        height = (self.height() - GAP * (ROWS - 1)) / float(ROWS)
        return QRectF(column * (width + GAP), row * (height + GAP), width, height)

    def month_at(self, pos):
        for index in range(12):
            if self._card_rect(index).contains(pos.x(), pos.y()):
                return index + 1
        return None

    # ---------- 交互 ----------

    def mouseMoveEvent(self, event):
        month = self.month_at(event.pos())
        if month != self._hover:
            self._hover = month
            self.setCursor(Qt.PointingHandCursor if month else Qt.ArrowCursor)
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        if self._hover is not None:
            self._hover = None
            self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        month = self.month_at(event.pos())
        if month:
            self.monthClicked.emit(self._year, month)
            return
        super().mouseReleaseEvent(event)

    # ---------- 绘制 ----------

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.fillRect(self.rect(), QColor(theme.SURFACE))

        now = date.today()
        for index in range(12):
            month = index + 1
            card = self._card_rect(index)
            if card.width() <= 0 or card.height() <= 0:
                continue
            is_current = self._year == now.year and month == now.month
            if month == self._hover:
                painter.setPen(QPen(QColor(theme.PRIMARY_SOFT_STRONG), 1))
            elif is_current:
                painter.setPen(QPen(QColor(theme.PRIMARY), 1))
            else:
                painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(theme.SURFACE_MUTED))
            painter.drawRoundedRect(card, 12, 12)

            painter.setFont(theme.app_font(theme.FONT_PT_SMALL, bold=is_current))
            painter.setPen(
                QColor(theme.PRIMARY_TEXT if is_current else theme.TEXT_SECONDARY)
            )
            painter.drawText(
                QRectF(card.left() + 12, card.top() + 8, card.width() - 24, 16),
                Qt.AlignLeft | Qt.AlignVCenter,
                "%d 月" % month,
            )
            self._paint_mini(painter, card, month, now)

        painter.end()

    def _paint_mini(self, painter, card, month, now):
        first = date(self._year, month, 1)
        leading = first.weekday()
        if month == 12:
            last = date(self._year, 12, 31)
        else:
            last = date(self._year, month + 1, 1) - timedelta(days=1)
        days = last.day

        area_left = card.left() + 12
        area_top = card.top() + 32
        area_width = card.width() - 24
        area_height = card.height() - 44
        if area_width <= 0 or area_height <= 0:
            return
        cell = min(area_width / MINI_COLS, area_height / MINI_ROWS)
        radius = max(2.6, min(4.2, cell / 3.0))
        offset_x = area_left + (area_width - cell * MINI_COLS) / 2.0
        offset_y = area_top + (area_height - cell * MINI_ROWS) / 2.0

        for day_number in range(1, days + 1):
            position = leading + day_number - 1
            row = position // MINI_COLS
            column = position % MINI_COLS
            if row >= MINI_ROWS:
                break
            center_x = offset_x + column * cell + cell / 2.0
            center_y = offset_y + row * cell + cell / 2.0
            day_text = "%04d-%02d-%02d" % (self._year, month, day_number)
            if day_text == today_str():
                color = QColor(theme.PRIMARY)
            elif day_text in self._marked:
                color = QColor(theme.DOT_MARKED)
            else:
                color = QColor(theme.DOT_IDLE)
            painter.setPen(Qt.NoPen)
            painter.setBrush(color)
            painter.drawEllipse(
                QRectF(
                    center_x - radius,
                    center_y - radius,
                    radius * 2,
                    radius * 2,
                )
            )


class YearView(QWidget):
    modeRequested = pyqtSignal(str)
    monthRequested = pyqtSignal(int, int)

    def __init__(self, context, parent=None):
        super().__init__(parent)
        self.setObjectName("yearView")
        self._service = ScheduleService(context.conn)
        self._color_service = ColorService(context.conn)
        self.year = date.today().year

        self.header = CalendarHeader("year")
        self.title_label = self.header.title_label
        self.header.prevClicked.connect(self.go_prev)
        self.header.nextClicked.connect(self.go_next)
        self.header.todayClicked.connect(self.go_today)
        self.header.modeChanged.connect(self.modeRequested.emit)

        self.canvas = YearCanvas()
        self.canvas.monthClicked.connect(self.monthRequested.emit)

        card = QFrame()
        card.setObjectName("calendarCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(10, 8, 10, 10)
        card_layout.addWidget(self.canvas)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)
        layout.addWidget(self.header)
        layout.addWidget(card, 1)

        self.refresh()

    def refresh(self):
        start = date(self.year, 1, 1)
        end = date(self.year, 12, 31)
        views = self._service.list_overlapping(
            start.strftime(DATE_FORMAT), end.strftime(DATE_FORMAT)
        )
        marked = set()
        for view in views:
            first = parse_date(view.start_date)
            last = parse_date(view.end_date)
            if first is None or last is None:
                continue
            current = max(first, start)
            limit = min(last, end)
            while current <= limit:
                marked.add(current.strftime(DATE_FORMAT))
                current += timedelta(days=1)
        self.canvas.set_year(self.year, marked)
        self.header.set_title("%d 年" % self.year)
        return marked

    # ---------- 导航 ----------

    def go_prev(self):
        self.year -= 1
        self.refresh()

    def go_next(self):
        self.year += 1
        self.refresh()

    def go_today(self):
        self.year = date.today().year
        self.refresh()
