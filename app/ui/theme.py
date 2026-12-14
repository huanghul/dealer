"""全局主题（v0.6.0 界面重构）：iOS 浅色设计令牌与 QSS。

设计口径：
- 主色 #2563EB（iOS 蓝），圆形高亮用于“今天”，浅蓝底用于“选中”；
- 中性面 #FFFFFF / #F2F2F7，分隔线 #E5E7EB，正文 #1C1C1E；
- 圆角统一 8/12/999，间距 4/8/12/16/20/24，字号 11/12/13/14/16；
- 自绘画布（月/周/年）与本文件取同一套颜色，避免两套视觉。
"""

from PyQt5.QtGui import QFont, QFontDatabase

# ---------- 颜色令牌 ----------

PRIMARY = "#2563EB"
PRIMARY_HOVER = "#1D4ED8"
PRIMARY_PRESSED = "#1E40AF"
PRIMARY_SOFT = "#E8EFFE"
PRIMARY_SOFT_STRONG = "#BFDBFE"
PRIMARY_TEXT = "#1E3A8A"

TEXT = "#1C1C1E"
TEXT_SECONDARY = "#6B7280"
TEXT_TERTIARY = "#9CA3AF"
TEXT_DISABLED = "#B6BAC2"

SURFACE = "#FFFFFF"
SURFACE_MUTED = "#F2F2F7"
SURFACE_HOVER = "#F8F9FB"
BORDER = "#E5E7EB"
DIVIDER = "#EEF0F3"

DANGER = "#DC2626"
DANGER_SOFT = "#FDECEC"
WARNING = "#B45309"
WARNING_DOT = "#F59E0B"

DOT_IDLE = "#D4D7DE"
DOT_MARKED = "#60A5FA"

FONT_FAMILY = "Microsoft YaHei UI"
FONT_FALLBACK = "Microsoft YaHei"

# 字号统一用 pt：96/120/144 DPI 下分别换算为整数设备像素，
# 避免高 DPI 缩放时出现 19.5px 这类小数尺寸导致文字发虚。
FONT_PT_CAPTION = 9
FONT_PT_SMALL = 9
FONT_PT_BODY = 10
FONT_PT_LABEL = 10.5
FONT_PT_TITLE = 12

_resolved_family = None

RADIUS_CONTROL = 8
RADIUS_CARD = 12
RADIUS_PILL = 999

SPACING = (4, 8, 12, 16, 20, 24)

# 主按钮 / 危险按钮：QSS 里按 objectName 生效
PRIMARY_BUTTONS = (
    "saveButton",
    "generateLedgerButton",
    "runBackupButton",
    "saveColorButton",
    "saveLlmButton",
    "saveTemplateButton",
    "saveManualLedgerButton",
    "uploadButton",
    "todayButton",
    "dayPanelAddButton",
    "testLlmButton",
    "generateSummaryButton",
)

DANGER_BUTTONS = ("deleteButton", "deleteFileButton")


def font_family():
    """在已安装字体中挑第一可用族，结果缓存，避免每帧查询字体库。"""
    global _resolved_family
    if _resolved_family is None:
        families = set(QFontDatabase().families())
        _resolved_family = FONT_FALLBACK
        for name in (FONT_FAMILY, FONT_FALLBACK, "Segoe UI"):
            if name in families:
                _resolved_family = name
                break
    return _resolved_family


def _decorate(font):
    """统一字体渲染质量：全像素对齐 + 质量优先抗锯齿。"""
    font.setHintingPreference(QFont.PreferFullHinting)
    font.setStyleStrategy(QFont.PreferAntialias | QFont.PreferQuality)
    return font


def app_font(size=FONT_PT_BODY, bold=False):
    """自绘画布使用的字体（与 QSS 同族、同字号阶梯，单位 pt）。"""
    font = QFont(font_family())
    font.setPointSizeF(size)
    font.setBold(bold)
    return _decorate(font)


def _button_rules(names, normal, hover, pressed, color, border):
    parts = []
    for name in names:
        parts.append(
            "QPushButton#%s { background: %s; color: %s; border: %s; }\n"
            "QPushButton#%s:hover { background: %s; }\n"
            "QPushButton#%s:pressed { background: %s; }\n"
            "QPushButton#%s:disabled { background: %s; color: %s; border: %s; }\n"
            % (
                name,
                normal,
                color,
                border,
                name,
                hover,
                name,
                pressed,
                name,
                SURFACE_MUTED,
                TEXT_DISABLED,
                border,
            )
        )
    return "".join(parts)


