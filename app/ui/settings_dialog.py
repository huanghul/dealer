"""设置对话框（T-02 颜色设置页；T-11 大模型配置页）。"""

from PyQt5.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.services.autostart import AutostartService
from app.services.backup_service import KEEP_BACKUPS, BackupService
from app.services.color_service import MAX_MEANING_LENGTH, ColorService
from app.services.ledger_service import LedgerService
from app.services.llm_client import (
    DEFAULT_MAX_TOKENS,
    DEFAULT_TIMEOUT,
    LLMClient,
    LLMConfig,
)
from app.ui.color_swatch import ColorSwatch
from app.ui.worker import run_async


class ColorSettingsTab(QWidget):
    """8 个固定色块 + 含义编辑；不提供新增/删除/改色值入口。"""

    def __init__(self, color_service, parent=None):
        super().__init__(parent)
        self._service = color_service
        self._editors = {}
        self._swatches = {}
        self._build()
        self.reload()

    def _build(self):
        layout = QVBoxLayout(self)

        tip = QLabel(
            "固定 8 个颜色，色值不可修改；可为每个颜色自定义含义"
            "（不超过 %d 字），含义将作为选色时的提示。" % MAX_MEANING_LENGTH
        )
        tip.setWordWrap(True)
        layout.addWidget(tip)

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        grid.addWidget(QLabel("颜色"), 0, 0)
        grid.addWidget(QLabel("含义"), 0, 1)

        for row, color in enumerate(self._service.list_colors(), start=1):
            swatch = ColorSwatch(color.hex_value, diameter=18)
            swatch.setObjectName("colorSwatch%d" % color.id)
            editor = QLineEdit()
            editor.setObjectName("meaningEdit%d" % color.id)
            editor.setMaxLength(MAX_MEANING_LENGTH)
            editor.setPlaceholderText("选填，例如：版本发布")

            self._swatches[color.id] = swatch
            self._editors[color.id] = editor

            grid.addWidget(swatch, row, 0)
            grid.addWidget(editor, row, 1)

        grid.setColumnStretch(1, 1)
        layout.addLayout(grid)

        footer = QHBoxLayout()
        self._status = QLabel("")
        self._status.setObjectName("colorStatusLabel")
        save_button = QPushButton("保存")
        save_button.setObjectName("saveColorButton")
        save_button.clicked.connect(self.save)
        footer.addWidget(self._status)
        footer.addStretch(1)
        footer.addWidget(save_button)
        layout.addLayout(footer)

    def reload(self):
        for color in self._service.list_colors():
            self._editors[color.id].setText(color.meaning)
            self._swatches[color.id].setToolTip(
                "%s · %s" % (color.hex_value, color.tooltip)
            )

    def save(self):
        meanings = {cid: editor.text() for cid, editor in self._editors.items()}
        result = self._service.update_meanings(meanings)
        if not result.ok:
            self._status.setText("保存失败：%s" % result.message)
            return False
        self.reload()
        self._status.setText("已保存")
        return True


