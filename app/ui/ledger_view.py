"""台账页：选择日期与模板生成台账、预览结果（FR-12；手动录入由 T-13 扩展）。"""

from PyQt5.QtCore import QDate
from PyQt5.QtWidgets import (
    QComboBox,
    QDateEdit,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.services.ledger_service import LedgerService

DATE_DISPLAY = "yyyy-MM-dd"


class LedgerView(QWidget):
    def __init__(self, context, parent=None):
        super().__init__(parent)
        self.setObjectName("ledgerView")
        self._context = context
        self._service = LedgerService(context.conn, context.config)

        self.date_edit = QDateEdit(QDate.currentDate())
        self.date_edit.setObjectName("ledgerDateEdit")
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat(DATE_DISPLAY)
        self.date_edit.dateChanged.connect(self.reload)

        self.template_combo = QComboBox()
        self.template_combo.setObjectName("ledgerTemplateCombo")
        for template in self._service.list_templates():
            self.template_combo.addItem(template.name, template.id)

        self.generate_button = QPushButton("生成台账")
        self.generate_button.setObjectName("generateLedgerButton")
        self.generate_button.clicked.connect(self.generate)

        self.reload_button = QPushButton("刷新")
        self.reload_button.clicked.connect(self.reload)

        header = QHBoxLayout()
        header.addWidget(QLabel("日期"))
        header.addWidget(self.date_edit)
        header.addSpacing(8)
        header.addWidget(QLabel("模板"))
        header.addWidget(self.template_combo, 1)
        header.addWidget(self.generate_button)
        header.addWidget(self.reload_button)

        self.status_label = QLabel("")
        self.status_label.setObjectName("ledgerStatusLabel")
        self.status_label.setWordWrap(True)

        self.preview = QPlainTextEdit()
        self.preview.setObjectName("ledgerPreview")
        self.preview.setReadOnly(True)
        self.preview.setPlaceholderText("当日台账内容将显示在这里")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addLayout(header)
        layout.addWidget(self.status_label)
        layout.addWidget(self.preview)

        self.reload()

    # ---------- 状态 ----------

    def selected_date(self):
        return self.date_edit.date().toString(DATE_DISPLAY)

    def selected_template_id(self):
        return self.template_combo.currentData()

    def reload(self):
        ledger = self._service.get(self.selected_date())
        if ledger is None:
            self.preview.setPlainText("")
            self.status_label.setText("当日尚无台账")
            return None
        self.preview.setPlainText(ledger.content)
        source_text = "LLM 生成" if ledger.source == "llm" else "手动录入"
        self.status_label.setText(
            "来源：%s，最近更新：%s" % (source_text, ledger.updated_at)
        )
        return ledger

    # ---------- 生成 ----------

    def generate(self):
        date_text = self.selected_date()
        existing = self._service.get(date_text)
        if existing is not None and not self._confirm_overwrite(existing):
            self.status_label.setText("已取消生成，保留原有台账")
            return None

        result = self._service.generate_llm(date_text, self.selected_template_id())
        if not result.ok:
            self.status_label.setText("生成失败：%s" % result.message)
            return result
        self.preview.setPlainText(result.value.content)
        counts = result.value.counts()
        self.status_label.setText(
            "生成成功（%s），条目统计：%s"
            % (
                "LLM",
                "、".join("%s %d 条" % (title, count) for title, count in counts.items())
                or "无",
            )
        )
        return result

    def _confirm_overwrite(self, ledger):
        source_text = "LLM 生成" if ledger.source == "llm" else "手动录入"
        answer = QMessageBox.question(
            self,
            "台账已存在",
            "当日已有台账（来源：%s），确认覆盖？" % source_text,
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        return answer == QMessageBox.Yes
