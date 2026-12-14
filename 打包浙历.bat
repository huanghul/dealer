@echo off
rem 打包脚本：把「浙历」打包为单文件可执行程序 dist\ZheLi.exe
rem 依据 SPEC FR-15.1：PyInstaller 4.10 + zheli.spec，无控制台窗口
rem 用法：双击运行，或在命令行执行 打包浙历.bat
setlocal enabledelayedexpansion
chcp 65001 >nul
cd /d "%~dp0"

set "PY=.venv\Scripts\python.exe"
set "PI_VER=4.10"

echo === 浙历打包 ===
echo.

rem ---------- 1. 准备虚拟环境 ----------
echo [1/6] 准备虚拟环境 .venv ...
if exist "%PY%" goto env_ok
where python >nul 2>&1
if errorlevel 1 (
    py -3.8 -m venv .venv
) else (
    python -m venv .venv
)
if not exist "%PY%" (
    echo 创建虚拟环境失败：请先安装 Python 3.8 x32 并加入 PATH。
    pause
    exit /b 1
)
:env_ok

rem ---------- 2. 检查解释器与打包工具版本 ----------
echo [2/6] 检查环境...
"%PY%" -c "import sys,struct;print('  Python', sys.version.split()[0], struct.calcsize('P')*8, '位')"
"%PY%" -c "import struct,sys;sys.exit(0 if sys.version_info[:2]==(3,8) and struct.calcsize('P')==4 else 1)"
if errorlevel 1 (
    echo   提示：目标运行环境为 Python 3.8 x32（Win7 x32 兼容），当前环境不是该组合，产物仅供本机测试。
)

set "PI_NEED=1"
"%PY%" -m PyInstaller --version >nul 2>&1 && set "PI_NEED=0"
if "%PI_NEED%"=="1" goto install
for /f "delims=" %%v in ('%PY% -m PyInstaller --version 2^>nul') do set "PI_CUR=%%v"
if not "%PI_CUR%"=="%PI_VER%" set "PI_NEED=1"

:install
if "%PI_NEED%"=="0" (
    echo   PyInstaller %PI_VER% 已就绪
    goto build
)
echo   安装依赖 requirements.txt 与 PyInstaller %PI_VER% ...
"%PY%" -m pip install -r requirements.txt "pyinstaller==%PI_VER%"
if errorlevel 1 (
    echo 依赖安装失败，请检查网络或 pip 源后重试。
    pause
    exit /b 1
)

rem ---------- 3. 清理旧产物 ----------
:build
echo [3/6] 清理 build\ 与 dist\ ...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

rem ---------- 4. 打包 ----------
echo [4/6] 执行 PyInstaller 打包...
"%PY%" -m PyInstaller --noconfirm --clean zheli.spec
if errorlevel 1 (
    echo.
    echo 打包失败，请查看上方日志。
    pause
    exit /b 1
)
if not exist "dist\ZheLi.exe" (
    echo 打包失败：未生成 dist\ZheLi.exe
    pause
    exit /b 1
)

rem ---------- 5. 冒烟校验 ----------
echo [5/6] 冒烟校验 dist\ZheLi.exe --self-test ...
start "" /wait "dist\ZheLi.exe" --self-test
set "SMOKE=%errorlevel%"
if not "%SMOKE%"=="0" (
    echo 冒烟校验失败：退出码 %SMOKE%（0 为成功，2 为启动装配失败）
    echo 可在开发环境执行 python -m app.main --self-test 查看具体报错。
    pause
    exit /b 1
)

rem ---------- 6. 图标自检 ----------
rem 校验 exe 内嵌的图标资源，并通知 Shell 丢弃该文件的旧图标缓存
rem （否则打包后目录里仍可能显示上一次构建的图标）
echo [6/6] 校验图标资源并刷新资源管理器图标缓存...
"%PY%" tools\check_exe_icon.py "dist\ZheLi.exe"
if errorlevel 1 (
    echo 图标自检失败：exe 内嵌图标缺失，请检查 assets\app_icon.ico 与 zheli.spec 的 icon 配置。
    pause
    exit /b 1
)

echo.
echo 打包完成：%CD%\dist\ZheLi.exe
for %%f in ("dist\ZheLi.exe") do echo 文件大小：%%~zf 字节
echo 冒烟校验通过，图标资源自检通过。
echo 若资源管理器里仍显示旧图标，请运行 tools\refresh_icon_cache.bat 后重试。
pause
exit /b 0
