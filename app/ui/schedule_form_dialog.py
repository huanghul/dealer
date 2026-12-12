"""单日日程表单（FR-01）。"""

from PyQt5.QtCore import QDate, QTime, Qt
from PyQt5.QtWidgets import (
    QCheckBox,
    QDateEdit,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QTimeEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.services.color_service import ColorService
from app.services.rules import CONTENT_MAX_LENGTH, NAME_MAX_LENGTH, today_str
from app.services.schedule_service import ScheduleIn, SchedulePatch, ScheduleService

DATE_DISPLAY = "yyyy-MM-dd"
TIME_DISPLAY = "HH:mm"


class ScheduleFormDialog(QDialog):
    """新建/编辑单日日程；历史日程自动锁定提醒与日期。"""

    def __init__(self, context, schedule_id=None, default_date=None, parent=None):
        super().__init__(parent)
        self._service = ScheduleService(context.conn)
        self._color_service = ColorService(context.conn)
        self._schedule_id = schedule_id
        self._color_buttons = {}
        self._locked_history = False
        self.saved_schedule = None
        self.deleted = False

        self.setObjectName("scheduleFormDialog")
        self.setWindowTitle("新建日程" if schedule_id is None else "编辑日程")
        self.resize(560, 640)
        self._build()

        if default_date is not None:
            self.date_edit.setDate(QDate.fromString(str(default_date), DATE_DISPLAY))
        if schedule_id is not None:
            self._load_schedule()
        self._refresh_state()

    # ---------- 构建 ----------

    def _build(self):
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.date_edit = QDateEdit()
        self.date_edit.setObjectName("dateEdit")
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat(DATE_DISPLAY)
        self.date_edit.setDateRange(QDate(1900, 1, 1), QDate(2100, 12, 31))
        self.date_edit.setDate(QDate.currentDate())
        self.date_edit.dateChanged.connect(self._refresh_state)
        form.addRow("日期", self.date_edit)

        self.name_edit = QLineEdit()
        self.name_edit.setObjectName("nameEdit")
        self.name_edit.setMaxLength(NAME_MAX_LENGTH)
        self.name_edit.setPlaceholderText("必填，不超过 %d 字" % NAME_MAX_LENGTH)
        form.addRow("名称", self.name_edit)

        content_box = QWidget()
        content_layout = QVBoxLayout(content_box)
        content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_edit = QTextEdit()
        self.content_edit.setObjectName("contentEdit")
        self.content_edit.setPlaceholderText("选填，不超过 %d 字" % CONTENT_MAX_LENGTH)
        self.content_edit.textChanged.connect(self._on_content_changed)
        self.content_counter = QLabel("0/%d" % CONTENT_MAX_LENGTH)
        self.content_counter.setObjectName("contentCounter")
        self.content_counter.setAlignment(Qt.AlignRight)
        content_layout.addWidget(self.content_edit)
        content_layout.addWidget(self.content_counter)
        form.addRow("事项", content_box)

        form.addRow("颜色", self._build_color_row())

        reminder_row = QWidget()
        reminder_layout = QHBoxLayout(reminder_row)
        reminder_layout.setContentsMargins(0, 0, 0, 0)
        self.reminder_check = QCheckBox("按时刻提醒")
        self.reminder_check.setObjectName("reminderCheck")
        self.reminder_check.toggled.connect(self._refresh_state)
        self.time_edit = QTimeEdit()
        self.time_edit.setObjectName("timeEdit")
        self.time_edit.setDisplayFormat(TIME_DISPLAY)
        self.time_edit.setTime(QTime(9, 0))
        reminder_layout.addWidget(self.reminder_check)
        reminder_layout.addWidget(self.time_edit)
        reminder_layout.addStretch(1)
        form.addRow("提醒", reminder_row)

        layout.addLayout(form)

        self.error_label = QLabel("")
        self.error_label.setObjectName("errorLabel")
        self.error_label.setStyleSheet("color: #c62828;")
        self.error_label.setWordWrap(True)
        layout.addWidget(self.error_label)

        buttons = QHBoxLayout()
        self.delete_button = QPushButton("删除")
        self.delete_button.setObjectName("deleteButton")
        self.delete_button.clicked.connect(self.delete)
        self.delete_button.setVisible(self._schedule_id is not None)

        cancel_button = QPushButton("取消")
        cancel_button.setObjectName("cancelButton")
        cancel_button.clicked.connect(self.reject)

        self.save_button = QPushButton("保存")
        self.save_button.setObjectName("saveButton")
        self.save_button.setDefault(True)
        self.save_button.clicked.connect(self.save)

        buttons.addWidget(self.delete_button)
        buttons.addStretch(1)
        buttons.addWidget(cancel_button)
        buttons.addWidget(self.save_button)
        layout.addLayout(buttons)

    def _build_color_row(self):
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        for color in self._color_service.list_colors():
            button = QToolButton()
            button.setObjectName("colorButton%d" % color.id)
            button.setCheckable(True)
            button.setFixedSize(30, 30)
            button.setToolTip(color.tooltip)
            button.setStyleSheet(
                "QToolButton { background-color: %s; border: 2px solid #bdbdbd;"
                " border-radius: 4px; }"
                "QToolButton:checked { border: 3px solid #212121; }" % color.hex_value
            )
            self._color_buttons[color.id] = button
            layout.addWidget(button)
        layout.addStretch(1)
        return row

    # ---------- 状态 ----------

    def selected_date(self):
        return self.date_edit.date().toString(DATE_DISPLAY)

    def selected_color_ids(self):
        return tuple(
            color_id for color_id in sorted(self._color_buttons) if self._color_buttons[color_id].isChecked()
        )

    def _refresh_state(self):
        history = self.selected_date() < today_str()
        if history:
            self.reminder_check.setChecked(False)
        self.reminder_check.setEnabled(not history)
        self.time_edit.setEnabled(not history and self.reminder_check.isChecked())
        self.date_edit.setEnabled(not self._locked_history)
        if history:
            self.reminder_check.setToolTip("历史日期不能设置提醒")
        else:
            self.reminder_check.setToolTip("")

    def _on_content_changed(self):
        text = self.content_edit.toPlainText()
        if len(text) > CONTENT_MAX_LENGTH:
            position = min(self.content_edit.textCursor().position(), CONTENT_MAX_LENGTH)
            self.content_edit.blockSignals(True)
            self.content_edit.setPlainText(text[:CONTENT_MAX_LENGTH])
            self.content_edit.blockSignals(False)
            cursor = self.content_edit.textCursor()
            cursor.setPosition(position)
            self.content_edit.setTextCursor(cursor)
            text = text[:CONTENT_MAX_LENGTH]
        self.content_counter.setText("%d/%d" % (len(text), CONTENT_MAX_LENGTH))

    def _load_schedule(self):
        view = self._service.get(self._schedule_id)
        if view is None:
            return
        self._locked_history = view.is_history
        self.date_edit.setDate(QDate.fromString(view.start_date, DATE_DISPLAY))
        self.name_edit.setText(view.name)
        self.content_edit.setPlainText(view.content)
        for color_id, button in self._color_buttons.items():
            button.setChecked(color_id in view.color_ids)
        self.reminder_check.setChecked(view.reminder_enabled)
        if view.remind_at:
            self.time_edit.setTime(QTime.fromString(view.remind_at[-5:], TIME_DISPLAY))

    # ---------- 保存 / 删除 ----------

    def save(self):
        self._clear_error()
        if self._schedule_id is None:
            return self._create()
        return self._update()

    def _create(self):
        fields = self._collect_fields()
        result = self._service.create(
            ScheduleIn(start_date=self.selected_date(), **fields)
        )
        if not result.ok and result.code == "REMIND_TIME_PASSED":
            if self._ask_save_without_reminder(result.message):
                fields["reminder_enabled"] = False
                fields["remind_time"] = ""
                result = self._service.create(
                    ScheduleIn(start_date=self.selected_date(), **fields)
                )
        return self._finish(result)

    def _update(self):
        fields = self._collect_fields()
        if self._locked_history:
            patch = SchedulePatch(
                name=fields["name"],
                content=fields["content"],
                color_ids=fields["color_ids"],
            )
        else:
            patch = SchedulePatch(
                name=fields["name"],
                content=fields["content"],
                color_ids=fields["color_ids"],
                reminder_enabled=fields["reminder_enabled"],
                remind_time=fields["remind_time"],
                start_date=self.selected_date(),
            )
        result = self._service.update(self._schedule_id, patch)
        if not result.ok and result.code == "REMIND_TIME_PASSED":
            if self._ask_save_without_reminder(result.message):
                patch.reminder_enabled = False
                patch.remind_time = ""
                result = self._service.update(self._schedule_id, patch)
        return self._finish(result)

    def delete(self):
        if self._schedule_id is None:
            return False
        if not self._confirm_delete():
            return False
        result = self._service.delete(self._schedule_id)
        if not result.ok:
            self._show_error(result)
            return False
        self.deleted = True
        self.accept()
        return True

    def _collect_fields(self):
        return {
            "name": self.name_edit.text(),
            "content": self.content_edit.toPlainText(),
            "color_ids": self.selected_color_ids(),
            "reminder_enabled": self.reminder_check.isChecked(),
            "remind_time": self.time_edit.time().toString(TIME_DISPLAY),
        }

    # ---------- 反馈 ----------

    def _finish(self, result):
        if result.ok:
            self.saved_schedule = result.value
            self.accept()
            return True
        self._show_error(result)
        return False

    def _clear_error(self):
        self.error_label.setText("")

    def _show_error(self, result):
        self.error_label.setText(result.message)
        target = {
            "NAME_REQUIRED": self.name_edit,
            "NAME_TOO_LONG": self.name_edit,
            "CONTENT_TOO_LONG": self.content_edit,
            "COLOR_REQUIRED": self._color_buttons.get(1),
            "COLOR_NOT_FOUND": self._color_buttons.get(1),
            "REMIND_TIME_INVALID": self.time_edit,
            "REMIND_TIME_PASSED": self.time_edit,
            "REMINDER_NOT_ALLOWED_FOR_HISTORY": self.reminder_check,
            "REMINDER_IMMUTABLE": self.reminder_check,
            "DATE_INVALID": self.date_edit,
            "DATE_IMMUTABLE_FOR_HISTORY": self.date_edit,
        }.get(result.code)
        if target is not None:
            target.setFocus()

    def _ask_save_without_reminder(self, message):
        answer = QMessageBox.question(
            self,
            "提醒时刻已过",
            "%s，是否仍保存（不提醒）？" % message,
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        return answer == QMessageBox.Yes

    def _confirm_delete(self):
        answer = QMessageBox.question(
            self,
            "删除日程",
            "确定删除该日程吗？删除后不可恢复。",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        return answer == QMessageBox.Yes
