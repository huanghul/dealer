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
from app.ui.worker import run_async

DATE_DISPLAY = "yyyy-MM-dd"


class LedgerView(QWidget):
    def __init__(self, context, parent=None):
        super().__init__(parent)
        self.setObjectName("ledgerView")
        self._context = context
        self._service = LedgerService(context.conn, context.config)
        self._manual_mode = False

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
        self.generate_button.clicked.connect(self.generate_async)

        self.manual_button = QPushButton("手动录入")
        self.manual_button.setObjectName("manualLedgerButton")
        self.manual_button.clicked.connect(self.start_manual)

        self.summary_button = QPushButton("台账汇总")
        self.summary_button.setObjectName("summaryLedgerButton")
        self.summary_button.clicked.connect(self.open_summary)

        self.save_manual_button = QPushButton("保存台账")
        self.save_manual_button.setObjectName("saveManualLedgerButton")
        self.save_manual_button.clicked.connect(self.save_manual)
        self.save_manual_button.setVisible(False)

        self.cancel_manual_button = QPushButton("取消")
        self.cancel_manual_button.setObjectName("cancelManualLedgerButton")
        self.cancel_manual_button.clicked.connect(self.cancel_manual)
        self.cancel_manual_button.setVisible(False)

        self.reload_button = QPushButton("刷新")
        self.reload_button.clicked.connect(self.reload)

        header = QHBoxLayout()
        header.addWidget(QLabel("日期"))
        header.addWidget(self.date_edit)
        header.addSpacing(8)
        header.addWidget(QLabel("模板"))
        header.addWidget(self.template_combo, 1)
        header.addWidget(self.generate_button)
        header.addWidget(self.manual_button)
        header.addWidget(self.summary_button)
        header.addWidget(self.save_manual_button)
        header.addWidget(self.cancel_manual_button)
        header.addWidget(self.reload_button)

        self.status_label = QLabel("")
        self.status_label.setObjectName("ledgerStatusLabel")
        self.status_label.setWordWrap(True)

        self.preview = QPlainTextEdit()
        self.preview.setObjectName("ledgerPreview")
        self.preview.setReadOnly(True)
        self.preview.setPlaceholderText("当日台账内容将显示在这里")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)
        layout.addLayout(header)
        layout.addWidget(self.status_label)
        layout.addWidget(self.preview, 1)

        self.reload()

    # ---------- 状态 ----------

    def selected_date(self):
        return self.date_edit.date().toString(DATE_DISPLAY)

    def selected_template_id(self):
        return self.template_combo.currentData()

    def reload(self):
        self._set_manual_mode(False)
        self._sync_templates()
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

    def _sync_templates(self):
        current = self.template_combo.currentData()
        self.template_combo.blockSignals(True)
        self.template_combo.clear()
        for template in self._service.list_templates():
            self.template_combo.addItem(template.name, template.id)
        self.template_combo.blockSignals(False)
        index = self.template_combo.findData(current)
        if index >= 0:
            self.template_combo.setCurrentIndex(index)

    def open_summary(self):
        from app.ui.ledger_summary_dialog import LedgerSummaryDialog

        dialog = LedgerSummaryDialog(self._context, self)
        dialog.exec_()
        return dialog

    # ---------- 生成 ----------

    def generate(self):
        """同步生成：供测试与无等待场景使用；界面按钮走 generate_async。"""
        prepared = self._prepare_generate()
        if prepared is None:
            return None
        date_text, template_id = prepared
        result = self._service.generate_llm(date_text, template_id)
        return self._apply_generate_result(result)

    def generate_async(self):
        """按钮入口：LLM 调用放后台线程，期间禁用按钮并提示，避免冻结界面。"""
        prepared = self._prepare_generate()
        if prepared is None:
            return None
        date_text, template_id = prepared
        self.generate_button.setEnabled(False)
        self.status_label.setText("正在生成台账（大模型处理中，请稍候）……")
        self._generate_signals = run_async(
            self,
            lambda: self._service.generate_llm(date_text, template_id),
            self._on_generate_done,
        )
        return None

    def _prepare_generate(self):
        date_text = self.selected_date()
        existing = self._service.get(date_text)
        if existing is not None and not self._confirm_overwrite(existing):
            self.status_label.setText("已取消生成，保留原有台账")
            return None
        return date_text, self.selected_template_id()

    def _on_generate_done(self, result):
        self.generate_button.setEnabled(True)
        if isinstance(result, Exception):
            self.status_label.setText("生成失败：%s" % result)
            return
        self._apply_generate_result(result)

    def _apply_generate_result(self, result):
        if not result.ok:
            message = "生成失败：%s" % result.message
            if result.code.startswith("LLM_") or result.code == "NO_PARSABLE_FILES":
                message += "；可点击“手动录入”改用人工编辑"
            self.status_label.setText(message)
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

    # ---------- 手动录入与降级（FR-13） ----------

    def _set_manual_mode(self, enabled):
        self._manual_mode = enabled
        self.preview.setReadOnly(not enabled)
        self.manual_button.setVisible(not enabled)
        self.save_manual_button.setVisible(enabled)
        self.cancel_manual_button.setVisible(enabled)
        self.generate_button.setEnabled(not enabled)
        self.template_combo.setEnabled(not enabled)

    def is_manual_mode(self):
        return self._manual_mode

    def start_manual(self):
        existing = self._service.get(self.selected_date())
        if existing is not None:
            self.preview.setPlainText(existing.content)
            self.status_label.setText("正在编辑当日台账（手动录入）")
        else:
            self.preview.setPlainText(
                self._service.template_draft(
                    self.selected_date(), self.selected_template_id()
                )
            )
            self.status_label.setText("已按模板预填结构，补全内容后保存（手动录入）")
        self._set_manual_mode(True)
        return self.preview.toPlainText()

    def cancel_manual(self):
        self._set_manual_mode(False)
        self.reload()

    def save_manual(self):
        result = self._service.save_manual(
            self.selected_date(),
            self.preview.toPlainText(),
            self.selected_template_id(),
        )
        if not result.ok:
            self.status_label.setText("保存失败：%s" % result.message)
            return result
        self._set_manual_mode(False)
        self.preview.setPlainText(result.value.content)
        self.status_label.setText(
            "已保存（手动录入），最近更新：%s" % result.value.updated_at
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
