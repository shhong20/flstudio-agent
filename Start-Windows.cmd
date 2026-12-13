@echo off
setlocal
cd /d "%~dp0"
where py.exe >nul 2>nul
if errorlevel 1 (
  python -E -s -X utf8 desktop_host.py
) else (
  py -3 -E -s -X utf8 desktop_host.py
)
if errorlevel 1 pause
