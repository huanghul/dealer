"""周视图：时间轴 + 全天区（v0.6.0 新增）。"""

from datetime import date, timedelta

from PyQt5.QtCore import QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFontMetrics, QPainter, QPen
from PyQt5.QtWidgets import QFrame, QVBoxLayout, QWidget

from app.services.color_service import ColorService
from app.services.rules import today_str
from app.services.schedule_service import ScheduleService
from app.ui import theme
from app.ui.calendar_header import CalendarHeader
from app.ui.day_panel import WEEKDAY_NAMES

DATE_FORMAT = "%Y-%m-%d"
GUTTER = 56
HEADER_HEIGHT = 44
HOUR_MIN = 8
HOUR_MAX = 19
HOUR_HEIGHT_MIN = 34
EVENT_HEIGHT = 24
ALLDAY_LABEL_HEIGHT = 20


class WeekCanvas(QWidget):
    dayClicked = pyqtSignal(str)
    dayDoubleClicked = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("weekCanvas")
        self._days = []
        self._views_by_day = {}
        self._hex_by_id = {}
        self._hover_column = -1
        self.setMinimumHeight(420)
        self.setMouseTracking(True)

    # ---------- 数据 ----------

    def set_week(self, days, views_by_day, color_hex_by_id=None):
        self._days = list(days)
        self._views_by_day = dict(views_by_day)
        if color_hex_by_id is not None:
            self._hex_by_id = dict(color_hex_by_id)
        self.update()

    def days(self):
        return list(self._days)

    def events_for(self, day_text):
        """[(HH:MM, 名称)]：有提醒时刻的日程。"""
        return [
            (view.remind_at[-5:], view.name)
            for view in self._views_by_day.get(day_text, [])
            if view.remind_at
        ]

    def all_day_for(self, day_text):
        """[名称]：无提醒时刻（全天）的日程。"""
        return [view.name for view in self._all_day_views(day_text)]

    def _all_day_views(self, day_text):
        return [
            view
            for view in self._views_by_day.get(day_text, [])
            if not view.remind_at
        ]

    def hex_for(self, view):
        if view.color_ids:
            return self._hex_by_id.get(view.color_ids[0], theme.TEXT_TERTIARY)
        return theme.TEXT_TERTIARY

    # ---------- 几何 ----------

    def _all_day_count(self):
        return max(
            [len(self._all_day_views(day.strftime(DATE_FORMAT))) for day in self._days]
            or [0]
        )

    def _allday_height(self):
        count = self._all_day_count()
        if not count:
            return ALLDAY_LABEL_HEIGHT + 8
        return ALLDAY_LABEL_HEIGHT + count * 20 + 8

    def _hours(self):
        minutes = []
        for day in self._days:
            for view in self._views_by_day.get(day.strftime(DATE_FORMAT), []):
                if view.remind_at:
                    minutes.append(int(view.remind_at[-5:-3]))
        start = min(minutes + [HOUR_MIN]) if minutes else HOUR_MIN
        end = max(minutes + [HOUR_MAX]) if minutes else HOUR_MAX
        start = max(0, min(start, 23))
        end = min(24, max(end + 1, start + 1))
        return start, end

    def _grid_top(self):
        return HEADER_HEIGHT + self._allday_height()

    def _hour_height(self):
        start, end = self._hours()
        available = self.height() - self._grid_top() - 8
        return max(HOUR_HEIGHT_MIN, available / float(end - start))

    def _column_rect(self, index):
        width = max(1.0, (self.width() - GUTTER) / 7.0)
        return QRectF(GUTTER + index * width, 0, width, self.height())

    def column_at(self, pos):
        if pos.x() < GUTTER:
            return -1
        width = max(1.0, (self.width() - GUTTER) / 7.0)
        index = int((pos.x() - GUTTER) // width)
        return index if 0 <= index < 7 else -1

    # ---------- 交互 ----------

    def mouseMoveEvent(self, event):
        column = self.column_at(event.pos())
        if column != self._hover_column:
            self._hover_column = column
            self.setCursor(Qt.PointingHandCursor if column >= 0 else Qt.ArrowCursor)
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        if self._hover_column != -1:
            self._hover_column = -1
            self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        column = self.column_at(event.pos())
        if column >= 0 and column < len(self._days):
            self.dayClicked.emit(self._days[column].strftime(DATE_FORMAT))
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        column = self.column_at(event.pos())
        if column >= 0 and column < len(self._days):
            self.dayDoubleClicked.emit(self._days[column].strftime(DATE_FORMAT))
            return
        super().mouseDoubleClickEvent(event)

    # ---------- 绘制 ----------

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.fillRect(self.rect(), QColor(theme.SURFACE))
        if not self._days:
            painter.end()
            return

        today = today_str()
        width = max(1.0, (self.width() - GUTTER) / 7.0)
        for index, day in enumerate(self._days):
            day_text = day.strftime(DATE_FORMAT)
            rect = self._column_rect(index)
            if day_text == today or index == self._hover_column:
                painter.fillRect(
                    QRectF(
                        rect.left(),
                        HEADER_HEIGHT,
                        width,
                        self.height() - HEADER_HEIGHT,
                    ),
                    QColor(theme.SURFACE_MUTED if day_text == today else theme.SURFACE_HOVER),
                )

        self._paint_day_header(painter, width)
        self._paint_all_day(painter, width)
        self._paint_time_grid(painter, width)
        self._paint_events(painter, width)
        painter.end()

    def _paint_day_header(self, painter, width):
        today = today_str()
        for index, day in enumerate(self._days):
            day_text = day.strftime(DATE_FORMAT)
            center_x = GUTTER + index * width + width / 2.0
            painter.setFont(theme.app_font(theme.FONT_PT_CAPTION))
            painter.setPen(QColor(theme.TEXT_SECONDARY))
            painter.drawText(
                QRectF(center_x - width / 2, 4, width, 16),
                Qt.AlignCenter,
                WEEKDAY_NAMES[day.weekday()],
            )
            circle = QRectF(center_x - 13, 17, 26, 26)
            if day_text == today:
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(theme.PRIMARY))
                painter.drawEllipse(circle)
                painter.setPen(QColor("#FFFFFF"))
                painter.setFont(theme.app_font(theme.FONT_PT_BODY, bold=True))
            else:
                painter.setPen(QColor(theme.TEXT))
                painter.setFont(theme.app_font(theme.FONT_PT_BODY))
            painter.drawText(circle, Qt.AlignCenter, str(day.day))

    def _paint_all_day(self, painter, width):
        top = HEADER_HEIGHT
        height = self._allday_height()
        painter.setPen(QPen(QColor(theme.DIVIDER), 1))
        painter.drawLine(0, int(top), int(self.width()), int(top))
        painter.setFont(theme.app_font(theme.FONT_PT_CAPTION))
        painter.setPen(QColor(theme.TEXT_SECONDARY))
        painter.drawText(
            QRectF(0, top + 2, GUTTER - 8, 16), Qt.AlignRight | Qt.AlignVCenter, "全天"
        )
        for index, day in enumerate(self._days):
            views = self._all_day_views(day.strftime(DATE_FORMAT))
            for row, view in enumerate(views):
                chip = QRectF(
                    GUTTER + index * width + 4,
                    top + ALLDAY_LABEL_HEIGHT + row * 20 - 2,
                    max(width - 8, 16),
                    17,
                )
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(theme.SURFACE_MUTED))
                painter.drawRoundedRect(chip, 5, 5)
                painter.setBrush(QColor(self.hex_for(view)))
                painter.drawRoundedRect(
                    QRectF(chip.left(), chip.top(), 3, chip.height()), 1.5, 1.5
                )
                painter.setPen(QColor(theme.TEXT))
                painter.setFont(theme.app_font(theme.FONT_PT_CAPTION))
                metrics = QFontMetrics(painter.font())
                painter.drawText(
                    chip.adjusted(8, 0, -4, 0),
                    Qt.AlignLeft | Qt.AlignVCenter,
                    metrics.elidedText(view.name, Qt.ElideRight, int(chip.width() - 14)),
                )
        painter.setPen(QPen(QColor(theme.DIVIDER), 1))
        painter.drawLine(0, int(top + height), int(self.width()), int(top + height))

    def _paint_time_grid(self, painter, width):
        start, end = self._hours()
        top = self._grid_top()
        hour_height = self._hour_height()
        painter.setFont(theme.app_font(theme.FONT_PT_CAPTION))
        for hour in range(start, end + 1):
            y = top + (hour - start) * hour_height
            painter.setPen(QPen(QColor(theme.DIVIDER), 1))
            painter.drawLine(GUTTER, int(y), int(self.width()), int(y))
            painter.setPen(QColor(theme.TEXT_SECONDARY))
            painter.drawText(
                QRectF(0, y - 8, GUTTER - 8, 16),
                Qt.AlignRight | Qt.AlignVCenter,
                "%02d:00" % hour,
            )
        painter.setPen(QPen(QColor(theme.BORDER), 1))
        painter.drawLine(int(GUTTER), 0, int(GUTTER), int(self.height()))

    def _paint_events(self, painter, width):
        start, _end = self._hours()
        top = self._grid_top()
        hour_height = self._hour_height()
        today = today_str()
        for index, day in enumerate(self._days):
            day_text = day.strftime(DATE_FORMAT)
            events = [
                view
                for view in self._views_by_day.get(day_text, [])
                if view.remind_at
            ]
            events.sort(key=lambda view: view.remind_at)
            for order, view in enumerate(events):
                minutes = int(view.remind_at[-5:-3]) * 60 + int(view.remind_at[-2:])
                y = top + (minutes - start * 60) / 60.0 * hour_height
                box = QRectF(
                    GUTTER + index * width + 3 + order * 2,
                    y,
                    max(width - 8 - order * 2, 24),
                    EVENT_HEIGHT,
                )
                painter.setPen(QPen(QColor(theme.BORDER), 1))
                painter.setBrush(QColor(theme.SURFACE))
                painter.drawRoundedRect(box, 6, 6)
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(self.hex_for(view)))
                painter.drawRoundedRect(
                    QRectF(box.left() + 1, box.top() + 3, 3, box.height() - 6),
                    1.5,
                    1.5,
                )
                painter.setPen(QColor(theme.TEXT))
                painter.setFont(theme.app_font(theme.FONT_PT_CAPTION))
                metrics = QFontMetrics(painter.font())
                text = "%s %s" % (view.remind_at[-5:], view.name)
                painter.drawText(
                    box.adjusted(9, 0, -4, 0),
                    Qt.AlignLeft | Qt.AlignVCenter,
                    metrics.elidedText(text, Qt.ElideRight, int(box.width() - 14)),
                )
            if not events and day_text == today:
                painter.setPen(QColor(theme.TEXT_TERTIARY))
                painter.setFont(theme.app_font(theme.FONT_PT_SMALL))
                painter.drawText(
                    QRectF(GUTTER + index * width, top + 12, width, 20),
                    Qt.AlignHCenter | Qt.AlignTop | Qt.TextSingleLine,
                    "今天无日程",
                )


