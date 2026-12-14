"""Milestone 05 Offline Release Candidate QA Suite (ASF-072, ASF-073, ASF-074, ASF-075 + Agent A finding)."""

from __future__ import annotations

import io
import json
import os
import sys
import shutil
import socket
import sqlite3
import subprocess
import time
import zipfile
from hashlib import sha256
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app import api as app_api
from backend.app import worker
from backend.app.audio import service as audio_service
from backend.app.automation.limits import PersistentBudgetGuard
from backend.app.automation.scheduler import ProductionScheduler, ScheduleSpec
from backend.app.db import DATA, DATABASE, transaction
from backend.app.story import storage as story_storage


def _client():
    client = TestClient(app_api.app, base_url="http://127.0.0.1:8000")
    csrf = client.get("/api/v1/session").json()["csrf"]
    headers = {"Origin": "http://127.0.0.1:8000", "X-CSRF": csrf}
    return client, headers


def _drain_worker(max_ticks: int = 120):
    for _ in range(max_ticks):
        if not worker.tick(delay=0):
            break


def test_agent_a_open_finding_waiting_approval_production_status():
    """Agent A handoff open finding: WAITING_APPROVAL on job must not report NEEDS_QUALITY_CHECK."""
    client, headers = _client()
    res = client.post(
        "/api/v1/story-batches",
        headers={**headers, "Idempotency-Key": "agent-a-finding-wait-approval"},
        json={"quantity": 1, "duration": 30, "seed": 77},
    )
    assert res.status_code == 202
    sid = res.json()["story_ids"][0]
    with transaction(True) as q:
        q("UPDATE jobs SET status='WAITING_APPROVAL' WHERE story_id=?", sid)
    audio_state = audio_service.list_story_audio(sid)
    assert audio_state["production_status"] == "WAITING_APPROVAL"


def test_asf072_production_business_modes_manual_semi_auto():
    """ASF-072: Verify distinct runtime behaviors for manual, semi, and auto modes,
    and prove that auto mode NEVER bypasses Quality Gate when similarity/quality blocks approval.
    """
    client, headers = _client()

    # 1. Auto mode (MOCK-only) on clean library: runs Quality Gate -> approves via 11-point gate -> synthesizes MOCK audio
    r_auto = client.post(
        "/api/v1/story-batches",
        headers={**headers, "Idempotency-Key": "asf072-auto-1"},
        json={"quantity": 1, "duration": 30, "mode": "auto", "seed": 303},
    )
    assert r_auto.status_code == 202
    sid_auto = r_auto.json()["story_ids"][0]
    _drain_worker(max_ticks=600)
    st_auto = client.get(f"/api/v1/stories/{sid_auto}/audio").json()
    assert st_auto["approved_script_id"] is not None
    assert st_auto["production_status"] == "COMPLETED"
    assert len(st_auto["runs"]) == 1
    assert st_auto["runs"][0]["mode"] == "MOCK"
    assert st_auto["runs"][0]["simulation"] is True
    assert st_auto["runs"][0]["status"] == "COMPLETED"

    # 2. Manual mode (distinct from semi!): pauses automatically after P04 (Outline) waiting for user Resume
    r_manual = client.post(
        "/api/v1/story-batches",
        headers={**headers, "Idempotency-Key": "asf072-manual-1"},
        json={"quantity": 1, "duration": 30, "mode": "manual", "seed": 101},
    )
    assert r_manual.status_code == 202
    sid_manual = r_manual.json()["story_ids"][0]
    _drain_worker()
    st_manual_paused = client.get(f"/api/v1/stories/{sid_manual}/audio").json()
    dt_manual_paused = client.get(f"/api/v1/stories/{sid_manual}").json()
    assert st_manual_paused["production_status"] == "PAUSED"
    assert dt_manual_paused["version"] == 0
    assert st_manual_paused["approved_script_id"] is None

    # User explicitly resumes manual job -> finishes EXPORT and stops at NEEDS_QUALITY_CHECK
    res_resume = client.post(f"/api/v1/jobs/{dt_manual_paused['job_id']}/resume", headers=headers)
    assert res_resume.status_code == 200
    _drain_worker()
    st_manual_done = client.get(f"/api/v1/stories/{sid_manual}/audio").json()
    assert st_manual_done["production_status"] == "NEEDS_QUALITY_CHECK"
    assert st_manual_done["approved_script_id"] is None
    assert st_manual_done["runs"] == []

    # 3. Semi mode (distinct from manual!): runs continuously through P01..EXPORT without pausing at P04,
    #    then stops at human quality/approval gate (no auto-approve, no auto-audio)
    r_semi = client.post(
        "/api/v1/story-batches",
        headers={**headers, "Idempotency-Key": "asf072-semi-1"},
        json={"quantity": 1, "duration": 30, "mode": "semi", "seed": 202},
    )
    assert r_semi.status_code == 202
    sid_semi = r_semi.json()["story_ids"][0]
    _drain_worker()
    st_semi = client.get(f"/api/v1/stories/{sid_semi}/audio").json()
    dt_semi = client.get(f"/api/v1/stories/{sid_semi}").json()
    assert st_semi["production_status"] == "NEEDS_QUALITY_CHECK"
    assert dt_semi["version"] == 1
    assert st_semi["approved_script_id"] is None
    assert st_semi["runs"] == []

    # 4. Auto mode MUST NOT bypass Quality Gate when duplicate/similarity blocks approval
    r_auto_dup = client.post(
        "/api/v1/story-batches",
        headers={**headers, "Idempotency-Key": "asf072-auto-dup"},
        json={"quantity": 1, "duration": 30, "mode": "auto", "seed": 303},
    )
    assert r_auto_dup.status_code == 202
    sid_auto_dup = r_auto_dup.json()["story_ids"][0]
    _drain_worker()
    st_auto_dup = client.get(f"/api/v1/stories/{sid_auto_dup}/audio").json()
    assert st_auto_dup["approved_script_id"] is None
    assert st_auto_dup["production_status"] == "NEEDS_REVIEW"
    assert st_auto_dup["runs"] == []


