"""数据库表结构与迁移定义。

DDL 与 SPEC.md 第 5 节（v0.4.1）保持一致；版本号递增即新增一条迁移。
"""

SCHEMA_META_DDL = (
    "CREATE TABLE IF NOT EXISTS schema_meta ("
    "id INTEGER PRIMARY KEY CHECK (id = 1), "
    "version INTEGER NOT NULL)"
)

# FR-08：固定 8 色，色值不可增删改，仅含义可自定义
DEFAULT_COLORS = (
    (1, "#E53935", "红"),
    (2, "#FB8C00", "橙"),
    (3, "#FDD835", "黄"),
    (4, "#43A047", "绿"),
    (5, "#00ACC1", "青"),
    (6, "#1E88E5", "蓝"),
    (7, "#8E24AA", "紫"),
    (8, "#757575", "灰"),
)

V1_STATEMENTS = [
    """
    CREATE TABLE color (
      id INTEGER PRIMARY KEY,
      hex_value TEXT NOT NULL,
      meaning TEXT DEFAULT ''
    )
    """,
    """
    CREATE TABLE schedule (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      type TEXT NOT NULL CHECK(type IN ('single','multi','weekly')),
      name TEXT NOT NULL,
      content TEXT DEFAULT '',
      start_date TEXT NOT NULL,
      end_date TEXT NOT NULL,
      end_of_repeat TEXT,
      weekday INTEGER,
      reminder_enabled INTEGER NOT NULL DEFAULT 0,
      remind_start TEXT,
      remind_end TEXT,
      created_at TEXT,
      updated_at TEXT
    )
    """,
    """
    CREATE TABLE schedule_color (
      schedule_id INTEGER NOT NULL REFERENCES schedule(id) ON DELETE CASCADE,
      color_id INTEGER NOT NULL REFERENCES color(id),
      PRIMARY KEY (schedule_id, color_id)
    )
    """,
    """
    CREATE TABLE schedule_exception (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      schedule_id INTEGER NOT NULL REFERENCES schedule(id) ON DELETE CASCADE,
      occur_date TEXT NOT NULL,
      action TEXT NOT NULL CHECK(action IN ('modify','delete')),
      patch_json TEXT
    )
    """,
    """
    CREATE TABLE file_record (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      upload_date TEXT NOT NULL,
      dir_name TEXT NOT NULL,
      original_name TEXT NOT NULL,
      stored_path TEXT NOT NULL,
      size INTEGER NOT NULL,
      sha256 TEXT NOT NULL,
      uploaded_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE ledger_template (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      name TEXT NOT NULL UNIQUE,
      content TEXT NOT NULL,
      is_builtin INTEGER NOT NULL DEFAULT 1,
      updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE ledger (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      ledger_date TEXT NOT NULL UNIQUE,
      file_path TEXT NOT NULL,
      source TEXT NOT NULL CHECK(source IN ('llm','manual')),
      template_id INTEGER REFERENCES ledger_template(id),
      generated_at TEXT NOT NULL,
      updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE ledger_summary (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      range_start TEXT NOT NULL,
      range_end TEXT NOT NULL,
      file_path TEXT NOT NULL,
      source TEXT NOT NULL CHECK(source IN ('llm','manual')),
      generated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE reminder_log (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      schedule_id INTEGER NOT NULL,
      remind_at TEXT NOT NULL,
      status TEXT NOT NULL CHECK(status IN ('pending','fired','expired')),
      fired_at TEXT,
      UNIQUE (schedule_id, remind_at)
    )
    """,
    "CREATE INDEX idx_schedule_type ON schedule(type)",
    "CREATE INDEX idx_schedule_dates ON schedule(start_date, end_date)",
    "CREATE INDEX idx_file_record_date ON file_record(upload_date)",
    "CREATE INDEX idx_reminder_pending ON reminder_log(status, remind_at)",
]

for _id, _hex, _meaning in DEFAULT_COLORS:
    V1_STATEMENTS.append(
        "INSERT INTO color (id, hex_value, meaning) VALUES (%d, '%s', '%s')"
        % (_id, _hex, _meaning)
    )

SCHEMA_VERSION = 1

# (版本号, 该版本要执行的语句列表)
MIGRATIONS = [(1, V1_STATEMENTS)]

EXPECTED_TABLES = (
    "color",
    "schedule",
    "schedule_color",
    "schedule_exception",
    "file_record",
    "ledger_template",
    "ledger",
    "ledger_summary",
    "reminder_log",
)
