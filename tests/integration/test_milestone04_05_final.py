"""Milestone 04 & 05 Final Integration Tests (ASF-068, ASF-069, FE-GAP-005..009, Multi-DB Backup/Restore)."""

from __future__ import annotations

import io
import sqlite3
import time
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app import api as app_api
from backend.app.automation.limits import PersistentBudgetGuard
from backend.app.automation.scheduler import ProductionScheduler, ScheduleSpec, SchedulerRuntime
from backend.app.db import DATA, transaction


def _client():
    client = TestClient(app_api.app, base_url="http://127.0.0.1:8000")
    csrf = client.get("/api/v1/session").json()["csrf"]
    headers = {"Origin": "http://127.0.0.1:8000", "X-CSRF": csrf}
    return client, headers


def test_asf068_scheduler_runtime_automatic_queue_dispatch_and_restart_dedup(tmp_path):
    """ASF-068: SchedulerRuntime automatically dispatches a due schedule into the real queue
    without manual trigger, enforces single-instance lease, and deduplicates across restarts.
    """
    sched_db = tmp_path / "scheduler_e2e.sqlite"
    sched = ProductionScheduler(db_path=sched_db)
    created = sched.create_schedule(
        ScheduleSpec(
            name="auto-dispatch-e2e",
            kind="interval",
            interval_seconds=3600,
            quantity=1,
            duration=30,
            timezone="Asia/Ho_Chi_Minh",
            voice_profile_id="vp-mock-north",
            mode="MOCK",
            seed=901,
        )
    )

    rt = SchedulerRuntime(sched, app_api._dispatch_scheduled_batch, poll_interval_s=0.1)
    assert rt.start() is True
    try:
        # Second instance cannot steal active lease
        other = ProductionScheduler(db_path=sched_db)
        other_rt = SchedulerRuntime(other, app_api._dispatch_scheduled_batch, poll_interval_s=0.1)
        assert other_rt.start() is False

        # Wait for automatic background dispatch (no manual tick call!)
        deadline = time.time() + 5.0
        triggers = []
        while time.time() < deadline:
            triggers = sched.list_triggers(created["id"])
            if triggers and triggers[0]["status"] == "DISPATCHED":
                break
            time.sleep(0.05)

        assert len(triggers) == 1
        assert triggers[0]["status"] == "DISPATCHED"
        batch_id = triggers[0]["batch_id"]
        assert batch_id

        # Verify real batch/job/step created in Core SQLite queue
        with transaction() as q:
            b = q("SELECT id FROM batches WHERE id=?", batch_id).first()
            jobs = q("SELECT id, status FROM jobs WHERE batch_id=?", batch_id).all()
            assert b is not None
            assert len(jobs) == 1
            assert jobs[0]["status"] == "QUEUED"
    finally:
        rt.stop()

    # After shutdown, lease is released and restart in same window MUST NOT create a duplicate batch
    restarted = ProductionScheduler(db_path=sched_db)
    rt2 = SchedulerRuntime(restarted, app_api._dispatch_scheduled_batch, poll_interval_s=0.1)
    assert rt2.start() is True
    try:
        time.sleep(0.25)
        triggers_after = restarted.list_triggers(created["id"])
        assert len(triggers_after) == 1
    finally:
        rt2.stop()


