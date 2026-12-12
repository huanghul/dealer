"""文件服务测试（FR-10 / TC-10.1~TC-10.3）。"""

from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

import app.services.file_service as file_service_module
from app.db.database import Database
from app.services.file_service import MAX_FILE_SIZE, FileService


def day(offset=0):
    return (date.today()).strftime("%Y-%m-%d")


@pytest.fixture()
def service(tmp_path):
    database = Database(tmp_path / "data" / "zheli.db")
    conn = database.initialize()
    config = SimpleNamespace(data_dir=tmp_path / "data")
    yield FileService(conn, config)
    conn.close()


@pytest.fixture()
def sample(tmp_path):
    folder = tmp_path / "incoming"
    folder.mkdir()

    def make(name, content=b"hello"):
        path = folder / name
        path.write_bytes(content)
        return str(path)

    return make


def test_upload_stores_file_under_date_and_dir(service, sample):
    # TC-10.1
    target_date = day()

    result = service.upload(target_date, "版本验证", [sample("a.txt")])

    assert result.ok
    stored = Path(result.value[0].stored_path)
    assert stored == Path(service.root) / target_date / "版本验证" / "a.txt"
    assert stored.read_bytes() == b"hello"
    assert service.list_by_date(target_date)[0].original_name == "a.txt"


def test_upload_records_size_and_hash(service, sample):
    record = service.upload(day(), "目录", [sample("a.txt", b"abc")]).value[0]

    assert record.size == 3
    assert len(record.sha256) == 64
    assert record.exists() is True


def test_oversized_file_is_rejected(service, sample, monkeypatch):
    # TC-10.2：超出大小限制不落盘
    monkeypatch.setattr(file_service_module, "MAX_FILE_SIZE", 4)

    result = service.upload(day(), "目录", [sample("big.txt", b"12345")])

    assert result.code == "FILE_TOO_LARGE"
    assert "超出大小限制" in result.message
    assert service.list_by_date(day()) == []
    assert not (Path(service.root) / day() / "目录" / "big.txt").exists()


def test_default_limit_is_200mb():
    assert MAX_FILE_SIZE == 200 * 1024 * 1024


def test_duplicate_file_name_gets_index(service, sample):
    first = service.upload(day(), "目录", [sample("a.txt", b"1")]).value[0]
    second = service.upload(day(), "目录", [sample("a.txt", b"2")]).value[0]

    assert Path(first.stored_path).name == "a.txt"
    assert Path(second.stored_path).name == "a(1).txt"
    assert Path(second.stored_path).read_bytes() == b"2"


def test_same_dir_merges_into_one_directory(service, sample):
    # TC-10.3
    service.upload(day(), "版本验证", [sample("a.txt")])
    service.upload(day(), "版本验证", [sample("b.txt")])

    records = service.list_by_date(day())

    assert [record.original_name for record in records] == ["a.txt", "b.txt"]
    assert len({Path(record.stored_path).parent for record in records}) == 1
    assert service.list_dirs(day()) == ["版本验证"]


def test_multiple_files_in_one_upload(service, sample):
    result = service.upload(
        day(), "批量", [sample("a.txt"), sample("b.log"), sample("c.zip")]
    )

    assert result.ok
    assert len(result.value) == 3
    assert len(service.list_by_date(day())) == 3


def test_any_extension_is_allowed(service, sample):
    result = service.upload(day(), "混合", [sample("x.unknownext", b"data")])

    assert result.ok


def test_dir_name_validation(service, sample):
    assert service.upload(day(), "", [sample("a.txt")]).code == "DIR_NAME_REQUIRED"
    assert service.upload(day(), "a/b", [sample("a.txt")]).code == "DIR_NAME_INVALID"
    assert service.upload(day(), "..", [sample("a.txt")]).code == "DIR_NAME_INVALID"
    assert (
        service.upload(day(), "目录" * 30, [sample("a.txt")]).code
        == "DIR_NAME_TOO_LONG"
    )


def test_invalid_date_is_rejected(service, sample):
    assert service.upload("2026/12/12", "目录", [sample("a.txt")]).code == "DATE_INVALID"


def test_missing_source_is_rejected(service, tmp_path):
    result = service.upload(day(), "目录", [str(tmp_path / "not-here.txt")])

    assert result.code == "FILE_NOT_FOUND"


def test_empty_selection_is_rejected(service):
    assert service.upload(day(), "目录", []).code == "FILE_REQUIRED"


def test_list_by_date_isolated_per_day(service, sample):
    service.upload(day(), "今天", [sample("a.txt")])
    service.upload("2026-12-20", "指定日", [sample("b.txt")])

    assert [record.dir_name for record in service.list_by_date(day())] == ["今天"]
    assert [record.dir_name for record in service.list_by_date("2026-12-20")] == [
        "指定日"
    ]
