"""主窗口骨架（T-01 仅提供外壳，功能视图由后续任务填充）。"""

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QAction, QLabel, QMainWindow, QMessageBox

from app.ui.schedule_form_dialog import ScheduleFormDialog
from app.ui.settings_dialog import SettingsDialog

WINDOW_TITLE = "浙历"


class MainWindow(QMainWindow):
    def __init__(self, context, parent=None):
        super().__init__(parent)
        self.context = context
        self.setWindowTitle(WINDOW_TITLE)
        self.resize(1024, 700)
        self.setMinimumSize(800, 560)
        self._build_central()
        self._build_menus()
        self.statusBar().showMessage("数据目录：%s" % context.config.data_dir)

    def _build_central(self):
        placeholder = QLabel("浙历 · 月视图将在此处呈现")
        placeholder.setObjectName("placeholderLabel")
        placeholder.setAlignment(Qt.AlignCenter)
        self.setCentralWidget(placeholder)

    def _build_menus(self):
        file_menu = self.menuBar().addMenu("文件(&F)")
        new_action = QAction("新建日程(&N)...", self)
        new_action.setObjectName("newScheduleAction")
        new_action.setShortcut("Ctrl+N")
        new_action.triggered.connect(self.open_schedule_form)
        file_menu.addAction(new_action)
        file_menu.addSeparator()
        quit_action = QAction("退出(&Q)", self)
        quit_action.setShortcut("Ctrl+Q")
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)

        settings_menu = self.menuBar().addMenu("设置(&S)")
        color_action = QAction("颜色设置(&C)...", self)
        color_action.setObjectName("colorSettingsAction")
        color_action.triggered.connect(self.open_settings)
        settings_menu.addAction(color_action)

        help_menu = self.menuBar().addMenu("帮助(&H)")
        about_action = QAction("关于(&A)", self)
        about_action.triggered.connect(self._show_about)
        help_menu.addAction(about_action)

    def open_schedule_form(self, schedule_id=None, default_date=None):
        dialog = ScheduleFormDialog(
            self.context, schedule_id=schedule_id, default_date=default_date, parent=self
        )
        dialog.exec_()
        if dialog.saved_schedule is not None:
            self.statusBar().showMessage(
                "已保存日程：%s" % dialog.saved_schedule.name, 5000
            )
        elif dialog.deleted:
            self.statusBar().showMessage("日程已删除", 5000)
        return dialog

    def open_settings(self):
        dialog = SettingsDialog(self.context, self)
        dialog.exec_()
        return dialog

    def _show_about(self):
        QMessageBox.about(self, "关于浙历", "浙历——日程管理工具")
