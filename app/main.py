"""程序入口：python -m app.main"""

import sys

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication, QMessageBox

from app.bootstrap import bootstrap
from app.config import ConfigError
from app.db.database import DatabaseError
from app.services.backup_service import BackupService
from app.services.reminder_engine import ReminderEngine
from app.services.schedule_service import ScheduleService
from app.ui.main_window import MainWindow
from app.ui.reminder_ui import TrayNotifier


def create_application(argv=None):
    # 高 DPI 缩放必须在 QApplication 实例化之前设置
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    return QApplication(argv if argv is not None else sys.argv)


def main(argv=None):
    app = create_application(argv)
    try:
        context = bootstrap()
    except (ConfigError, DatabaseError) as exc:
        QMessageBox.critical(None, "启动失败", str(exc))
        return 2

    window = MainWindow(context)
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

    window.show()
    exit_code = app.exec_()
    engine.stop()
    notifier.hide()
    context.close()
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