class LLMSettingsTab(QWidget):
    """大模型配置：地址/密钥/模型/超时/tokens + 连接测试（FR-11）。"""

    def __init__(self, app_config, parent=None):
        super().__init__(parent)
        self._config = app_config
        self.client_factory = LLMClient
        self._build()
        self.load()

    def _build(self):
        layout = QVBoxLayout(self)
        tip = QLabel(
            "填写内网 OpenAI 兼容接口。密钥仅保存在本机配置文件"
            "（config.local.json，已被 .gitignore 排除），不会写入仓库或日志。"
        )
        tip.setWordWrap(True)
        layout.addWidget(tip)

        form = QFormLayout()
        self.base_url_edit = QLineEdit()
        self.base_url_edit.setObjectName("llmBaseUrlEdit")
        self.base_url_edit.setPlaceholderText("例如：http://10.0.0.1:8000/v1")
        form.addRow("API 地址", self.base_url_edit)

        self.api_key_edit = QLineEdit()
        self.api_key_edit.setObjectName("llmApiKeyEdit")
        self.api_key_edit.setEchoMode(QLineEdit.Password)
        self.api_key_edit.setPlaceholderText("可选，如内网模型无需鉴权可留空")
        form.addRow("API Key", self.api_key_edit)

        self.model_edit = QLineEdit()
        self.model_edit.setObjectName("llmModelEdit")
        self.model_edit.setPlaceholderText("例如：deepseek-chat")
        form.addRow("模型名称", self.model_edit)

        self.timeout_spin = QSpinBox()
        self.timeout_spin.setObjectName("llmTimeoutSpin")
        self.timeout_spin.setRange(1, 300)
        self.timeout_spin.setSuffix(" 秒")
        self.timeout_spin.setValue(DEFAULT_TIMEOUT)
        form.addRow("超时", self.timeout_spin)

        self.max_tokens_spin = QSpinBox()
        self.max_tokens_spin.setObjectName("llmMaxTokensSpin")
        self.max_tokens_spin.setRange(1, 32768)
        self.max_tokens_spin.setValue(DEFAULT_MAX_TOKENS)
        form.addRow("最大 tokens", self.max_tokens_spin)
        layout.addLayout(form)

        footer = QHBoxLayout()
        self.status_label = QLabel("")
        self.status_label.setObjectName("llmStatusLabel")
        self.status_label.setWordWrap(True)
        self.test_button = QPushButton("测试连接")
        self.test_button.setObjectName("testLlmButton")
        self.test_button.clicked.connect(self.test_connection_async)
        self.save_button = QPushButton("保存")
        self.save_button.setObjectName("saveLlmButton")
        self.save_button.clicked.connect(self.save)
        footer.addWidget(self.status_label, 1)
        footer.addWidget(self.test_button)
        footer.addWidget(self.save_button)
        layout.addLayout(footer)
        layout.addStretch(1)

    # ---------- 读写 ----------

    def load(self):
        config = LLMConfig.from_app_config(self._config)
        self.base_url_edit.setText(config.base_url)
        self.api_key_edit.setText(config.api_key)
        self.model_edit.setText(config.model)
        self.timeout_spin.setValue(config.timeout)
        self.max_tokens_spin.setValue(config.max_tokens)
        return config

    def build_config(self):
        return LLMConfig(
            base_url=self.base_url_edit.text().strip(),
            api_key=self.api_key_edit.text().strip(),
            model=self.model_edit.text().strip(),
            timeout=self.timeout_spin.value(),
            max_tokens=self.max_tokens_spin.value(),
        )

    def validate(self, config):
        if not config.base_url:
            return "API 地址必填"
        if not (config.base_url.startswith("http://") or config.base_url.startswith("https://")):
            return "API 地址需以 http:// 或 https:// 开头"
        if not config.model:
            return "模型名称必填"
        return None

    def save(self):
        config = self.build_config()
        error = self.validate(config)
        if error:
            self.status_label.setText("保存失败：%s" % error)
            return False
        config.save_to(self._config)
        self.load()
        self.status_label.setText("已保存到 %s" % self._config.path)
        return True

    def test_connection(self):
        """同步测试：供测试与无等待场景使用；界面按钮走 test_connection_async。"""
        config = self.build_config()
        error = self.validate(config)
        if error:
            self.status_label.setText("连接失败：%s" % error)
            return None
        result = self.client_factory(config).test_connection()
        self._apply_test_result(result)
        return result

    def test_connection_async(self):
        """按钮入口：网络请求放后台线程，避免冻结界面。"""
        config = self.build_config()
        error = self.validate(config)
        if error:
            self.status_label.setText("连接失败：%s" % error)
            return None
        self.test_button.setEnabled(False)
        self.status_label.setText("正在测试连接（最长 %d 秒）……" % config.timeout)
        self._test_signals = run_async(
            self,
            lambda: self.client_factory(config).test_connection(),
            self._on_test_done,
        )
        return None

    def _on_test_done(self, result):
        self.test_button.setEnabled(True)
        if isinstance(result, Exception):
            self.status_label.setText("连接失败：%s" % result)
            return
        self._apply_test_result(result)

    def _apply_test_result(self, result):
        if result.ok:
            self.status_label.setText("连接成功：%s" % result.value)
        else:
            self.status_label.setText("连接失败：%s" % result.message)