class WeekView(QWidget):
    modeRequested = pyqtSignal(str)
    dayClicked = pyqtSignal(str)
    addScheduleRequested = pyqtSignal(str)

    def __init__(self, context, parent=None):
        super().__init__(parent)
        self.setObjectName("weekView")
        self._service = ScheduleService(context.conn)
        self._color_service = ColorService(context.conn)
        self.start = self._monday(date.today())

        self.header = CalendarHeader("week")
        self.title_label = self.header.title_label
        self.header.prevClicked.connect(self.go_prev)
        self.header.nextClicked.connect(self.go_next)
        self.header.todayClicked.connect(self.go_today)
        self.header.modeChanged.connect(self.modeRequested.emit)

        self.canvas = WeekCanvas()
        self.canvas.dayClicked.connect(self.dayClicked.emit)
        self.canvas.dayDoubleClicked.connect(self.addScheduleRequested.emit)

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

    @staticmethod
    def _monday(day):
        return day - timedelta(days=day.weekday())

    def days(self):
        return [self.start + timedelta(days=offset) for offset in range(7)]

    def refresh(self):
        days = self.days()
        views_by_day = {
            day.strftime(DATE_FORMAT): self._service.list_by_date(
                day.strftime(DATE_FORMAT)
            )
            for day in days
        }
        hex_by_id = {
            color.id: color.hex_value
            for color in self._color_service.list_colors()
        }
        self.canvas.set_week(days, views_by_day, hex_by_id)
        self.header.set_title(self._title(days))
        return views_by_day

    def _title(self, days):
        first, last = days[0], days[-1]
        if first.year != last.year:
            return "%d 年 %d 月 %d 日 – %d 年 %d 月 %d 日" % (
                first.year, first.month, first.day, last.year, last.month, last.day
            )
        if first.month != last.month:
            return "%d 月 %d 日 – %d 月 %d 日" % (
                first.month, first.day, last.month, last.day
            )
        return "%d 月 %d 日 – %d 日" % (first.month, first.day, last.day)

    # ---------- 导航 ----------

    def go_prev(self):
        self.start -= timedelta(days=7)
        self.refresh()

    def go_next(self):
        self.start += timedelta(days=7)
        self.refresh()

    def go_today(self):
        self.start = self._monday(date.today())
        self.refresh()
