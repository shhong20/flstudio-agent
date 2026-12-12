@echo off
cd /d "%~dp0"
if exist "worker\studio-worker.exe" (
  "worker\studio-worker.exe" --install
) else (
  py -3 setup_studio.py
)
if errorlevel 1 (
  echo Installation failed. Close the host and check the extracted files.
  pause
  exit /b 1
)
pause
