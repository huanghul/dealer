"""台账（FR-12）：当日文件 → LLM 整理 → 结构校验 → UTF-8 台账落盘。"""

import json
import re
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree

from app.core.result import Err, Ok
from app.services.llm_client import LLMClient, LLMConfig
from app.services.rules import parse_date

TEXT_EXTENSIONS = (".txt", ".md", ".log", ".csv", ".json")
DOC_EXTENSIONS = (".docx", ".xlsx")
EXTRACT_LIMIT = 100 * 1024
# 单个 Office 文件解压后的总字节上限，防止 zip bomb 耗尽内存
ZIP_UNPACK_LIMIT = 64 * 1024 * 1024
# 送入大模型的文件内容总字节上限（可在 config.local.json 用 ledger.prompt_total_limit 覆盖）
DEFAULT_PROMPT_TOTAL_LIMIT = 512 * 1024
SYSTEM_PROMPT = (
    "你是银行测试团队的台账整理助手。只能整理用户提供的文件内容，"
    "不得虚构、不得新增结论、不得补充文件中没有的信息；"
    "内容不足的条目留空即可。必须只输出 JSON，不要输出解释或代码块标记。"
)
FORMAT_HINT = (
    "输出 JSON 结构："
    '{"summary": "一段概述", "sections": [{"title": "小节标题", "items": ["条目"]}]}；'
    "sections 的 title 必须且只能使用给定小节标题，items 每项为一句话。"
)
CODE_FENCE = re.compile(r"^```[a-zA-Z]*\s*|\s*```$", re.MULTILINE)

BUILTIN_TEMPLATES = (
    (
        "测试执行人员",
        "## 今日完成\n## 遇到的问题\n## 明日计划\n## 需协调事项\n",
    ),
    (
        "测试经理",
        "## 今日完成\n## 团队进展\n## 风险与阻塞\n## 明日安排\n",
    ),
    (
        "测试组长",
        "## 用例执行\n## 缺陷情况\n## 人员安排\n## 风险\n",
    ),
    (
        "主管",
        "## 重点项目进展\n## 关键风险\n## 资源需求\n## 决策事项\n",
    ),
)


@dataclass
class LedgerTemplate:
    id: int
    name: str
    content: str

    def section_titles(self):
        titles = []
        for line in self.content.splitlines():
            text = line.strip()
            if text.startswith("##"):
                titles.append(text.lstrip("#").strip())
        return titles


@dataclass
class LedgerView:
    id: int
    ledger_date: str
    file_path: str
    source: str
    template_id: int
    generated_at: str
    updated_at: str
    content: str = ""

    def counts(self):
        """从 Markdown 各小节标题中解析“（N 条）”的计数。"""
        result = {}
        for line in self.content.splitlines():
            match = re.match(r"^## (.+?)（(\d+) 条）$", line.strip())
            if match:
                result[match.group(1)] = int(match.group(2))
        return result


