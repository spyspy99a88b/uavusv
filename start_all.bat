@echo off
chcp 65001 > nul
setlocal
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
where pwsh.exe > nul 2>&1
if %errorlevel% equ 0 (
  pwsh.exe -ExecutionPolicy Bypass -File "%~dp0scripts\start_all.ps1"
) else (
  powershell.exe -ExecutionPolicy Bypass -File "%~dp0scripts\start_all.ps1"
)
endlocal
