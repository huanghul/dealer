"""文件管理页：选择日期与目录上传、查看列表、打开目录（FR-10）。"""

from pathlib import Path

from PyQt5.QtCore import QDate, QUrl
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import (
    QComboBox,
    QDateEdit,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.services.file_service import FileService

DATE_DISPLAY = "yyyy-MM-dd"


class FileView(QWidget):
    def __init__(self, context, parent=None):
        super().__init__(parent)
        self.setObjectName("fileView")
        self._service = FileService(context.conn, context.config)

        self.date_edit = QDateEdit(QDate.currentDate())
        self.date_edit.setObjectName("fileDateEdit")
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat(DATE_DISPLAY)
        self.date_edit.dateChanged.connect(self._on_date_changed)

        self.dir_combo = QComboBox()
        self.dir_combo.setObjectName("fileDirCombo")
        self.dir_combo.setEditable(True)
        self.dir_combo.setMinimumWidth(180)
        self.dir_combo.lineEdit().setPlaceholderText("目录名，如：版本验证")

        self.upload_button = QPushButton("选择文件上传")
        self.upload_button.setObjectName("uploadButton")
        self.upload_button.clicked.connect(self.choose_files)

        self.open_button = QPushButton("打开目录")
        self.open_button.setObjectName("openDirButton")
        self.open_button.clicked.connect(self.open_directory)

        self.status_label = QLabel("")
        self.status_label.setObjectName("fileStatusLabel")

        header = QHBoxLayout()
        header.addWidget(QLabel("日期"))
        header.addWidget(self.date_edit)
        header.addSpacing(8)
        header.addWidget(QLabel("目录"))
        header.addWidget(self.dir_combo, 1)
        header.addWidget(self.upload_button)
        header.addWidget(self.open_button)

        self.table = QTableWidget(0, 4)
        self.table.setObjectName("fileTable")
        self.table.setHorizontalHeaderLabels(["目录", "文件名", "大小", "上传时间"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        table_header = self.table.horizontalHeader()
        table_header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        table_header.setSectionResizeMode(1, QHeaderView.Stretch)
        table_header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        table_header.setSectionResizeMode(3, QHeaderView.ResizeToContents)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addLayout(header)
        layout.addWidget(self.status_label)
        layout.addWidget(self.table)

        self.refresh()

    # ---------- 状态 ----------

    def selected_date(self):
        return self.date_edit.date().toString(DATE_DISPLAY)

    def selected_dir(self):
        return self.dir_combo.currentText().strip()

    def refresh(self):
        records = self._service.list_by_date(self.selected_date())
        self.table.setRowCount(len(records))
        for row, record in enumerate(records):
            self.table.setItem(row, 0, QTableWidgetItem(record.dir_name))
            self.table.setItem(row, 1, QTableWidgetItem(record.original_name))
            self.table.setItem(row, 2, QTableWidgetItem(record.size_text()))
            self.table.setItem(row, 3, QTableWidgetItem(record.uploaded_at))
        self._sync_dir_options()
        return records

    def _sync_dir_options(self):
        current = self.dir_combo.currentText()
        dirs = self._service.list_dirs(self.selected_date())
        self.dir_combo.blockSignals(True)
        self.dir_combo.clear()
        self.dir_combo.addItems(dirs)
        if current:
            self.dir_combo.setCurrentText(current)
        self.dir_combo.blockSignals(False)

    def _on_date_changed(self, _date):
        self.refresh()

    def row_count(self):
        return self.table.rowCount()

    # ---------- 操作 ----------

    def choose_files(self):
        paths, _selected_filter = QFileDialog.getOpenFileNames(
            self, "选择要上传的文件", "", "全部文件 (*.*)"
        )
        if not paths:
            return None
        return self.upload_paths(paths)

    def upload_paths(self, paths):
        result = self._service.upload(
            self.selected_date(), self.selected_dir(), paths
        )
        if not result.ok:
            self.status_label.setText(result.message)
            return result
        self.refresh()
        self.status_label.setText("已上传 %d 个文件" % len(result.value))
        return result

    def open_directory(self):
        path = self.current_directory()
        if path is None:
            self.status_label.setText("请先选择或输入目录名")
            return None
        if not Path(path).is_dir():
            self.status_label.setText("目录尚不存在，请先上传文件")
            return None
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        self.status_label.setText("已打开：%s" % path)
        return path

    def current_directory(self):
        dir_name = self.selected_dir()
        if not dir_name:
            return None
        return self._service.dir_path(self.selected_date(), dir_name)