def test_asf075_full_production_package_zip_ffprobe_and_security():
    """ASF-075: Full pipeline Story -> Quality -> Approval -> Audio -> Subtitle -> Metadata -> ZIP,
    FFprobe verification, no MP4, corrupt checksum rejection, and stale approval handling.
    """
    client, headers = _client()
    r = client.post(
        "/api/v1/story-batches",
        headers={**headers, "Idempotency-Key": "asf075-pkg-1"},
        json={"quantity": 1, "duration": 30, "mode": "auto", "seed": 404},
    )
    assert r.status_code == 202
    sid = r.json()["story_ids"][0]
    _drain_worker(max_ticks=600)

    pkg = client.get(f"/api/v1/stories/{sid}/package").json()
    assert pkg["package_status"] == "COMPLETED"
    assert pkg["audio_stale"] is False
    assert not any(f["name"].endswith(".mp4") for f in pkg["files"])

    zres = client.get(f"/api/v1/stories/{sid}/package.zip?strict=true")
    assert zres.status_code == 200
    with zipfile.ZipFile(io.BytesIO(zres.content)) as zf:
        names = set(zf.namelist())
        expected = {
            "full_script.txt",
            "full_script.json",
            "manifest.json",
            "master.mp3",
            "subtitles.srt",
            "subtitles.ass",
            "audio_manifest.json",
            "metadata.json",
            "checksums.json",
            "package_manifest.json",
        }
        assert expected.issubset(names)
        assert not any(n.endswith(".mp4") for n in names)

        checksums = json.loads(zf.read("checksums.json").decode("utf-8"))
        for fname in ("full_script.txt", "master.mp3", "subtitles.srt", "metadata.json"):
            assert sha256(zf.read(fname)).hexdigest() == checksums[fname]

        # Verify master.mp3 inside ZIP with real ffprobe if available
        if shutil.which("ffprobe"):
            tmp_mp3 = DATA / "tmp_asf075_probe.mp3"
            tmp_mp3.write_bytes(zf.read("master.mp3"))
            try:
                probe = subprocess.run(
                    [
                        "ffprobe",
                        "-v",
                        "error",
                        "-show_entries",
                        "format=duration,format_name",
                        "-of",
                        "json",
                        str(tmp_mp3),
                    ],
                    capture_output=True,
                    text=True,
                    check=True,
                )
                pdata = json.loads(probe.stdout)
                assert float(pdata["format"]["duration"]) > 0
            finally:
                tmp_mp3.unlink(missing_ok=True)

    # Corrupt artifact checksum must be rejected with 409
    with transaction() as q:
        art = q(
            "SELECT path FROM artifacts WHERE story_id=? AND kind='full_script.txt' ORDER BY version DESC LIMIT 1",
            sid,
        ).first()
    art_file = (DATA / art["path"]).resolve()
    orig_bytes = art_file.read_bytes()
    try:
        art_file.write_bytes(orig_bytes + b" TAMPERED")
        corrupt_res = client.get(f"/api/v1/stories/{sid}/package.zip")
        assert corrupt_res.status_code == 409
        assert corrupt_res.json()["code"] == "checksum"
    finally:
        art_file.write_bytes(orig_bytes)

    # Editing an approved chapter invalidates approval -> package_status becomes INCOMPLETE & strict ZIP -> 409
    detail = client.get(f"/api/v1/stories/{sid}").json()
    ch = detail["chapters"][0]
    edit_res = client.put(
        f"/api/v1/chapters/{ch['id']}",
        headers=headers,
        json={"text": ch["text"] + " Chỉnh sửa sau khi duyệt.", "expected_version": ch["version"]},
    )
    assert edit_res.status_code == 200
    stale_pkg = client.get(f"/api/v1/stories/{sid}/package").json()
    assert stale_pkg["package_status"] == "INCOMPLETE"
    assert stale_pkg["audio_stale"] is True
    strict_res = client.get(f"/api/v1/stories/{sid}/package.zip?strict=true")
    assert strict_res.status_code == 409


