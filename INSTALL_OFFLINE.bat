@echo off
setlocal
cd /d "%~dp0"
set "UV_OFFLINE=1"
set "UV_CACHE_DIR=%CD%\.cache\uv"
set "UV_PYTHON_INSTALL_DIR=%CD%\.runtime"
set "npm_config_cache=%CD%\.cache\npm"
set "npm_config_offline=true"
set "UV_PYTHON_DOWNLOADS=never"
uv sync --offline --frozen --no-progress || exit /b 1
if not exist "frontend\dist\index.html" (
  if not exist "frontend\node_modules\.bin\vite.cmd" (
    call npm.cmd --prefix frontend ci --offline --no-audit --no-fund || exit /b 1
  )
  call npm.cmd --prefix frontend run build || exit /b 1
)
echo Ready. Launch STUDIO.bat. Stop with STOP.bat.
