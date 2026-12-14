"""台账汇总对话框（FR-16）：周/月/自定义区间，LLM 或纯文本降级。"""

from PyQt5.QtCore import QDate
from PyQt5.QtWidgets import (
    QComboBox,
    QDateEdit,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from app.services.ledger_summary_service import (
    RANGE_CUSTOM,
    RANGE_MONTH,
    RANGE_WEEK,
    LedgerSummaryService,
)
from app.ui.worker import run_async

DATE_DISPLAY = "yyyy-MM-dd"


class LedgerSummaryDialog(QDialog):
    def __init__(self, context, parent=None):
        super().__init__(parent)
        self.setObjectName("ledgerSummaryDialog")
        self.setWindowTitle("台账汇总")
        self.resize(620, 520)
        self._service = LedgerSummaryService(context.conn, context.config)

        self.kind_combo = QComboBox()
        self.kind_combo.setObjectName("summaryRangeCombo")
        self.kind_combo.addItem("本周（周一~周日）", RANGE_WEEK)
        self.kind_combo.addItem("本月", RANGE_MONTH)
        self.kind_combo.addItem("自定义区间", RANGE_CUSTOM)
        self.kind_combo.currentIndexChanged.connect(self._on_kind_changed)

        self.anchor_edit = QDateEdit(QDate.currentDate())
        self.anchor_edit.setObjectName("summaryAnchorEdit")
        self.anchor_edit.setCalendarPopup(True)
        self.anchor_edit.setDisplayFormat(DATE_DISPLAY)

        interval = QDate.currentDate()
        self.start_edit = QDateEdit(interval.addDays(-6))
        self.start_edit.setObjectName("summaryStartEdit")
        self.start_edit.setCalendarPopup(True)
        self.start_edit.setDisplayFormat(DATE_DISPLAY)
        self.end_edit = QDateEdit(interval)
        self.end_edit.setObjectName("summaryEndEdit")
        self.end_edit.setCalendarPopup(True)
        self.end_edit.setDisplayFormat(DATE_DISPLAY)

        self.generate_button = QPushButton("生成汇总")
        self.generate_button.setObjectName("generateSummaryButton")
        self.generate_button.clicked.connect(self.generate_async)

        header = QHBoxLayout()
        header.addWidget(QLabel("范围"))
        header.addWidget(self.kind_combo)
        header.addWidget(QLabel("基准日"))
        header.addWidget(self.anchor_edit)
        header.addWidget(QLabel("起"))
        header.addWidget(self.start_edit)
        header.addWidget(QLabel("止"))
        header.addWidget(self.end_edit)
        header.addWidget(self.generate_button)

        self.status_label = QLabel("")
        self.status_label.setObjectName("summaryStatusLabel")
        self.status_label.setWordWrap(True)

        self.preview = QPlainTextEdit()
        self.preview.setObjectName("summaryPreview")
        self.preview.setReadOnly(True)
        self.preview.setPlaceholderText("汇总内容将显示在这里（同时保存为文本文件）")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)
        layout.addLayout(header)
        layout.addWidget(self.status_label)
        layout.addWidget(self.preview, 1)

        self._on_kind_changed()

    # ---------- 状态 ----------

    def selected_range(self):
        return {
            "kind": self.kind_combo.currentData(),
            "anchor": self.anchor_edit.date().toString(DATE_DISPLAY),
            "start": self.start_edit.date().toString(DATE_DISPLAY),
            "end": self.end_edit.date().toString(DATE_DISPLAY),
        }

    def _on_kind_changed(self, *_args):
        custom = self.kind_combo.currentData() == RANGE_CUSTOM
        self.anchor_edit.setEnabled(not custom)
        self.start_edit.setEnabled(custom)
        self.end_edit.setEnabled(custom)

    # ---------- 生成 ----------

    def generate(self):
        """同步生成：供测试与无等待场景使用；界面按钮走 generate_async。"""
        return self._apply_result(self._service.summarize(**self.selected_range()))

    def generate_async(self):
        """按钮入口：LLM 调用放后台线程，避免冻结界面。"""
        selection = self.selected_range()
        self.generate_button.setEnabled(False)
        self.status_label.setText("正在生成汇总（大模型处理中，请稍候）……")
        self._generate_signals = run_async(
            self,
            lambda: self._service.summarize(**selection),
            self._on_generate_done,
        )
        return None

    def _on_generate_done(self, result):
        self.generate_button.setEnabled(True)
        if isinstance(result, Exception):
            self.status_label.setText("汇总失败：%s" % result)
            return
        self._apply_result(result)

    def _apply_result(self, result):
        if not result.ok:
            self.status_label.setText("汇总失败：%s" % result.message)
            return result
        summary = result.value
        self.preview.setPlainText(summary["content"])
        source_text = "LLM 分析" if summary["source"] == "llm" else "纯文本汇总"
        self.status_label.setText(
            "%s（%d 天台账），已保存：%s"
            % (source_text, summary["ledger_count"], summary["file_path"])
        )
        return result
