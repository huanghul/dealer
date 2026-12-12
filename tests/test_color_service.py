"""颜色模块测试（FR-08、TC-08.1、TC-08.2 数据侧）。"""

import pytest

from app.db.database import Database
from app.services.color_service import MAX_MEANING_LENGTH, ColorService


@pytest.fixture()
def service(tmp_path):
    database = Database(tmp_path / "zheli.db")
    conn = database.initialize()
    yield ColorService(conn)
    conn.close()


def test_lists_exactly_eight_colors_in_order(service):
    colors = service.list_colors()

    assert [color.id for color in colors] == list(range(1, 9))
    assert all(color.hex_value.startswith("#") for color in colors)


def test_meanings_are_empty_by_default(service):
    assert all(color.meaning == "" for color in service.list_colors())


def test_update_meaning_persists(service):
    result = service.update_meaning(1, "版本发布")

    assert result.ok
    assert service.get(1).meaning == "版本发布"


def test_meaning_is_trimmed_and_allows_empty(service):
    service.update_meaning(2, "   回归测试   ")
    assert service.get(2).meaning == "回归测试"

    service.update_meaning(2, "   ")
    assert service.get(2).meaning == ""


def test_meaning_length_limit(service):
    too_long = "字" * (MAX_MEANING_LENGTH + 1)

    result = service.update_meaning(3, too_long)

    assert not result.ok
    assert result.code == "MEANING_TOO_LONG"
    assert service.get(3).meaning == ""


def test_meaning_at_limit_is_accepted(service):
    exactly_max = "字" * MAX_MEANING_LENGTH

    assert service.update_meaning(3, exactly_max).ok
    assert service.get(3).meaning == exactly_max


def test_unknown_color_is_rejected(service):
    result = service.update_meaning(99, "不存在")

    assert not result.ok
    assert result.code == "COLOR_NOT_FOUND"


def test_batch_update_applies_all_values(service):
    result = service.update_meanings({1: "版本发布", 2: "回归"})

    assert result.ok
    assert [color.meaning for color in service.list_colors()][:2] == ["版本发布", "回归"]


def test_batch_update_is_all_or_nothing(service):
    result = service.update_meanings({1: "版本发布", 2: "字" * 21})

    assert not result.ok
    assert service.get(1).meaning == ""


def test_tooltip_falls_back_when_meaning_empty(service):
    assert service.get(1).tooltip == "未设置含义"

    service.update_meaning(1, "版本发布")
    assert service.get(1).tooltip == "版本发布"


def test_service_offers_no_way_to_add_or_remove_colors(service):
    assert not hasattr(service, "create")
    assert not hasattr(service, "delete")
    assert not hasattr(service, "add_color")
    assert not hasattr(service, "remove_color")
