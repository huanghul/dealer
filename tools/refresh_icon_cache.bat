@echo off
rem 刷新 Windows 资源管理器图标缓存（重建 exe 后仍显示旧图标时使用）
chcp 65001 >nul
setlocal

echo 即将重启资源管理器并清理图标缓存。
echo 若桌面/窗口闪一下属正常现象，未保存的文件请先保存。
echo.
choice /c YN /m "继续刷新图标缓存"
if errorlevel 2 exit /b 0

echo [1/4] 结束资源管理器...
taskkill /f /im explorer.exe >nul 2>&1
timeout /t 1 /nobreak >nul

echo [2/4] 删除图标缓存数据库...
del /a /f /q "%LocalAppData%\IconCache.db" >nul 2>&1
del /a /f /q "%LocalAppData%\Microsoft\Windows\Explorer\iconcache_*.db" >nul 2>&1
del /a /f /q "%LocalAppData%\Microsoft\Windows\Explorer\thumbcache_*.db" >nul 2>&1

echo [3/4] 重启资源管理器...
start explorer.exe
timeout /t 2 /nobreak >nul

echo [4/4] 通知 Shell 刷新图标...
if exist "%SystemRoot%\System32\ie4uinit.exe" (
    "%SystemRoot%\System32\ie4uinit.exe" -show >nul 2>&1
)

echo.
echo 完成。若仍显示旧图标，请注销用户或重启后再看。
pause
exit /b 0
