@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo Run INSTALL_OFFLINE.bat first.
  pause
  exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" studio.pyw
