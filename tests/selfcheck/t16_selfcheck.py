"""T-16 自测：台账模板与台账汇总（FR-16 / FR-17，TC-16.1~TC-16.3、TC-17.1、TC-17.2）。"""

import json
import os
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ZHELI_CONFIG", None)
os.environ.pop("ZHELI_DATA_DIR", None)

from PyQt5.QtCore import QDate
from PyQt5.QtWidgets import QApplication

from app.bootstrap import bootstrap
from app.core.result import Ok
from app.services.file_service import FileService
from app.services.ledger_service import LedgerService
from app.services.ledger_summary_service import (
    RANGE_CUSTOM,
    RANGE_MONTH,
    RANGE_WEEK,
    LedgerSummaryService,
)
from app.ui.ledger_summary_dialog import LedgerSummaryDialog
from app.ui.ledger_view import LedgerView
from app.ui.settings_dialog import TemplateSettingsTab

failures = []
WEEK_ANCHOR = "2026-12-12"
EDITED_MANAGER = "## 测试经理小结\n## 团队进展\n## 风险与阻塞\n## 明日安排\n"


class FakeLLM:
    response = Ok("## 汇总\n整体进展正常。\n")

    def __init__(self, config):
        self.config = config

    def chat(self, messages, max_tokens=None):
        return FakeLLM.response


def check(title, condition, detail=""):
    if condition:
        print("[PASS] %s" % title)
    else:
        print("[FAIL] %s %s" % (title, detail))
        failures.append(title)


def template_by_name(service, name):
    return [t for t in service.list_templates() if t.name == name][0]


def use_llm(context, enabled):
    """切换大模型配置：仅影响是否走 LLM 分支，不发起真实网络请求。"""
    context.config.set("llm.base_url", "http://llm.local/v1" if enabled else "")
    context.config.set("llm.model", "test-model" if enabled else "")
    context.config.set("llm.timeout", 5)
    context.config.set("llm.max_tokens", 512)
    context.config.save()


