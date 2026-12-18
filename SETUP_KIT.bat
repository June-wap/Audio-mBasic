@echo off
setlocal
cd /d "%~dp0"
set "PYLAUNCHER_ALLOW_INSTALL="
if exist ".venv" (
  echo Use a new folder for the kit. Existing environment preserved.
  exit /b 1
)
py -3.12 -I -c "import sys,struct;sys.exit(0 if sys.version_info[:2]==(3,12) and struct.calcsize('P')==8 else 1)" || (
  echo Python 3.12 x64 required with py launcher.
  exit /b 1
)
py -3.12 -I -c "from pathlib import Path; import json,hashlib,sys;sys.exit(int(any(hashlib.sha256(Path(k).read_bytes()).hexdigest()!=v for k,v in json.loads(Path('checksums.json').read_text()).items())))" || exit /b 1
py -3.12 -I -m venv --without-pip .venv || exit /b 1
xcopy runtime ".venv\Lib\site-packages" /E /I /Q /Y >nul || exit /b 1
".venv\Scripts\python.exe" -c "import backend.app.api, backend.app.worker, alembic, uvicorn" || exit /b 1
echo Ready. Use STUDIO.bat to launch and STOP.bat to stop.
