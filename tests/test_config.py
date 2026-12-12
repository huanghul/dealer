"""外部配置加载测试（NFR-09、FR-11、FR-14 配置项）。"""

import json

import pytest

from app.config import AppConfig, ConfigError


def test_first_load_creates_file_with_defaults(tmp_path):
    config_path = tmp_path / "config.local.json"

    config = AppConfig(config_path).load()

    assert config_path.exists()
    saved = json.loads(config_path.read_text(encoding="utf-8"))
    assert saved["llm"]["timeout"] == 30
    assert saved["llm"]["max_tokens"] == 2048
    assert saved["llm"]["api_key"] == ""
    assert config.get("llm.base_url") == ""


def test_set_and_save_persists_value(isolated_data_dir, tmp_path):
    config_path = tmp_path / "config.local.json"

    AppConfig(config_path).load().set("llm.model", "deepseek-chat").save()

    assert AppConfig(config_path).load().get("llm.model") == "deepseek-chat"


def test_missing_key_returns_given_default(tmp_path):
    config = AppConfig(tmp_path / "config.local.json").load()

    assert config.get("llm.不存在", "兜底") == "兜底"


def test_partial_file_is_filled_with_defaults(tmp_path):
    config_path = tmp_path / "config.local.json"
    config_path.write_text(json.dumps({"llm": {"model": "m"}}), encoding="utf-8")

    config = AppConfig(config_path).load()

    assert config.get("llm.model") == "m"
    assert config.get("llm.timeout") == 30


def test_corrupt_file_raises_config_error(tmp_path):
    config_path = tmp_path / "config.local.json"
    config_path.write_text("{ 这不是合法 JSON", encoding="utf-8")

    with pytest.raises(ConfigError):
        AppConfig(config_path).load()


def test_non_object_root_raises_config_error(tmp_path):
    config_path = tmp_path / "config.local.json"
    config_path.write_text("[1, 2, 3]", encoding="utf-8")

    with pytest.raises(ConfigError):
        AppConfig(config_path).load()


def test_env_overrides_data_dir(tmp_path, monkeypatch):
    expected = tmp_path / "自定义数据目录"
    monkeypatch.setenv("ZHELI_DATA_DIR", str(expected))

    config = AppConfig(tmp_path / "config.local.json").load()

    assert config.data_dir == expected


def test_backup_dir_defaults_under_data_dir(isolated_data_dir, tmp_path):
    config = AppConfig(tmp_path / "config.local.json").load()

    assert config.backup_dir == isolated_data_dir / "backup"


def test_backup_dir_can_be_configured(isolated_data_dir, tmp_path):
    custom_backup = tmp_path / "自定义备份"

    config = AppConfig(tmp_path / "config.local.json").load()
    config.set("backup.dir", str(custom_backup))

    assert config.backup_dir == custom_backup


def test_ensure_dirs_creates_data_and_files_dirs(isolated_data_dir, tmp_path):
    config = AppConfig(tmp_path / "config.local.json").load()
    config.ensure_dirs()

    assert isolated_data_dir.is_dir()
    assert (isolated_data_dir / "files").is_dir()
    assert (isolated_data_dir / "backup").is_dir()


def test_save_leaves_no_temp_file(isolated_data_dir, tmp_path):
    config = AppConfig(tmp_path / "config.local.json").load()

    config.set("llm.model", "x").save()

    leftovers = [p.name for p in tmp_path.iterdir() if p.name.startswith(".config-")]
    assert leftovers == []
