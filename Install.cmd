@echo off
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
  python setup_studio.py
) else (
  py -3 setup_studio.py
)
if errorlevel 1 echo Check that Python 3.12 is installed.
pause
