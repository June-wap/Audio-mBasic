"""Offline V1.2 recovery smoke. SELECTION requires no model or account."""
import os
import shutil
import socket
import subprocess
import sys
import time
from uuid import uuid4

import httpx

from backend.app.db import DATA, ROOT
from backend.app.story import local


def launcher(action):
    # Exercise the shipped wrappers when running inside the installed project.
    if os.name == "nt" and (ROOT / ".venv/Scripts/python.exe").is_file():
        return ["cmd.exe", "/d", "/c", action.upper() + ".bat"]
    return [sys.executable, "manage.py", action]


def test_script_backup_restore_restart(tmp_path):
    draft = local.create(uuid4().hex)
    sid = draft["story_id"]
    state = local.advance(sid, draft["cursor"])
    assert state["stage"] == "P01"
    backups = DATA / "backups"
    before = set(backups.glob("*"))
    subprocess.run(launcher("backup"), cwd=ROOT, check=True, timeout=30)
    (snapshot,) = set(backups.glob("*")) - before
    restored = tmp_path / "restored"
    (restored / "database").mkdir(parents=True)
    shutil.copyfile(snapshot / "asf.sqlite", restored / "database/asf.sqlite")
    shutil.copytree(snapshot / "workspace", restored / "workspace")

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = dict(os.environ, ASF_DATA=str(restored), ASF_PORT=str(port), ASF_BROWSER="0")
    proc = subprocess.Popen(launcher("start"), cwd=ROOT, env=env)
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=2) as client:
            for _ in range(100):
                assert proc.poll() is None
                try:
                    if client.get("/api/v1/session").is_success:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(0.2)
            else:
                raise AssertionError("Script service did not start")
            response = client.get(f"/api/v1/scripts/{sid}")
            assert response.status_code == 200
            assert response.json() == state
    finally:
        subprocess.run(launcher("stop"), cwd=ROOT, env=env, check=True, timeout=20)
        assert proc.wait(timeout=20) == 0
