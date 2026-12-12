"""数据备份测试（FR-14 / TC-14.1、TC-14.2）。"""

import zipfile
from datetime import datetime
from pathlib import Path

import pytest

import app.services.backup_service as backup_module
from app.bootstrap import bootstrap
from app.services.backup_service import BackupService
from app.services.file_service import FileService


@pytest.fixture()
def context(isolated_data_dir, tmp_path):
    ctx = bootstrap(tmp_path / "config.local.json")
    yield ctx
    ctx.close()


@pytest.fixture()
def service(context):
    return BackupService(context.conn, context.config, context.db.path)


def seed(context, tmp_path):
    folder = tmp_path / "incoming"
    folder.mkdir(exist_ok=True)
    path = folder / "a.txt"
    path.write_text("回归记录", encoding="utf-8")
    FileService(context.conn, context.config).upload(
        "2026-12-12", "版本验证", [str(path)]
    )
    ledger_dir = Path(context.config.data_dir) / "ledgers"
    ledger_dir.mkdir(parents=True, exist_ok=True)
    (ledger_dir / "2026-12-12.md").write_text("# 台账\n内容", encoding="utf-8")


def test_default_backup_dir(context, service):
    assert service.backup_dir == Path(context.config.data_dir) / "backup"


def test_backup_contains_db_files_and_ledgers(context, service, tmp_path):
    # TC-14.1
    seed(context, tmp_path)

    result = service.run()

    assert result.ok
    archive_path = Path(result.value)
    assert archive_path.is_file()
    assert archive_path.parent == Path(context.config.data_dir) / "backup"
    with zipfile.ZipFile(str(archive_path)) as archive:
        names = archive.namelist()
        assert "zheli.db" in names
        assert "files/2026-12-12/版本验证/a.txt" in names
        assert "ledgers/2026-12-12.md" in names
        assert "config.local.json" in names


def test_backup_file_name_has_timestamp(context, service):
    result = service.run(now=datetime(2026, 12, 12, 9, 30, 15))

    assert Path(result.value).name == "zheli-backup-20261212-093015.zip"


def test_backup_database_is_readable(context, service, tmp_path):
    seed(context, tmp_path)
    archive_path = Path(service.run().value)

    extract_dir = tmp_path / "restore"
    with zipfile.ZipFile(str(archive_path)) as archive:
        archive.extract("zheli.db", str(extract_dir))

    import sqlite3

    conn = sqlite3.connect(str(extract_dir / "zheli.db"))
    try:
        count = conn.execute("SELECT COUNT(*) FROM file_record").fetchone()[0]
    finally:
        conn.close()
    assert count == 1


def test_backup_dir_can_be_changed(context, service, tmp_path):
    # TC-14.2
    target = tmp_path / "mybackup"

    changed = service.set_backup_dir(str(target))
    result = service.run()

    assert changed.ok
    assert result.ok
    assert Path(result.value).parent == target
    assert str(context.config.get("backup.dir")) == str(target)


def test_invalid_backup_dir_is_rejected(service, tmp_path):
    blocking = tmp_path / "file.txt"
    blocking.write_text("x", encoding="utf-8")

    result = service.set_backup_dir(str(blocking / "sub"))

    assert result.code == "BACKUP_DIR_INVALID"


def test_rotation_keeps_latest(context, service, tmp_path, monkeypatch):
    monkeypatch.setattr(backup_module, "KEEP_BACKUPS", 3)
    for index in range(5):
        service.run(now=datetime(2026, 12, 12, 10, index, 0))

    backups = service.list_backups()

    assert len(backups) == 3
    assert backups[0].name == "zheli-backup-20261212-100400.zip"


def test_daily_auto_backup_runs_once(context, service):
    first = service.run_daily_if_due(now=datetime(2026, 12, 12, 9, 0))
    second = service.run_daily_if_due(now=datetime(2026, 12, 12, 18, 0))

    assert first is not None and first.ok
    assert second is None
    assert len(service.list_backups()) == 1
    assert context.config.get("backup.last_auto_date") == "2026-12-12"


def test_daily_auto_backup_runs_next_day(context, service):
    service.run_daily_if_due(now=datetime(2026, 12, 12, 9, 0))

    third = service.run_daily_if_due(now=datetime(2026, 12, 13, 9, 0))

    assert third is not None and third.ok
    assert len(service.list_backups()) == 2


def test_last_backup_reported(context, service):
    assert service.last_backup() is None

    result = service.run(now=datetime(2026, 12, 12, 11, 0, 0))

    assert service.last_backup() == Path(result.value)
