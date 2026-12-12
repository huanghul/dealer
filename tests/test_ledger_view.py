"""台账页测试（FR-12）。"""

import json

import pytest

from app.bootstrap import bootstrap
from app.services.file_service import FileService
from app.ui.ledger_view import LedgerView


class FakeLLM:
    response = ""

    def __init__(self, config):
        self.config = config

    def chat(self, messages, max_tokens=None):
        from app.core.result import Ok

        return Ok(FakeLLM.response)


@pytest.fixture()
def context(isolated_data_dir, tmp_path):
    ctx = bootstrap(tmp_path / "config.local.json")
    ctx.config.set("llm.base_url", "http://llm.local/v1")
    ctx.config.set("llm.model", "test-model")
    ctx.config.save()
    yield ctx
    ctx.close()


def upload(context, tmp_path, name="a.txt", content="回归执行"):
    folder = tmp_path / "incoming"
    folder.mkdir(exist_ok=True)
    path = folder / name
    path.write_text(content, encoding="utf-8")
    FileService(context.conn, context.config).upload(
        "2026-12-12", "材料", [str(path)]
    )


def payload():
    return json.dumps(
        {
            "summary": "完成回归",
            "sections": [
                {"title": "今日完成", "items": ["执行 20 条用例"]},
                {"title": "遇到的问题", "items": []},
                {"title": "明日计划", "items": ["回归复测"]},
                {"title": "需协调事项", "items": []},
            ],
        },
        ensure_ascii=False,
    )


def make_view(context):
    view = LedgerView(context)
    view.date_edit.setDate(view.date_edit.date().fromString("2026-12-12", "yyyy-MM-dd"))
    view._service._llm_factory = FakeLLM
    return view


def test_initial_state_has_no_ledger(qapp, context):
    view = make_view(context)
    try:
        assert view.status_label.text() == "当日尚无台账"
        assert view.preview.toPlainText() == ""
        assert view.template_combo.count() == 4
    finally:
        view.close()


def test_generate_shows_content_and_counts(qapp, context, tmp_path):
    # TC-12.1 界面侧
    upload(context, tmp_path)
    FakeLLM.response = payload()
    view = make_view(context)
    try:
        result = view.generate()

        assert result.ok
        text = view.preview.toPlainText()
        assert "台账 2026-12-12" in text
        assert "今日完成（1 条）" in text
        assert "今日完成 1 条" in view.status_label.text()
        assert view.status_label.text().startswith("生成成功")
    finally:
        view.close()


def test_generate_failure_shows_reason(qapp, context, tmp_path):
    # TC-12.2 界面侧
    upload(context, tmp_path)
    FakeLLM.response = "不是 JSON"
    view = make_view(context)
    try:
        result = view.generate()

        assert result.code == "LEDGER_FORMAT_ERROR"
        assert view.status_label.text().startswith("生成失败：")
        assert view.preview.toPlainText() == ""
    finally:
        view.close()


def test_overwrite_requires_confirmation(qapp, context, tmp_path):
    upload(context, tmp_path)
    FakeLLM.response = payload()
    view = make_view(context)
    try:
        view.generate()
        asked = []
        view._confirm_overwrite = lambda ledger: asked.append(ledger) or False

        result = view.generate()

        assert result is None
        assert len(asked) == 1
        assert view.status_label.text() == "已取消生成，保留原有台账"
        assert "台账 2026-12-12" in view.preview.toPlainText()

        view._confirm_overwrite = lambda ledger: True
        FakeLLM.response = payload()
        assert view.generate().ok
    finally:
        view.close()


def test_reload_after_reopen(qapp, context, tmp_path):
    upload(context, tmp_path)
    FakeLLM.response = payload()
    view = make_view(context)
    view.generate()
    view.close()

    reopened = make_view(context)
    try:
        assert "台账 2026-12-12" in reopened.preview.toPlainText()
        assert "来源：LLM 生成" in reopened.status_label.text()
    finally:
        reopened.close()