class TemplateSettingsTab(QWidget):
    """台账模板编辑（FR-17）：四种模板均可改并持久化。"""

    def __init__(self, context, parent=None):
        super().__init__(parent)
        self._service = LedgerService(context.conn, context.config)
        self._build()
        self.load()

    def _build(self):
        from PyQt5.QtWidgets import QComboBox, QPlainTextEdit

        layout = QVBoxLayout(self)
        tip = QLabel(
            "台账模板用于生成与手动录入。小节以“## 标题”开头，每行一个小节；"
            "保存后立即生效，重启保留。"
        )
        tip.setWordWrap(True)
        layout.addWidget(tip)

        row = QHBoxLayout()
        self.template_combo = QComboBox()
        self.template_combo.setObjectName("templateCombo")
        self.template_combo.currentIndexChanged.connect(self._on_changed)
        row.addWidget(QLabel("模板"))
        row.addWidget(self.template_combo, 1)
        layout.addLayout(row)

        self.editor = QPlainTextEdit()
        self.editor.setObjectName("templateEditor")
        layout.addWidget(self.editor, 1)

        footer = QHBoxLayout()
        self.status_label = QLabel("")
        self.status_label.setObjectName("templateStatusLabel")
        self.save_button = QPushButton("保存模板")
        self.save_button.setObjectName("saveTemplateButton")
        self.save_button.clicked.connect(self.save)
        footer.addWidget(self.status_label, 1)
        footer.addWidget(self.save_button)
        layout.addLayout(footer)

    def load(self):
        self._templates = self._service.list_templates()
        current = self.current_template_id()
        self.template_combo.blockSignals(True)
        self.template_combo.clear()
        for template in self._templates:
            self.template_combo.addItem(template.name, template.id)
        self.template_combo.blockSignals(False)
        if current is not None:
            index = self.template_combo.findData(current)
            if index >= 0:
                self.template_combo.setCurrentIndex(index)
        self._on_changed()
        return self._templates

    def current_template_id(self):
        return self.template_combo.currentData()

    def _on_changed(self, *_args):
        template = self._service.get_template(self.current_template_id())
        self.editor.setPlainText(template.content if template else "")

    def save(self):
        result = self._service.update_template(
            self.current_template_id(), self.editor.toPlainText()
        )
        if result.ok:
            self.status_label.setText("已保存模板：%s" % result.value.name)
            self.load()
        else:
            self.status_label.setText("保存失败：%s" % result.message)
        return result


class BackupSettingsTab(QWidget):
    """数据备份：备份目录、立即备份、最近备份信息（FR-14）。"""

    def __init__(self, context, parent=None):
        super().__init__(parent)
        self._config = context.config
        self._service = BackupService(
            context.conn, context.config, getattr(context.db, "path", None)
        )
        self._build()
        self.load()

    def _build(self):
        layout = QVBoxLayout(self)
        tip = QLabel(
            "备份内容：数据库、上传文件、台账与脱敏后的外部配置"
            "（api_key 等敏感字段不会打入备份）。"
            "每日首次启动自动备份一次，最多保留最近 %d 份。" % KEEP_BACKUPS
        )
        tip.setWordWrap(True)
        layout.addWidget(tip)

        row = QHBoxLayout()
        self.dir_edit = QLineEdit()
        self.dir_edit.setObjectName("backupDirEdit")
        self.dir_edit.setReadOnly(True)
        self.choose_button = QPushButton("选择目录")
        self.choose_button.setObjectName("chooseBackupDirButton")
        self.choose_button.clicked.connect(self.choose_dir)
        row.addWidget(QLabel("备份目录"))
        row.addWidget(self.dir_edit, 1)
        row.addWidget(self.choose_button)
        layout.addLayout(row)

        actions = QHBoxLayout()
        self.backup_button = QPushButton("立即备份")
        self.backup_button.setObjectName("runBackupButton")
        self.backup_button.clicked.connect(self.run_backup)
        self.status_label = QLabel("")
        self.status_label.setObjectName("backupStatusLabel")
        self.status_label.setWordWrap(True)
        actions.addWidget(self.status_label, 1)
        actions.addWidget(self.backup_button)
        layout.addLayout(actions)

        self.last_label = QLabel("")
        self.last_label.setObjectName("lastBackupLabel")
        layout.addWidget(self.last_label)
        layout.addStretch(1)

    def load(self):
        self.dir_edit.setText(str(self._service.backup_dir))
        last = self._service.last_backup()
        self.last_label.setText(
            "最近备份：%s" % last.name if last is not None else "最近备份：暂无"
        )
        return last

    def choose_dir(self):
        path = QFileDialog.getExistingDirectory(
            self, "选择备份目录", self.dir_edit.text()
        )
        if not path:
            return None
        return self.set_dir(path)

    def set_dir(self, path):
        result = self._service.set_backup_dir(path)
        if result.ok:
            self.status_label.setText("备份目录已更新为：%s" % result.value)
            self.load()
        else:
            self.status_label.setText("设置失败：%s" % result.message)
        return result

    def run_backup(self):
        result = self._service.run()
        if result.ok:
            self.status_label.setText("备份完成：%s" % result.value)
            self.load()
        else:
            self.status_label.setText("备份失败：%s" % result.message)
        return result


