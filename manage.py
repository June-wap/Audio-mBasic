from contextlib import closing
from hashlib import sha256
import json
import msvcrt
import os
from pathlib import Path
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

from backend.app.backup import copy_database
from backend.app.db import DATA, DATABASE, ROOT

STOP = DATA / "stop.request"


def checksum(path):
    with path.open("rb") as stream:
        digest = sha256()
        while block := stream.read(1024 * 1024):
            digest.update(block)
        return digest.hexdigest()


def check_entry(path, names):
    for name in names:
        item = Path(path) / name
        if item.is_symlink() or item.is_junction():
            raise RuntimeError("Linked files cannot be included in backup")
    return shutil.ignore_patterns("*.tmp")(path, names)


def inventory(folder):
    result = {}
    for item in folder.rglob("*"):
        if item.is_symlink() or item.is_junction() or item.resolve() != item:
            raise RuntimeError("Linked files cannot be included in backup")
        if item.is_file() and item != folder / "checksums.json":
            result[item.relative_to(folder).as_posix()] = checksum(item)
    return result


def verify_artifacts(db, folder):
    for path, digest in db.execute("SELECT path,sha256 FROM artifacts"):
        item = (folder / path).resolve()
        if not item.is_relative_to(folder / "workspace") or checksum(item) != digest:
            raise RuntimeError("Backup checksum mismatch")


def backup():
    if not DATABASE.exists():
        raise SystemExit("Run INSTALL.bat first")
    target = DATA / "backups" / (time.strftime("%Y%m%d-%H%M%S") + "-" + uuid4().hex[:8])
    if target.resolve() != target or DATABASE.resolve() != DATABASE:
        raise RuntimeError("Linked backup path")
    target.mkdir(parents=True)
    with (
        closing(sqlite3.connect(DATABASE)) as src,
        closing(sqlite3.connect(target / DATABASE.name)) as dest,
    ):
        copy_database(src, dest)
        if (DATA / "workspace").exists():
            if (DATA / "workspace").resolve() != DATA / "workspace":
                raise RuntimeError("Linked workspace")
            shutil.copytree(
                DATA / "workspace",
                target / "workspace",
                ignore=check_entry,
            )
        verify_artifacts(dest, target)
    for name in ("scheduler.sqlite", "limits.sqlite"):
        original = DATA / "automation" / name
        if original.resolve() != original:
            raise RuntimeError("Linked automation database")
        if original.is_file():
            (target / "automation").mkdir(exist_ok=True)
            with (
                closing(sqlite3.connect(original)) as src,
                closing(sqlite3.connect(target / "automation" / name)) as dest,
            ):
                copy_database(src, dest)
    (target / "checksums.json").write_text(
        json.dumps(inventory(target)), encoding="utf8"
    )
    print("Backup OK", target)
    return target


def restore_copy():
    """Recover into a separate data root. Never switch or replace production data."""
    name = sys.argv[2]
    source = DATA / "backups" / name
    if (
        not name
        or name != Path(name).name
        or source.resolve() != source
        or not source.is_dir()
    ):
        raise SystemExit("Expected a backup folder name under data/backups")
    manifest = source / "checksums.json"
    if manifest.resolve() != manifest or not manifest.is_file():
        raise SystemExit("Missing backup checksums")
    expected = json.loads(manifest.read_text("utf8"))
    if inventory(source) != expected or DATABASE.name not in expected:
        raise SystemExit("Damaged backup")
    target = DATA / "recovered" / uuid4().hex
    if target.resolve() != target:
        raise SystemExit("Invalid recovery folder")
    (target / "database").mkdir(parents=True)
    for part in ("workspace", "automation"):
        if (source / part).is_dir():
            shutil.copytree(source / part, target / part)
    db = target / "database" / DATABASE.name
    shutil.copyfile(source / DATABASE.name, db)
    expected["database/" + DATABASE.name] = expected.pop(DATABASE.name)
    if inventory(target) != expected:
        raise SystemExit("Recovery copy mismatch")
    for path in [db, *(target / "automation").glob("*.sqlite")]:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as conn:
            if (
                conn.execute("PRAGMA integrity_check").fetchone() != ("ok",)
                or conn.execute("PRAGMA foreign_key_check").fetchone()
            ):
                raise SystemExit("Recovery database check failed")
            if path == db:
                verify_artifacts(conn, target)
    print("Verified recovery copy", target)
    return target


def upgrade():
    from alembic.script import ScriptDirectory

    config = Config("alembic.ini")
    if DATABASE.is_file() and DATABASE.stat().st_size:
        with closing(sqlite3.connect(DATABASE)) as db:
            current = db.execute("SELECT version_num FROM alembic_version").fetchall()
        if current != [(ScriptDirectory.from_config(config).get_current_head(),)]:
            backup()
    command.upgrade(config, "head")


def start():
    port = int(os.getenv("ASF_PORT", "8765"))
    address = f"http://127.0.0.1:{port}"
    with (DATA / "server.lock").open("a+b") as lock:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        STOP.unlink(missing_ok=True)
        upgrade()
        from backend.app.ai.gateway import recover_pending

        recover_pending()
        children = []
        try:
            api = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "backend.app.api:app",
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
            children.append(
                subprocess.Popen([sys.executable, "-m", "backend.app.worker"])
            )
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
    {
        "start": start,
        "stop": STOP.touch,
        "backup": backup,
        "restore-copy": restore_copy,
    }[sys.argv[1]]()
