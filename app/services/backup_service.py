"""数据备份（FR-14）：db + 文件 + 台账 + 脱敏后外部配置打 zip，保留最近 30 份。"""

import json
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from app.core.result import Err, Ok

KEEP_BACKUPS = 30
NAME_PREFIX = "zheli-backup-"
NAME_STAMP = "%Y%m%d-%H%M%S"
AUTO_DATE_KEY = "backup.last_auto_date"
BACKUP_DIR_KEY = "backup.dir"


class BackupService:
    def __init__(self, conn, config, db_path=None):
        self._conn = conn
        self._config = config
        self._db_path = Path(db_path) if db_path else None

    # ---------- 目录 ----------

    @property
    def backup_dir(self):
        configured = str(self._config.get(BACKUP_DIR_KEY, "") or "").strip()
        if configured:
            return Path(configured)
        return Path(self._config.data_dir) / "backup"

    def set_backup_dir(self, path_text):
        text = (path_text or "").strip()
        if not text:
            return Err("BACKUP_DIR_REQUIRED", "备份目录不能为空")
        target = Path(text)
        try:
            target.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            return Err("BACKUP_DIR_INVALID", "备份目录不可用：%s" % exc)
        if not _is_writable(target):
            return Err("BACKUP_DIR_INVALID", "备份目录不可写：%s" % target)
        self._config.set(BACKUP_DIR_KEY, str(target))
        self._config.save()
        return Ok(str(target))

    # ---------- 备份 ----------

    def run(self, now=None):
        stamp = (now or datetime.now()).strftime(NAME_STAMP)
        target_dir = self.backup_dir
        try:
            target_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            return Err("BACKUP_DIR_INVALID", "备份目录不可写：%s" % exc)
        if not _is_writable(target_dir):
            return Err("BACKUP_DIR_INVALID", "备份目录不可写：%s" % target_dir)

        zip_path = target_dir / ("%s%s.zip" % (NAME_PREFIX, stamp))
        try:
            with tempfile.TemporaryDirectory(prefix="zheli-backup-") as workdir:
                db_copy = Path(workdir) / "zheli.db"
                self._dump_database(db_copy)
                with zipfile.ZipFile(str(zip_path), "w", zipfile.ZIP_DEFLATED) as archive:
                    archive.write(str(db_copy), "zheli.db")
                    self._add_tree(archive, Path(self._config.data_dir) / "files", "files")
                    self._add_tree(
                        archive, Path(self._config.data_dir) / "ledgers", "ledgers"
                    )
                    config_path = getattr(self._config, "path", None)
                    if config_path and Path(config_path).is_file():
                        # 脱敏后再打入备份：密钥类字段不随备份文件外泄
                        sanitized = _sanitize_config(Path(config_path))
                        sanitized_path = Path(workdir) / "config.local.json"
                        sanitized_path.write_text(sanitized, encoding="utf-8")
                        archive.write(str(sanitized_path), "config.local.json")
        except (OSError, sqlite3.Error, zipfile.BadZipFile) as exc:
            return Err("BACKUP_FAILED", "备份失败：%s" % exc)

        self._rotate(target_dir)
        return Ok(str(zip_path))

    def run_daily_if_due(self, now=None):
        """每日首次启动自动备份；同日重复启动不再执行。"""
        today_text = (now or datetime.now()).strftime("%Y-%m-%d")
        if str(self._config.get(AUTO_DATE_KEY, "") or "") == today_text:
            return None
        result = self.run(now)
        if result.ok:
            self._config.set(AUTO_DATE_KEY, today_text)
            self._config.save()
        return result

    def list_backups(self):
        directory = self.backup_dir
        if not directory.is_dir():
            return []
        return sorted(directory.glob("%s*.zip" % NAME_PREFIX), reverse=True)

    def last_backup(self):
        backups = self.list_backups()
        return backups[0] if backups else None

    # ---------- 内部 ----------

    def _dump_database(self, target):
        conn = sqlite3.connect(str(target))
        try:
            self._conn.backup(conn)
        finally:
            conn.close()

    @staticmethod
    def _add_tree(archive, root, arc_prefix):
        if not root.is_dir():
            return
        for path in sorted(root.rglob("*")):
            if path.is_file():
                archive.write(
                    str(path),
                    "%s/%s" % (arc_prefix, path.relative_to(root).as_posix()),
                )

    @staticmethod
    def _rotate(directory):
        backups = sorted(directory.glob("%s*.zip" % NAME_PREFIX))
        for stale in backups[:-KEEP_BACKUPS] if len(backups) > KEEP_BACKUPS else []:
            try:
                stale.unlink()
            except OSError:
                pass


SENSITIVE_KEYS = ("api_key",)
SENSITIVE_MASK = "***"


def _sanitize_config(config_path):
    """读取外部配置并抹除敏感字段（如 llm.api_key），返回脱敏后的 JSON 文本。"""
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "{}"
    llm = data.get("llm")
    if isinstance(llm, dict):
        for key in SENSITIVE_KEYS:
            if llm.get(key):
                llm[key] = SENSITIVE_MASK
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)


def _is_writable(directory):
    probe = directory / ".zheli-write-test"
    try:
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False
