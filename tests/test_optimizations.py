"""v0.4.18 优化项测试：

- weekly "仅本次"改期落入目标日后可见且可提醒
- 提醒日志清理 / 过期明细上限
- 备份配置脱敏
- 文件重复上传跳过与删除
- docx 损坏容错、xlsx 数值单元格提取
- Python 3.8 语法守卫
"""

import ast
import json
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.bootstrap import bootstrap
from app.db.database import Database
from app.services.backup_service import BackupService, _sanitize_config
from app.services.conflict import MAX_WEEKLY_SCAN, ConflictChecker
from app.services.file_service import FileService
from app.services.ledger_service import LedgerService
from app.services.reminder_engine import ReminderEngine
from app.services.schedule_service import (
    ScheduleIn,
    SchedulePatch,
    ScheduleService,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def day_text(offset=0):
    return (date.today() + timedelta(days=offset)).strftime("%Y-%m-%d")


@pytest.fixture()
def conn(tmp_path):
    database = Database(tmp_path / "zheli.db")
    connection = database.initialize()
    yield connection
    connection.close()


@pytest.fixture()
def service(conn):
    return ScheduleService(conn)


def create_weekly(service, weekday, remind="09:00"):
    start = date.today() + timedelta(days=7)
    # 对齐到目标星期
    start += timedelta(days=(weekday - start.isoweekday()) % 7)
    return service.create(
        ScheduleIn(
            name="每周例会",
            start_date=start.strftime("%Y-%m-%d"),
            color_ids=(1,),
            reminder_enabled=True,
            remind_time=remind,
            weekday=weekday,
        )
    ).value


# ---------- weekly 改期例外在目标日期可见 ----------

def test_moved_occurrence_visible_on_target_date(service):
    weekly = create_weekly(service, weekday=1)  # 周一
    first_occur = parse_date = datetime.strptime(
        weekly.start_date, "%Y-%m-%d"
    ).date()
    target = first_occur + timedelta(days=2)  # 改期到周三
    assert target >= date.today()

    moved = service.update(
        weekly.id,
        SchedulePatch(occur_date=target.strftime("%Y-%m-%d")),
        scope="once",
        occur_date=first_occur.strftime("%Y-%m-%d"),
    )
    assert moved.ok

    target_text = target.strftime("%Y-%m-%d")
    # 目标日期（周三）能看到该出现次
    views = service.list_by_date(target_text)
    assert any(view.id == weekly.id for view in views)
    # 原日期（周一）不再出现
    origin_views = service.list_by_date(first_occur.strftime("%Y-%m-%d"))
    assert all(view.id != weekly.id for view in origin_views)
    # 提醒点也跟随到目标日期
    points = service.reminder_points(
        target_text, target_text
    )
    assert (weekly.id, "%s 09:00" % target_text) in points


# ---------- 提醒日志清理与过期明细上限 ----------

@pytest.fixture()
def engine(qapp, service):
    return ReminderEngine(service)


def test_purge_old_removes_finished_logs(engine, service, conn):
    old = (datetime.now() - timedelta(days=120)).strftime("%Y-%m-%d %H:%M")
    recent = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d %H:%M")
    conn.execute(
        "INSERT INTO reminder_log (schedule_id, remind_at, status)"
        " VALUES (999001, ?, 'fired')",
        (old,),
    )
    conn.execute(
        "INSERT INTO reminder_log (schedule_id, remind_at, status)"
        " VALUES (999002, ?, 'expired')",
        (old,),
    )
    conn.execute(
        "INSERT INTO reminder_log (schedule_id, remind_at, status)"
        " VALUES (999003, ?, 'fired')",
        (recent,),
    )

    removed = engine.purge_old()

    assert removed == 2
    remaining = conn.execute(
        "SELECT remind_at FROM reminder_log ORDER BY remind_at"
    ).fetchall()
    assert [row["remind_at"] for row in remaining] == [recent]


def test_expired_details_respects_limit(engine, conn):
    for index in range(5):
        conn.execute(
            "INSERT INTO reminder_log (schedule_id, remind_at, status)"
            " VALUES (?, ?, 'expired')",
            (999100 + index, "2026-01-0%d 08:00" % (index + 1)),
        )

    assert len(engine.expired_details(limit=3)) == 3
    assert len(engine.expired_details()) == 5


def test_materialize_queries_only_horizon_rows(engine, service):
    """物化不受历史日志影响：旧 fired 行存在时幂等性仍成立。"""
    moment = datetime.now().replace(second=0, microsecond=0) + timedelta(minutes=5)
    service.create(
        ScheduleIn(
            name="提醒日程",
            start_date=moment.strftime("%Y-%m-%d"),
            color_ids=(1,),
            reminder_enabled=True,
            remind_time=moment.strftime("%H:%M"),
        )
    )
    engine.materialize()
    engine.materialize()
    rows = engine._conn.execute(
        "SELECT * FROM reminder_log WHERE status = 'pending'"
    ).fetchall()
    assert len(rows) == 1


# ---------- 冲突检测截断提示 ----------

def test_weekly_scan_truncation_flag(service):
    checker = ConflictChecker(service)
    start = (date.today() + timedelta(days=1)).strftime("%Y-%m-%d")
    checker.check_input(
        "weekly", start, weekday=2, remind_start_time="10:00"
    )
    assert checker.last_scan_truncated is True

    near_end = (date.today() + timedelta(days=7)).strftime("%Y-%m-%d")
    checker.check_input(
        "weekly", start, weekday=2, remind_start_time="10:00",
        end_of_repeat=near_end,
    )
    assert checker.last_scan_truncated is False
    assert MAX_WEEKLY_SCAN == 60


# ---------- 备份配置脱敏 ----------

def test_sanitize_config_masks_api_key(tmp_path):
    config_path = tmp_path / "config.local.json"
    config_path.write_text(
        json.dumps({"llm": {"api_key": "secret-key", "model": "m"}}),
        encoding="utf-8",
    )

    sanitized = json.loads(_sanitize_config(config_path))

    assert sanitized["llm"]["api_key"] == "***"
    assert sanitized["llm"]["model"] == "m"


def test_backup_zip_contains_masked_config(isolated_data_dir, tmp_path):
    context = bootstrap(tmp_path / "config.local.json")
    try:
        context.config.set("llm.api_key", "secret-key")
        context.config.save()
        service = BackupService(context.conn, context.config, context.db.path)

        result = service.run()

        assert result.ok
        with zipfile.ZipFile(result.value) as archive:
            data = json.loads(archive.read("config.local.json").decode("utf-8"))
        assert data["llm"]["api_key"] == "***"
        # 本地配置文件不受影响
        assert context.config.get("llm.api_key") == "secret-key"
    finally:
        context.close()


# ---------- 文件重复上传与删除 ----------

@pytest.fixture()
def file_service(conn, tmp_path):
    config = SimpleNamespace(data_dir=tmp_path / "data")
    return FileService(conn, config)


def test_upload_skips_same_content_duplicate(file_service, tmp_path):
    source = tmp_path / "a.txt"
    source.write_bytes(b"same-content")

    first = file_service.upload(day_text(), "目录", [str(source)])
    second = file_service.upload(day_text(), "目录", [str(source)])

    assert first.ok and len(first.value) == 1
    assert second.ok
    assert second.value == []
    assert second.extra["duplicates"] == ["a.txt"]
    assert len(file_service.list_by_date(day_text())) == 1


def test_upload_same_name_different_content_keeps_both(file_service, tmp_path):
    source = tmp_path / "a.txt"
    source.write_bytes(b"v1")
    file_service.upload(day_text(), "目录", [str(source)])
    source.write_bytes(b"v2")

    result = file_service.upload(day_text(), "目录", [str(source)])

    assert len(result.value) == 1
    assert result.extra["duplicates"] == []
    assert len(file_service.list_by_date(day_text())) == 2


def test_delete_removes_record_and_file(file_service, tmp_path):
    source = tmp_path / "a.txt"
    source.write_bytes(b"data")
    record = file_service.upload(day_text(), "目录", [str(source)]).value[0]
    stored = Path(record.stored_path)
    assert stored.is_file()

    result = file_service.delete(record.id)

    assert result.ok
    assert not stored.exists()
    assert file_service.get(record.id) is None


def test_delete_missing_record(file_service):
    assert file_service.delete(999999).code == "FILE_NOT_FOUND"


# ---------- docx 损坏容错 / xlsx 数值提取 ----------

def make_docx(path, document_xml):
    with zipfile.ZipFile(str(path), "w") as archive:
        archive.writestr("word/document.xml", document_xml)


def make_xlsx(path, sheet_xml):
    with zipfile.ZipFile(str(path), "w") as archive:
        archive.writestr("xl/worksheets/sheet1.xml", sheet_xml)


def ledger_service(conn, tmp_path):
    config = SimpleNamespace(
        data_dir=tmp_path / "data",
        get=lambda key, default=None: default,
    )
    return LedgerService(conn, config)


def test_corrupt_docx_falls_back_to_unparsed(conn, tmp_path):
    bad = tmp_path / "bad.docx"
    make_docx(bad, "<w:document><broken")
    conn.execute(
        "INSERT INTO file_record"
        " (upload_date, dir_name, original_name, stored_path, size, sha256, uploaded_at)"
        " VALUES (?, '目录', 'bad.docx', ?, 1, 'x', ?)",
        (day_text(), str(bad), day_text()),
    )

    extracted, unparsed = ledger_service(conn, tmp_path).extract_files(day_text())

    assert extracted == [("bad.docx", "")]
    assert unparsed == []


def test_xlsx_numeric_cells_extracted(conn, tmp_path):
    sheet = (
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<sheetData><row>'
        '<c r="A1" t="inlineStr"><is><t>项目</t></is></c>'
        '<c r="B1"><v>42</v></c>'
        '<c r="C1" t="s"><v>0</v></c>'
        "</row></sheetData></worksheet>"
    )
    xlsx = tmp_path / "data.xlsx"
    make_xlsx(xlsx, sheet)
    conn.execute(
        "INSERT INTO file_record"
        " (upload_date, dir_name, original_name, stored_path, size, sha256, uploaded_at)"
        " VALUES (?, '目录', 'data.xlsx', ?, 1, 'x', ?)",
        (day_text(), str(xlsx), day_text()),
    )

    extracted, _unparsed = ledger_service(conn, tmp_path).extract_files(day_text())

    name, text = extracted[0]
    assert name == "data.xlsx"
    assert "项目" in text
    assert "42" in text  # 数值单元格不再丢失
    # 共享字符串索引（t="s" 的 <v>）不应混入
    assert text.splitlines().count("0") == 0


def test_prompt_total_limit_marks_overflow(conn, tmp_path):
    service = ledger_service(conn, tmp_path)
    service._config = SimpleNamespace(
        data_dir=tmp_path / "data",
        get=lambda key, default=None: 10 if key == "ledger.prompt_total_limit" else default,
    )
    for index in range(2):
        path = tmp_path / ("f%d.txt" % index)
        path.write_text("内容" * 20, encoding="utf-8")
        conn.execute(
            "INSERT INTO file_record"
            " (upload_date, dir_name, original_name, stored_path, size, sha256, uploaded_at)"
            " VALUES (?, '目录', ?, ?, 1, 'x', ?)",
            (day_text(), path.name, str(path), day_text()),
        )

    extracted, unparsed = service.extract_files(day_text())

    assert len(extracted) + len(unparsed) == 2
    assert any("超出内容总量上限" in name for name in unparsed)


# ---------- Python 3.8 语法守卫 ----------

def test_app_sources_parse_as_python38():
    app_dir = PROJECT_ROOT / "app"
    failures = []
    for path in sorted(app_dir.rglob("*.py")):
        try:
            ast.parse(
                path.read_text(encoding="utf-8"),
                filename=str(path),
                feature_version=(3, 8),
            )
        except SyntaxError as exc:
            failures.append("%s: %s" % (path, exc))
    assert not failures, (
        "以下文件使用了 Python 3.8 不支持的语法：\n" + "\n".join(failures)
    )
