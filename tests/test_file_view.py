"""文件管理界面测试（FR-10）。"""

import os

import app.services.file_service as file_service_module
from app.bootstrap import bootstrap
from app.ui.file_view import FileView


def make_file(tmp_path, name, content=b"data"):
    path = tmp_path / name
    path.write_bytes(content)
    return str(path)


def test_upload_through_view(qapp, isolated_data_dir, tmp_path):
    context = bootstrap(tmp_path / "config.local.json")
    widget = FileView(context)
    try:
        widget.dir_combo.setCurrentText("版本验证")

        result = widget.upload_paths([make_file(tmp_path, "a.txt")])

        assert result.ok
        assert widget.row_count() == 1
        assert widget.table.item(0, 0).text() == "版本验证"
        assert widget.table.item(0, 1).text() == "a.txt"
        assert widget.status_label.text() == "已上传 1 个文件"
    finally:
        widget.close()
        context.close()


def test_view_lists_existing_files_on_startup(qapp, isolated_data_dir, tmp_path):
    context = bootstrap(tmp_path / "config.local.json")
    widget = FileView(context)
    widget.dir_combo.setCurrentText("目录")
    widget.upload_paths([make_file(tmp_path, "a.txt")])
    widget.close()

    reopened = FileView(context)
    try:
        assert reopened.row_count() == 1
        assert reopened.dir_combo.findText("目录") >= 0
    finally:
        reopened.close()
        context.close()


def test_oversized_upload_shows_error(qapp, isolated_data_dir, tmp_path, monkeypatch):
    monkeypatch.setattr(file_service_module, "MAX_FILE_SIZE", 2)
    context = bootstrap(tmp_path / "config.local.json")
    widget = FileView(context)
    try:
        widget.dir_combo.setCurrentText("目录")

        widget.upload_paths([make_file(tmp_path, "big.txt", b"12345")])

        assert widget.row_count() == 0
        assert "超出大小限制" in widget.status_label.text()
    finally:
        widget.close()
        context.close()


def test_current_directory_path(qapp, isolated_data_dir, tmp_path):
    context = bootstrap(tmp_path / "config.local.json")
    widget = FileView(context)
    try:
        widget.dir_combo.setCurrentText("版本验证")

        path = widget.current_directory()

        assert "files" in path
        assert "版本验证" in path
        assert widget.selected_date() in path
        assert path == os.path.join(
            str(context.config.data_dir), "files", widget.selected_date(), "版本验证"
        )
    finally:
        widget.close()
        context.close()


def test_open_directory_requires_existing_dir(qapp, isolated_data_dir, tmp_path):
    context = bootstrap(tmp_path / "config.local.json")
    widget = FileView(context)
    try:
        widget.dir_combo.setCurrentText("还没建的目录")

        assert widget.open_directory() is None
        assert "请先上传文件" in widget.status_label.text()
    finally:
        widget.close()
        context.close()
