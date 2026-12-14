"""界面骨架测试（T-01 仅校验外壳可构造）。"""

from PyQt5.QtWidgets import QAction, QApplication

from app.bootstrap import bootstrap
from app.ui.main_window import WINDOW_TITLE, MainWindow


class _FakeScheduleFormDialog:
    instances = []

    def __init__(
        self,
        context,
        schedule_id=None,
        default_date=None,
        parent=None,
        mode="single",
        occur_date=None,
    ):
        self.schedule_id = schedule_id
        self.default_date = default_date
        self.mode = mode
        self.saved_schedule = None
        self.deleted = False
        _FakeScheduleFormDialog.instances.append(self)

    def exec_(self):
        return 0


def test_main_window_constructs_with_expected_shell(qapp, isolated_data_dir, tmp_path):
    context = bootstrap(tmp_path / "config.local.json")
    try:
        window = MainWindow(context)
        try:
            assert window.windowTitle() == WINDOW_TITLE
            assert str(isolated_data_dir) in window.statusBar().currentMessage()
            assert window.centralWidget() is not None
            menu_titles = [action.text() for action in window.menuBar().actions()]
            assert any("日程" in title for title in menu_titles)
            assert not any("文件" in title for title in menu_titles)
        finally:
            window.close()
    finally:
        context.close()


def test_window_default_size_fits_screen(qapp, isolated_data_dir, tmp_path):
    context = bootstrap(tmp_path / "config.local.json")
    try:
        window = MainWindow(context)
        try:
            area = QApplication.primaryScreen().availableGeometry()
            assert window.width() <= area.width()
            assert window.height() <= area.height()
            assert window.width() >= min(900, area.width())
            assert window.height() >= min(600, area.height())
        finally:
            window.close()
    finally:
        context.close()


def test_new_schedule_actions_open_create_form(
    qapp, isolated_data_dir, tmp_path, monkeypatch
):
    monkeypatch.setattr(
        "app.ui.main_window.ScheduleFormDialog", _FakeScheduleFormDialog
    )
    _FakeScheduleFormDialog.instances = []
    context = bootstrap(tmp_path / "config.local.json")
    try:
        window = MainWindow(context)
        try:
            for object_name in (
                "newScheduleAction",
                "newMultiScheduleAction",
                "newWeeklyScheduleAction",
            ):
                window.findChild(QAction, object_name).trigger()
        finally:
            window.close()
    finally:
        context.close()

    assert [
        (dialog.schedule_id, dialog.mode)
        for dialog in _FakeScheduleFormDialog.instances
    ] == [(None, "single"), (None, "multi"), (None, "weekly")]
