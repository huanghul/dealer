"""主窗口骨架（T-01 仅提供外壳，功能视图由后续任务填充）。"""

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QAction, QLabel, QMainWindow, QMessageBox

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
        quit_action = QAction("退出(&Q)", self)
        quit_action.setShortcut("Ctrl+Q")
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)

        help_menu = self.menuBar().addMenu("帮助(&H)")
        about_action = QAction("关于(&A)", self)
        about_action.triggered.connect(self._show_about)
        help_menu.addAction(about_action)

    def _show_about(self):
        QMessageBox.about(self, "关于浙历", "浙历——日程管理工具")
