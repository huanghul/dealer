"""台账生成测试（FR-12 / TC-12.1、TC-12.2）。"""

import json
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.result import Err, Ok
from app.db.database import Database
from app.services.file_service import FileService
from app.services.ledger_service import LedgerService
from app.services.llm_client import LLMClient

DATE = "2026-12-12"


class FakeLLM:
    response = ""
    calls = []

    def __init__(self, config):
        self.config = config

    def chat(self, messages, max_tokens=None):
        FakeLLM.calls.append(messages)
        if hasattr(FakeLLM.response, "ok"):
            return FakeLLM.response
        return Ok(FakeLLM.response)


def sections_payload(counts=(2, 1, 0, 1)):
    titles = ["今日完成", "遇到的问题", "明日计划", "需协调事项"]
    return json.dumps(
        {
            "summary": "完成回归与联调",
            "sections": [
                {
                    "title": title,
                    "items": ["条目 %d-%d" % (index, i) for i in range(count)],
                }
                for index, (title, count) in enumerate(zip(titles, counts))
            ],
        },
        ensure_ascii=False,
    )


@pytest.fixture()
def env(tmp_path):
    conn = Database(tmp_path / "data" / "zheli.db").initialize()
    config = SimpleNamespace(data_dir=tmp_path / "data")
    config.get = lambda key, default=None: {
        "llm.base_url": "http://llm.local/v1",
        "llm.model": "test-model",
        "llm.timeout": 5,
        "llm.max_tokens": 512,
        "llm.api_key": "k",
    }.get(key, default)
    files = FileService(conn, config)
    service = LedgerService(conn, config, llm_factory=FakeLLM)
    FakeLLM.calls = []
    FakeLLM.response = sections_payload()
    yield SimpleNamespace(
        conn=conn, config=config, files=files, service=service, root=tmp_path / "data"
    )
    conn.close()


def upload(env, name, content, date=DATE):
    folder = env.root / "incoming"
    folder.mkdir(exist_ok=True)
    path = folder / name
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")
    return env.files.upload(date, "材料", [str(path)]).value[0]


def template_id(env, name="测试执行人员"):
    return [t.id for t in env.service.list_templates() if t.name == name][0]


def test_builtin_templates(env):
    templates = env.service.list_templates()

    assert [item.name for item in templates] == [
        "测试执行人员",
        "测试经理",
        "测试组长",
        "主管",
    ]
    assert all(len(item.section_titles()) == 4 for item in templates)
    assert len(env.service.list_templates()) == 4


def test_generate_writes_ledger(env):
    # TC-12.1
    upload(env, "a.txt", "回归执行 20 条用例")

    result = env.service.generate_llm(DATE, template_id(env))

    assert result.ok
    ledger = result.value
    assert ledger.source == "llm"
    assert Path(ledger.file_path).is_file()
    assert ledger.content.startswith("# 台账 2026-12-12")
    assert "模板：测试执行人员" in ledger.content
    counts = ledger.counts()
    assert counts["今日完成"] == 2
    assert counts["遇到的问题"] == 1
    assert counts["明日计划"] == 0
    assert counts["需协调事项"] == 1


def test_generate_prompt_contains_constraints(env):
    upload(env, "a.txt", "联调用例通过")

    env.service.generate_llm(DATE, template_id(env, "测试经理"))

    system_prompt = FakeLLM.calls[0][0]["content"]
    user_prompt = FakeLLM.calls[0][1]["content"]
    assert "不得虚构" in system_prompt
    assert "不得新增结论" in system_prompt
    assert "今日完成" in user_prompt
    assert "a.txt" in user_prompt
    assert "联调用例通过" in user_prompt


def test_invalid_json_is_rejected(env):
    # TC-12.2
    upload(env, "a.txt", "内容")
    FakeLLM.response = "这是一段普通文字，不是 JSON"

    result = env.service.generate_llm(DATE, template_id(env))

    assert result.code == "LEDGER_FORMAT_ERROR"
    assert env.service.get(DATE) is None
    assert not (env.root / "ledgers" / "2026-12-12.md").exists()


