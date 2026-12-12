"""备份设置页测试（FR-14）。"""

from pathlib import Path

import pytest

from app.bootstrap import bootstrap
from app.ui.settings_dialog import BackupSettingsTab, SettingsDialog


@pytest.fixture()
def context(isolated_data_dir, tmp_path):
    ctx = bootstrap(tmp_path / "config.local.json")
    yield ctx
    ctx.close()


def test_default_dir_shown(qapp, context):
    tab = BackupSettingsTab(context)
    try:
        assert tab.dir_edit.text() == str(Path(context.config.data_dir) / "backup")
        assert tab.last_label.text() == "最近备份：暂无"
    finally:
        tab.close()


def test_run_backup_updates_status(qapp, context):
    tab = BackupSettingsTab(context)
    try:
        result = tab.run_backup()

        assert result.ok
        assert tab.status_label.text().startswith("备份完成：")
        assert tab.last_label.text().startswith("最近备份：zheli-backup-")
    finally:
        tab.close()


def test_change_dir_through_tab(qapp, context, tmp_path):
    # TC-14.2
    target = tmp_path / "custom-backup"
    tab = BackupSettingsTab(context)
    try:
        changed = tab.set_dir(str(target))
        result = tab.run_backup()

        assert changed.ok
        assert str(target) in tab.status_label.text()
        assert Path(result.value).parent == target
        assert tab.dir_edit.text() == str(target)
    finally:
        tab.close()


def test_invalid_dir_shows_error(qapp, context, tmp_path):
    blocking = tmp_path / "blocking.txt"
    blocking.write_text("x", encoding="utf-8")
    tab = BackupSettingsTab(context)
    try:
        result = tab.set_dir(str(blocking / "sub"))

        assert result.code == "BACKUP_DIR_INVALID"
        assert tab.status_label.text().startswith("设置失败：")
    finally:
        tab.close()


def test_settings_dialog_has_backup_tab(qapp, context):
    dialog = SettingsDialog(context)
    try:
        titles = [dialog.tabs.tabText(index) for index in range(dialog.tabs.count())]
        assert titles[:2] == ["颜色", "大模型"]
        assert dialog.backup_tab is dialog.tabs.widget(titles.index("备份"))
    finally:
        dialog.close()
