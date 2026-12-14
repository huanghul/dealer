"""资源路径：源码运行与 PyInstaller 单文件解包目录共用一套解析。"""

import sys
from pathlib import Path


def resource_path(relative):
    base = getattr(sys, "_MEIPASS", None)
    if base:
        bundled = Path(base) / relative
        if bundled.exists():
            return str(bundled)
    return str(Path(__file__).resolve().parents[2] / relative)


def app_icon_path():
    return resource_path("assets/app_icon.ico")