def test_structure_mismatch_is_rejected(env):
    upload(env, "a.txt", "内容")
    FakeLLM.response = json.dumps(
        {"summary": "x", "sections": [{"title": "模板外小节", "items": ["a"]}]},
        ensure_ascii=False,
    )

    result = env.service.generate_llm(DATE, template_id(env))

    assert result.code == "LEDGER_FORMAT_ERROR"
    assert "模板小节" in result.message
    assert env.service.get(DATE) is None


def test_missing_keys_is_rejected(env):
    upload(env, "a.txt", "内容")
    FakeLLM.response = json.dumps({"summary": "只有概述"})

    assert env.service.generate_llm(DATE, template_id(env)).code == "LEDGER_FORMAT_ERROR"


def test_code_fence_json_is_tolerated(env):
    upload(env, "a.txt", "内容")
    FakeLLM.response = "```json\n%s\n```" % sections_payload()

    assert env.service.generate_llm(DATE, template_id(env)).ok


def test_no_parsable_files_returns_error(env):
    env.service.generate_llm(DATE, template_id(env))

    result = env.service.generate_llm(DATE, template_id(env))

    assert result.code == "NO_PARSABLE_FILES"
    assert FakeLLM.calls == []


def test_unparsed_files_are_listed(env):
    upload(env, "a.txt", "文本内容")
    upload(env, "photo.png", b"\x89PNG\r\n")

    ledger = env.service.generate_llm(DATE, template_id(env)).value

    assert "未解析文件" in ledger.content
    assert "photo.png" in ledger.content


def test_docx_text_is_extracted(env):
    document = (
        '<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/'
        'wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>回归全部通过</w:t></w:r>'
        "</w:p></w:body></w:document>"
    )
    path = env.root / "incoming" / "report.docx"
    path.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(str(path), "w") as archive:
        archive.writestr("word/document.xml", document)
    env.files.upload(DATE, "材料", [str(path)])

    env.service.generate_llm(DATE, template_id(env))

    assert "回归全部通过" in FakeLLM.calls[0][1]["content"]


def test_xlsx_text_is_extracted(env):
    shared = (
        '<?xml version="1.0"?><sst xmlns="http://schemas.openxmlformats.org/'
        'spreadsheetml/2006/main"><si><t>用例总数 120</t></si></sst>'
    )
    path = env.root / "incoming" / "sheet.xlsx"
    path.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(str(path), "w") as archive:
        archive.writestr("xl/sharedStrings.xml", shared)
    env.files.upload(DATE, "材料", [str(path)])

    env.service.generate_llm(DATE, template_id(env))

    assert "用例总数 120" in FakeLLM.calls[0][1]["content"]


def test_large_file_is_truncated(env):
    upload(env, "big.log", "x" * (110 * 1024))

    env.service.generate_llm(DATE, template_id(env))

    assert "已截断" in FakeLLM.calls[0][1]["content"]


def test_regenerate_overwrites_single_ledger(env):
    # Q6：重新生成=覆盖
    upload(env, "a.txt", "第一次")
    first = env.service.generate_llm(DATE, template_id(env)).value
    FakeLLM.response = json.dumps(
        {
            "summary": "主管视角汇总",
            "sections": [{"title": "重点项目进展", "items": ["进展一条"]}],
        },
        ensure_ascii=False,
    )
    second = env.service.generate_llm(DATE, template_id(env, "主管")).value

    rows = env.conn.execute("SELECT COUNT(*) AS c FROM ledger").fetchone()["c"]
    assert rows == 1
    assert first.id == second.id
    assert "模板：主管" in second.content


def test_unconfigured_llm_returns_error(env):
    upload(env, "a.txt", "内容")
    broken = SimpleNamespace(data_dir=env.root, get=lambda key, default=None: default)
    service = LedgerService(env.conn, broken, llm_factory=LLMClient)

    result = service.generate_llm(DATE, template_id(env))

    assert result.code == "LLM_NOT_CONFIGURED"
    assert env.service.get(DATE) is None


def test_llm_failure_propagates(env):
    upload(env, "a.txt", "内容")
    FakeLLM.response = Err("LLM_TIMEOUT", "连接超时（超过 5 秒）")

    result = env.service.generate_llm(DATE, template_id(env))

    assert result.code == "LLM_TIMEOUT"
    assert env.service.get(DATE) is None


def test_unknown_template_is_rejected(env):
    upload(env, "a.txt", "内容")

    assert env.service.generate_llm(DATE, 999).code == "TEMPLATE_NOT_FOUND"
