"""列表视图：关键词与颜色筛选（FR-05）。"""

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QIcon, QPainter, QPixmap
from PyQt5.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.services.color_service import ColorService
from app.services.schedule_service import ScheduleService

TYPE_LABELS = {"single": "单日", "multi": "多日", "weekly": "固定"}
DOT_SIZE = 12


class ListView(QWidget):
    def __init__(self, context, parent=None):
        super().__init__(parent)
        self.setObjectName("listView")
        self._service = ScheduleService(context.conn)
        self._color_service = ColorService(context.conn)
        self._hex_by_id = {}
        self._views = []
        self._color_buttons = {}

        self.keyword_edit = QLineEdit()
        self.keyword_edit.setObjectName("keywordEdit")
        self.keyword_edit.setPlaceholderText("输入关键词，匹配名称或事项")
        self.keyword_edit.setClearButtonEnabled(True)
        self.keyword_edit.textChanged.connect(self.refresh)

        self.color_row = QWidget()
        color_layout = QHBoxLayout(self.color_row)
        color_layout.setContentsMargins(0, 0, 0, 0)
        color_layout.setSpacing(6)
        for color in self._color_service.list_colors():
            self._hex_by_id[color.id] = color.hex_value
            button = QToolButton()
            button.setObjectName("colorFilter%d" % color.id)
            button.setCheckable(True)
            button.setFixedSize(24, 24)
            button.setToolTip(color.tooltip)
            button.setStyleSheet(
                "QToolButton { background-color: %s; border: 2px solid #bdbdbd;"
                " border-radius: 4px; }"
                "QToolButton:checked { border: 3px solid #212121; }" % color.hex_value
            )
            button.toggled.connect(self.refresh)
            self._color_buttons[color.id] = button
            color_layout.addWidget(button)
        color_layout.addStretch(1)

        self.count_label = QLabel("")
        self.count_label.setObjectName("resultCountLabel")

        self.table = QTableWidget(0, 5)
        self.table.setObjectName("scheduleTable")
        self.table.setHorizontalHeaderLabels(["日期", "名称", "类型", "提醒", "颜色"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)

        filter_layout = QHBoxLayout()
        filter_layout.addWidget(QLabel("关键词"))
        filter_layout.addWidget(self.keyword_edit, 1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addLayout(filter_layout)
        layout.addWidget(QLabel("颜色筛选（可多选，留空表示不限）"))
        layout.addWidget(self.color_row)
        layout.addWidget(self.count_label)
        layout.addWidget(self.table)

        self.refresh()

    # ---------- 查询 ----------

    def selected_color_ids(self):
        return tuple(
            color_id
            for color_id in sorted(self._color_buttons)
            if self._color_buttons[color_id].isChecked()
        )

    def refresh(self):
        self._views = self._service.list(
            keyword=self.keyword_edit.text(),
            color_ids=self.selected_color_ids() or None,
        )
        self._expired_ids = self._service.expired_reminder_schedule_ids()
        self._fill_table()
        self.count_label.setText("共 %d 条" % len(self._views))
        return self._views

    def row_count(self):
        return self.table.rowCount()

    def visible_names(self):
        return [self.table.item(row, 1).text() for row in range(self.table.rowCount())]

    def _fill_table(self):
        self.table.clearContents()
        self.table.setRowCount(len(self._views))
        for row, view in enumerate(self._views):
            if view.start_date == view.end_date:
                date_text = view.start_date
            else:
                date_text = "%s ~ %s" % (view.start_date, view.end_date)
            self.table.setItem(row, 0, QTableWidgetItem(date_text))
            self.table.setItem(row, 1, QTableWidgetItem(view.name))
            self.table.setItem(
                row, 2, QTableWidgetItem(TYPE_LABELS.get(view.type, view.type))
            )
            remind = view.remind_at
            if len(remind) > 5:
                remind = remind[-5:]
            if remind and view.id in getattr(self, "_expired_ids", ()): 
                remind = "%s（已过期）" % remind
            self.table.setItem(row, 3, QTableWidgetItem(remind or "—"))
            color_item = QTableWidgetItem("")
            color_item.setIcon(self._color_icon(view))
            self.table.setItem(row, 4, color_item)
            self.table.setRowHeight(row, 26)

    def _color_icon(self, view):
        color_ids = view.color_ids or ()
        width = max(1, len(color_ids)) * (DOT_SIZE + 4)
        pixmap = QPixmap(width, DOT_SIZE + 4)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(Qt.NoPen)
        for index, color_id in enumerate(color_ids):
            painter.setBrush(QColor(self._hex_by_id.get(color_id, "#9e9e9e")))
            painter.drawEllipse(index * (DOT_SIZE + 4) + 2, 2, DOT_SIZE, DOT_SIZE)
        painter.end()
        return QIcon(pixmap)
