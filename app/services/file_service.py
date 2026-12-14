"""文件管理（FR-10）：按"日期/目录名"组织存储，单文件 ≤200MB。"""

import hashlib
import re
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from app.core.result import Err, Ok
from app.services.rules import parse_date

MAX_FILE_SIZE = 200 * 1024 * 1024
DIR_NAME_MAX_LENGTH = 50
UPLOADED_AT_FORMAT = "%Y-%m-%d %H:%M:%S"
INVALID_CHARS = re.compile(r'[\\/:*?"<>|\r\n\t]')

# 便于按大小分块计算 sha256，避免整文件读入内存
HASH_CHUNK = 1024 * 1024


@dataclass
class FileRecord:
    id: int
    upload_date: str
    dir_name: str
    original_name: str
    stored_path: str
    size: int
    sha256: str
    uploaded_at: str

    def exists(self):
        return Path(self.stored_path).is_file()

    def size_text(self):
        value = float(self.size)
        for unit in ("B", "KB", "MB", "GB"):
            if value < 1024 or unit == "GB":
                return "%.0f %s" % (value, unit) if unit == "B" else "%.1f %s" % (value, unit)
            value /= 1024
        return "%.1f GB" % value


class FileService:
    def __init__(self, conn, config):
        self._conn = conn
        self._config = config

    # ---------- 路径 ----------

    @property
    def root(self):
        return Path(self._config.data_dir) / "files"

    def dir_path(self, date_text, dir_name):
        return str(self.root / date_text / dir_name)

    # ---------- 上传 ----------

    def upload(self, date_text, dir_name, paths):
        if parse_date(date_text) is None:
            return Err("DATE_INVALID", "日期格式应为 YYYY-MM-DD")
        name_check = self._validate_dir_name(dir_name)
        if not name_check.ok:
            return name_check
        dir_name = name_check.value

        sources = [Path(path) for path in (paths or [])]
        if not sources:
            return Err("FILE_REQUIRED", "请选择要上传的文件")
        for source in sources:
            if not source.is_file():
                return Err("FILE_NOT_FOUND", "文件不存在：%s" % source.name)
            if source.stat().st_size > MAX_FILE_SIZE:
                return Err(
                    "FILE_TOO_LARGE",
                    "超出大小限制（单文件上限 200MB）：%s" % source.name,
                )

        target_dir = Path(self.dir_path(date_text, dir_name))
        target_dir.mkdir(parents=True, exist_ok=True)

        records = []
        duplicates = []
        now = datetime.now().strftime(UPLOADED_AT_FORMAT)
        for source in sources:
            digest = self._sha256(source)
            if self._find_duplicate(
                date_text, dir_name, source.name, digest
            ) is not None:
                # 同日同目录已有同名同内容文件：跳过拷贝，仅提示
                duplicates.append(source.name)
                continue
            target = self._unique_target(target_dir, source.name)
            shutil.copy2(str(source), str(target))
            size = target.stat().st_size
            cursor = self._conn.execute(
                "INSERT INTO file_record"
                " (upload_date, dir_name, original_name, stored_path, size, sha256, uploaded_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    date_text,
                    dir_name,
                    source.name,
                    str(target),
                    size,
                    digest,
                    now,
                ),
            )
            records.append(
                FileRecord(
                    id=cursor.lastrowid,
                    upload_date=date_text,
                    dir_name=dir_name,
                    original_name=source.name,
                    stored_path=str(target),
                    size=size,
                    sha256=digest,
                    uploaded_at=now,
                )
            )
        return Ok(records, extra={"duplicates": duplicates})

    # ---------- 查询 ----------

    def list_by_date(self, date_text):
        rows = self._conn.execute(
            "SELECT * FROM file_record WHERE upload_date = ?"
            " ORDER BY dir_name, original_name, id",
            (date_text,),
        ).fetchall()
        return [self._to_record(row) for row in rows]

    def list_dirs(self, date_text):
        rows = self._conn.execute(
            "SELECT DISTINCT dir_name FROM file_record WHERE upload_date = ?"
            " ORDER BY dir_name",
            (date_text,),
        ).fetchall()
        return [row["dir_name"] for row in rows]

    def get(self, record_id):
        row = self._conn.execute(
            "SELECT * FROM file_record WHERE id = ?", (record_id,)
        ).fetchone()
        return self._to_record(row) if row else None

    # ---------- 删除 ----------

    def delete(self, record_id):
        """删除一条文件记录及其磁盘文件；磁盘文件缺失时仅删记录。"""
        record = self.get(record_id)
        if record is None:
            return Err("FILE_NOT_FOUND", "文件记录不存在")
        self._conn.execute(
            "DELETE FROM file_record WHERE id = ?", (record_id,)
        )
        try:
            Path(record.stored_path).unlink()
        except OSError:
            pass
        return Ok(record)

    # ---------- 内部 ----------

    def _find_duplicate(self, date_text, dir_name, original_name, sha256):
        return self._conn.execute(
            "SELECT id FROM file_record"
            " WHERE upload_date = ? AND dir_name = ?"
            " AND original_name = ? AND sha256 = ? LIMIT 1",
            (date_text, dir_name, original_name, sha256),
        ).fetchone()

    def _validate_dir_name(self, dir_name):
        text = (dir_name or "").strip()
        if not text:
            return Err("DIR_NAME_REQUIRED", "目录名必填")
        if len(text) > DIR_NAME_MAX_LENGTH:
            return Err(
                "DIR_NAME_TOO_LONG", "目录名不能超过 %d 字" % DIR_NAME_MAX_LENGTH
            )
        if INVALID_CHARS.search(text) or text in (".", ".."):
            return Err("DIR_NAME_INVALID", "目录名不能包含 \\ / : * ? \" < > | 等字符")
        return Ok(text)

    @staticmethod
    def _unique_target(target_dir, file_name):
        candidate = target_dir / file_name
        if not candidate.exists():
            return candidate
        stem = Path(file_name).stem
        suffix = Path(file_name).suffix
        index = 1
        while True:
            candidate = target_dir / ("%s(%d)%s" % (stem, index, suffix))
            if not candidate.exists():
                return candidate
            index += 1

    @staticmethod
    def _sha256(path):
        digest = hashlib.sha256()
        with open(str(path), "rb") as handle:
            for chunk in iter(lambda: handle.read(HASH_CHUNK), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _to_record(row):
        return FileRecord(
            id=row["id"],
            upload_date=row["upload_date"],
            dir_name=row["dir_name"],
            original_name=row["original_name"],
            stored_path=row["stored_path"],
            size=row["size"],
            sha256=row["sha256"],
            uploaded_at=row["uploaded_at"],
        )
