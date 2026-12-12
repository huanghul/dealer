"""界面骨架测试（T-01 仅校验外壳可构造）。"""

from app.bootstrap import bootstrap
from app.ui.main_window import WINDOW_TITLE, MainWindow


def test_main_window_constructs_with_expected_shell(qapp, isolated_data_dir, tmp_path):
    context = bootstrap(tmp_path / "config.local.json")
    try:
        window = MainWindow(context)
        try:
            assert window.windowTitle() == WINDOW_TITLE
            assert str(isolated_data_dir) in window.statusBar().currentMessage()
            assert window.centralWidget() is not None
            menu_titles = [action.text() for action in window.menuBar().actions()]
            assert any("文件" in title for title in menu_titles)
        finally:
            window.close()
    finally:
        context.close()
