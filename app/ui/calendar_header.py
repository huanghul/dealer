"""日历页统一头部：标题 + 翻页 + 今天 + 月/周/年切换。"""

from PyQt5.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QWidget,
)
from PyQt5.QtCore import pyqtSignal

MODES = (("month", "月"), ("week", "周"), ("year", "年"))


class CalendarHeader(QWidget):
    prevClicked = pyqtSignal()
    nextClicked = pyqtSignal()
    todayClicked = pyqtSignal()
    modeChanged = pyqtSignal(str)

    def __init__(self, mode="month", parent=None):
        super().__init__(parent)
        self.setObjectName("calendarHeader")
        self._mode = mode

        self.title_label = QLabel("")
        self.title_label.setObjectName("monthTitleLabel")

        self.prev_button = QPushButton("‹")
        self.prev_button.setObjectName("navArrowButton")
        self.prev_button.setFixedSize(28, 28)
        self.prev_button.setToolTip("上一页")
        self.prev_button.clicked.connect(lambda: self.prevClicked.emit())

        self.next_button = QPushButton("›")
        self.next_button.setObjectName("navArrowButton")
        self.next_button.setFixedSize(28, 28)
        self.next_button.setToolTip("下一页")
        self.next_button.clicked.connect(lambda: self.nextClicked.emit())

        self.today_button = QPushButton("今天")
        self.today_button.setObjectName("todayButton")
        self.today_button.setToolTip("回到今天")
        self.today_button.clicked.connect(lambda: self.todayClicked.emit())

        seg = QWidget()
        seg.setObjectName("modeSeg")
        seg_layout = QHBoxLayout(seg)
        seg_layout.setContentsMargins(3, 3, 3, 3)
        seg_layout.setSpacing(0)
        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)
        self.mode_buttons = {}
        for key, text in MODES:
            button = QPushButton(text)
            button.setObjectName("modeButton")
            button.setCheckable(True)
            button.setFixedHeight(26)
            button.clicked.connect(
                lambda checked=False, current=key: self._on_mode_clicked(current)
            )
            self.mode_group.addButton(button)
            self.mode_buttons[key] = button
            seg_layout.addWidget(button)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(self.title_label)
        layout.addStretch(1)
        layout.addWidget(self.prev_button)
        layout.addWidget(self.today_button)
        layout.addWidget(self.next_button)
        layout.addSpacing(4)
        layout.addWidget(seg)

        self.set_mode(mode)

    def set_title(self, text):
        self.title_label.setText(text)
        return text

    def mode(self):
        return self._mode

    def set_mode(self, mode):
        """切换高亮但不触发信号（由页面统一切换时调用）。"""
        if mode not in self.mode_buttons:
            return
        self._mode = mode
        self.mode_buttons[mode].setChecked(True)
        self.today_button.setText("今年" if mode == "year" else "今天")

    def _on_mode_clicked(self, mode):
        if mode == self._mode:
            return
        self._mode = mode
        self.modeChanged.emit(mode)
