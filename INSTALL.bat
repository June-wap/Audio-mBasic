@echo off
setlocal
cd /d "%~dp0"
set "UV_CACHE_DIR=%CD%\.cache\uv"
set "UV_PYTHON_INSTALL_DIR=%CD%\.runtime"
set "npm_config_cache=%CD%\.cache\npm"
uv sync --frozen || exit /b 1
call npm.cmd --prefix frontend ci --no-audit --no-fund || exit /b 1
call npm.cmd --prefix frontend run build || exit /b 1
".venv\Scripts\python.exe" -m alembic upgrade head || exit /b 1
echo ASF installed.
