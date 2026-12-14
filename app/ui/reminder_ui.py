"""提醒通知：系统托盘气泡 + 应用内弹窗（FR-07，无提示音）。"""

from PyQt5.QtCore import QObject
from PyQt5.QtWidgets import (
    QAction,
    QDialog,
    QHeaderView,
    QLabel,
    QMenu,
    QPushButton,
    QStyle,
    QSystemTrayIcon,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

POPUP_TITLE = "日程提醒"


class ReminderPopup(QDialog):
    """应用内提醒弹窗（非模态，不阻断操作）。"""

    def __init__(self, name, remind_at, parent=None):
        super().__init__(parent)
        self.setObjectName("reminderPopup")
        self.setWindowTitle(POPUP_TITLE)
        self.setModal(False)
        self.resize(320, 150)

        layout = QVBoxLayout(self)
        title = QLabel(name)
        title.setObjectName("reminderNameLabel")
        title.setWordWrap(True)
        layout.addWidget(title)

        self.time_label = QLabel(remind_at)
        self.time_label.setObjectName("reminderTimeLabel")
        layout.addWidget(self.time_label)

        close_button = QPushButton("知道了")
        close_button.setObjectName("reminderCloseButton")
        close_button.clicked.connect(self.accept)
        layout.addWidget(close_button)


class ExpiredRemindersDialog(QDialog):
    """过期提醒只读列表（FR-07：启动提示"查看明细"）。"""

    def __init__(self, details, parent=None):
        super().__init__(parent)
        self.setObjectName("expiredRemindersDialog")
        self.setWindowTitle("已过期的提醒")
        self.resize(420, 320)
        self.details = list(details)

        layout = QVBoxLayout(self)
        hint = QLabel("以下提醒在程序未运行期间错过，不会再补发。")
        hint.setObjectName("expiredHint")
        layout.addWidget(hint)

        self.table = QTableWidget(len(self.details), 2)
        self.table.setObjectName("expiredTable")
        self.table.setHorizontalHeaderLabels(["提醒时刻", "日程"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        for row, (remind_at, name) in enumerate(self.details):
            self.table.setItem(row, 0, QTableWidgetItem(remind_at))
            self.table.setItem(row, 1, QTableWidgetItem(name))
        layout.addWidget(self.table)

        close_button = QPushButton("关闭")
        close_button.clicked.connect(self.accept)
        layout.addWidget(close_button)


class TrayNotifier(QObject):
    """常驻托盘：接收提醒并同时发出系统气泡与应用内弹窗。"""

    def __init__(self, app, window=None, parent=None):
        super().__init__(parent)
        self._app = app
        self._window = window
        self._popups = []
        self.tray = QSystemTrayIcon(self._icon(), self)
        self.tray.setToolTip("浙历")
        self.tray.setObjectName("trayIcon")

        menu = QMenu()
        show_action = QAction("显示主窗口", self)
        show_action.setObjectName("trayShowAction")
        show_action.triggered.connect(self.show_window)
        quit_action = QAction("退出", self)
        quit_action.setObjectName("trayQuitAction")
        quit_action.triggered.connect(self.quit)
        menu.addAction(show_action)
        menu.addAction(quit_action)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_activated)

    def _icon(self):
        from PyQt5.QtGui import QIcon

        from app.ui.resources import app_icon_path

        icon = QIcon(app_icon_path())
        if not icon.isNull():
            return icon
        style = self._app.style()
        return style.standardIcon(QStyle.SP_MessageBoxInformation)

    def is_available(self):
        return QSystemTrayIcon.isSystemTrayAvailable()

    def show(self):
        if self.is_available():
            self.tray.show()
            return True
        return False

    def hide(self):
        self.tray.hide()

    def notify(self, schedule_id, name, remind_at):
        message = "%s\n%s" % (name, remind_at)
        if self.is_available() and self.tray.isVisible():
            self.tray.showMessage(POPUP_TITLE, message, QSystemTrayIcon.Information, 10000)
        popup = ReminderPopup(name, remind_at, parent=self._window)
        popup.show()
        self._popups.append(popup)
        return popup

    def show_window(self):
        if self._window is None:
            return
        self._window.showNormal()
        self._window.raise_()
        self._window.activateWindow()

    def quit(self):
        self.tray.hide()
        self._app.quit()

    def _on_activated(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.show_window()
