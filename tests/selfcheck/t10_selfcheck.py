"""T-10 自测：文件管理（FR-10 / TC-10.1~TC-10.3）。"""

import os
import sys
import tempfile
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ZHELI_CONFIG", None)
os.environ.pop("ZHELI_DATA_DIR", None)

from PyQt5.QtWidgets import QApplication

import app.services.file_service as file_service_module
from app.bootstrap import bootstrap
from app.services.file_service import FileService
from app.ui.file_view import FileView
from app.ui.main_window import MainWindow

failures = []


def check(title, condition, detail=""):
    if condition:
        print("[PASS] %s" % title)
    else:
        print("[FAIL] %s %s" % (title, detail))
        failures.append(title)


def main():
    workspace = Path(tempfile.mkdtemp(prefix="zheli-t10-"))
    os.environ["ZHELI_DATA_DIR"] = str(workspace / "data")
    context = bootstrap(workspace / "config.local.json")
    app = QApplication.instance() or QApplication([])
    service = FileService(context.conn, context.config)

    incoming = workspace / "incoming"
    incoming.mkdir()

    def make(name, content=b"hello"):
        path = incoming / name
        path.write_bytes(content)
        return str(path)

    today = date.today().strftime("%Y-%m-%d")

    # TC-10.1：按 日期/目录名 落盘
    result = service.upload(today, "版本验证", [make("a.txt")])
    expected = Path(context.config.data_dir) / "files" / today / "版本验证" / "a.txt"
    check("上传成功", result.ok)
    check(
        "落盘路径为 数据目录/files/日期/目录名/文件名",
        expected.is_file() and Path(result.value[0].stored_path) == expected,
        str(expected),
    )
    check("列表可见该文件", [r.original_name for r in service.list_by_date(today)] == ["a.txt"])
    check("记录含大小与 sha256", result.value[0].size == 5 and len(result.value[0].sha256) == 64)

    # TC-10.2：超出大小限制不落盘
    original_limit = file_service_module.MAX_FILE_SIZE
    file_service_module.MAX_FILE_SIZE = 4
    try:
        oversize = service.upload(today, "超限目录", [make("big.txt", b"12345")])
    finally:
        file_service_module.MAX_FILE_SIZE = original_limit
    check("超限被拒绝", (not oversize.ok) and oversize.code == "FILE_TOO_LARGE")
    check("错误提示包含超出大小限制", "超出大小限制" in oversize.message, oversize.message)
    check(
        "超限文件未落盘",
        not (Path(context.config.data_dir) / "files" / today / "超限目录" / "big.txt").exists(),
    )
    check("超限目录无记录", service.list_dirs(today) == ["版本验证"], str(service.list_dirs(today)))

    # TC-10.3：同日同名目录合并
    service.upload(today, "版本验证", [make("b.txt")])
    records = service.list_by_date(today)
    check("同日同名目录合并展示", [r.original_name for r in records] == ["a.txt", "b.txt"], str([r.original_name for r in records]))
    check(
        "两个文件位于同一目录",
        len({Path(r.stored_path).parent for r in records}) == 1,
    )

    # 同名文件自动加序号
    service.upload(today, "版本验证", [make("a.txt", b"second")])
    names = [Path(r.stored_path).name for r in service.list_by_date(today)]
    check("同名文件自动加序号", "a(1).txt" in names, str(names))

    # 目录名校验
    check("目录名必填", service.upload(today, "", [make("c.txt")]).code == "DIR_NAME_REQUIRED")
    check("目录名不能含路径分隔符", service.upload(today, "a/b", [make("c.txt")]).code == "DIR_NAME_INVALID")
    check("文件类型不限", service.upload(today, "混合", [make("x.weird", b"z")]).ok)

    # 界面
    widget = FileView(context)
    widget.dir_combo.setCurrentText("版本验证")
    widget.refresh()
    rows = widget.row_count()
    check("界面列表展示当日文件", rows >= 3, str(rows))
    check("目录下拉包含已有目录", widget.dir_combo.findText("版本验证") >= 0)
    check("可取得目录路径", Path(widget.current_directory()).is_dir())

    upload_result = widget.upload_paths([make("d.txt")])
    check("界面内上传成功", upload_result.ok and widget.status_label.text() == "已上传 1 个文件")

    widget.close()

    window = MainWindow(context)
    check("主窗口含文件管理页签", window.tabs.indexOf(window.file_view) >= 0)
    window.tabs.setCurrentWidget(window.file_view)
    check("切换到文件管理页有数据", window.file_view.row_count() >= 3)
    window.close()

    context.close()

    print("")
    if failures:
        print("T-10 自测失败 %d 项：%s" % (len(failures), "、".join(failures)))
        return 1
    print("T-10 自测全部通过")
    del app
    return 0


if __name__ == "__main__":
    sys.exit(main())
