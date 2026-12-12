"""开机自启（FR-15）：写入当前用户注册表 Run 键，运行时不需要管理员权限。"""

import sys

from app.core.result import Err, Ok

APP_NAME = "ZheLi"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
MINIMIZED_FLAG = "--minimized"


def startup_command():
    """登录启动时执行的命令：打包后为 exe 本体，开发态为 python -m app.main。"""
    executable = sys.executable
    if getattr(sys, "frozen", False):
        return '"%s" %s' % (executable, MINIMIZED_FLAG)
    return '"%s" -m app.main %s' % (executable, MINIMIZED_FLAG)


class RegistryBackend:
    """winreg 薄封装；测试注入替代实现，避免触碰真实注册表。"""

    def __init__(self, key_path=RUN_KEY):
        self._key_path = key_path

    def read(self, name):
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self._key_path) as key:
                value, _ = winreg.QueryValueEx(key, name)
        except FileNotFoundError:
            return None
        return str(value)

    def write(self, name, value):
        import winreg

        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, self._key_path) as key:
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)

    def delete(self, name):
        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, self._key_path, 0, winreg.KEY_SET_VALUE
            ) as key:
                winreg.DeleteValue(key, name)
        except FileNotFoundError:
            return False
        return True


class AutostartService:
    def __init__(self, backend=None, command=None):
        self._backend = backend or RegistryBackend()
        self._command = command or startup_command()

    @property
    def command(self):
        return self._command

    def registered_command(self):
        """已登记命令；未登记返回空串，读取失败返回 Err。"""
        try:
            value = self._backend.read(APP_NAME)
        except OSError as exc:
            return Err("AUTOSTART_FAILED", "读取开机自启设置失败：%s" % exc)
        return Ok(value or "")

    def is_enabled(self):
        result = self.registered_command()
        return result.ok and bool(result.value)

    def enable(self):
        try:
            self._backend.write(APP_NAME, self._command)
        except OSError as exc:
            return Err("AUTOSTART_FAILED", "写入开机自启失败：%s" % exc)
        return Ok(self._command)

    def disable(self):
        try:
            self._backend.delete(APP_NAME)
        except OSError as exc:
            return Err("AUTOSTART_FAILED", "取消开机自启失败：%s" % exc)
        return Ok("")

    def set_enabled(self, enabled):
        return self.enable() if enabled else self.disable()
