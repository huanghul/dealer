"""开机自启测试（FR-15 / TC-15.2）。"""

import sys

import pytest

from app.bootstrap import bootstrap
from app.services.autostart import (
    APP_NAME,
    MINIMIZED_FLAG,
    AutostartService,
    startup_command,
)
from app.ui.settings_dialog import SettingsDialog, StartupSettingsTab


class FakeRegistry:
    """替代真实注册表，避免测试污染本机 HKCU。"""

    def __init__(self, values=None, read_error=False, write_error=False):
        self.values = dict(values or {})
        self.read_error = read_error
        self.write_error = write_error

    def read(self, name):
        if self.read_error:
            raise OSError("拒绝访问")
        return self.values.get(name)

    def write(self, name, value):
        if self.write_error:
            raise OSError("拒绝访问")
        self.values[name] = value

    def delete(self, name):
        if self.write_error:
            raise OSError("拒绝访问")
        existed = name in self.values
        self.values.pop(name, None)
        return existed


@pytest.fixture()
def context(isolated_data_dir, tmp_path):
    ctx = bootstrap(tmp_path / "config.local.json")
    yield ctx
    ctx.close()


def make_service(**kwargs):
    registry = FakeRegistry(**kwargs)
    return AutostartService(registry, command='"C:\\Apps\\ZheLi.exe" --minimized'), registry


# ---------- 服务侧 ----------


def test_disabled_by_default():
    service, registry = make_service()

    assert service.is_enabled() is False
    assert service.registered_command().value == ""
    assert registry.values == {}


def test_enable_writes_current_user_run_key():
    service, registry = make_service()

    result = service.enable()

    assert result.ok
    assert registry.values[APP_NAME] == '"C:\\Apps\\ZheLi.exe" --minimized'
    assert service.is_enabled() is True


def test_enable_is_idempotent():
    service, registry = make_service()
    service.enable()

    assert service.enable().ok
    assert len(registry.values) == 1


def test_disable_removes_value():
    service, registry = make_service()
    service.enable()

    result = service.disable()

    assert result.ok
    assert registry.values == {}
    assert service.is_enabled() is False


def test_disable_when_absent_is_ok():
    service, _registry = make_service()

    assert service.disable().ok


def test_set_enabled_dispatches():
    service, registry = make_service()

    service.set_enabled(True)
    assert APP_NAME in registry.values

    service.set_enabled(False)
    assert registry.values == {}


def test_write_failure_returns_error():
    service, _registry = make_service(write_error=True)

    result = service.enable()

    assert result.code == "AUTOSTART_FAILED"
    assert "写入开机自启失败" in result.message
    assert service.is_enabled() is False


def test_read_failure_is_reported():
    service, _registry = make_service(read_error=True)

    result = service.registered_command()

    assert result.code == "AUTOSTART_FAILED"
    assert service.is_enabled() is False


def test_startup_command_for_frozen_exe(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", r"C:\Apps\ZheLi.exe")

    assert startup_command() == '"C:\\Apps\\ZheLi.exe" --minimized'


def test_startup_command_for_dev_mode(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.setattr(sys, "executable", r"C:\Python37\python.exe")

    command = startup_command()

    assert command == '"C:\\Python37\\python.exe" -m app.main --minimized'
    assert MINIMIZED_FLAG in command


# ---------- 界面 ----------


def test_tab_reflects_disabled_state(qapp):
    service, _registry = make_service()
    tab = StartupSettingsTab(service)
    try:
        assert tab.checkbox.isChecked() is False
        assert "登记命令：" in tab.command_label.text()
    finally:
        tab.close()


def test_tab_reflects_enabled_state(qapp):
    registry = FakeRegistry({APP_NAME: '"C:\\Apps\\ZheLi.exe" --minimized'})
    tab = StartupSettingsTab(AutostartService(registry))
    try:
        assert tab.checkbox.isChecked() is True
        assert '"C:\\Apps\\ZheLi.exe"' in tab.command_label.text()
    finally:
        tab.close()


def test_toggle_checkbox_updates_registry(qapp):
    # TC-15.2 界面侧
    service, registry = make_service()
    tab = StartupSettingsTab(service)
    try:
        tab.checkbox.setChecked(True)

        assert APP_NAME in registry.values
        assert tab.status_label.text() == "已开启开机自启"

        tab.checkbox.setChecked(False)

        assert registry.values == {}
        assert tab.status_label.text() == "已关闭开机自启"
    finally:
        tab.close()


def test_toggle_failure_reverts_checkbox(qapp):
    service, _registry = make_service(write_error=True)
    tab = StartupSettingsTab(service)
    try:
        tab.checkbox.setChecked(True)

        assert tab.checkbox.isChecked() is False
        assert tab.status_label.text().startswith("设置失败：")
    finally:
        tab.close()


def test_settings_dialog_has_startup_tab(qapp, context):
    dialog = SettingsDialog(context, autostart=make_service()[0])
    try:
        titles = [dialog.tabs.tabText(index) for index in range(dialog.tabs.count())]
        assert "启动" in titles
        assert dialog.startup_tab is dialog.tabs.widget(titles.index("启动"))
    finally:
        dialog.close()
