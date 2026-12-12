"""建表迁移与数据库约束测试（SPEC 第 5 节数据模型）。"""

import sqlite3

import pytest

from app.bootstrap import bootstrap
from app.db.database import Database
from app.db.schema import DEFAULT_COLORS, EXPECTED_TABLES, SCHEMA_VERSION


@pytest.fixture()
def conn(tmp_path):
    database = Database(tmp_path / "zheli.db")
    connection = database.initialize()
    yield connection
    connection.close()


def _insert_schedule(conn, name="示例日程", schedule_type="single"):
    cursor = conn.execute(
        "INSERT INTO schedule (type, name, start_date, end_date)"
        " VALUES (?, ?, '2026-12-12', '2026-12-12')",
        (schedule_type, name),
    )
    return cursor.lastrowid


def test_all_tables_created(conn):
    tables = Database.table_names(conn)

    for expected in EXPECTED_TABLES:
        assert expected in tables
    assert "schema_meta" in tables


def test_schema_version_recorded(conn):
    assert Database.current_version(conn) == SCHEMA_VERSION


def test_initialize_is_idempotent(tmp_path):
    database = Database(tmp_path / "zheli.db")
    first = database.initialize()
    first.close()

    second = database.initialize()
    try:
        assert Database.current_version(second) == SCHEMA_VERSION
        color_count = second.execute("SELECT COUNT(*) AS c FROM color").fetchone()["c"]
        assert color_count == len(DEFAULT_COLORS)
    finally:
        second.close()


def test_eight_fixed_colors_seeded(conn):
    rows = conn.execute("SELECT id, hex_value, meaning FROM color ORDER BY id").fetchall()

    assert len(rows) == 8
    assert [row["id"] for row in rows] == list(range(1, 9))
    assert len({row["hex_value"] for row in rows}) == 8
    # FR-08：含义默认空
    assert all(row["meaning"] == "" for row in rows)


def test_wal_and_foreign_keys_enabled(conn):
    assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_integrity_check_passes(conn):
    assert Database.verify_integrity(conn) is True


def test_ledger_date_is_unique(conn):
    conn.execute(
        "INSERT INTO ledger (ledger_date, file_path, source, generated_at, updated_at)"
        " VALUES ('2026-12-12', 'a.txt', 'manual', '2026-12-12 10:00', '2026-12-12 10:00')"
    )

    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO ledger (ledger_date, file_path, source, generated_at, updated_at)"
            " VALUES ('2026-12-12', 'b.txt', 'llm', '2026-12-12 11:00', '2026-12-12 11:00')"
        )


def test_reminder_log_rejects_duplicate_occurrence(conn):
    schedule_id = _insert_schedule(conn)
    conn.execute(
        "INSERT INTO reminder_log (schedule_id, remind_at, status)"
        " VALUES (?, '2026-12-12 09:00', 'pending')",
        (schedule_id,),
    )

    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO reminder_log (schedule_id, remind_at, status)"
            " VALUES (?, '2026-12-12 09:00', 'pending')",
            (schedule_id,),
        )


def test_schedule_type_is_constrained(conn):
    with pytest.raises(sqlite3.IntegrityError):
        _insert_schedule(conn, schedule_type="daily")


def test_deleting_schedule_cascades_colors(conn):
    schedule_id = _insert_schedule(conn)
    conn.execute(
        "INSERT INTO schedule_color (schedule_id, color_id) VALUES (?, 1)",
        (schedule_id,),
    )

    conn.execute("DELETE FROM schedule WHERE id = ?", (schedule_id,))

    remaining = conn.execute(
        "SELECT COUNT(*) AS c FROM schedule_color WHERE schedule_id = ?", (schedule_id,)
    ).fetchone()["c"]
    assert remaining == 0


def test_bootstrap_prepares_data_directory(isolated_data_dir, tmp_path):
    context = bootstrap(tmp_path / "config.local.json")
    try:
        assert context.db.path.exists()
        assert (isolated_data_dir / "files").is_dir()
        assert (isolated_data_dir / "backup").is_dir()
    finally:
        context.close()