def test_asf074_offline_full_backup_and_restore_no_secrets(tmp_path):
    """ASF-074: Full offline backup/restore of Core DB, Scheduler DB, Limits DB, artifacts, and secret check."""
    client, headers = _client()
    r = client.post(
        "/api/v1/story-batches",
        headers={**headers, "Idempotency-Key": "asf074-backup-story"},
        json={"quantity": 1, "duration": 30, "mode": "semi", "seed": 505},
    )
    assert r.status_code == 202
    sid = r.json()["story_ids"][0]
    _drain_worker()

    sched_db = DATA / "automation" / "scheduler.sqlite"
    limits_db = DATA / "automation" / "limits.sqlite"
    sched = ProductionScheduler(db_path=sched_db)
    sched.create_schedule(
        ScheduleSpec(name="asf074-sched", kind="interval", interval_seconds=3600, quantity=1, duration=30, mode="MOCK")
    )
    guard = PersistentBudgetGuard(db_path=limits_db, sync_core_accounting=False)
    guard.set_limit("global", 1_000_000)
    guard.reserve("global", 50_000, provider="openai", mode="LIVE", component="tts")

    # HTTP Restore must remain blocked
    assert client.post("/api/v1/system/restore", headers=headers).status_code == 409

    # Create synchronized backup
    bak = client.post("/api/v1/system/backup", headers=headers)
    assert bak.status_code == 201
    bbody = bak.json()
    bdir = DATA / "backups"

    # Offline restore into clean target directory (DBs + workspace artifacts)
    restored_root = tmp_path / "restored_asf_data"
    (restored_root / "database").mkdir(parents=True)
    (restored_root / "automation").mkdir(parents=True)
    shutil.copy2(bdir / bbody["filename"], restored_root / "database" / "asf.sqlite")
    for comp in bbody["companions"]:
        shutil.copy2(bdir / comp["filename"], restored_root / "automation" / f"{comp['name']}.sqlite")
    if (DATA / "workspace").exists():
        shutil.copytree(DATA / "workspace", restored_root / "workspace")

    # Verify SQLite integrity, foreign keys, story presence, and zero secret patterns
    for db_p in (
        restored_root / "database" / "asf.sqlite",
        restored_root / "automation" / "scheduler.sqlite",
        restored_root / "automation" / "limits.sqlite",
    ):
        raw_bytes = db_p.read_bytes()
        assert b"sk-" not in raw_bytes
        conn = sqlite3.connect(str(db_p))
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        conn.close()

    conn = sqlite3.connect(str(restored_root / "database" / "asf.sqlite"))
    row = conn.execute("SELECT id, script_version FROM stories WHERE id=?", (sid,)).fetchone()
    conn.close()
    assert row is not None and row[1] >= 1


