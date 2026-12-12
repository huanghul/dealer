"""设置对话框（T-02：颜色设置页；LLM/备份页由后续任务追加）。"""

from PyQt5.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.services.color_service import MAX_MEANING_LENGTH, ColorService


class ColorSettingsTab(QWidget):
    """8 个固定色块 + 含义编辑；不提供新增/删除/改色值入口。"""

    def __init__(self, color_service, parent=None):
        super().__init__(parent)
        self._service = color_service
        self._editors = {}
        self._swatches = {}
        self._build()
        self.reload()

    def _build(self):
        layout = QVBoxLayout(self)

        tip = QLabel(
            "固定 8 个颜色，色值不可修改；可为每个颜色自定义含义"
            "（不超过 %d 字），含义将作为选色时的提示。" % MAX_MEANING_LENGTH
        )
        tip.setWordWrap(True)
        layout.addWidget(tip)

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        grid.addWidget(QLabel("颜色"), 0, 0)
        grid.addWidget(QLabel("色值"), 0, 1)
        grid.addWidget(QLabel("含义"), 0, 2)

        for row, color in enumerate(self._service.list_colors(), start=1):
            swatch = QLabel()
            swatch.setObjectName("colorSwatch%d" % color.id)
            swatch.setFixedSize(22, 22)
            swatch.setStyleSheet(
                "background-color: %s; border: 1px solid #9e9e9e; border-radius: 3px;"
                % color.hex_value
            )
            hex_label = QLabel(color.hex_value)
            editor = QLineEdit()
            editor.setObjectName("meaningEdit%d" % color.id)
            editor.setMaxLength(MAX_MEANING_LENGTH)
            editor.setPlaceholderText("选填，例如：版本发布")

            self._swatches[color.id] = swatch
            self._editors[color.id] = editor

            grid.addWidget(swatch, row, 0)
            grid.addWidget(hex_label, row, 1)
            grid.addWidget(editor, row, 2)

        grid.setColumnStretch(2, 1)
        layout.addLayout(grid)

        footer = QHBoxLayout()
        self._status = QLabel("")
        self._status.setObjectName("colorStatusLabel")
        save_button = QPushButton("保存")
        save_button.setObjectName("saveColorButton")
        save_button.clicked.connect(self.save)
        footer.addWidget(self._status)
        footer.addStretch(1)
        footer.addWidget(save_button)
        layout.addLayout(footer)

    def reload(self):
        for color in self._service.list_colors():
            self._editors[color.id].setText(color.meaning)
            self._swatches[color.id].setToolTip(color.tooltip)

    def save(self):
        meanings = {cid: editor.text() for cid, editor in self._editors.items()}
        result = self._service.update_meanings(meanings)
        if not result.ok:
            self._status.setText("保存失败：%s" % result.message)
            return False
        self.reload()
        self._status.setText("已保存")
        return True


class SettingsDialog(QDialog):
    def __init__(self, context, parent=None):
        super().__init__(parent)
        self.setWindowTitle("设置")
        self.resize(560, 420)
        self.setObjectName("settingsDialog")

        self.color_tab = ColorSettingsTab(ColorService(context.conn), self)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("settingsTabs")
        self.tabs.addTab(self.color_tab, "颜色")

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        close_button = buttons.button(QDialogButtonBox.Close)
        close_button.setText("关闭")
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(self.tabs)
        layout.addWidget(buttons)
