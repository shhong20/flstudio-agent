@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist ".venv\Scripts\fl-studio-mcp.exe" (
  echo Installing Python packages and the pinned FL Studio bridge in .venv ...
  where py.exe >nul 2>nul
  if errorlevel 1 (
    python -E -s -X utf8 install.py --with-bridge
  ) else (
    py -3 -E -s -X utf8 install.py --with-bridge
  )
  if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -E -s -X utf8 windows_keys.py
if errorlevel 1 goto failed
pause
exit /b 0
:failed
echo Stopped. Check the message above before trying again.
pause
exit /b 1
