"""台账汇总（FR-16）：周/月/自定义区间，LLM 分析或纯文本降级。"""

from datetime import datetime, timedelta
from pathlib import Path

from app.core.result import Err, Ok
from app.services.ledger_service import LedgerService
from app.services.llm_client import LLMClient, LLMConfig
from app.services.rules import parse_date

RANGE_WEEK = "week"
RANGE_MONTH = "month"
RANGE_CUSTOM = "custom"
STAMP_FORMAT = "%Y%m%d-%H%M%S"
SUMMARY_SYSTEM_PROMPT = (
    "你是银行测试团队的台账汇总助手。只能依据给定台账整理汇总，"
    "不得虚构、不得新增结论、不得引入台账之外的信息。"
    "输出一段 Markdown 文本，不要输出 JSON 或代码块标记。"
)


class LedgerSummaryService:
    def __init__(self, conn, config, llm_factory=None, ledger_service=None):
        self._conn = conn
        self._config = config
        self._llm_factory = llm_factory or LLMClient
        self._ledgers = ledger_service or LedgerService(conn, config)

    # ---------- 区间 ----------

    def resolve_range(self, kind, anchor=None, start=None, end=None):
        if anchor:
            anchor_date = parse_date(anchor)
            if anchor_date is None:
                return Err("RANGE_INVALID", "基准日期格式应为 YYYY-MM-DD")
        else:
            anchor_date = datetime.now().date()
        if kind == RANGE_WEEK:
            begin = anchor_date - timedelta(days=anchor_date.weekday())
            finish = begin + timedelta(days=6)
            return Ok((begin.strftime("%Y-%m-%d"), finish.strftime("%Y-%m-%d")))
        if kind == RANGE_MONTH:
            begin = anchor_date.replace(day=1)
            next_month = (begin + timedelta(days=32)).replace(day=1)
            finish = next_month - timedelta(days=1)
            return Ok((begin.strftime("%Y-%m-%d"), finish.strftime("%Y-%m-%d")))
        if kind == RANGE_CUSTOM:
            begin = parse_date(start) if start else None
            finish = parse_date(end) if end else None
            if begin is None or finish is None:
                return Err("RANGE_INVALID", "自定义区间需填写起止日期")
            if finish < begin:
                return Err("RANGE_INVALID", "结束日期不能早于开始日期")
            return Ok((begin.strftime("%Y-%m-%d"), finish.strftime("%Y-%m-%d")))
        return Err("RANGE_INVALID", "未知的汇总范围")

    # ---------- 生成 ----------

    def summarize(self, kind, anchor=None, start=None, end=None):
        resolved = self.resolve_range(kind, anchor=anchor, start=start, end=end)
        if not resolved.ok:
            return resolved
        range_start, range_end = resolved.value

        ledgers = self._ledgers.list_by_range(range_start, range_end)
        if not ledgers:
            return Err("NO_LEDGERS", "范围内无台账")

        target = self._call_llm(ledgers)
        source = "llm"
        if not target.ok:
            target = Ok(self._plain_text(range_start, range_end, ledgers))
            source = "manual"
        text = target.value

        file_path = self._write(range_start, range_end, text)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cursor = self._conn.execute(
            "INSERT INTO ledger_summary (range_start, range_end, file_path, source,"
            " generated_at) VALUES (?, ?, ?, ?, ?)",
            (range_start, range_end, str(file_path), source, now),
        )
        return Ok(
            {
                "id": cursor.lastrowid,
                "range_start": range_start,
                "range_end": range_end,
                "file_path": str(file_path),
                "source": source,
                "generated_at": now,
                "content": text,
                "ledger_count": len(ledgers),
            }
        )

    def list_summaries(self):
        rows = self._conn.execute(
            "SELECT * FROM ledger_summary ORDER BY generated_at DESC, id DESC"
        ).fetchall()
        return [dict(row) for row in rows]

    # ---------- 内部 ----------

    def _call_llm(self, ledgers):
        config = LLMConfig.from_app_config(self._config)
        if not config.is_configured():
            return Err("LLM_NOT_CONFIGURED", "未配置大模型，改用纯文本汇总")
        blocks = []
        for ledger in ledgers:
            blocks.append("【%s】\n%s" % (ledger.ledger_date, ledger.content))
        messages = [
            {"role": "system", "content": SUMMARY_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": "请汇总以下台账（按日期先后）：\n\n%s" % "\n\n".join(blocks),
            },
        ]
        result = self._llm_factory(config).chat(messages)
        if not result.ok:
            return result
        text = (result.value or "").strip()
        if not text:
            return Err("LLM_BAD_RESPONSE", "模型返回内容为空，改用纯文本汇总")
        return Ok(text + "\n")

    @staticmethod
    def _plain_text(range_start, range_end, ledgers):
        lines = [
            "# 台账汇总 %s ~ %s" % (range_start, range_end),
            "共 %d 天台账" % len(ledgers),
            "",
        ]
        for ledger in ledgers:
            lines.append("## %s" % ledger.ledger_date)
            lines.append(ledger.content.strip())
            lines.append("")
        return "\n".join(lines).rstrip() + "\n"

    def _write(self, range_start, range_end, text):
        folder = Path(self._config.data_dir) / "ledgers" / "summaries"
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime(STAMP_FORMAT)
        stem = "汇总-%s_%s-%s" % (range_start, range_end, stamp)
        file_path = folder / (stem + ".md")
        index = 2
        while file_path.exists():
            file_path = folder / ("%s-%d.md" % (stem, index))
            index += 1
        file_path.write_text(text, encoding="utf-8")
        return file_path
