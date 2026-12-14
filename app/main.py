"""程序入口：python -m app.main"""

import sys
from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QIcon
from PyQt5.QtNetwork import QLocalServer, QLocalSocket
from PyQt5.QtWidgets import QApplication, QMessageBox

from app.bootstrap import bootstrap
from app.config import ConfigError
from app.db.database import DatabaseError
from app.services.autostart import MINIMIZED_FLAG
from app.services.backup_service import BackupService
from app.services.reminder_engine import ReminderEngine
from app.services.schedule_service import ScheduleService
from app.ui.main_window import MainWindow
from app.ui.reminder_ui import TrayNotifier
from app.ui.resources import app_icon_path
from app.ui.theme import apply_theme

SELF_TEST_FLAG = "--self-test"
SINGLE_INSTANCE_KEY = "ZheLi-single-instance"


def create_application(argv=None):
    # 高 DPI 缩放必须在 QApplication 实例化之前设置
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(argv if argv is not None else sys.argv)
    icon_file = app_icon_path()
    if Path(icon_file).is_file():
        app.setWindowIcon(QIcon(icon_file))
    return app


def notify_existing_instance():
    """已有实例在运行时唤醒其主窗口并返回 True（单实例守护）。"""
    socket = QLocalSocket()
    socket.connectToServer(SINGLE_INSTANCE_KEY)
    if not socket.waitForConnected(500):
        # 连接失败可能是异常退出残留的 socket，清理后允许本次启动
        QLocalServer.removeServer(SINGLE_INSTANCE_KEY)
        return False
    socket.write(b"raise")
    socket.flush()
    socket.waitForBytesWritten(500)
    socket.disconnectFromServer()
    return True


class SingleInstanceServer:
    """监听二次启动请求：收到后把主窗口提到前台。"""

    def __init__(self, window):
        self._window = window
        self._server = QLocalServer(window)
        self._server.listen(SINGLE_INSTANCE_KEY)
        self._server.newConnection.connect(self._on_connection)

    def _on_connection(self):
        conn = self._server.nextPendingConnection()
        if conn is not None:
            conn.deleteLater()
        self._window.showNormal()
        self._window.raise_()
        self._window.activateWindow()


def main(argv=None):
    args = list(sys.argv if argv is None else argv)
    minimized = MINIMIZED_FLAG in args
    self_test = SELF_TEST_FLAG in args
    app = create_application(
        [item for item in args if item not in (MINIMIZED_FLAG, SELF_TEST_FLAG)]
    )
    apply_theme(app)
    if not self_test and notify_existing_instance():
        # 已有实例运行：唤醒其窗口，本次直接退出
        return 0
    try:
        context = bootstrap()
    except (ConfigError, DatabaseError) as exc:
        if not self_test:
            QMessageBox.critical(None, "启动失败", str(exc))
        return 2

    if self_test:
        # 冒烟自检：仅验证启动装配（配置、数据目录、数据库）可完成
        context.close()
        return 0

    window = MainWindow(context)
    instance_server = SingleInstanceServer(window)
    notifier = TrayNotifier(app, window)
    engine = ReminderEngine(ScheduleService(context.conn), notifier=notifier.notify)
    window.attach_reminder_engine(engine, notifier)

    tray_available = notifier.show()
    if tray_available:
        app.setQuitOnLastWindowClosed(False)

    expired = engine.start()
    window.show_expired_notice(expired)

    backup = BackupService(context.conn, context.config, getattr(context.db, "path", None))
    auto_backup = backup.run_daily_if_due()
    if auto_backup is not None:
        if auto_backup.ok:
            window.statusBar().showMessage(
                "已完成每日自动备份：%s" % auto_backup.value, 15000
            )
        else:
            window.statusBar().showMessage(
                "自动备份失败：%s" % auto_backup.message, 15000
            )

    if not minimized:
        window.show()
    exit_code = app.exec_()
    engine.stop()
    notifier.hide()
    context.close()
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
