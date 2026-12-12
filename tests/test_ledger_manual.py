"""台账手动录入与降级测试（FR-13 / TC-13.1、TC-13.2）。"""

from pathlib import Path
from types import SimpleNamespace

import pytest

from app.bootstrap import bootstrap
from app.db.database import Database
from app.services.file_service import FileService
from app.services.ledger_service import LedgerService
from app.ui.ledger_view import LedgerView

DATE = "2026-12-12"


@pytest.fixture()
def env(tmp_path):
    conn = Database(tmp_path / "data" / "zheli.db").initialize()
    config = SimpleNamespace(
        data_dir=tmp_path / "data",
        get=lambda key, default=None: default,
    )
    yield SimpleNamespace(
        conn=conn, config=config, service=LedgerService(conn, config)
    )
    conn.close()


@pytest.fixture()
def context(isolated_data_dir, tmp_path):
    ctx = bootstrap(tmp_path / "config.local.json")
    yield ctx
    ctx.close()


def template_id(env):
    return [t.id for t in env.service.list_templates() if t.name == "测试执行人员"][0]


def make_view(context):
    view = LedgerView(context)
    view.date_edit.setDate(view.date_edit.date().fromString(DATE, "yyyy-MM-dd"))
    return view


def test_save_manual_creates_ledger(env):
    # TC-13.2 服务侧
    result = env.service.save_manual(DATE, "# 台账\n手动内容", template_id(env))

    assert result.ok
    ledger = result.value
    assert ledger.source == "manual"
    assert Path(ledger.file_path).is_file()
    assert Path(ledger.file_path).read_text(encoding="utf-8") == "# 台账\n手动内容\n"
    assert env.service.get(DATE).content == "# 台账\n手动内容\n"


def test_manual_edit_updates_same_ledger(env):
    first = env.service.save_manual(DATE, "第一版", template_id(env)).value
    second = env.service.save_manual(DATE, "第二版", template_id(env)).value

    rows = env.conn.execute("SELECT COUNT(*) AS c FROM ledger").fetchone()["c"]
    assert rows == 1
    assert first.id == second.id
    assert second.content == "第二版\n"


def test_manual_overwrites_llm_ledger_source(env):
    env.service._save(DATE, "LLM 内容\n", "llm", template_id(env))

    result = env.service.save_manual(DATE, "人工改写", template_id(env))

    assert result.ok
    assert result.value.source == "manual"


def test_empty_manual_content_is_rejected(env):
    assert env.service.save_manual(DATE, "   ", None).code == "CONTENT_REQUIRED"
    assert env.service.get(DATE) is None


def test_invalid_date_is_rejected(env):
    assert env.service.save_manual("2026-13-40", "内容", None).code == "DATE_INVALID"


def test_template_draft_prefills_sections(env):
    draft = env.service.template_draft(DATE, template_id(env))

    assert draft.startswith("# 台账 2026-12-12")
    assert "模板：测试执行人员" in draft
    for title in ("## 今日完成", "## 遇到的问题", "## 明日计划", "## 需协调事项"):
        assert title in draft


def test_manual_entry_available_without_llm(qapp, context):
    # TC-13.1：未配置 LLM 时台账页提供手动入口且不报错
    view = make_view(context)
    try:
        assert view.manual_button.isHidden() is False
        assert view.manual_button.isEnabled() is True

        result = view.generate()

        assert result.code in ("LLM_NOT_CONFIGURED", "NO_PARSABLE_FILES")
        assert "手动录入" in view.status_label.text()

        view.start_manual()
        assert view.is_manual_mode() is True
        assert view.preview.isReadOnly() is False
        assert "## 今日完成" in view.preview.toPlainText()
    finally:
        view.close()


def test_manual_save_through_view(qapp, context):
    # TC-13.2 界面侧
    view = make_view(context)
    try:
        view.start_manual()
        view.preview.setPlainText("# 台账 2026-12-12\n\n## 今日完成\n- 执行回归 20 条")

        result = view.save_manual()

        assert result.ok
        assert view.is_manual_mode() is False
        assert view.save_manual_button.isVisible() is False
        assert "已保存（手动录入）" in view.status_label.text()
        assert "执行回归 20 条" in view.preview.toPlainText()
    finally:
        view.close()

    reopened = make_view(context)
    try:
        assert "执行回归 20 条" in reopened.preview.toPlainText()
        assert "手动录入" in reopened.status_label.text()
    finally:
        reopened.close()


def test_manual_edit_existing_content(qapp, context):
    view = make_view(context)
    view.start_manual()
    view.preview.setPlainText("初版内容")
    view.save_manual()
    view.close()

    reopened = make_view(context)
    try:
        reopened.start_manual()
        assert reopened.preview.toPlainText().startswith("初版内容")

        reopened.preview.setPlainText("补充后的内容")
        reopened.save_manual()

        assert reopened._service.get(DATE).content == "补充后的内容\n"
    finally:
        reopened.close()


def test_empty_manual_save_shows_error(qapp, context):
    view = make_view(context)
    try:
        view.start_manual()
        view.preview.setPlainText("   ")

        result = view.save_manual()

        assert result.code == "CONTENT_REQUIRED"
        assert view.status_label.text() == "保存失败：台账内容不能为空"
        assert view.is_manual_mode() is True
    finally:
        view.close()


def test_cancel_manual_restores_readonly(qapp, context):
    view = make_view(context)
    try:
        view.start_manual()

        view.cancel_manual()

        assert view.is_manual_mode() is False
        assert view.preview.isReadOnly() is True
        assert view.manual_button.isHidden() is False
        assert view.save_manual_button.isVisible() is False
    finally:
        view.close()


def test_manual_upload_files_not_required(qapp, context, tmp_path):
    # 手动录入不依赖当日文件
    folder = tmp_path / "incoming"
    folder.mkdir()
    FileService(context.conn, context.config)
    view = make_view(context)
    try:
        view.start_manual()
        view.preview.setPlainText("无文件也能手工写台账")

        assert view.save_manual().ok
    finally:
        view.close()
