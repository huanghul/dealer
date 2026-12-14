"""颜色设置页测试（TC-08.1、TC-08.2 界面侧）。"""

import pytest
from PyQt5.QtWidgets import QLineEdit, QPushButton, QWidget

from app.bootstrap import bootstrap
from app.services.color_service import ColorService
from app.ui.settings_dialog import SettingsDialog


@pytest.fixture()
def context(isolated_data_dir, tmp_path):
    ctx = bootstrap(tmp_path / "config.local.json")
    yield ctx
    ctx.close()


@pytest.fixture()
def dialog(qapp, context):
    dlg = SettingsDialog(context)
    yield dlg
    dlg.close()


def test_shows_eight_fixed_swatches_without_add_entry(qapp, dialog):
    assert dialog.tabs.currentWidget() is dialog.color_tab
    assert dialog.tabs.tabText(0) == "颜色"

    for color_id in range(1, 9):
        assert dialog.findChild(QWidget, "colorSwatch%d" % color_id) is not None

    button_texts = [button.text() for button in dialog.findChildren(QPushButton)]
    assert [text for text in button_texts if "新增" in text or "添加" in text] == []


def test_editing_meaning_and_saving_updates_storage(qapp, dialog, context):
    editor = dialog.findChild(QLineEdit, "meaningEdit1")
    editor.setText("版本发布")

    dialog.findChild(QPushButton, "saveColorButton").click()

    saved = ColorService(context.conn).get(1)
    assert saved.meaning == "版本发布"
    assert (
        dialog.findChild(QWidget, "colorSwatch1").toolTip() == "#E53935 · 版本发布"
    )


def test_reopening_settings_shows_saved_meaning(qapp, context):
    ColorService(context.conn).update_meaning(4, "联调")

    dlg = SettingsDialog(context)
    try:
        assert dlg.findChild(QLineEdit, "meaningEdit4").text() == "联调"
    finally:
        dlg.close()


def test_meaning_editor_limits_length(qapp, dialog):
    editor = dialog.findChild(QLineEdit, "meaningEdit5")

    assert editor.maxLength() == 20
