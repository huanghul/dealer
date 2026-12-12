"""T-01 自测：技术底座（外部配置 / 建表迁移 / 界面骨架）。

以临时数据目录跑真实启动链路，逐项输出 PASS/FAIL；任一 FAIL 退出码非 0。
"""

import os
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ZHELI_CONFIG", None)
os.environ.pop("ZHELI_DATA_DIR", None)

from app.bootstrap import bootstrap
from app.config import AppConfig
from app.db.database import DB_FILENAME, Database
from app.db.schema import DEFAULT_COLORS, EXPECTED_TABLES, SCHEMA_VERSION

failures = []


def check(title, condition, detail=""):
    if condition:
        print("[PASS] %s" % title)
    else:
        print("[FAIL] %s %s" % (title, detail))
        failures.append(title)


def main():
    workspace = Path(tempfile.mkdtemp(prefix="zheli-t01-"))
    config_path = workspace / "config.local.json"
    data_dir = workspace / "data"
    os.environ["ZHELI_DATA_DIR"] = str(data_dir)

    # 1. 首次加载自动生成配置文件
    config = AppConfig(config_path).load()
    check("首次加载生成配置文件", config_path.exists(), str(config_path))

    # 2. 默认配置齐备
    check(
        "默认配置含 LLM 超时与最大 tokens",
        config.get("llm.timeout") == 30 and config.get("llm.max_tokens") == 2048,
        str(config.get("llm")),
    )

    # 3. 配置写入后重新加载仍保留（NFR-09：改配置无需重新打包）
    config.set("llm.model", "deepseek-chat").save()
    reloaded = AppConfig(config_path).load()
    check("配置修改可持久化", reloaded.get("llm.model") == "deepseek-chat")

    # 4. 启动装配创建数据目录与数据库
    context = bootstrap(config_path)
    db_path = data_dir / DB_FILENAME
    check("启动创建数据库文件", db_path.exists(), str(db_path))
    check(
        "启动创建 files 与 backup 目录",
        (data_dir / "files").is_dir() and (data_dir / "backup").is_dir(),
    )

    # 5. 表结构与迁移版本
    tables = Database.table_names(context.conn)
    missing = [name for name in EXPECTED_TABLES if name not in tables]
    check("9 张业务表全部建立", not missing, str(missing))
    check(
        "迁移版本为 %d" % SCHEMA_VERSION,
        Database.current_version(context.conn) == SCHEMA_VERSION,
    )

    # 6. 固定 8 色种子
    color_rows = context.conn.execute("SELECT id, hex_value FROM color ORDER BY id").fetchall()
    check("固定 8 个颜色已内置", len(color_rows) == len(DEFAULT_COLORS))
    check(
        "颜色色值互不重复",
        len({row["hex_value"] for row in color_rows}) == len(DEFAULT_COLORS),
    )

    # 7. WAL 与外键（NFR-08）
    check(
        "数据库启用 WAL 与外键约束",
        context.conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
        and context.conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1,
    )

    # 8. 完整性检查（SPEC 第 7 节数据库损坏检测）
    check("数据库完整性检查通过", Database.verify_integrity(context.conn))

    # 9. 重复启动幂等
    context.close()
    second = bootstrap(config_path)
    check(
        "重复启动不产生重复初始化",
        second.conn.execute("SELECT COUNT(*) AS c FROM color").fetchone()["c"]
        == len(DEFAULT_COLORS),
    )
    second.close()

    # 10. 界面骨架可构造
    context = bootstrap(config_path)
    try:
        from PyQt5.QtWidgets import QApplication

        from app.ui.main_window import MainWindow

        app = QApplication.instance() or QApplication([])
        window = MainWindow(context)
        check("主窗口标题为 浙历", window.windowTitle() == "浙历", window.windowTitle())
        check(
            "状态栏显示数据目录",
            str(context.config.data_dir) in window.statusBar().currentMessage(),
        )
        window.close()
        del app
    finally:
        context.close()

    print("")
    if failures:
        print("T-01 自测失败 %d 项：%s" % (len(failures), "、".join(failures)))
        return 1
    print("T-01 自测全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