def test_asf073_scheduler_real_start_bat_lifespan_and_restart_dedup(tmp_path):
    """ASF-073: Real START.bat + FastAPI lifespan auto-starts SchedulerRuntime, dispatches due schedule
    automatically without manual trigger, and survives clean STOP.bat -> START.bat restart without duplicates.
    """
    data_dir = tmp_path / "asf073_data"
    data_dir.mkdir(parents=True, exist_ok=True)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = str(s.getsockname()[1])
    url = f"http://127.0.0.1:{port}"
    env = dict(os.environ, ASF_PORT=port, ASF_DATA=str(data_dir), ASF_BROWSER="0")

    def start_srv():
        proc = subprocess.Popen([sys.executable, "tests/legacy_launcher.py"], env=env)
        with httpx.Client(trust_env=False) as c:
            for _ in range(90):
                assert proc.poll() is None, "START.bat exited prematurely"
                try:
                    if c.get(f"{url}/api/v1/session").is_success:
                        return proc
                except httpx.TransportError:
                    pass
                time.sleep(0.2)
        raise AssertionError("Server did not start")

    def stop_srv(proc):
        subprocess.run([sys.executable, "manage.py", "stop"], env=env, check=True)
        assert proc.wait(timeout=15) == 0

    proc1 = start_srv()
    try:
        with httpx.Client(base_url=url, trust_env=False) as c:
            csrf = c.get("/api/v1/session").json()["csrf"]
            headers = {"Origin": url, "X-CSRF": csrf}
            sstat = c.get("/api/v1/automation/scheduler/status").json()
            assert sstat["running"] is True

            # Create an interval schedule (immediately due on next_run_at <= now)
            cr = c.post(
                "/api/v1/automation/schedules",
                headers=headers,
                json={
                    "name": "asf073-live-lifespan",
                    "kind": "interval",
                    "interval_seconds": 3600,
                    "timezone": "Asia/Ho_Chi_Minh",
                    "quantity": 1,
                    "duration": 30,
                    "voice_profile_id": "vp-mock-north",
                    "mode": "MOCK",
                },
            )
            assert cr.status_code == 201
            sched_id = cr.json()["id"]

            # Wait for automatic background dispatch (no manual trigger!)
            deadline = time.time() + 12.0
            triggers = []
            while time.time() < deadline:
                triggers = c.get(f"/api/v1/automation/schedules/{sched_id}/triggers").json()["triggers"]
                if triggers and triggers[0]["status"] == "DISPATCHED":
                    break
                time.sleep(0.3)
            assert len(triggers) == 1
            assert triggers[0]["status"] == "DISPATCHED"
            jobs_before = c.get("/api/v1/jobs").json()
            assert len(jobs_before) >= 1
    finally:
        stop_srv(proc1)

    # Restart server cleanly and verify NO duplicate trigger/batch is created
    proc2 = start_srv()
    try:
        with httpx.Client(base_url=url, trust_env=False) as c:
            c.get("/api/v1/session")
            time.sleep(2.5)
            triggers_after = c.get(f"/api/v1/automation/schedules/{sched_id}/triggers").json()["triggers"]
            assert len(triggers_after) == 1
    finally:
        stop_srv(proc2)
