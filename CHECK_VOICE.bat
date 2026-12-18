@echo off
setlocal
cd /d "%~dp0"
".venv\Scripts\python.exe" -m backend.app.studio_check
set "rc=%errorlevel%"
if not "%rc%"=="0" echo Review the default Piper voice and the report in outputs.
pause
exit /b %rc%