class LedgerService:
    def __init__(self, conn, config, llm_factory=None):
        self._conn = conn
        self._config = config
        self._llm_factory = llm_factory or LLMClient

    # ---------- 模板 ----------

    def ensure_templates(self):
        for name, content in BUILTIN_TEMPLATES:
            row = self._conn.execute(
                "SELECT id FROM ledger_template WHERE name = ?", (name,)
            ).fetchone()
            if row is None:
                self._conn.execute(
                    "INSERT INTO ledger_template (name, content, is_builtin, updated_at)"
                    " VALUES (?, ?, 1, ?)",
                    (name, content, self._now()),
                )

    def list_templates(self):
        self.ensure_templates()
        rows = self._conn.execute(
            "SELECT id, name, content FROM ledger_template ORDER BY id"
        ).fetchall()
        return [
            LedgerTemplate(id=row["id"], name=row["name"], content=row["content"])
            for row in rows
        ]

    def get_template(self, template_id):
        row = self._conn.execute(
            "SELECT id, name, content FROM ledger_template WHERE id = ?", (template_id,)
        ).fetchone()
        if row is None:
            return None
        return LedgerTemplate(id=row["id"], name=row["name"], content=row["content"])

    def update_template(self, template_id, content):
        """编辑模板正文（FR-17），空内容或缺少小节则拒绝。"""
        text = (content or "").strip()
        if not text:
            return Err("TEMPLATE_EMPTY", "模板内容不能为空")
        template = self.get_template(template_id)
        if template is None:
            return Err("TEMPLATE_NOT_FOUND", "台账模板不存在")
        candidate = LedgerTemplate(id=template.id, name=template.name, content=text)
        if not candidate.section_titles():
            return Err("TEMPLATE_EMPTY", "模板至少需要一个以 ## 开头的小节")
        self._conn.execute(
            "UPDATE ledger_template SET content = ?, updated_at = ? WHERE id = ?",
            (text, self._now(), template_id),
        )
        return Ok(candidate)

    # ---------- 查询 ----------

    def get(self, date_text):
        row = self._conn.execute(
            "SELECT * FROM ledger WHERE ledger_date = ?", (date_text,)
        ).fetchone()
        if row is None:
            return None
        return self._to_view(row)

    def list_by_range(self, range_start, range_end):
        rows = self._conn.execute(
            "SELECT * FROM ledger WHERE ledger_date BETWEEN ? AND ?"
            " ORDER BY ledger_date",
            (range_start, range_end),
        ).fetchall()
        return [self._to_view(row) for row in rows]

    # ---------- 生成 ----------

    def generate_llm(self, date_text, template_id):
        if parse_date(date_text) is None:
            return Err("DATE_INVALID", "日期格式应为 YYYY-MM-DD")
        template = self.get_template(template_id)
        if template is None:
            return Err("TEMPLATE_NOT_FOUND", "台账模板不存在")
        titles = template.section_titles()
        if not titles:
            return Err("TEMPLATE_EMPTY", "模板未定义小节")

        extracted, unparsed = self.extract_files(date_text)
        if not extracted:
            return Err(
                "NO_PARSABLE_FILES",
                "当日没有可解析的文件内容，未生成台账",
            )

        config = LLMConfig.from_app_config(self._config)
        if not config.is_configured():
            return Err("LLM_NOT_CONFIGURED", "未配置大模型，请改用手动录入")
        client = self._llm_factory(config)
        messages = self._build_messages(template, titles, extracted)
        response = client.chat(messages)
        if not response.ok:
            return response

        parsed = self._parse_response(response.value, titles)
        if not parsed.ok:
            return parsed
        summary, sections = parsed.value
        content = self._render(date_text, template, summary, sections, unparsed)
        return self._save(date_text, content, "llm", template_id)

    # ---------- 手动录入（FR-13） ----------

    def save_manual(self, date_text, content, template_id=None):
        if parse_date(date_text) is None:
            return Err("DATE_INVALID", "日期格式应为 YYYY-MM-DD")
        text = (content or "").strip()
        if not text:
            return Err("CONTENT_REQUIRED", "台账内容不能为空")
        return self._save(date_text, text + "\n", "manual", template_id)

    def template_draft(self, date_text, template_id):
        """手动录入的预填结构（沿用所选模板小节）。"""
        template = self.get_template(template_id)
        titles = template.section_titles() if template else []
        lines = ["# 台账 %s" % date_text]
        if template is not None:
            lines.append("模板：%s" % template.name)
        lines.extend(["", "> ", ""])
        for title in titles:
            lines.extend(["## %s" % title, "- ", ""])
        return "\n".join(lines).rstrip() + "\n"

    # ---------- 文件提取 ----------

    def extract_files(self, date_text):
        rows = self._conn.execute(
            "SELECT original_name, stored_path FROM file_record"
            " WHERE upload_date = ? ORDER BY dir_name, original_name, id",
            (date_text,),
        ).fetchall()
        budget = self._prompt_total_limit()
        extracted = []
        unparsed = []
        for row in rows:
            path = Path(row["stored_path"])
            name = row["original_name"]
            text = self._read_text(path)
            if text is None:
                unparsed.append(name)
                continue
            if budget <= 0:
                unparsed.append("%s（超出内容总量上限，未送入模型）" % name)
                continue
            if len(text) > budget:
                text = text[:budget] + "\n（当日文件内容总量超限，已截断）"
            budget -= len(text)
            extracted.append((name, text))
        return extracted, unparsed

    def _prompt_total_limit(self):
        try:
            value = int(
                self._config.get("ledger.prompt_total_limit", DEFAULT_PROMPT_TOTAL_LIMIT)
            )
        except (TypeError, ValueError):
            return DEFAULT_PROMPT_TOTAL_LIMIT
        return value if value > 0 else DEFAULT_PROMPT_TOTAL_LIMIT

    def _read_text(self, path):
        if not path.is_file():
            return None
        suffix = path.suffix.lower()
        if suffix in TEXT_EXTENSIONS:
            return self._limit(path.read_text(encoding="utf-8", errors="replace"))
        if suffix == ".docx":
            return self._limit(self._read_docx(path))
        if suffix == ".xlsx":
            return self._limit(self._read_xlsx(path))
        return None

    @staticmethod
    def _limit(text):
        text = text or ""
        if len(text) > EXTRACT_LIMIT:
            return text[:EXTRACT_LIMIT] + "\n（内容超过 100KB，已截断）"
        return text

    def _read_docx(self, path):
        try:
            with zipfile.ZipFile(str(path)) as archive:
                if _zip_uncompressed_size(archive) > ZIP_UNPACK_LIMIT:
                    return ""
                xml = archive.read("word/document.xml").decode("utf-8", "replace")
        except (KeyError, zipfile.BadZipFile, OSError):
            return ""
        try:
            root = ElementTree.fromstring(xml)
        except ElementTree.ParseError:
            return ""
        parts = [
            node.text or ""
            for node in root.iter()
            if node.tag.endswith("}t")
        ]
        return "\n".join(part for part in parts if part)

    def _read_xlsx(self, path):
        try:
            with zipfile.ZipFile(str(path)) as archive:
                if _zip_uncompressed_size(archive) > ZIP_UNPACK_LIMIT:
                    return ""
                names = archive.namelist()
                texts = []
                if "xl/sharedStrings.xml" in names:
                    xml = archive.read("xl/sharedStrings.xml").decode(
                        "utf-8", "replace"
                    )
                    root = ElementTree.fromstring(xml)
                    texts.extend(
                        node.text or "" for node in root.iter() if node.tag.endswith("}t")
                    )
                for name in sorted(n for n in names if n.startswith("xl/worksheets/")):
                    xml = archive.read(name).decode("utf-8", "replace")
                    root = ElementTree.fromstring(xml)
                    for node in root.iter():
                        if node.tag.endswith("}is"):
                            texts.extend(
                                child.text or ""
                                for child in node.iter()
                                if child.tag.endswith("}t")
                            )
                        elif node.tag.endswith("}c") and node.get("t") != "s":
                            # 非共享字符串单元格：取数值/日期等原始值，避免数字内容丢失
                            texts.extend(
                                child.text or ""
                                for child in node
                                if child.tag.endswith("}v")
                            )
        except (zipfile.BadZipFile, OSError, ElementTree.ParseError):
            return ""
        return "\n".join(text for text in texts if text)

    # ---------- prompt ----------

    def _build_messages(self, template, titles, extracted):
        file_blocks = []
        for name, text in extracted:
            file_blocks.append("【%s】\n%s" % (name, text))
        user_prompt = "\n\n".join(
            [
                "台账模板：%s" % template.name,
                "小节标题（只能使用这些标题）：%s" % "、".join(titles),
                FORMAT_HINT,
                "以下是当日上传的文件内容：",
                "\n\n".join(file_blocks),
            ]
        )
        return [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ]

    # ---------- 解析 ----------

    def _parse_response(self, raw, titles):
        text = CODE_FENCE.sub("", raw or "").strip()
        try:
            data = json.loads(text)
        except ValueError:
            return Err("LEDGER_FORMAT_ERROR", "模型返回内容不是合法 JSON，未生成台账")
        if not isinstance(data, dict):
            return Err("LEDGER_FORMAT_ERROR", "模型返回结构不符，未生成台账")

        summary = data.get("summary")
        sections = data.get("sections")
        if not isinstance(summary, str) or not isinstance(sections, list) or not sections:
            return Err("LEDGER_FORMAT_ERROR", "模型返回结构不符，未生成台账")

        cleaned = []
        for section in sections:
            if not isinstance(section, dict):
                return Err("LEDGER_FORMAT_ERROR", "模型返回结构不符，未生成台账")
            title = section.get("title")
            items = section.get("items")
            if not isinstance(title, str) or not isinstance(items, list):
                return Err("LEDGER_FORMAT_ERROR", "模型返回结构不符，未生成台账")
            if title.strip() not in titles:
                return Err(
                    "LEDGER_FORMAT_ERROR",
                    "模型返回结构与模板小节不一致：%s" % title.strip(),
                )
            cleaned.append(
                (title.strip(), [str(item).strip() for item in items if str(item).strip()])
            )
        if not cleaned:
            return Err("LEDGER_FORMAT_ERROR", "模型返回结构不符，未生成台账")
        return Ok((summary.strip(), cleaned))

    # ---------- 落盘 ----------

    def _render(self, date_text, template, summary, sections, unparsed):
        lines = [
            "# 台账 %s" % date_text,
            "模板：%s" % template.name,
            "",
            "> %s" % (summary or "（无概述）"),
            "",
        ]
        for title, items in sections:
            lines.append("## %s（%d 条）" % (title, len(items)))
            if items:
                lines.extend("- %s" % item for item in items)
            else:
                lines.append("- （无）")
            lines.append("")
        if unparsed:
            lines.append("## 未解析文件")
            lines.extend("- %s" % name for name in unparsed)
            lines.append("")
        return "\n".join(lines).rstrip() + "\n"

    def _save(self, date_text, content, source, template_id):
        ledger_dir = Path(self._config.data_dir) / "ledgers"
        ledger_dir.mkdir(parents=True, exist_ok=True)
        file_path = ledger_dir / ("%s.md" % date_text)
        file_path.write_text(content, encoding="utf-8")

        now = self._now()
        existing = self.get(date_text)
        if existing is None:
            self._conn.execute(
                "INSERT INTO ledger (ledger_date, file_path, source, template_id,"
                " generated_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                (date_text, str(file_path), source, template_id, now, now),
            )
        else:
            self._conn.execute(
                "UPDATE ledger SET file_path = ?, source = ?, template_id = ?,"
                " generated_at = ?, updated_at = ? WHERE ledger_date = ?",
                (str(file_path), source, template_id, now, now, date_text),
            )
        return Ok(self.get(date_text))

    # ---------- 内部 ----------

    def _to_view(self, row):
        content = ""
        path = Path(row["file_path"])
        if path.is_file():
            content = path.read_text(encoding="utf-8", errors="replace")
        return LedgerView(
            id=row["id"],
            ledger_date=row["ledger_date"],
            file_path=row["file_path"],
            source=row["source"],
            template_id=row["template_id"],
            generated_at=row["generated_at"],
            updated_at=row["updated_at"],
            content=content,
        )

    @staticmethod
    def _now():
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _zip_uncompressed_size(archive):
    """zip 内全部成员解压后的总字节数。"""
    return sum(info.file_size for info in archive.infolist())
