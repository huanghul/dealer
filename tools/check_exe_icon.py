"""构建后自检：确认 exe 内嵌的应用图标资源完整，并通知 Shell 刷新该文件的图标缓存。

用法：python tools/check_exe_icon.py dist/ZheLi.exe
退出码：0 通过；1 缺少图标或尺寸不全；缺 pefile 时跳过（返回 0）。

为什么要通知 Shell：资源管理器按“文件路径”缓存图标，重建后会继续显示旧图标
（典型现象是窗口图标已更新、目录里仍是上一次构建的图标）。这里用 SHChangeNotify
让 Shell 丢弃这一条目的缓存，免去重启 explorer 或清 iconcache 的手工操作。
"""

import struct
import sys
from pathlib import Path

REQUIRED = (16, 32, 48, 256)
RT_GROUP_ICON = 14


def icon_sizes(path):
    import pefile

    pe = pefile.PE(str(path), fast_load=True)
    pe.parse_data_directories(
        directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]]
    )
    sizes = []
    root = getattr(pe, "DIRECTORY_ENTRY_RESOURCE", None)
    for entry in getattr(root, "entries", []):
        if entry.id != RT_GROUP_ICON:
            continue
        for item in entry.directory.entries:
            for language in item.directory.entries:
                data = pe.get_data(
                    language.data.struct.OffsetToData, language.data.struct.Size
                )
                _reserved, _type, count = struct.unpack_from("<HHH", data, 0)
                offset = 6
                for _index in range(count):
                    width, height = struct.unpack_from("<BB", data, offset)
                    sizes.append((width or 256, height or 256))
                    offset += 14
    pe.close()
    return sizes


def refresh_shell_icon(path):
    """通知资源管理器该文件的图标已变，丢弃旧缓存（不重启 explorer）。"""
    import ctypes
    import subprocess

    SHCNE_UPDATEITEM = 0x00002000
    SHCNE_ASSOCCHANGED = 0x08000000
    SHCNF_PATHW = 0x0005
    SHCNF_IDLIST = 0x0000

    shell32 = ctypes.windll.shell32
    shell32.SHChangeNotify(
        SHCNE_UPDATEITEM, SHCNF_PATHW, ctypes.c_wchar_p(str(path)), None
    )
    shell32.SHChangeNotify(SHCNE_ASSOCCHANGED, SHCNF_IDLIST, None, None)
    # Win10+ 重建用户级图标缓存；旧系统没有该参数时静默忽略
    try:
        subprocess.run(
            ["ie4uinit.exe", "-show"],
            check=False,
            timeout=10,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError):
        pass


def main(argv):
    if len(argv) < 2:
        print("用法：python tools/check_exe_icon.py <exe 路径>")
        return 2
    path = Path(argv[1])
    if not path.is_file():
        print("[FAIL] 找不到文件：%s" % path)
        return 2
    try:
        sizes = icon_sizes(path)
    except ImportError:
        print("[SKIP] 未安装 pefile，跳过图标资源校验")
        return 0
    except Exception as exc:  # noqa: BLE001 - 构建自检需要给出可读错误
        print("[FAIL] 读取图标资源失败：%s" % exc)
        return 1

    found = sorted(set(size[0] for size in sizes))
    print("[INFO] 内嵌图标尺寸：%s" % ", ".join("%dpx" % size for size in found))
    missing = [size for size in REQUIRED if size not in found]
    if missing:
        print("[FAIL] 缺少尺寸：%s" % ", ".join("%dpx" % size for size in missing))
        return 1
    print("[PASS] 图标资源完整")
    refresh_shell_icon(path.resolve())
    print("[INFO] 已通知资源管理器刷新该文件图标")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