def main():
    workspace = Path(tempfile.mkdtemp(prefix="zheli-t16-"))
    os.environ["ZHELI_DATA_DIR"] = str(workspace / "data")
    context = bootstrap(workspace / "config.local.json")
    app = QApplication.instance() or QApplication([])
    data_dir = Path(context.config.data_dir)
    ledgers = LedgerService(context.conn, context.config)
    executor = template_by_name(ledgers, "测试执行人员")

    for date_text, text in (
        ("2026-12-07", "周一：执行冒烟 12 条"),
        ("2026-12-09", "周三：回归 20 条，6 条失败"),
        ("2026-12-13", "周日：复测全部通过"),
        ("2026-12-20", "区间外：与本周无关"),
    ):
        ledgers.save_manual(date_text, text, executor.id)

    summary_service = LedgerSummaryService(context.conn, context.config)

    # ---------- TC-16.1 周汇总与纯文本降级 ----------
    check(
        "本周范围取周一至周日",
        summary_service.resolve_range(RANGE_WEEK, anchor=WEEK_ANCHOR).value
        == ("2026-12-07", "2026-12-13"),
        str(summary_service.resolve_range(RANGE_WEEK, anchor=WEEK_ANCHOR).value),
    )
    check(
        "本月范围覆盖整月",
        summary_service.resolve_range(RANGE_MONTH, anchor=WEEK_ANCHOR).value
        == ("2026-12-01", "2026-12-31"),
    )
    check(
        "自定义区间需填起止且顺序正确",
        summary_service.resolve_range(RANGE_CUSTOM).code == "RANGE_INVALID"
        and summary_service.resolve_range(
            RANGE_CUSTOM, start="2026-12-10", end="2026-12-01"
        ).code
        == "RANGE_INVALID",
    )

    week_result = summary_service.summarize(RANGE_WEEK, anchor=WEEK_ANCHOR)
    check("未配置大模型仍可生成周汇总", week_result.ok, str(week_result))
    week = week_result.value
    check("汇总来源降级为纯文本", week["source"] == "manual", week["source"])
    check("周汇总只含本周三天", week["ledger_count"] == 3, str(week["ledger_count"]))
    check(
        "汇总按日期先后排列",
        week["content"].index("## 2026-12-07")
        < week["content"].index("## 2026-12-09")
        < week["content"].index("## 2026-12-13"),
    )
    check("区间外台账未混入", "区间外" not in week["content"])
    week_path = Path(week["file_path"])
    check(
        "汇总按范围命名并落盘",
        week_path.parent == data_dir / "ledgers" / "summaries"
        and week_path.name.startswith("汇总-2026-12-07_2026-12-13-")
        and week_path.read_text(encoding="utf-8") == week["content"],
        str(week_path),
    )
    check(
        "汇总记录入库",
        len(summary_service.list_summaries()) == 1
        and summary_service.list_summaries()[0]["range_start"] == "2026-12-07",
    )

    month = summary_service.summarize(RANGE_MONTH, anchor=WEEK_ANCHOR).value
    check("月汇总含当月全部台账", month["ledger_count"] == 4, str(month["ledger_count"]))
    custom = summary_service.summarize(
        RANGE_CUSTOM, start="2026-12-07", end="2026-12-09"
    ).value
    check("自定义区间按起止筛选", custom["ledger_count"] == 2, str(custom["ledger_count"]))

    again = summary_service.summarize(RANGE_WEEK, anchor=WEEK_ANCHOR).value
    check(
        "同范围重复生成不覆盖历史文件",
        again["file_path"] != week["file_path"]
        and week_path.is_file()
        and Path(again["file_path"]).is_file(),
        "%s / %s" % (week["file_path"], again["file_path"]),
    )

    # ---------- TC-16.3 空区间 ----------
    empty = summary_service.summarize(
        RANGE_CUSTOM, start="2026-11-01", end="2026-11-02"
    )
    check(
        "空区间提示范围内无台账",
        (not empty.ok) and empty.code == "NO_LEDGERS",
        str(empty),
    )
    check("空区间不生成汇总文件", len(list((data_dir / "ledgers" / "summaries").glob("汇总-2026-11-01*"))) == 0)

    # ---------- TC-16.2 大模型分析 ----------
    use_llm(context, True)
    llm_service = LedgerSummaryService(
        context.conn, context.config, llm_factory=FakeLLM
    )
    llm_result = llm_service.summarize(RANGE_WEEK, anchor=WEEK_ANCHOR)
    check("配置大模型时输出 LLM 汇总", llm_result.ok and llm_result.value["source"] == "llm")
    check(
        "LLM 内容原样落盘",
        Path(llm_result.value["file_path"]).read_text(encoding="utf-8")
        == llm_result.value["content"],
    )
    FakeLLM.response = Ok("   ")
    fallback = llm_service.summarize(RANGE_WEEK, anchor=WEEK_ANCHOR).value
    check("模型空返回时降级纯文本", fallback["source"] == "manual", fallback["source"])
    FakeLLM.response = Ok("## 汇总\n整体进展正常。\n")
    use_llm(context, False)

    # ---------- 界面：台账页汇总入口 ----------
    view = LedgerView(context)
    check(
        "台账页提供台账汇总入口",
        view.summary_button.text() == "台账汇总" and not view.summary_button.isHidden(),
    )
    dialog = LedgerSummaryDialog(context)
    dialog.kind_combo.setCurrentIndex(dialog.kind_combo.findData(RANGE_WEEK))
    dialog.anchor_edit.setDate(QDate(2026, 12, 12))
    ui_result = dialog.generate()
    check("汇总对话框生成成功", ui_result.ok, str(ui_result))
    check(
        "对话框提示纯文本汇总与保存路径",
        "纯文本汇总（3 天台账），已保存：" in dialog.status_label.text(),
        dialog.status_label.text(),
    )
    check("预览区显示汇总内容", "台账汇总 2026-12-07 ~ 2026-12-13" in dialog.preview.toPlainText())
    dialog.close()
    view.close()

    # ---------- TC-17.1 模板可编辑持久化 ----------
    tab = TemplateSettingsTab(context)
    check("模板页列出四种内置模板", tab.template_combo.count() == 4, str(tab.template_combo.count()))
    manager = template_by_name(ledgers, "测试经理")
    tab.template_combo.setCurrentIndex(tab.template_combo.findData(manager.id))
    check("切换模板回显正文", "## 团队进展" in tab.editor.toPlainText())
    tab.editor.setPlainText(EDITED_MANAGER)
    save_result = tab.save()
    check("模板保存成功", save_result.ok, str(save_result))
    check(
        "模板保存后提示",
        tab.status_label.text() == "已保存模板：测试经理",
        tab.status_label.text(),
    )
    check(
        "模板改动持久化",
        LedgerService(context.conn, context.config).get_template(manager.id).content
        == EDITED_MANAGER.strip(),
    )

    tab.editor.setPlainText("")
    empty_save = tab.save()
    check(
        "空模板保存被拒绝",
        (not empty_save.ok) and empty_save.code == "TEMPLATE_EMPTY",
        str(empty_save),
    )
    tab.editor.setPlainText("没有小节")
    no_section = tab.save()
    check("无小节模板被拒绝", (not no_section.ok) and no_section.code == "TEMPLATE_EMPTY")
    tab.template_combo.setCurrentIndex(tab.template_combo.findData(manager.id))
    tab.close()

    # ---------- TC-17.2 模板改动影响生成结构 ----------
    check(
        "手动录入预填结构随模板变化",
        "## 测试经理小结"
        in ledgers.template_draft("2026-12-21", manager.id),
    )
    upload_dir = workspace / "incoming"
    upload_dir.mkdir(exist_ok=True)
    upload_path = upload_dir / "a.txt"
    upload_path.write_text("回归执行 20 条", encoding="utf-8")
    FileService(context.conn, context.config).upload(
        "2026-12-21", "材料", [str(upload_path)]
    )
    FakeLLM.response = Ok(
        json.dumps(
            {
                "summary": "完成回归",
                "sections": [
                    {"title": "测试经理小结", "items": ["执行 20 条"]},
                    {"title": "团队进展", "items": []},
                    {"title": "风险与阻塞", "items": []},
                    {"title": "明日安排", "items": []},
                ],
            },
            ensure_ascii=False,
        )
    )
    generate_service = LedgerService(context.conn, context.config, llm_factory=FakeLLM)
    use_llm(context, True)
    generated = generate_service.generate_llm("2026-12-21", manager.id)
    check("按改后模板生成台账", generated.ok, str(generated))
    check(
        "生成结构与改后模板一致",
        generated.ok
        and "测试经理小结（1 条）" in generated.value.content
        and generated.value.counts().get("测试经理小结") == 1,
    )

    context.close()

    print("")
    if failures:
        print("T-16 自测失败 %d 项：%s" % (len(failures), "、".join(failures)))
        return 1
    print("T-16 自测全部通过")
    del app
    return 0


if __name__ == "__main__":
    sys.exit(main())