def test_fe_gaps_005_through_009_real_endpoints():
    """Verify FE-GAP-005 (P12/P13 prompts), FE-GAP-006 (preview/estimate),
    FE-GAP-007 (package.zip), FE-GAP-008 (sanitized logs), FE-GAP-009 (pagination).
    """
    with TestClient(app_api.app, base_url="http://127.0.0.1:8000") as client:
        csrf = client.get("/api/v1/session").json()["csrf"]
        headers = {"Origin": "http://127.0.0.1:8000", "X-CSRF": csrf}

        # Scheduler runtime status visible via lifespan
        sstat = client.get("/api/v1/automation/scheduler/status")
        assert sstat.status_code == 200
        assert sstat.json()["running"] is True

        # FE-GAP-005: P12 and P13 initialized in /story-settings
        settings = client.get("/api/v1/story-settings").json()
        tasks = {p["task"] for p in settings["prompts"]}
        assert {"P12", "P13"} <= tasks

        # Create 2 stories for pagination + estimate + package.zip
        res = client.post(
            "/api/v1/story-batches",
            headers={**headers, "Idempotency-Key": "fe-gap-batch-01"},
            json={"quantity": 2, "duration": 30, "seed": 808},
        )
        assert res.status_code == 202
        sid1, sid2 = res.json()["story_ids"]

        # FE-GAP-009: Pagination on GET /api/v1/stories
        page1 = client.get("/api/v1/stories?limit=1&offset=0").json()
        page2 = client.get("/api/v1/stories?limit=1&offset=1").json()
        assert len(page1) == 1 and len(page2) == 1
        assert page1[0]["id"] != page2[0]["id"]

        # FE-GAP-006: Voice preview WAV (MOCK)
        voices = client.get("/api/v1/voices").json()
        vid = voices[0]["id"]
        prev = client.post(
            f"/api/v1/voices/{vid}/preview",
            headers=headers,
            json={"text": "Xin chào kiểm tra giọng mẫu."},
        )
        assert prev.status_code == 200
        assert prev.headers["content-type"].startswith("audio/wav")
        assert prev.content[:4] == b"RIFF"

        # Seed a chapter so estimate can compute real segments & 0 USD MOCK cost
        with transaction(write=True) as q:
            q(
                "INSERT INTO chapters(id, story_id, ordinal, text, version) VALUES(?,?,?,?,1)",
                "ch-est-1",
                sid1,
                1,
                "Đây là đoạn văn bản mẫu tiếng Việt để ước lượng chi phí TTS.",
            )
        est = client.post(
            "/api/v1/audio/estimate",
            headers=headers,
            json={"story_id": sid1, "voice_profile_id": vid, "mode": "MOCK"},
        )
        assert est.status_code == 200
        ebody = est.json()
        assert ebody["simulation"] is True
        assert ebody["segments"] >= 1
        assert ebody["estimated_cost_microusd"] == 0

        # FE-GAP-007: Production Package ZIP (no .mp4, includes metadata.json)
        zres = client.get(f"/api/v1/stories/{sid1}/package.zip")
        assert zres.status_code == 200
        with zipfile.ZipFile(io.BytesIO(zres.content)) as zf:
            names = zf.namelist()
            assert "metadata.json" in names
            assert "package_manifest.json" in names
            assert not any(n.endswith(".mp4") for n in names)

        # FE-GAP-008: Sanitized system logs redact secret-like tokens
        with transaction(write=True) as q:
            q(
                "INSERT INTO events(job_id, status, stage, progress, message, created_at) VALUES(NULL,'RUNNING','TEST',50,?,?)",
                "Leak test sk-1234567890abcdef123456 should be redacted",
                time.time(),
            )
        logs = client.get("/api/v1/system/logs?limit=20").json()
        assert logs["sanitized"] is True
        assert all("sk-1234567890abcdef123456" not in (r.get("message") or "") for r in logs["logs"])
        assert any("[REDACTED]" in (r.get("message") or "") for r in logs["logs"])


def test_milestone05_synchronized_multi_db_backup_and_restore(tmp_path):
    """Milestone 05: Synchronized backup of asf.sqlite + scheduler.sqlite + limits.sqlite,
    verifying integrity, FK, checksums, preserved budget reservation and scheduler dedup after restore.
    """
    client, headers = _client()

    # Populate scheduler.sqlite and limits.sqlite under DATA/automation
    sched_db = DATA / "automation" / "scheduler.sqlite"
    limits_db = DATA / "automation" / "limits.sqlite"
    sched = ProductionScheduler(db_path=sched_db)
    sc = sched.create_schedule(
        ScheduleSpec(name="backup-sync-sched", kind="interval", interval_seconds=3600, quantity=1, duration=30, mode="MOCK")
    )
    sched.tick(lambda _s, _k: "batch-sync-01")

    guard = PersistentBudgetGuard(db_path=limits_db, sync_core_accounting=False)
    guard.set_limit("global", 500_000)
    res = guard.reserve("global", 100_000, provider="openai", mode="LIVE", component="tts")
    assert res.reservation_id

    # Trigger synchronized online backup via API
    bak = client.post("/api/v1/system/backup", headers=headers)
    assert bak.status_code == 201
    bbody = bak.json()
    comp_names = {c["name"] for c in bbody["companions"]}
    assert {"scheduler", "limits"} <= comp_names

    # Verify every backup SQLite file passes integrity_check and foreign_key_check
    bdir = DATA / "backups"
    for fname in [bbody["filename"]] + [c["filename"] for c in bbody["companions"]]:
        conn = sqlite3.connect(str(bdir / fname))
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        conn.close()

    # Restore scheduler + limits backups to a clean directory and verify zero lost reservation & zero duplicate dispatch
    restore_dir = tmp_path / "restored"
    restore_dir.mkdir()
    sched_bak = next(c["filename"] for c in bbody["companions"] if c["name"] == "scheduler")
    limits_bak = next(c["filename"] for c in bbody["companions"] if c["name"] == "limits")
    restored_sched = restore_dir / "scheduler.sqlite"
    restored_limits = restore_dir / "limits.sqlite"
    restored_sched.write_bytes((bdir / sched_bak).read_bytes())
    restored_limits.write_bytes((bdir / limits_bak).read_bytes())

    r_sched = ProductionScheduler(db_path=restored_sched)
    assert len(r_sched.list_triggers(sc["id"])) == 1
    assert r_sched.tick(lambda _s, _k: "batch-dup") == []  # No duplicate batch!

    r_guard = PersistentBudgetGuard(db_path=restored_limits, sync_core_accounting=False)
    assert r_guard.reservation_state(res.reservation_id) == "ACTIVE_LEASE"