class StartupSettingsTab(QWidget):
    """开机自启（FR-15）：当前用户注册表 Run 键，登录后最小化到托盘。"""

    def __init__(self, autostart=None, parent=None):
        super().__init__(parent)
        self._service = autostart or AutostartService()
        self._build()
        self.load()

    def _build(self):
        layout = QVBoxLayout(self)
        tip = QLabel(
            "勾选后登录 Windows 时自动启动“浙历”，并最小化到系统托盘（提醒继续生效）。"
            "写入当前用户注册表，不需要管理员权限。"
        )
        tip.setWordWrap(True)
        layout.addWidget(tip)

        self.checkbox = QCheckBox("登录 Windows 时自动启动“浙历”")
        self.checkbox.setObjectName("autostartCheck")
        self.checkbox.stateChanged.connect(self.apply)
        layout.addWidget(self.checkbox)

        self.command_label = QLabel("")
        self.command_label.setObjectName("autostartCommandLabel")
        self.command_label.setWordWrap(True)
        layout.addWidget(self.command_label)

        self.status_label = QLabel("")
        self.status_label.setObjectName("autostartStatusLabel")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        layout.addStretch(1)

    def load(self):
        registered = self._service.registered_command()
        enabled = registered.ok and bool(registered.value)
        self.checkbox.blockSignals(True)
        self.checkbox.setChecked(enabled)
        self.checkbox.blockSignals(False)
        self.command_label.setText(
            "登记命令：%s" % (registered.value or self._service.command)
        )
        return enabled

    def apply(self, state=None):
        enabled = bool(state) if state is not None else self.checkbox.isChecked()
        result = self._service.set_enabled(enabled)
        if not result.ok:
            self.checkbox.blockSignals(True)
            self.checkbox.setChecked(not enabled)
            self.checkbox.blockSignals(False)
            self.status_label.setText("设置失败：%s" % result.message)
            return result
        self.load()
        self.status_label.setText("已开启开机自启" if enabled else "已关闭开机自启")
        return result


class SettingsDialog(QDialog):
    def __init__(self, context, parent=None, autostart=None):
        super().__init__(parent)
        self.setWindowTitle("设置")
        self.resize(560, 460)
        self.setObjectName("settingsDialog")

        self.color_tab = ColorSettingsTab(ColorService(context.conn), self)
        self.llm_tab = LLMSettingsTab(context.config, self)
        self.template_tab = TemplateSettingsTab(context, self)
        self.backup_tab = BackupSettingsTab(context, self)
        self.startup_tab = StartupSettingsTab(autostart, self)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("settingsTabs")
        self.tabs.addTab(self.color_tab, "颜色")
        self.tabs.addTab(self.llm_tab, "大模型")
        self.tabs.addTab(self.template_tab, "台账模板")
        self.tabs.addTab(self.backup_tab, "备份")
        self.tabs.addTab(self.startup_tab, "启动")

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        close_button = buttons.button(QDialogButtonBox.Close)
        close_button.setText("关闭")
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(self.tabs)
        layout.addWidget(buttons)
