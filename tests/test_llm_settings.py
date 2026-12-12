"""大模型设置页测试（FR-11）。"""

import json

import pytest

from app.bootstrap import bootstrap
from app.core.result import Err, Ok
from app.ui.settings_dialog import LLMSettingsTab, SettingsDialog


@pytest.fixture()
def context(isolated_data_dir, tmp_path):
    ctx = bootstrap(tmp_path / "config.local.json")
    yield ctx
    ctx.close()


def test_fields_have_defaults(qapp, context):
    tab = LLMSettingsTab(context.config)
    try:
        assert tab.timeout_spin.value() == 30
        assert tab.max_tokens_spin.value() == 2048
        assert tab.api_key_edit.echoMode() == tab.api_key_edit.Password
    finally:
        tab.close()


def test_save_persists_to_config_file(qapp, context, tmp_path):
    # TC-11.3
    tab = LLMSettingsTab(context.config)
    try:
        tab.base_url_edit.setText("http://10.0.0.1:8000/v1")
        tab.api_key_edit.setText("YOUR_API_KEY")
        tab.model_edit.setText("intranet-model")
        tab.timeout_spin.setValue(45)
        tab.max_tokens_spin.setValue(1024)

        assert tab.save() is True
    finally:
        tab.close()

    saved = json.loads((tmp_path / "config.local.json").read_text(encoding="utf-8"))
    assert saved["llm"]["base_url"] == "http://10.0.0.1:8000/v1"
    assert saved["llm"]["api_key"] == "YOUR_API_KEY"
    assert saved["llm"]["model"] == "intranet-model"
    assert saved["llm"]["timeout"] == 45
    assert saved["llm"]["max_tokens"] == 1024


def test_reload_reads_saved_values(qapp, context):
    tab = LLMSettingsTab(context.config)
    tab.base_url_edit.setText("http://10.0.0.2/v1")
    tab.model_edit.setText("m2")
    tab.save()
    tab.close()

    reopened = LLMSettingsTab(context.config)
    try:
        assert reopened.base_url_edit.text() == "http://10.0.0.2/v1"
        assert reopened.model_edit.text() == "m2"
    finally:
        reopened.close()


def test_validation_rejects_incomplete_config(qapp, context):
    tab = LLMSettingsTab(context.config)
    try:
        tab.base_url_edit.setText("10.0.0.1/v1")
        tab.model_edit.setText("m")
        assert tab.save() is False
        assert "http://" in tab.status_label.text()

        tab.base_url_edit.setText("http://10.0.0.1/v1")
        tab.model_edit.setText("")
        assert tab.save() is False
        assert "模型名称必填" in tab.status_label.text()
    finally:
        tab.close()


def test_connection_success_message(qapp, context):
    # TC-11.1 界面侧
    class FakeClient:
        def __init__(self, config):
            self.config = config

        def test_connection(self):
            return Ok("intranet-model")

    tab = LLMSettingsTab(context.config)
    try:
        tab.client_factory = FakeClient
        tab.base_url_edit.setText("http://10.0.0.1/v1")
        tab.model_edit.setText("intranet-model")

        result = tab.test_connection()

        assert result.ok
        assert tab.status_label.text() == "连接成功：intranet-model"
    finally:
        tab.close()


def test_connection_failure_message(qapp, context):
    # TC-11.2 界面侧
    class FakeClient:
        def __init__(self, config):
            self.config = config

        def test_connection(self):
            return Err("LLM_HTTP_ERROR", "HTTP 401：invalid api key")

    tab = LLMSettingsTab(context.config)
    try:
        tab.client_factory = FakeClient
        tab.base_url_edit.setText("http://10.0.0.1/v1")
        tab.model_edit.setText("m")

        result = tab.test_connection()

        assert result.code == "LLM_HTTP_ERROR"
        assert "连接失败：HTTP 401" in tab.status_label.text()
    finally:
        tab.close()


def test_test_connection_requires_fields(qapp, context):
    tab = LLMSettingsTab(context.config)
    try:
        result = tab.test_connection()

        assert result is None
        assert "连接失败：API 地址必填" in tab.status_label.text()
    finally:
        tab.close()


def test_settings_dialog_has_llm_tab(qapp, context):
    dialog = SettingsDialog(context)
    try:
        titles = [dialog.tabs.tabText(index) for index in range(dialog.tabs.count())]
        assert titles[:2] == ["颜色", "大模型"]
        assert dialog.llm_tab is dialog.tabs.widget(1)
    finally:
        dialog.close()
