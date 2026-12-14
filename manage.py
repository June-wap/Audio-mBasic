import msvcrt
import os
import shutil
import sqlite3
import subprocess
import sys
import time
import webbrowser
from uuid import uuid4

import httpx
from alembic import command
from alembic.config import Config

from backend.app.db import DATA, DATABASE, ROOT

STOP = DATA / "stop.request"


def backup():
    if not DATABASE.exists():
        raise SystemExit("Run INSTALL.bat first")
    target = DATA / "backups" / (time.strftime("%Y%m%d-%H%M%S") + "-" + uuid4().hex[:8])
    target.mkdir(parents=True)
    with (
        sqlite3.connect(DATABASE) as src,
        sqlite3.connect(target / DATABASE.name) as dest,
    ):
        src.backup(dest)
        if dest.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise RuntimeError("Backup integrity check failed")
        if (DATA / "workspace").exists():
            shutil.copytree(
                DATA / "workspace",
                target / "workspace",
                ignore=shutil.ignore_patterns("*.tmp"),
            )
        for path, digest in dest.execute("SELECT path,sha256 FROM artifacts"):
            from hashlib import sha256

            if sha256((target / path).read_bytes()).hexdigest() != digest:
                raise RuntimeError("Backup checksum mismatch")
    # Preserve the rate window separately. A backup must not grant LIVE access.
    for name in ("gemini-quota.sqlite", "script_account.sqlite"):
        ledger = DATA / "database" / name
        if ledger.is_file():
            with sqlite3.connect(ledger) as src, sqlite3.connect(target / name) as dest:
                src.backup(dest)
                if dest.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                    raise RuntimeError("Ledger backup integrity check failed")
    print("Backup OK", target)


def start():
    port = int(os.getenv("ASF_PORT", "8765"))
    address = f"http://127.0.0.1:{port}"
    with (DATA / "server.lock").open("a+b") as lock:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        STOP.unlink(missing_ok=True)
        command.upgrade(Config("alembic.ini"), "head")
        os.environ["ASF_DATA"] = str(DATA)
        children = []
        try:
            api = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "backend.app.script_api:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(port),
                    "--no-access-log",
                ]
            )
            children.append(api)
            with httpx.Client(trust_env=False, timeout=1) as client:
                for _ in range(60):
                    if api.poll() is not None:
                        raise RuntimeError("API exited, check port")
                    try:
                        if client.get(address + "/api/v1/session").is_success:
                            break
                    except httpx.TransportError:
                        pass
                    time.sleep(0.25)
                else:
                    raise RuntimeError("API startup timeout")

            print(address, flush=True)
            if os.getenv("ASF_BROWSER", "1") == "1":
                webbrowser.open(address)
            while not STOP.exists():
                if any(p.poll() is not None for p in children):
                    raise RuntimeError("ASF process exited")
                time.sleep(0.4)
        finally:
            for child in children:
                if child.poll() is None:
                    child.terminate()
                child.wait()
            STOP.unlink(missing_ok=True)


if __name__ == "__main__":
    os.chdir(ROOT)
    {"start": start, "stop": STOP.touch, "backup": backup}[sys.argv[1]]()