def build_stylesheet():
    primary = _button_rules(
        PRIMARY_BUTTONS,
        PRIMARY,
        PRIMARY_HOVER,
        PRIMARY_PRESSED,
        "#FFFFFF",
        "none",
    )
    danger = _button_rules(
        DANGER_BUTTONS,
        SURFACE,
        DANGER_SOFT,
        "#F9DADA",
        DANGER,
        "1px solid #F3C9C9",
    )
    return (
        """
QWidget {
    color: %(text)s;
    font-family: "%(font)s", "%(font_fallback)s", "Segoe UI", "PingFang SC";
    font-size: %(body)spt;
}
QMainWindow { background: %(surface_muted)s; }
QDialog { background: %(surface)s; }
QDialog QLabel { color: %(text)s; }
QToolTip {
    background: %(text)s; color: #FFFFFF; border: none;
    padding: 4px 8px; font-size: %(small)spt;
}

/* ---------- 页签：iOS 胶囊分段 ---------- */
QTabWidget::pane { border: 0; background: %(surface)s; }
QTabWidget#mainTabs::pane { background: %(surface_muted)s; }
QTabBar { background: transparent; }
QTabBar::tab {
    background: transparent; color: %(text_secondary)s;
    padding: 6px 16px; margin: 8px 4px 6px 4px;
    border-radius: 15px; font-size: %(body)spt;
}
QTabBar::tab:hover { color: %(text)s; }
QTabBar::tab:selected { background: %(surface)s; color: %(primary_text)s; }
QTabWidget#settingsTabs QTabBar::tab {
    margin: 0 6px 8px 0; border-radius: 14px; padding: 5px 14px;
    background: %(surface_muted)s; font-size: %(small)spt;
}
QTabWidget#settingsTabs QTabBar::tab:selected { background: %(primary_soft)s; color: %(primary_text)s; }

/* ---------- 按钮 ---------- */
QPushButton {
    background: %(surface)s; color: %(text)s;
    border: 1px solid %(border)s; border-radius: %(radius_control)dpx;
    padding: 6px 14px; font-size: %(body)spt;
}
QPushButton:hover { background: %(surface_hover)s; }
QPushButton:pressed { background: %(surface_muted)s; }
QPushButton:disabled { color: %(text_disabled)s; background: %(surface_muted)s; }
%(primary_rules)s%(danger_rules)s
QPushButton#navArrowButton {
    background: %(surface)s; color: %(text_secondary)s; border: 1px solid %(border)s;
    border-radius: 14px; padding: 0; font-size: %(label)spt;
}
QPushButton#navArrowButton:hover { background: %(surface_muted)s; color: %(text)s; }
QPushButton#modeButton {
    background: transparent; color: %(text_secondary)s; border: none;
    border-radius: 12px; padding: 4px 14px; font-size: %(small)spt;
}
QPushButton#modeButton:hover { color: %(text)s; }
QPushButton#modeButton:checked { background: %(surface)s; color: %(primary_text)s; }
QWidget#modeSeg { background: %(surface_muted)s; border-radius: 16px; }
QPushButton#dayPanelAddButton { text-align: center; }

/* ---------- 输入控件 ---------- */
QLineEdit, QComboBox, QDateEdit, QTimeEdit, QSpinBox, QPlainTextEdit, QTextEdit {
    background: %(surface)s; color: %(text)s;
    border: 1px solid %(border)s; border-radius: %(radius_control)dpx;
    padding: 5px 8px; min-height: 20px;
    selection-background-color: %(primary_soft_strong)s;
    selection-color: %(text)s;
}
QDateEdit::drop-down, QTimeEdit::drop-down { width: 0; border: none; }
QDateEdit::up-button, QDateEdit::down-button,
QTimeEdit::up-button, QTimeEdit::down-button { width: 0; height: 0; border: none; }
QDateEdit::down-arrow, QTimeEdit::down-arrow,
QDateEdit::up-arrow, QTimeEdit::up-arrow { width: 0; height: 0; }
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QTimeEdit:focus,
QSpinBox:focus, QPlainTextEdit:focus, QTextEdit:focus { border: 1px solid %(primary)s; }
QLineEdit:disabled, QComboBox:disabled, QDateEdit:disabled, QTimeEdit:disabled,
QSpinBox:disabled, QPlainTextEdit:disabled { color: %(text_disabled)s; background: %(surface_muted)s; }
QComboBox::drop-down { border: none; width: 18px; }
QComboBox QAbstractItemView {
    background: %(surface)s; border: 1px solid %(border)s;
    selection-background-color: %(primary_soft)s; selection-color: %(primary_text)s;
    padding: 4px;
}
QPlainTextEdit#ledgerPreview, QPlainTextEdit#templateEditor, QPlainTextEdit#summaryPreview {
    padding: 10px; font-size: %(body)spt;
    selection-background-color: %(primary_soft_strong)s;
}
QCheckBox { spacing: 8px; color: %(text)s; }
QCheckBox::indicator { width: 15px; height: 15px; }
QLabel#contentCounter, QLabel#colorStatusLabel, QLabel#llmStatusLabel,
QLabel#templateStatusLabel, QLabel#backupStatusLabel, QLabel#lastBackupLabel,
QLabel#autostartCommandLabel, QLabel#autostartStatusLabel, QLabel#ledgerStatusLabel,
QLabel#fileStatusLabel, QLabel#resultCountLabel, QLabel#reminderTimeLabel,
QLabel#expiredHint, QLabel#summaryStatusLabel { color: %(text_secondary)s; font-size: %(small)spt; }
QLabel#filterHint { color: %(text_secondary)s; font-size: %(small)spt; }
QLabel#errorLabel { color: %(danger)s; font-size: %(small)spt; }

/* ---------- 表格 ---------- */
QTableWidget, QTableView {
    background: %(surface)s; border: 1px solid %(border)s;
    border-radius: %(radius_card)dpx; gridline-color: transparent;
    alternate-background-color: #FAFAFC;
    selection-background-color: %(primary_soft)s; selection-color: %(text)s;
}
QTableWidget::item { padding: 4px 8px; border-bottom: 1px solid %(divider)s; }
QTableWidget::item:selected { background: %(primary_soft)s; color: %(text)s; }
QHeaderView::section {
    background: %(surface_muted)s; color: %(text_secondary)s;
    border: none; border-bottom: 1px solid %(border)s;
    padding: 7px 8px; font-size: %(small)spt;
}
QTableCornerButton::section { background: %(surface_muted)s; border: none; }

/* ---------- 菜单 / 状态栏 ---------- */
QMenuBar { background: %(surface)s; border-bottom: 1px solid %(divider)s; padding: 2px 6px; }
QMenuBar::item { background: transparent; padding: 4px 10px; border-radius: 6px; }
QMenuBar::item:selected { background: %(surface_muted)s; }
QMenu { background: %(surface)s; border: 1px solid %(border)s; border-radius: 8px; padding: 6px; }
QMenu::item { padding: 6px 22px 6px 16px; border-radius: 6px; font-size: %(body)spt; }
QMenu::item:selected { background: %(primary_soft)s; color: %(primary_text)s; }
QMenu::separator { height: 1px; background: %(divider)s; margin: 4px 8px; }
QStatusBar { background: %(surface)s; border-top: 1px solid %(divider)s; color: %(text_secondary)s; }
QStatusBar::item { border: none; }
QPushButton#expiredNoticeButton {
    background: %(surface_muted)s; color: %(warning)s; border: 1px solid %(border)s;
    border-radius: 10px; padding: 3px 10px; font-size: %(small)spt;
}

/* ---------- 滚动条 ---------- */
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #D6D9DF; border-radius: 5px; min-height: 28px; }
QScrollBar::handle:vertical:hover { background: #C2C6CE; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: #D6D9DF; border-radius: 5px; min-width: 28px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }

/* ---------- 日历容器 ---------- */
QWidget#monthView, QWidget#weekView, QWidget#yearView, QWidget#calendarView,
QWidget#listView, QWidget#fileView, QWidget#ledgerView { background: %(surface_muted)s; }
QFrame#calendarCard {
    background: %(surface)s; border: 1px solid %(border)s;
    border-radius: %(radius_card)dpx;
}
QWidget#dayPanel { background: %(surface_muted)s; border-radius: %(radius_card)dpx; }
QWidget#dayPanelRow { background: %(surface)s; border: 1px solid %(border)s; border-radius: 8px; }
QLabel#monthTitleLabel { font-size: %(title)spt; font-weight: 700; }
QLabel#dayPanelDate { font-size: %(title)spt; font-weight: 700; }
QLabel#dayPanelSub, QLabel#dayPanelEmpty { color: %(text_secondary)s; font-size: %(small)spt; }
QLabel#dayPanelConflict { color: %(warning)s; font-size: %(small)spt; }
/* ---------- 提醒弹窗 ---------- */
QLabel#reminderNameLabel { font-size: %(title)spt; font-weight: 700; }
""" 
        % {
            "text": TEXT,
            "text_secondary": TEXT_SECONDARY,
            "text_tertiary": TEXT_TERTIARY,
            "text_disabled": TEXT_DISABLED,
            "surface": SURFACE,
            "surface_muted": SURFACE_MUTED,
            "surface_hover": SURFACE_HOVER,
            "border": BORDER,
            "divider": DIVIDER,
            "primary": PRIMARY,
            "primary_text": PRIMARY_TEXT,
            "primary_soft": PRIMARY_SOFT,
            "primary_soft_strong": PRIMARY_SOFT_STRONG,
            "danger": DANGER,
            "warning": WARNING,
            "radius_control": RADIUS_CONTROL,
            "radius_card": RADIUS_CARD,
            "font": FONT_FAMILY,
            "font_fallback": FONT_FALLBACK,
            "caption": FONT_PT_CAPTION,
            "small": FONT_PT_SMALL,
            "body": FONT_PT_BODY,
            "label": FONT_PT_LABEL,
            "title": FONT_PT_TITLE,
            "primary_rules": primary,
            "danger_rules": danger,
        }
    )


def apply_theme(app):
    """给 QApplication 挂全局主题；重复调用安全。"""
    app.setStyle("Fusion")
    app.setFont(app_font(FONT_PT_BODY))
    app.setStyleSheet(build_stylesheet())
    return app.styleSheet()
