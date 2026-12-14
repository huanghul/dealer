"""月视图右侧常驻“当日日程”面板（v0.6.0 取代浮层）。"""

from datetime import datetime

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.ui import theme

WEEKDAY_NAMES = ("星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日")


class DayEventRow(QWidget):
    activated = pyqtSignal(int)

    def __init__(self, view, hex_value, parent=None):
        super().__init__(parent)
        self.setObjectName("dayPanelRow")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("双击编辑该日程")
        self._schedule_id = view.id

        time_text = view.remind_at[-5:] if view.remind_at else "全天"
        self._text = "%s %s" % (time_text, view.name)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(10)

        time_label = QLabel(time_text)
        time_label.setObjectName("dayPanelTime")
        time_label.setFixedWidth(38)
        time_label.setStyleSheet(
            "color: %s; font-size: %spt;"
            % (theme.TEXT_SECONDARY, theme.FONT_PT_SMALL)
        )

        bar = QFrame()
        bar.setFixedSize(3, 18)
        bar.setStyleSheet(
            "background: %s; border-radius: 2px;" % (hex_value or theme.TEXT_TERTIARY)
        )

        name_label = QLabel(view.name)
        name_label.setObjectName("dayPanelName")
        name_label.setWordWrap(True)

        layout.addWidget(time_label)
        layout.addWidget(bar)
        layout.addWidget(name_label, 1)

    def mouseDoubleClickEvent(self, event):
        self.activated.emit(self._schedule_id)
        event.accept()

    def text(self):
        return self._text


class DayPanel(QWidget):
    addRequested = pyqtSignal(str)
    scheduleActivated = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("dayPanel")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedWidth(272)
        self._day = None
        self._rows = []

        self.date_label = QLabel("")
        self.date_label.setObjectName("dayPanelDate")
        self.sub_label = QLabel("")
        self.sub_label.setObjectName("dayPanelSub")

        self._rows_host = QWidget()
        self._rows_layout = QVBoxLayout(self._rows_host)
        self._rows_layout.setContentsMargins(0, 0, 0, 0)
        self._rows_layout.setSpacing(8)
        self._rows_layout.addStretch(1)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea { background: transparent; }")
        self.scroll.setWidget(self._rows_host)

        self.empty_label = QLabel("当日无日程")
        self.empty_label.setObjectName("dayPanelEmpty")
        self.empty_label.setAlignment(Qt.AlignLeft | Qt.AlignTop)

        self.conflict_label = QLabel("提示：当日存在同色日程")
        self.conflict_label.setObjectName("dayPanelConflict")
        self.conflict_label.setWordWrap(True)
        self.conflict_label.setVisible(False)

        self.add_button = QPushButton("＋ 添加日程")
        self.add_button.setObjectName("dayPanelAddButton")
        self.add_button.setToolTip("在选中的日期新建单日日程")
        self.add_button.clicked.connect(self._request_add)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)
        layout.addWidget(self.date_label)
        layout.addWidget(self.sub_label)
        layout.addWidget(self.scroll, 1)
        layout.addWidget(self.empty_label)
        layout.addWidget(self.conflict_label)
        layout.addWidget(self.add_button)

    # ---------- 数据 ----------

    def set_day(self, day_text, views, hex_by_id, conflict=False, is_today=False):
        self._day = day_text
        self._clear_rows()
        parsed = self._parse(day_text)
        if parsed is not None:
            self.date_label.setText("%d 月 %d 日" % (parsed.month, parsed.day))
            weekday = WEEKDAY_NAMES[parsed.weekday()]
        else:
            self.date_label.setText(day_text)
            weekday = ""
        pieces = [weekday] if weekday else []
        if is_today:
            pieces.insert(0, "今天")
        pieces.append("%d 条日程" % len(views))
        self.sub_label.setText(" · ".join(pieces))

        for view in views:
            hex_value = None
            if view.color_ids:
                hex_value = (hex_by_id or {}).get(view.color_ids[0])
            row = DayEventRow(view, hex_value)
            row.activated.connect(self.scheduleActivated.emit)
            self._rows_layout.insertWidget(self._rows_layout.count() - 1, row)
            self._rows.append(row.text())

        self.scroll.setVisible(bool(views))
        self.empty_label.setVisible(not views)
        self.conflict_label.setVisible(bool(conflict and views))
        return self._rows

    def _clear_rows(self):
        self._rows = []
        while self._rows_layout.count() > 1:
            item = self._rows_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def row_texts(self):
        return list(self._rows)

    def day(self):
        return self._day

    def _request_add(self):
        if self._day:
            self.addRequested.emit(self._day)

    @staticmethod
    def _parse(day_text):
        try:
            return datetime.strptime(day_text, "%Y-%m-%d").date()
        except (TypeError, ValueError):
            return None
