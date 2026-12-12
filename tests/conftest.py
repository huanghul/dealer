"""pytest 公共夹具。"""

import os
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# 无显示环境也能构造 Qt 控件
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="session")
def qapp():
    from PyQt5.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    return app


@pytest.fixture()
def isolated_data_dir(tmp_path, monkeypatch):
    """把数据目录隔离到临时路径，避免测试写入真实 %APPDATA%。"""
    data_dir = tmp_path / "data"
    monkeypatch.setenv("ZHELI_DATA_DIR", str(data_dir))
    return data_dir
