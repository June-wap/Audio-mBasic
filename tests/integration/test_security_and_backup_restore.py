"""Security, Anti-Escalation, and Backup/Restore Integrity Tests (Task 10)."""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app import queue, worker
from backend.app.api import app
from backend.app.automation import (
    ApprovalGateError,
    BatchOrchestrator,
    BatchProductionSpec,
    ProductionScheduler,
    ScheduleSpec,
    scan_for_secrets,
    verify_audio_entry_gate,
)
from backend.app.db import DATA, transaction
from backend.app.mock import Batch
from tests.fixtures.production_fixtures import MockAudioEngineFixture


# ---------------------------------------------------------------------------
# 1. Transport, Origin, CSRF, Session & Path Traversal Security Tests
# ---------------------------------------------------------------------------


def test_security_host_origin_csrf_and_session_guards():
    client = TestClient(app, base_url="http://127.0.0.1:8003")

    # Missing session cookie -> 401
    r_no_session = client.get("/api/v1/stories")
    assert r_no_session.status_code == 401
    assert r_no_session.json()["code"] == "session"

    # Bootstrap session
    sess = client.get("/api/v1/session")
    assert sess.status_code == 200
    csrf = sess.json()["csrf"]

    # Missing CSRF on POST -> 403
    r_no_csrf = client.post(
        "/api/v1/story-batches",
        headers={"Origin": "http://127.0.0.1:8003", "Idempotency-Key": "sec-001"},
        json={"quantity": 1, "duration": 30},
    )
    assert r_no_csrf.status_code == 403
    assert r_no_csrf.json()["code"] == "csrf"

    # Wrong Origin -> 403
    r_bad_origin = client.post(
        "/api/v1/story-batches",
        headers={"Origin": "http://evil.example.com", "X-CSRF": csrf, "Idempotency-Key": "sec-002"},
        json={"quantity": 1, "duration": 30},
    )
    assert r_bad_origin.status_code == 403
    assert r_bad_origin.json()["code"] == "origin"

    # Wrong Host -> 403
    r_bad_host = client.get("/api/v1/session", headers={"Host": "evil.example.com:8003"})
    assert r_bad_host.status_code == 403
    assert r_bad_host.json()["code"] == "host"

    # Security headers present
    assert sess.headers.get("cache-control") == "no-store"
    assert "frame-ancestors 'none'" in sess.headers.get("content-security-policy", "")


def test_security_mock_approval_cannot_trigger_live_audio():
    orch = BatchOrchestrator(data_root=DATA)
    report = orch.run_batch(
        BatchProductionSpec(quantity=1, duration=30, seed=909, mode="MOCK"),
        idempotency_key="sec-mode-001",
        run_audio=False,
        export_packages=False,
    )
    sid = report.outcomes[0].story_id

    with transaction() as q:
        with pytest.raises(ApprovalGateError) as exc_info:
            verify_audio_entry_gate(q, sid, 1, requested_mode="LIVE", data_root=DATA)
    assert exc_info.value.code == "mode_mismatch"


@pytest.mark.integration_audio
def test_security_zero_secret_leakage_across_db_manifests_and_exports():
    fixture = MockAudioEngineFixture(data_root=DATA)
    orch = BatchOrchestrator(audio_synthesizer=fixture.synthesize, data_root=DATA)
    report = orch.run_batch(
        BatchProductionSpec(quantity=1, duration=30, seed=910, mode="MOCK"),
        idempotency_key="sec-leak-001",
        run_audio=True,
        export_packages=True,
    )
    pkg = report.outcomes[0].export_package
    assert pkg is not None
    export_dir = (DATA / pkg["export_rel_dir"]).resolve()

    # Scan every text/json file in export package
    for fpath in export_dir.iterdir():
        if fpath.suffix in (".json", ".txt", ".srt", ".ass"):
            content = fpath.read_text(encoding="utf-8")
            assert scan_for_secrets(content) == [], f"Secret leaked in {fpath.name}"

    # Scan SQLite events & artifacts tables
    with transaction() as q:
        for row in q("SELECT message FROM events").all():
            assert scan_for_secrets(row["message"]) == []


# ---------------------------------------------------------------------------
# 2. Backup & Restore Integrity (Core DB + Automation Scheduler Dedup DB)
# ---------------------------------------------------------------------------


def test_backup_restore_core_and_automation_scheduler_dedup(tmp_path):
    # 1. Submit a Core job and advance 1 tick
    queue.submit(Batch(), "backup-restore-001")
    assert worker.tick(delay=0)

    # 2. Create an automation schedule and trigger window 1
    now = [1_700_000_000.0]
    sched_db = DATA / "automation" / "scheduler.sqlite"
    sched = ProductionScheduler(db_path=sched_db, clock=lambda: now[0])
    sched.create_schedule(
        ScheduleSpec(name="backup-sched", kind="interval", interval_seconds=3600, quantity=1, seed=11)
    )
    t1 = sched.tick(lambda _s, _k: "batch-before-backup")
    assert len(t1) == 1

    # 3. Backup Core DB via official manage.py backup (SQLite Backup API)
    before = set((DATA / "backups").glob("*"))
    subprocess.run([sys.executable, "manage.py", "backup"], check=True)
    (backup_folder,) = set((DATA / "backups").glob("*")) - before

    # Also backup automation scheduler.sqlite using SQLite online backup API
    sched_backup = backup_folder / "scheduler.sqlite"
    with closing(sqlite3.connect(sched_db)) as src, closing(sqlite3.connect(sched_backup)) as dst:
        src.backup(dst)

    # 4. Restore into isolated directory
    restored = tmp_path / "restored_data"
    (restored / "database").mkdir(parents=True)
    (restored / "automation").mkdir(parents=True)
    restored_core_db = restored / "database" / "asf.sqlite"
    restored_sched_db = restored / "automation" / "scheduler.sqlite"
    shutil.copyfile(backup_folder / "asf.sqlite", restored_core_db)
    shutil.copytree(backup_folder / "workspace", restored / "workspace")
    shutil.copyfile(sched_backup, restored_sched_db)

    # 5. Run alembic upgrade head + resume remaining Core worker steps in restored env
    env = dict(os.environ, ASF_DATA=str(restored))
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], env=env, check=True)
    subprocess.run(
        [
            sys.executable,
            "-c",
            "from backend.app.worker import tick; assert tick(0) and tick(0) and not tick(0)",
        ],
        env=env,
        check=True,
    )

    # 6. Verify Core DB integrity & completion
    with closing(sqlite3.connect(restored_core_db)) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        assert conn.execute("SELECT status FROM jobs").fetchall() == [("COMPLETED",)]

    # 7. Verify restored Automation Scheduler DB integrity & restart dedup in same window!
    with closing(sqlite3.connect(restored_sched_db)) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []

    restored_sched = ProductionScheduler(db_path=restored_sched_db, clock=lambda: now[0] + 60.0)
    assert restored_sched.tick(lambda _s, _k: "duplicate-should-not-run") == []
    # Next window runs cleanly
    restored_sched_next = ProductionScheduler(db_path=restored_sched_db, clock=lambda: now[0] + 3600.0)
    t2 = restored_sched_next.tick(lambda _s, _k: "batch-after-restore")
    assert len(t2) == 1 and t2[0]["batch_id"] == "batch-after-restore"
