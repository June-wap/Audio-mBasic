@echo off
setlocal
cd /d "%~dp0"
set "npm_config_cache=%CD%\.cache\npm"
set "npm_config_offline=true"
set "PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1"
if not exist "frontend\node_modules\.bin\vite.cmd" (
  call npm.cmd --prefix frontend ci --offline --no-audit --no-fund || exit /b 1
)
call npm.cmd --prefix frontend run build || exit /b 1
".venv\Scripts\python.exe" -m pytest -q -W error --tb=short --durations=5 || exit /b 1
".venv\Scripts\python.exe" -m backend.app.local_capacity
exit /b %errorlevel%
