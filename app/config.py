"""外部配置加载与持久化。

NFR-09：所有参数（数据目录 / LLM / 备份目录）均由外部配置文件驱动，
修改配置无需重新打包。

配置文件默认位于 %APPDATA%\\ZheLi\\config.local.json，该路径不进入仓库。
"""

import json
import os
import tempfile
from pathlib import Path

APP_DIR_NAME = "ZheLi"
CONFIG_FILENAME = "config.local.json"

# 环境变量覆盖入口：便于便携使用与自动化测试，不写入配置文件
ENV_CONFIG_PATH = "ZHELI_CONFIG"
ENV_DATA_DIR = "ZHELI_DATA_DIR"


class ConfigError(Exception):
    """配置文件缺失、不可读或内容非法。"""


def _app_base_dir():
    base = os.environ.get("APPDATA")
    if base:
        return Path(base) / APP_DIR_NAME
    return Path.home() / APP_DIR_NAME


def default_config_path():
    return _app_base_dir() / CONFIG_FILENAME


def default_data_dir():
    return _app_base_dir() / "data"


def default_settings():
    """返回一份完整的默认配置。"""
    return {
        "app": {"data_dir": str(default_data_dir())},
        "backup": {"dir": ""},
        "ledger": {"prompt_total_limit": 524288},
        "llm": {
            "base_url": "",
            "api_key": "",
            "model": "",
            "timeout": 30,
            "max_tokens": 2048,
        },
    }


def _merge_defaults(defaults, loaded):
    """以默认值为骨架，用已加载内容覆盖，保证新增配置项自动补齐。"""
    merged = {}
    for key, value in defaults.items():
        if isinstance(value, dict):
            sub = loaded.get(key)
            merged[key] = _merge_defaults(value, sub if isinstance(sub, dict) else {})
        else:
            merged[key] = loaded.get(key, value)
    for key, value in loaded.items():
        if key not in merged:
            merged[key] = value
    return merged


class AppConfig:
    """键值形式的外部配置，支持点号路径访问（如 ``llm.timeout``）。"""

    def __init__(self, config_path=None):
        self._path = Path(config_path) if config_path is not None else Path(
            os.environ.get(ENV_CONFIG_PATH) or default_config_path()
        )
        self._data = None

    @property
    def path(self):
        return self._path

    def load(self, create_if_missing=True):
        """读取配置；文件不存在时按默认值创建。"""
        if self._path.exists():
            self._data = _merge_defaults(default_settings(), self._read_file())
        elif create_if_missing:
            self._data = default_settings()
            self.save()
        else:
            raise ConfigError("配置文件不存在：%s" % self._path)
        return self

    def _read_file(self):
        try:
            text = self._path.read_text(encoding="utf-8")
        except OSError as exc:
            raise ConfigError("配置文件无法读取：%s（%s）" % (self._path, exc))
        if not text.strip():
            return {}
        try:
            loaded = json.loads(text)
        except ValueError as exc:
            raise ConfigError("配置文件不是合法 JSON：%s（%s）" % (self._path, exc))
        if not isinstance(loaded, dict):
            raise ConfigError("配置文件根节点必须是对象：%s" % self._path)
        return loaded

    def get(self, key, default=None):
        if self._data is None:
            raise ConfigError("配置尚未加载，请先调用 load()")
        node = self._data
        for part in key.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def set(self, key, value):
        if self._data is None:
            raise ConfigError("配置尚未加载，请先调用 load()")
        parts = key.split(".")
        node = self._data
        for part in parts[:-1]:
            nxt = node.get(part)
            if not isinstance(nxt, dict):
                nxt = {}
                node[part] = nxt
            node = nxt
        node[parts[-1]] = value
        return self

    def save(self):
        """原子写入：先写临时文件再替换，避免异常退出留下半截配置。"""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(
            dir=str(self._path.parent), prefix=".config-", suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(self._data, handle, ensure_ascii=False, indent=2, sort_keys=True)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, str(self._path))
        except OSError as exc:
            raise ConfigError("配置文件写入失败：%s（%s）" % (self._path, exc))
        finally:
            if os.path.exists(tmp_path):
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
        return self

    @property
    def data_dir(self):
        override = os.environ.get(ENV_DATA_DIR)
        if override:
            return Path(override)
        return Path(self.get("app.data_dir"))

    @property
    def files_dir(self):
        return self.data_dir / "files"

    @property
    def backup_dir(self):
        configured = self.get("backup.dir") or ""
        if configured:
            return Path(configured)
        return self.data_dir / "backup"

    def ensure_dirs(self):
        """首次运行创建数据目录与备份目录。"""
        for directory in (self.data_dir, self.files_dir, self.backup_dir):
            directory.mkdir(parents=True, exist_ok=True)
        return self
