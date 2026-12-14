"""SQLite 连接管理与建表迁移。

NFR-08：启用 WAL 与写事务，异常退出不丢数据。
"""

import sqlite3
from pathlib import Path

from app.db.schema import MIGRATIONS, SCHEMA_META_DDL

DB_FILENAME = "zheli.db"


class DatabaseError(Exception):
    """数据库不可用或损坏。"""


class Database:
    def __init__(self, db_path):
        self._path = Path(db_path)

    @property
    def path(self):
        return self._path

    def connect(self):
        self._path.parent.mkdir(parents=True, exist_ok=True)
        try:
            # check_same_thread=False：LLM 生成等后台线程任务会复用该连接；
            # 底层 SQLite 以串行模式编译，单写多读场景安全
            conn = sqlite3.connect(str(self._path), check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.isolation_level = None  # 自动提交，事务由调用方显式控制
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA synchronous=NORMAL")
        except sqlite3.Error as exc:
            raise DatabaseError("数据库无法打开：%s（%s）" % (self._path, exc))
        return conn

    def initialize(self):
        """建表并把结构升级到最新版本，可重复执行。"""
        conn = self.connect()
        try:
            conn.execute(SCHEMA_META_DDL)
            current = self.current_version(conn)
            for version, statements in MIGRATIONS:
                if version <= current:
                    continue
                self._apply(conn, version, statements)
            return conn
        except Exception:
            conn.close()
            raise

    def _apply(self, conn, version, statements):
        conn.execute("BEGIN")
        try:
            for statement in statements:
                conn.execute(statement)
            conn.execute(
                "INSERT OR REPLACE INTO schema_meta (id, version) VALUES (1, ?)",
                (version,),
            )
            conn.execute("COMMIT")
        except sqlite3.Error as exc:
            conn.execute("ROLLBACK")
            raise DatabaseError("数据库迁移失败（版本 %d）：%s" % (version, exc))

    @staticmethod
    def current_version(conn):
        row = conn.execute("SELECT version FROM schema_meta WHERE id = 1").fetchone()
        return int(row["version"]) if row else 0

    @staticmethod
    def verify_integrity(conn):
        """返回 True 表示完整性检查通过（SPEC 第 7 节：数据库损坏检测）。"""
        try:
            row = conn.execute("PRAGMA integrity_check").fetchone()
        except sqlite3.Error as exc:
            raise DatabaseError("完整性检查失败：%s" % exc)
        return bool(row) and row[0] == "ok"

    @staticmethod
    def table_names(conn):
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"
        ).fetchall()
        return [row["name"] for row in rows]
