"""台账汇总测试（FR-16 / TC-16.1~TC-16.3）。"""

from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.result import Err, Ok
from app.db.database import Database
from app.services.ledger_service import LedgerService
from app.services.ledger_summary_service import (
    RANGE_CUSTOM,
    RANGE_MONTH,
    RANGE_WEEK,
    LedgerSummaryService,
)

WEEK_ANCHOR = "2026-12-12"  # 周六
WEEK_START = "2026-12-07"  # 周一
WEEK_END = "2026-12-13"  # 周日

LLM_VALUES = {
    "llm.base_url": "http://llm.local/v1",
    "llm.model": "test-model",
    "llm.timeout": 5,
    "llm.max_tokens": 512,
    "llm.api_key": "k",
}


class FakeLLM:
    response = Ok("## 汇总\n整体进展正常。\n")
    calls = []

    def __init__(self, config):
        self.config = config

    def chat(self, messages, max_tokens=None):
        FakeLLM.calls.append(messages)
        return FakeLLM.response


@pytest.fixture()
def env(tmp_path):
    conn = Database(tmp_path / "data" / "zheli.db").initialize()
    config = SimpleNamespace(data_dir=tmp_path / "data")
    config.get = lambda key, default=None: {}.get(key, default)
    ledgers = LedgerService(conn, config)
    service = LedgerSummaryService(conn, config, llm_factory=FakeLLM)
    FakeLLM.calls = []
    FakeLLM.response = Ok("## 汇总\n整体进展正常。\n")
    yield SimpleNamespace(
        conn=conn,
        config=config,
        ledgers=ledgers,
        service=service,
        root=tmp_path / "data",
    )
    conn.close()


@pytest.fixture()
def llm_env(env):
    env.config.get = lambda key, default=None: LLM_VALUES.get(key, default)
    return env


def add_ledger(env, date_text, content):
    template = env.ledgers.list_templates()[0]
    return env.ledgers.save_manual(date_text, content, template.id).value


# ---------- 区间解析 ----------


def test_week_range_is_monday_to_sunday(env):
    result = env.service.resolve_range(RANGE_WEEK, anchor=WEEK_ANCHOR)

    assert result.ok
    assert result.value == (WEEK_START, WEEK_END)


def test_week_range_defaults_to_current_week(env):
    start, end = env.service.resolve_range(RANGE_WEEK).value
    today = date.today()

    assert start == (today - timedelta(days=today.weekday())).strftime("%Y-%m-%d")
    assert (date.fromisoformat(end) - date.fromisoformat(start)).days == 6


def test_month_range_covers_whole_month(env):
    assert env.service.resolve_range(RANGE_MONTH, anchor="2026-12-12").value == (
        "2026-12-01",
        "2026-12-31",
    )
    assert env.service.resolve_range(RANGE_MONTH, anchor="2028-02-15").value == (
        "2028-02-01",
        "2028-02-29",
    )


def test_custom_range_accepts_valid_dates(env):
    result = env.service.resolve_range(
        RANGE_CUSTOM, start="2026-12-01", end="2026-12-05"
    )

    assert result.value == ("2026-12-01", "2026-12-05")


def test_custom_range_requires_both_dates(env):
    assert (
        env.service.resolve_range(RANGE_CUSTOM, start="2026-12-01").code
        == "RANGE_INVALID"
    )
    assert env.service.resolve_range(RANGE_CUSTOM).code == "RANGE_INVALID"


def test_custom_range_rejects_reversed_dates(env):
    result = env.service.resolve_range(
        RANGE_CUSTOM, start="2026-12-10", end="2026-12-01"
    )

    assert result.code == "RANGE_INVALID"
    assert result.message == "结束日期不能早于开始日期"


def test_invalid_anchor_is_rejected(env):
    assert env.service.resolve_range(RANGE_WEEK, anchor="2026-13-40").code == (
        "RANGE_INVALID"
    )


def test_unknown_range_kind_is_rejected(env):
    assert env.service.resolve_range("quarter").code == "RANGE_INVALID"


# ---------- TC-16.1 纯文本降级 ----------


def test_empty_range_creates_no_summary(env):
    # TC-16.3：范围内无台账 → 不生成空文件
    result = env.service.summarize(RANGE_WEEK, anchor=WEEK_ANCHOR)

    assert result.code == "NO_LEDGERS"
    assert result.message == "范围内无台账"
    assert not (env.root / "ledgers" / "summaries").exists()
    assert env.service.list_summaries() == []


def test_plain_text_groups_seven_day_blocks(env):
    # TC-16.1：未配置大模型时按日期先后输出 7 天（有台账的天）
    add_ledger(env, "2026-12-09", "周三内容")
    add_ledger(env, "2026-12-07", "周一内容")
    add_ledger(env, "2026-12-13", "周日内容")

    result = env.service.summarize(RANGE_WEEK, anchor=WEEK_ANCHOR)

    assert result.ok
    summary = result.value
    assert summary["source"] == "manual"
    assert summary["range_start"] == WEEK_START
    assert summary["range_end"] == WEEK_END
    assert summary["ledger_count"] == 3
    content = summary["content"]
    assert content.startswith("# 台账汇总 2026-12-07 ~ 2026-12-13")
    assert "共 3 天台账" in content
    positions = [content.index("## " + d) for d in ("2026-12-07", "2026-12-09", "2026-12-13")]
    assert positions == sorted(positions)
    assert "周一内容" in content and "周日内容" in content


