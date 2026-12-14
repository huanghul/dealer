"""应用图标资源测试（T-21）。"""

from pathlib import Path

from PyQt5.QtGui import QIcon

from app.ui.resources import app_icon_path, resource_path


def test_icon_file_exists():
    path = Path(app_icon_path())

    assert path.is_file()
    assert path.suffix.lower() == ".ico"


def test_icon_contains_multiple_sizes_for_taskbar(qapp):
    icon = QIcon(app_icon_path())

    assert icon.isNull() is False
    sizes = {(size.width(), size.height()) for size in icon.availableSizes()}
    assert (16, 16) in sizes
    assert (32, 32) in sizes
    assert (256, 256) in sizes


def test_resource_path_resolves_project_assets():
    assert Path(resource_path("assets/app_icon.svg")).is_file()
