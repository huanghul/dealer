"""程序入口：python -m app.main"""

import sys

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication, QMessageBox

from app.bootstrap import bootstrap
from app.config import ConfigError
from app.db.database import DatabaseError
from app.ui.main_window import MainWindow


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
    window.show()
    exit_code = app.exec_()
    context.close()
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
