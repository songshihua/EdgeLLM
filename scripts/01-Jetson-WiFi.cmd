@echo off
setlocal
chcp 65001 >nul
python -X utf8 "%~dp0wifi.py"
if errorlevel 1 (
  pause
  exit /b 1
)
pause
