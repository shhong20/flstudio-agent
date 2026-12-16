@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" if exist "..\Run-FL-Keys.cmd" set "PY=..\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Missing FL Chat environment. Run from the installed FL Chat directory.
  pause
  exit /b 1
)
"%PY%" -I -X utf8 "%~dp0midi_check.py"
set "CHECK_RESULT=%ERRORLEVEL%"
pause
exit /b %CHECK_RESULT%
