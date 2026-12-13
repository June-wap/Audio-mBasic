import os
import shutil
import subprocess
import sys
import sqlite3
from contextlib import closing
from uuid import uuid4

from backend.app import queue, worker
from backend.app.db import DATA
from backend.app.mock import Batch


def test_restore_new_data(tmp_path):
    queue.submit(Batch(), uuid4().hex)
    assert worker.tick()
    before = set((DATA / "backups").glob("*"))
    subprocess.run([sys.executable, "manage.py", "backup"], check=True)
    (folder,) = set((DATA / "backups").glob("*")) - before
    restored = tmp_path / "restored"
    (restored / "database").mkdir(parents=True)
    database = restored / "database/asf.sqlite"
    shutil.copyfile(folder / "asf.sqlite", database)
    shutil.copytree(folder / "workspace", restored / "workspace")
    env = dict(os.environ, ASF_DATA=str(restored))
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"], env=env, check=True
    )
    subprocess.run(
        [
            sys.executable,
            "-c",
            "from backend.app.worker import tick; assert tick() and tick() and not tick()",
        ],
        env=env,
        check=True,
    )
    with closing(sqlite3.connect(database)) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert not conn.execute("PRAGMA foreign_key_check").fetchall()
        assert conn.execute("SELECT status FROM jobs").fetchall() == [("COMPLETED",)]
        assert (
            conn.execute("SELECT attempts FROM steps ORDER BY id").fetchall()
            == [(1,)] * 3
        )
    with closing(sqlite3.connect(DATA / "database/asf.sqlite")) as conn:
        assert conn.execute("SELECT progress FROM jobs").fetchone() == (33,)
