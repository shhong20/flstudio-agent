@echo off
setlocal
cd /d "%~dp0"
where py.exe >nul 2>nul
if errorlevel 1 (
  python -E -s -X utf8 audio_windows.py
) else (
  py -3 -E -s -X utf8 audio_windows.py
)
pause
