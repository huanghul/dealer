"""某日日程浮层：按提醒时刻从上到下排列（FR-04.2）。"""

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.ui.band_painter import FALLBACK_HEX

DOT_SIZE = 10


class DaySchedulesPopup(QFrame):
    def __init__(self, day_text, views, color_hex_by_id, conflict=False, parent=None):
        super().__init__(parent, Qt.Popup)
        self.setObjectName("daySchedulesPopup")
        self.setFrameShape(QFrame.StyledPanel)
        self.setStyleSheet("QFrame#daySchedulesPopup { background: #ffffff; }")
        self._rows = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(6)

        title = QLabel("%s 的日程" % day_text)
        title.setStyleSheet("font-weight: bold;")
        layout.addWidget(title)

        if not views:
            empty = QLabel("当日无日程")
            empty.setStyleSheet("color: #757575;")
            layout.addWidget(empty)
        for view in views:
            layout.addWidget(self._build_row(view, color_hex_by_id))

        if conflict:
            hint = QLabel("提示：当日存在同色日程")
            hint.setStyleSheet("color: #ef6c00;")
            layout.addWidget(hint)

        self.adjustSize()

    def _build_row(self, view, color_hex_by_id):
        row = QWidget()
        row.setObjectName("dayPopupRow")
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        time_text = view.remind_at[-5:] if view.remind_at else "全天"
        time_label = QLabel(time_text)
        time_label.setFixedWidth(58)
        time_label.setStyleSheet("color: #616161;")
        layout.addWidget(time_label)

        for color_id in view.color_ids:
            dot = QLabel()
            dot.setFixedSize(DOT_SIZE, DOT_SIZE)
            dot.setStyleSheet(
                "background-color: %s; border-radius: %dpx;"
                % (color_hex_by_id.get(color_id, FALLBACK_HEX), DOT_SIZE // 2)
            )
            layout.addWidget(dot)

        name_label = QLabel(view.name)
        layout.addWidget(name_label)
        layout.addStretch(1)

        self._rows.append("%s %s" % (time_text, view.name))
        return row

    def row_texts(self):
        return list(self._rows)