def test_summary_file_is_written_next_to_ledgers(env):
    # TC-16.1：汇总落盘为 UTF-8 文本
    add_ledger(env, "2026-12-09", "周三内容")

    summary = env.service.summarize(RANGE_WEEK, anchor=WEEK_ANCHOR).value

    path = Path(summary["file_path"])
    assert path.parent == env.root / "ledgers" / "summaries"
    assert path.name.startswith("汇总-%s_%s-" % (WEEK_START, WEEK_END))
    assert path.suffix == ".md"
    assert path.read_text(encoding="utf-8") == summary["content"]


def test_summary_record_is_stored(env):
    add_ledger(env, "2026-12-09", "周三内容")

    summary = env.service.summarize(RANGE_WEEK, anchor=WEEK_ANCHOR).value

    rows = env.service.list_summaries()
    assert len(rows) == 1
    assert rows[0]["id"] == summary["id"]
    assert rows[0]["range_start"] == WEEK_START
    assert rows[0]["source"] == "manual"


def test_month_range_only_includes_its_ledgers(env):
    add_ledger(env, "2026-11-30", "上月末")
    add_ledger(env, "2026-12-02", "本月内容")
    add_ledger(env, "2027-01-02", "下月内容")

    summary = env.service.summarize(RANGE_MONTH, anchor="2026-12-12").value

    assert summary["ledger_count"] == 1
    assert "本月内容" in summary["content"]
    assert "上月末" not in summary["content"]
    assert "下月内容" not in summary["content"]


def test_custom_range_summary(env):
    add_ledger(env, "2026-12-01", "区间内")
    add_ledger(env, "2026-12-20", "区间外")

    summary = env.service.summarize(
        RANGE_CUSTOM, start="2026-12-01", end="2026-12-05"
    ).value

    assert summary["range_start"] == "2026-12-01"
    assert summary["range_end"] == "2026-12-05"
    assert summary["ledger_count"] == 1
    assert "区间内" in summary["content"]


def test_regenerate_keeps_previous_files(env):
    # FR-16：同一范围反复生成不覆盖历史文件
    add_ledger(env, "2026-12-09", "周三内容")

    first = env.service.summarize(RANGE_WEEK, anchor=WEEK_ANCHOR).value
    second = env.service.summarize(RANGE_WEEK, anchor=WEEK_ANCHOR).value

    assert first["file_path"] != second["file_path"]
    assert Path(first["file_path"]).is_file()
    assert Path(second["file_path"]).is_file()
    assert len(env.service.list_summaries()) == 2


# ---------- TC-16.2 大模型分析 ----------


def test_llm_summary_is_used_when_configured(llm_env):
    # TC-16.2
    add_ledger(llm_env, "2026-12-09", "周三内容")
    add_ledger(llm_env, "2026-12-10", "周四内容")

    summary = llm_env.service.summarize(RANGE_WEEK, anchor=WEEK_ANCHOR).value

    assert summary["source"] == "llm"
    assert summary["content"] == "## 汇总\n整体进展正常。\n"
    assert len(FakeLLM.calls) == 1
    system_prompt = FakeLLM.calls[0][0]["content"]
    user_prompt = FakeLLM.calls[0][1]["content"]
    assert "不得虚构" in system_prompt
    assert "不得新增结论" in system_prompt
    assert "2026-12-09" in user_prompt and "周三内容" in user_prompt
    assert "2026-12-10" in user_prompt and "周四内容" in user_prompt


def test_llm_failure_falls_back_to_plain_text(llm_env):
    # TC-16.2：大模型不可用时降级为纯文本
    add_ledger(llm_env, "2026-12-09", "周三内容")
    FakeLLM.response = Err("LLM_TIMEOUT", "连接超时（超过 5 秒）")

    summary = llm_env.service.summarize(RANGE_WEEK, anchor=WEEK_ANCHOR).value

    assert summary["source"] == "manual"
    assert summary["content"].startswith("# 台账汇总")
    assert "周三内容" in summary["content"]


def test_empty_llm_response_falls_back_to_plain_text(llm_env):
    add_ledger(llm_env, "2026-12-09", "周三内容")
    FakeLLM.response = Ok("   ")

    summary = llm_env.service.summarize(RANGE_WEEK, anchor=WEEK_ANCHOR).value

    assert summary["source"] == "manual"
    assert "周三内容" in summary["content"]


# ---------- 列表 ----------


def test_list_summaries_returns_newest_first(env):
    add_ledger(env, "2026-12-09", "内容")
    env.service.summarize(RANGE_WEEK, anchor=WEEK_ANCHOR)
    env.service.summarize(RANGE_MONTH, anchor=WEEK_ANCHOR)

    rows = env.service.list_summaries()

    assert len(rows) == 2
    assert rows[0]["id"] > rows[1]["id"]
