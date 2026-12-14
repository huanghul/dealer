"""日程表单：单日与多日（FR-01、FR-02）。"""

from PyQt5.QtCore import QDate, QTime, Qt
from PyQt5.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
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
    QVBoxLayout,
    QWidget,
)

from app.services.color_service import ColorService
from app.services.conflict import MAX_WEEKLY_SCAN, ConflictChecker
from app.services.rules import CONTENT_MAX_LENGTH, NAME_MAX_LENGTH, today_str
from app.services.schedule_service import ScheduleIn, SchedulePatch, ScheduleService
from app.ui.color_swatch import ColorSwatch

DATE_DISPLAY = "yyyy-MM-dd"
TIME_DISPLAY = "HH:mm"


def _make_date_edit(object_name, initial):
    edit = QDateEdit()
    edit.setObjectName(object_name)
    edit.setCalendarPopup(True)
    edit.setDisplayFormat(DATE_DISPLAY)
    edit.setDateRange(QDate(1900, 1, 1), QDate(2100, 12, 31))
    edit.setDate(initial)
    edit.setMinimumHeight(30)
    edit.setToolTip("可直接输入日期，或用键盘 ↑↓ 调整，也可用滚轮切换")
    return edit


class ScheduleFormDialog(QDialog):
    """mode='single' 仅日期；mode='multi' 追加结束日期与结束提醒。"""

    def __init__(
        self,
        context,
        schedule_id=None,
        default_date=None,
        parent=None,
        mode="single",
        occur_date=None,
    ):
        super().__init__(parent)
        self._service = ScheduleService(context.conn)
        self._color_service = ColorService(context.conn)
        self._checker = ConflictChecker(self._service)
        self._schedule_id = schedule_id
        self._color_buttons = {}
        self._color_group = QButtonGroup(self)
        self._color_group.setExclusive(True)
        self._locked_history = False
        self._is_multi = mode == "multi"
        self._is_weekly = mode == "weekly"
        self._occur_date = occur_date
        self._loaded = None
        self.saved_schedule = None
        self.deleted = False

        self.setObjectName("scheduleFormDialog")
        self.setWindowTitle("新建日程" if schedule_id is None else "编辑日程")
        self.resize(560, 680)
        self._build()

        if default_date is not None:
            self.date_edit.setDate(QDate.fromString(str(default_date), DATE_DISPLAY))
            self.end_date_edit.setDate(self.date_edit.date())
        if schedule_id is not None:
            self._load_schedule()
        self._apply_mode()
        self._refresh_state()

    # ---------- 构建 ----------

    def _build(self):
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.date_edit = _make_date_edit("dateEdit", QDate.currentDate())
        self.date_edit.dateChanged.connect(self._refresh_state)
        self.date_edit.dateChanged.connect(self._sync_end_date_minimum)
        self._date_row = QWidget()
        date_row_layout = QHBoxLayout(self._date_row)
        date_row_layout.setContentsMargins(0, 0, 0, 0)
        self._date_label = QLabel("日期")
        date_row_layout.addWidget(self._date_label)
        date_row_layout.addWidget(self.date_edit, 1)
        form.addRow(self._date_row)

        self._weekday_row = QWidget()
        weekday_layout = QHBoxLayout(self._weekday_row)
        weekday_layout.setContentsMargins(0, 0, 0, 0)
        weekday_layout.addWidget(QLabel("星期"))
        self.weekday_combo = QComboBox()
        self.weekday_combo.setObjectName("weekdayCombo")
        for index, label in enumerate(["周一", "周二", "周三", "周四", "周五", "周六", "周日"]):
            self.weekday_combo.addItem(label, index + 1)
        weekday_layout.addWidget(self.weekday_combo)
        weekday_layout.addStretch(1)
        form.addRow(self._weekday_row)

        self._repeat_end_row = QWidget()
        repeat_layout = QHBoxLayout(self._repeat_end_row)
        repeat_layout.setContentsMargins(0, 0, 0, 0)
        repeat_layout.addWidget(QLabel("结束日"))
        self.repeat_end_check = QCheckBox("设置结束日期")
        self.repeat_end_check.setObjectName("repeatEndCheck")
        self.repeat_end_check.toggled.connect(self._refresh_state)
        self.repeat_end_edit = _make_date_edit("repeatEndEdit", QDate.currentDate().addMonths(1))
        repeat_layout.addWidget(self.repeat_end_check)
        repeat_layout.addWidget(self.repeat_end_edit)
        repeat_layout.addStretch(1)
        form.addRow(self._repeat_end_row)

        self._end_date_row = QWidget()
        row_layout = QHBoxLayout(self._end_date_row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.addWidget(QLabel("结束日期"))
        self.end_date_edit = _make_date_edit("endDateEdit", QDate.currentDate())
        self.end_date_edit.dateChanged.connect(self._refresh_state)
        row_layout.addWidget(self.end_date_edit, 1)
        form.addRow(self._end_date_row)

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
        self.time_edit.setFixedHeight(32)
        self.time_edit.setMinimumWidth(96)
        self.time_edit.setToolTip("可直接输入时刻，或用键盘 ↑↓ 调整")
        reminder_layout.addWidget(self.reminder_check)
        reminder_layout.addWidget(self.time_edit)
        reminder_layout.addStretch(1)
        form.addRow("开始提醒", reminder_row)

        self._end_reminder_row = QWidget()
        end_row_layout = QHBoxLayout(self._end_reminder_row)
        end_row_layout.setContentsMargins(0, 0, 0, 0)
        end_row_layout.addWidget(QLabel("结束提醒"))
        self.end_time_edit = QTimeEdit()
        self.end_time_edit.setObjectName("endTimeEdit")
        self.end_time_edit.setDisplayFormat(TIME_DISPLAY)
        self.end_time_edit.setTime(QTime(18, 0))
        self.end_time_edit.setFixedHeight(32)
        self.end_time_edit.setMinimumWidth(96)
        self.end_time_edit.setToolTip("可直接输入时刻，或用键盘 ↑↓ 调整")
        end_row_layout.addWidget(self.end_time_edit)
        end_row_layout.addStretch(1)
        form.addRow(self._end_reminder_row)

        self._scope_row = QWidget()
        scope_layout = QHBoxLayout(self._scope_row)
        scope_layout.setContentsMargins(0, 0, 0, 0)
        scope_layout.addWidget(QLabel("修改范围"))
        self.scope_combo = QComboBox()
        self.scope_combo.setObjectName("scopeCombo")
        self.scope_combo.addItem("所有未来", "all_future")
        self.scope_combo.addItem("仅本次", "once")
        scope_layout.addWidget(self.scope_combo)
        scope_layout.addStretch(1)
        form.addRow(self._scope_row)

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
            button = ColorSwatch(color.hex_value, diameter=20, checkable=True)
            button.setObjectName("colorButton%d" % color.id)
            button.setToolTip(color.tooltip)
            self._color_buttons[color.id] = button
            self._color_group.addButton(button, color.id)
            layout.addWidget(button)
        layout.addStretch(1)
        return row

    # ---------- 状态 ----------

    def _apply_mode(self):
        self._end_date_row.setVisible(self._is_multi)
        self._end_reminder_row.setVisible(self._is_multi)
        self._weekday_row.setVisible(self._is_weekly)
        self._repeat_end_row.setVisible(self._is_weekly)
        self._scope_row.setVisible(self._is_weekly and self._schedule_id is not None)
        self._date_label.setText("生效起始日" if self._is_weekly else "日期")
        if self._is_weekly:
            if self._loaded is not None and self._loaded.weekday:
                self.weekday_combo.setCurrentIndex(self._loaded.weekday - 1)
            if self._loaded is None:
                self.reminder_check.setChecked(True)
            tomorrow = QDate.currentDate().addDays(1)
            if self._loaded is None or self._loaded.start_date >= tomorrow.toString(
                DATE_DISPLAY
            ):
                self.date_edit.setMinimumDate(tomorrow)
        self.resize(560, 720 if self._is_weekly else (680 if self._is_multi else 600))

    def selected_date(self):
        return self.date_edit.date().toString(DATE_DISPLAY)

    def selected_end_date(self):
        if not self._is_multi:
            return self.selected_date()
        return self.end_date_edit.date().toString(DATE_DISPLAY)

    def selected_weekday(self):
        return self.weekday_combo.currentData()

    def selected_repeat_end(self):
        if not self._is_weekly or not self.repeat_end_check.isChecked():
            return None
        return self.repeat_end_edit.date().toString(DATE_DISPLAY)

    def selected_color_ids(self):
        return tuple(
            color_id
            for color_id in sorted(self._color_buttons)
            if self._color_buttons[color_id].isChecked()
        )

    def _sync_end_date_minimum(self):
        if not self._is_multi:
            return
        self.end_date_edit.setMinimumDate(self.date_edit.date())
        if self.end_date_edit.date() < self.date_edit.date():
            self.end_date_edit.setDate(self.date_edit.date())

    def _refresh_state(self):
        end_text = self.selected_end_date()
        if self._is_weekly:
            history = bool(self._loaded and self._loaded.is_history)
            started = bool(self._loaded and self._loaded.start_date <= today_str())
            self._start_passed = started
            self.reminder_check.setEnabled(not history)
            self.time_edit.setEnabled(not history and self.reminder_check.isChecked())
            self.end_time_edit.setEnabled(False)
            self.date_edit.setEnabled(not history and not started)
            self.weekday_combo.setEnabled(not history and not started)
            self.repeat_end_edit.setEnabled(self.repeat_end_check.isChecked())
            self.end_date_edit.setEnabled(False)
            return

        start_text = self.selected_date()
        self._start_passed = start_text < today_str()
        history = end_text < today_str()

        if history:
            self.reminder_check.setChecked(False)
        self.reminder_check.setEnabled(not history)
        self.time_edit.setEnabled(
            not history and not self._start_passed and self.reminder_check.isChecked()
        )
        self.end_time_edit.setEnabled(not history and self.reminder_check.isChecked())
        self.date_edit.setEnabled(not self._locked_history and not self._start_passed)
        self.end_date_edit.setEnabled(not self._locked_history and not self._start_passed)

        if history:
            self.reminder_check.setToolTip("历史日程不能设置提醒")
        elif self._start_passed:
            self.time_edit.setToolTip("起始日已过，开始提醒不再生效")
            self.reminder_check.setToolTip("")
        else:
            self.reminder_check.setToolTip("")
            self.time_edit.setToolTip("开始提醒时刻（仅在起始日提醒）")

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
        self._loaded = view
        self._is_multi = view.type == "multi"
        self._is_weekly = view.type == "weekly"
        self._locked_history = view.is_history
        self.date_edit.setDate(QDate.fromString(view.start_date, DATE_DISPLAY))
        self.end_date_edit.setDate(QDate.fromString(view.end_date, DATE_DISPLAY))
        if self._occur_date:
            self.date_edit.setDate(QDate.fromString(self._occur_date, DATE_DISPLAY))
        self.name_edit.setText(view.name)
        self.content_edit.setPlainText(view.content)
        for color_id, button in self._color_buttons.items():
            button.setChecked(color_id == (view.color_ids[0] if view.color_ids else None))
        self.reminder_check.setChecked(view.reminder_enabled)
        if view.remind_at:
            self.time_edit.setTime(QTime.fromString(view.remind_at[-5:], TIME_DISPLAY))
        if view.remind_end_at:
            self.end_time_edit.setTime(
                QTime.fromString(view.remind_end_at[-5:], TIME_DISPLAY)
            )
        if self._is_weekly:
            if view.weekday:
                self.weekday_combo.setCurrentIndex(view.weekday - 1)
            if view.end_of_repeat:
                self.repeat_end_check.setChecked(True)
                self.repeat_end_edit.setDate(
                    QDate.fromString(view.end_of_repeat, DATE_DISPLAY)
                )
            if self._occur_date:
                self.scope_combo.setCurrentIndex(1)

    # ---------- 保存 / 删除 ----------

    def save(self):
        self._clear_error()
        conflicts = self._check_conflicts()
        if conflicts and not self._ask_conflict_confirmation(conflicts):
            self.error_label.setText("存在时间冲突，已取消保存")
            return False
        if self._schedule_id is None:
            return self._create()
        return self._update()

    # ---------- 冲突检测（FR-06） ----------

    def _check_conflicts(self):
        if not self.reminder_check.isChecked():
            return []
        time_text = self.time_edit.time().toString(TIME_DISPLAY)
        if self._is_weekly:
            if self._schedule_id and self.scope_combo.currentData() == "once":
                return self._checker.check_points(
                    [(self.selected_date(), time_text)], exclude_id=self._schedule_id
                )
            return self._checker.check_input(
                "weekly",
                self.selected_date(),
                weekday=self.selected_weekday(),
                remind_start_time=time_text,
                end_of_repeat=self.selected_repeat_end(),
                exclude_id=self._schedule_id,
            )
        return self._checker.check_input(
            "multi" if self._is_multi else "single",
            self.selected_date(),
            end_date=self.selected_end_date(),
            remind_start_time=time_text,
            remind_end_time=(
                self.end_time_edit.time().toString(TIME_DISPLAY)
                if self._is_multi
                else ""
            ),
            exclude_id=self._schedule_id,
        )

    def _build_conflict_box(self, conflicts):
        lines = [conflict.label() for conflict in conflicts[:5]]
        if len(conflicts) > 5:
            lines.append("…等共 %d 处冲突" % len(conflicts))
        if self._checker.last_scan_truncated:
            lines.append(
                "（仅扫描了未来约 %d 周的出现次数，更远周次未参与冲突检测）"
                % MAX_WEEKLY_SCAN
            )
        box = QMessageBox(self)
        box.setObjectName("conflictBox")
        box.setWindowTitle("日程冲突")
        box.setIcon(QMessageBox.Warning)
        box.setText("以下日程与本次设置的时间冲突：")
        box.setInformativeText("\n".join(lines))
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.setDefaultButton(QMessageBox.No)
        box.button(QMessageBox.Yes).setText("仍然保存")
        box.button(QMessageBox.No).setText("取消")
        return box

    def _ask_conflict_confirmation(self, conflicts):
        return self._build_conflict_box(conflicts).exec_() == QMessageBox.Yes

    def _collect_fields(self):
        return {
            "name": self.name_edit.text(),
            "content": self.content_edit.toPlainText(),
            "color_ids": self.selected_color_ids(),
            "reminder_enabled": self.reminder_check.isChecked(),
            "remind_time": self.time_edit.time().toString(TIME_DISPLAY),
            "remind_end_time": self.end_time_edit.time().toString(TIME_DISPLAY),
        }

    def _create(self):
        fields = self._collect_fields()
        payload = dict(
            name=fields["name"],
            content=fields["content"],
            color_ids=fields["color_ids"],
            reminder_enabled=fields["reminder_enabled"],
            remind_time=fields["remind_time"],
            remind_end_time=fields["remind_end_time"] if self._is_multi else "",
            start_date=self.selected_date(),
            end_date=self.selected_end_date() if self._is_multi else None,
            weekday=self.selected_weekday() if self._is_weekly else None,
            end_of_repeat=self.selected_repeat_end(),
        )
        result = self._service.create(ScheduleIn(**payload))
        if not result.ok and result.code == "REMIND_TIME_PASSED":
            if self._ask_save_without_reminder(result.message):
                payload["reminder_enabled"] = False
                result = self._service.create(ScheduleIn(**payload))
        return self._finish(result)

    def _update(self):
        if self._is_weekly:
            return self._update_weekly()
        fields = self._collect_fields()
        patch = SchedulePatch(
            name=fields["name"],
            content=fields["content"],
            color_ids=fields["color_ids"],
        )
        if not self._locked_history:
            patch.reminder_enabled = fields["reminder_enabled"]
            if self._is_multi:
                patch.remind_end_time = fields["remind_end_time"]
            if not getattr(self, "_start_passed", False):
                patch.remind_time = fields["remind_time"]
        if not self._locked_history and not getattr(self, "_start_passed", False):
            patch.start_date = self.selected_date()
            if self._is_multi:
                patch.end_date = self.selected_end_date()

        result = self._service.update(self._schedule_id, patch)
        if not result.ok and result.code == "REMIND_TIME_PASSED":
            if self._ask_save_without_reminder(result.message):
                patch.reminder_enabled = False
                result = self._service.update(self._schedule_id, patch)
        return self._finish(result)

    def _update_weekly(self):
        fields = self._collect_fields()
        scope = self.scope_combo.currentData() or "all_future"
        patch = SchedulePatch(
            name=fields["name"],
            content=fields["content"],
            color_ids=fields["color_ids"],
            reminder_enabled=fields["reminder_enabled"],
            remind_time=fields["remind_time"],
        )
        if scope == "once":
            if self._occur_date and self.selected_date() != self._occur_date:
                patch.occur_date = self.selected_date()
            result = self._service.update(
                self._schedule_id, patch, scope="once", occur_date=self._occur_date
            )
            return self._finish(result)

        if self._loaded is not None:
            if self.selected_date() != self._loaded.start_date:
                patch.start_date = self.selected_date()
            if self.selected_weekday() != self._loaded.weekday:
                patch.weekday = self.selected_weekday()
            if self.selected_repeat_end() != self._loaded.end_of_repeat:
                patch.end_of_repeat = self.selected_repeat_end() or ""
        result = self._service.update(self._schedule_id, patch, scope="all_future")
        return self._finish(result)

    def delete(self):
        if self._schedule_id is None:
            return False
        if not self._confirm_delete():
            return False
        scope = "all_future"
        occur_date = None
        if self._is_weekly:
            scope = self.scope_combo.currentData() or "all_future"
            if scope == "once":
                occur_date = self._occur_date
        result = self._service.delete(
            self._schedule_id, scope=scope, occur_date=occur_date
        )
        if not result.ok:
            self._show_error(result)
            return False
        self.deleted = True
        self.accept()
        return True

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
            "COLOR_MULTIPLE": self._color_buttons.get(1),
            "REMIND_TIME_INVALID": self.time_edit,
            "REMIND_TIME_PASSED": self.time_edit,
            "REMINDER_NOT_ALLOWED_FOR_HISTORY": self.reminder_check,
            "REMINDER_IMMUTABLE": self.reminder_check,
            "DATE_INVALID": self.date_edit,
            "DATE_IMMUTABLE": self.date_edit,
            "DATE_IMMUTABLE_FOR_HISTORY": self.date_edit,
            "END_BEFORE_START": self.end_date_edit,
            "START_DATE_TOO_EARLY": self.date_edit,
            "WEEKDAY_INVALID": self.weekday_combo,
            "OCCURRENCE_REQUIRED": self.scope_combo,
            "OCCURRENCE_NOT_FOUND": self.scope_combo,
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
