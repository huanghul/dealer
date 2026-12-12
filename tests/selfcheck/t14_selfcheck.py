"""T-14 自测：数据备份（FR-14 / TC-14.1、TC-14.2）。"""

import os
import sqlite3
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ZHELI_CONFIG", None)
os.environ.pop("ZHELI_DATA_DIR", None)

from PyQt5.QtWidgets import QApplication

import app.services.backup_service as backup_module
from app.bootstrap import bootstrap
from app.services.backup_service import BackupService
from app.services.file_service import FileService
from app.ui.settings_dialog import BackupSettingsTab, SettingsDialog

failures = []


def check(title, condition, detail=""):
    if condition:
        print("[PASS] %s" % title)
    else:
        print("[FAIL] %s %s" % (title, detail))
        failures.append(title)


def main():
    workspace = Path(tempfile.mkdtemp(prefix="zheli-t14-"))
    os.environ["ZHELI_DATA_DIR"] = str(workspace / "data")
    context = bootstrap(workspace / "config.local.json")
    app = QApplication.instance() or QApplication([])
    service = BackupService(context.conn, context.config, context.db.path)

    # 造数据：文件 + 台账
    incoming = workspace / "incoming"
    incoming.mkdir()
    path = incoming / "回归记录.txt"
    path.write_text("回归用例 20 条", encoding="utf-8")
    FileService(context.conn, context.config).upload("2026-12-12", "版本验证", [str(path)])
    ledger_dir = Path(context.config.data_dir) / "ledgers"
    ledger_dir.mkdir(parents=True, exist_ok=True)
    (ledger_dir / "2026-12-12.md").write_text("# 台账\n内容", encoding="utf-8")

    check(
        "默认备份目录为 数据目录/backup",
        service.backup_dir == Path(context.config.data_dir) / "backup",
        str(service.backup_dir),
    )

    # TC-14.1：立即备份 → zip 含 db 与 files
    result = service.run(now=datetime(2026, 12, 12, 18, 30, 0))
    check("备份成功", result.ok, str(result))
    archive_path = Path(result.value)
    check("备份文件位于默认目录", archive_path.parent == service.backup_dir, str(archive_path.parent))
    check("文件名含时间戳", archive_path.name == "zheli-backup-20261212-183000.zip", archive_path.name)
    with zipfile.ZipFile(str(archive_path)) as archive:
        names = archive.namelist()
    check("zip 含数据库", "zheli.db" in names, str(names))
    check("zip 含上传文件目录", "files/2026-12-12/版本验证/回归记录.txt" in names, str(names))
    check("zip 含台账目录", "ledgers/2026-12-12.md" in names, str(names))
    check("zip 含外部配置", "config.local.json" in names, str(names))

    # 备份的数据库可还原读取
    extract_dir = workspace / "restore"
    with zipfile.ZipFile(str(archive_path)) as archive:
        archive.extract("zheli.db", str(extract_dir))
    conn = sqlite3.connect(str(extract_dir / "zheli.db"))
    try:
        count = conn.execute("SELECT COUNT(*) FROM file_record").fetchone()[0]
    finally:
        conn.close()
    check("备份数据库可打开且数据完整", count == 1, str(count))

    # TC-14.2：修改备份目录后下次落到新目录
    target = workspace / "custom-backup"
    changed = service.set_backup_dir(str(target))
    second = service.run(now=datetime(2026, 12, 12, 19, 0, 0))
    check("可修改备份目录", changed.ok, str(changed))
    check(
        "下次备份落在新目录",
        second.ok and Path(second.value).parent == target,
        str(second),
    )

    # 非法目录报错且不静默
    blocking = workspace / "blocking.txt"
    blocking.write_text("x", encoding="utf-8")
    invalid = service.set_backup_dir(str(blocking / "sub"))
    check(
        "非法备份目录报错",
        (not invalid.ok) and invalid.code == "BACKUP_DIR_INVALID",
        str(invalid),
    )

    # 保留最近 30 份（用 3 份验证轮转逻辑）
    original_keep = backup_module.KEEP_BACKUPS
    backup_module.KEEP_BACKUPS = 3
    try:
        for minute in range(5):
            service.run(now=datetime(2026, 12, 13, 10, minute, 0))
        backups = service.list_backups()
    finally:
        backup_module.KEEP_BACKUPS = original_keep
    check("超出保留份数自动删除最旧", len(backups) == 3, str(len(backups)))
    check("保留的是最新三份", backups[0].name == "zheli-backup-20261213-100400.zip", backups[0].name)

    # 每日首次启动自动备份
    auto_first = service.run_daily_if_due(now=datetime(2026, 12, 14, 8, 0))
    auto_second = service.run_daily_if_due(now=datetime(2026, 12, 14, 20, 0))
    auto_next_day = service.run_daily_if_due(now=datetime(2026, 12, 15, 8, 0))
    check("启动时自动备份一次", auto_first is not None and auto_first.ok, str(auto_first))
    check("同日再次启动不重复备份", auto_second is None, str(auto_second))
    check("次日启动再次备份", auto_next_day is not None and auto_next_day.ok, str(auto_next_day))

    # 界面
    tab = BackupSettingsTab(context)
    check("备份页显示当前目录", tab.dir_edit.text() == str(target), tab.dir_edit.text())
    run_result = tab.run_backup()
    check(
        "界面立即备份成功并更新最近备份",
        run_result.ok
        and tab.status_label.text().startswith("备份完成：")
        and tab.last_label.text().startswith("最近备份：zheli-backup-"),
        tab.status_label.text(),
    )
    tab.close()

    dialog = SettingsDialog(context)
    titles = [dialog.tabs.tabText(index) for index in range(dialog.tabs.count())]
    check("设置对话框含备份页", titles == ["颜色", "大模型", "备份"], str(titles))
    dialog.close()

    context.close()

    print("")
    if failures:
        print("T-14 自测失败 %d 项：%s" % (len(failures), "、".join(failures)))
        return 1
    print("T-14 自测全部通过")
    del app
    return 0


if __name__ == "__main__":
    sys.exit(main())
