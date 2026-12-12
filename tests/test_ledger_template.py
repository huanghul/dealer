"""台账模板测试（FR-17 / TC-17.1、TC-17.2）。"""

import json
from types import SimpleNamespace

import pytest

from app.bootstrap import bootstrap
from app.core.result import Ok
from app.db.database import Database
from app.services.file_service import FileService
from app.services.ledger_service import BUILTIN_TEMPLATES, LedgerService
from app.ui.settings_dialog import SettingsDialog, TemplateSettingsTab

DATE = "2026-12-12"

LLM_VALUES = {
    "llm.base_url": "http://llm.local/v1",
    "llm.model": "test-model",
    "llm.timeout": 5,
    "llm.max_tokens": 512,
    "llm.api_key": "k",
}

EDITED_EXECUTOR = "## 今日完成\n## 阻塞项\n## 明日计划\n## 需协调事项\n"
EDITED_MANAGER = "## 测试经理小结\n## 团队进展\n## 风险与阻塞\n## 明日安排\n"


class FakeLLM:
    response = ""

    def __init__(self, config):
        self.config = config

    def chat(self, messages, max_tokens=None):
        return Ok(FakeLLM.response)


@pytest.fixture()
def env(tmp_path):
    conn = Database(tmp_path / "data" / "zheli.db").initialize()
    config = SimpleNamespace(data_dir=tmp_path / "data")
    config.get = lambda key, default=None: LLM_VALUES.get(key, default)
    yield SimpleNamespace(
        conn=conn,
        config=config,
        files=FileService(conn, config),
        service=LedgerService(conn, config, llm_factory=FakeLLM),
        root=tmp_path / "data",
    )
    conn.close()


@pytest.fixture()
def context(isolated_data_dir, tmp_path):
    ctx = bootstrap(tmp_path / "config.local.json")
    yield ctx
    ctx.close()


def template(env, name):
    return [t for t in env.service.list_templates() if t.name == name][0]


def upload(env, name="a.txt", content="回归执行"):
    folder = env.root / "incoming"
    folder.mkdir(exist_ok=True)
    path = folder / name
    path.write_text(content, encoding="utf-8")
    env.files.upload(DATE, "材料", [str(path)])


# ---------- TC-17.1 服务侧 ----------


def test_builtin_templates_are_four(env):
    templates = env.service.list_templates()

    assert [item.name for item in templates] == [item[0] for item in BUILTIN_TEMPLATES]
    assert len(templates) == 4
    assert all(len(item.section_titles()) == 4 for item in templates)


def test_update_template_persists(env):
    target = template(env, "测试执行人员")

    result = env.service.update_template(target.id, EDITED_EXECUTOR)

    assert result.ok
    assert result.value.content == EDITED_EXECUTOR.strip()
    reloaded = LedgerService(env.conn, env.config).get_template(target.id)
    assert reloaded.content == EDITED_EXECUTOR.strip()
    assert reloaded.section_titles() == ["今日完成", "阻塞项", "明日计划", "需协调事项"]


def test_update_template_trims_whitespace(env):
    target = template(env, "主管")

    result = env.service.update_template(target.id, "\n  ## 重点项目进展\n## 关键风险  \n")

    assert result.ok
    assert result.value.content == "## 重点项目进展\n## 关键风险"


def test_empty_template_is_rejected(env):
    target = template(env, "测试组长")
    original = target.content

    assert env.service.update_template(target.id, "   ").code == "TEMPLATE_EMPTY"
    assert env.service.update_template(target.id, None).code == "TEMPLATE_EMPTY"
    assert env.service.get_template(target.id).content == original


def test_template_without_section_is_rejected(env):
    target = template(env, "测试组长")

    result = env.service.update_template(target.id, "只有文字没有小节")

    assert result.code == "TEMPLATE_EMPTY"
    assert "小节" in result.message
    assert env.service.get_template(target.id).content == target.content


def test_update_unknown_template_is_rejected(env):
    assert env.service.update_template(999, "## 小节\n").code == "TEMPLATE_NOT_FOUND"


# ---------- TC-17.2 模板改动影响生成结构 ----------


def test_edited_template_changes_manual_draft(env):
    target = template(env, "测试执行人员")
    env.service.update_template(target.id, EDITED_EXECUTOR)

    draft = env.service.template_draft(DATE, target.id)

    assert "## 阻塞项" in draft
    assert "## 遇到的问题" not in draft


def test_edited_template_changes_generation(env):
    target = template(env, "测试执行人员")
    env.service.update_template(target.id, EDITED_EXECUTOR)
    upload(env)
    FakeLLM.response = json.dumps(
        {
            "summary": "完成回归",
            "sections": [
                {"title": "今日完成", "items": ["执行 20 条"]},
                {"title": "阻塞项", "items": ["环境未就绪"]},
                {"title": "明日计划", "items": []},
                {"title": "需协调事项", "items": []},
            ],
        },
        ensure_ascii=False,
    )

    result = env.service.generate_llm(DATE, target.id)

    assert result.ok
    content = result.value.content
    assert "阻塞项（1 条）" in content
    assert "遇到的问题" not in content
    assert result.value.counts()["阻塞项"] == 1


# ---------- 界面 ----------


def test_template_tab_lists_builtin_templates(qapp, context):
    tab = TemplateSettingsTab(context)
    try:
        assert tab.template_combo.count() == 4
        assert tab.current_template_id() is not None
        assert tab.editor.toPlainText().startswith("## ")
    finally:
        tab.close()


def test_template_tab_shows_selected_content(qapp, context):
    tab = TemplateSettingsTab(context)
    try:
        index = tab.template_combo.findData(
            [t for t in tab._templates if t.name == "测试经理"][0].id
        )
        tab.template_combo.setCurrentIndex(index)

        assert "## 团队进展" in tab.editor.toPlainText()
    finally:
        tab.close()


def test_template_tab_save_persists(qapp, context):
    # TC-17.1 界面侧
    tab = TemplateSettingsTab(context)
    try:
        index = tab.template_combo.findData(
            [t for t in tab._templates if t.name == "测试经理"][0].id
        )
        tab.template_combo.setCurrentIndex(index)
        template_id = tab.current_template_id()
        tab.editor.setPlainText(EDITED_MANAGER)

        result = tab.save()

        assert result.ok
        assert tab.status_label.text() == "已保存模板：测试经理"
        saved = LedgerService(context.conn, context.config).get_template(template_id)
        assert saved.content == EDITED_MANAGER.strip()
    finally:
        tab.close()


def test_template_tab_empty_save_shows_error(qapp, context):
    tab = TemplateSettingsTab(context)
    try:
        tab.editor.setPlainText("")

        result = tab.save()

        assert result.code == "TEMPLATE_EMPTY"
        assert tab.status_label.text() == "保存失败：模板内容不能为空"
    finally:
        tab.close()


def test_settings_dialog_has_template_tab(qapp, context):
    dialog = SettingsDialog(context)
    try:
        titles = [dialog.tabs.tabText(index) for index in range(dialog.tabs.count())]
        assert "台账模板" in titles
        assert dialog.template_tab is dialog.tabs.widget(titles.index("台账模板"))
    finally:
        dialog.close()
