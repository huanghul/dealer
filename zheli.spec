# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置（FR-15）：单文件、无控制台窗口的 ZheLi.exe。

构建命令（须使用 PyInstaller 4.10，最后一个支持 Win7 的版本）：
    python -m PyInstaller --noconfirm --clean zheli.spec
产物：dist/ZheLi.exe
"""

block_cipher = None

a = Analysis(
    ["app/main.py"],
    pathex=[],
    binaries=[],
    datas=[("assets/app_icon.ico", "assets")],
    hiddenimports=[],
    hookspath=[],
    runtime_hooks=[],
    excludes=["pytest", "tests", "PyQt5.QtWebEngineWidgets"],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="ZheLi",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="assets/app_icon.ico",
)
