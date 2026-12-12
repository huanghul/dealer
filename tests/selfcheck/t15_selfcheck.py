"""T-15 自测：打包单 exe 与开机自启（FR-15 / TC-15.1、TC-15.2）。"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ZHELI_CONFIG", None)
os.environ.pop("ZHELI_DATA_DIR", None)

from PyQt5.QtWidgets import QApplication

from app.services.autostart import (
    APP_NAME,
    MINIMIZED_FLAG,
    AutostartService,
    startup_command,
)
from app.ui.settings_dialog import StartupSettingsTab

failures = []
skipped = []
SPEC_FILE = PROJECT_ROOT / "zheli.spec"
EXE_FILE = PROJECT_ROOT / "dist" / "ZheLi.exe"
EXE_LIMIT_MB = 60


class FakeRegistry:
    def __init__(self, values=None, write_error=False):
        self.values = dict(values or {})
        self.write_error = write_error

    def read(self, name):
        return self.values.get(name)

    def write(self, name, value):
        if self.write_error:
            raise OSError("拒绝访问")
        self.values[name] = value

    def delete(self, name):
        if self.write_error:
            raise OSError("拒绝访问")
        existed = name in self.values
        self.values.pop(name, None)
        return existed


def check(title, condition, detail=""):
    if condition:
        print("[PASS] %s" % title)
    else:
        print("[FAIL] %s %s" % (title, detail))
        failures.append(title)


def skip(title, detail=""):
    print("[SKIP] %s %s" % (title, detail))
    skipped.append(title)


def child_env(appdata):
    env = dict(os.environ)
    env["APPDATA"] = str(appdata)
    env.pop("ZHELI_CONFIG", None)
    env.pop("ZHELI_DATA_DIR", None)
    return env


def main():
    workspace = Path(tempfile.mkdtemp(prefix="zheli-t15-"))
    app = QApplication.instance() or QApplication([])

    # ---------- TC-15.2 开机自启（当前用户注册表） ----------
    registry = FakeRegistry()
    service = AutostartService(registry, command='"C:\\Apps\\ZheLi.exe" --minimized')
    check("默认未开启开机自启", service.is_enabled() is False)

    enabled = service.enable()
    check(
        "开启后写入 Run 键且命令带最小化参数",
        enabled.ok
        and registry.values.get(APP_NAME) == '"C:\\Apps\\ZheLi.exe" --minimized'
        and MINIMIZED_FLAG in registry.values[APP_NAME],
        str(registry.values),
    )
    check("重复开启不产生重复项", service.enable().ok and len(registry.values) == 1)

    disabled = service.disable()
    check("关闭后移除登记项", disabled.ok and registry.values == {})
    check("关闭未登记项不报错", service.disable().ok)

    broken = AutostartService(FakeRegistry(write_error=True), command="x")
    failed = broken.enable()
    check(
        "写入失败返回 AUTOSTART_FAILED 且不误报已开启",
        (not failed.ok)
        and failed.code == "AUTOSTART_FAILED"
        and broken.is_enabled() is False,
        str(failed),
    )

    command = startup_command()
    check(
        "开发态启动命令指向 python -m app.main 并带最小化参数",
        "-m app.main" in command and MINIMIZED_FLAG in command,
        command,
    )

    # ---------- 界面：设置页「启动」 ----------
    ui_registry = FakeRegistry()
    tab = StartupSettingsTab(
        AutostartService(ui_registry, command='"C:\\Apps\\ZheLi.exe" --minimized')
    )
    check("启动页默认未勾选", tab.checkbox.isChecked() is False)
    tab.checkbox.setChecked(True)
    check(
        "勾选后写入注册表且提示已开启",
        APP_NAME in ui_registry.values and tab.status_label.text() == "已开启开机自启",
        tab.status_label.text(),
    )
    tab.checkbox.setChecked(False)
    check(
        "取消勾选后移除注册表且提示已关闭",
        ui_registry.values == {} and tab.status_label.text() == "已关闭开机自启",
        tab.status_label.text(),
    )
    tab.close()

    failing_tab = StartupSettingsTab(
        AutostartService(FakeRegistry(write_error=True), command="x")
    )
    failing_tab.checkbox.setChecked(True)
    check(
        "写入失败时勾选自动回退并提示原因",
        failing_tab.checkbox.isChecked() is False
        and failing_tab.status_label.text().startswith("设置失败："),
        failing_tab.status_label.text(),
    )
    failing_tab.close()

    # ---------- 打包配置 ----------
    check("打包配置 zheli.spec 存在", SPEC_FILE.is_file(), str(SPEC_FILE))
    if SPEC_FILE.is_file():
        content = SPEC_FILE.read_text(encoding="utf-8")
        check(
            "打包为单文件且无控制台窗口",
            'name="ZheLi"' in content and "console=False" in content,
        )

    # ---------- TC-15.1 启动装配（源码态） ----------
    source_appdata = workspace / "appdata-source"
    source_appdata.mkdir(parents=True, exist_ok=True)
    source_run = subprocess.run(
        [sys.executable, "-m", "app.main", "--self-test"],
        cwd=str(PROJECT_ROOT),
        env=child_env(source_appdata),
        capture_output=True,
        timeout=120,
    )
    check("源码态 --self-test 退出码为 0", source_run.returncode == 0, str(source_run.returncode))

    # ---------- TC-15.1 打包产物 ----------
    if EXE_FILE.is_file():
        size_mb = EXE_FILE.stat().st_size / (1024.0 * 1024.0)
        check(
            "打包体积不超过 60MB（NFR-05）",
            size_mb <= EXE_LIMIT_MB,
            "%.2f MB" % size_mb,
        )
        exe_appdata = workspace / "appdata-exe"
        exe_appdata.mkdir(parents=True, exist_ok=True)
        run = subprocess.run(
            [str(EXE_FILE), "--self-test"],
            env=child_env(exe_appdata),
            capture_output=True,
            timeout=180,
        )
        check("exe --self-test 退出码为 0", run.returncode == 0, str(run.returncode))
        base = exe_appdata / "ZheLi"
        check(
            "exe 首次运行生成外部配置",
            (base / "config.local.json").is_file(),
            str(base / "config.local.json"),
        )
        check(
            "exe 首次运行生成数据目录与数据库",
            (base / "data" / "zheli.db").is_file()
            and (base / "data" / "files").is_dir()
            and (base / "data" / "backup").is_dir(),
            str(base / "data"),
        )
    else:
        skip("exe 打包产物检查", "未找到 dist/ZheLi.exe，请先执行打包")

    print("")
    if skipped:
        print("跳过 %d 项：%s" % (len(skipped), "、".join(skipped)))
    if failures:
        print("T-15 自测失败 %d 项：%s" % (len(failures), "、".join(failures)))
        return 1
    print("T-15 自测全部通过")
    del app
    return 0


if __name__ == "__main__":
    sys.exit(main())
