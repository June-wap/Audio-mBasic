"""Automation core unit & integration tests (Tasks 1, 2, 3, 4, 5, 7)."""

from __future__ import annotations

import json
import time
from hashlib import sha256
from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.app.automation import (
    AUDIO_ONLY_REQUIRED_FILES,
    BatchProductionSpec,
    BudgetExceededError,
    BudgetGuard,
    ConcurrencyLimits,
    ExportValidationError,
    ProductionScheduler,
    RateLimitExceeded,
    RateLimiter,
    RateLimitPolicy,
    ScheduleSpec,
    StateTransitionError,
    WorkerPool,
    assemble_production_package,
    resolve_production_status,
    scan_for_secrets,
    validate_relative_path,
    validate_transition,
)


# ---------------------------------------------------------------------------
# Task 1: Production Scheduler & Restart Deduplication
# ---------------------------------------------------------------------------


def test_scheduler_interval_and_restart_dedup(tmp_path):
    now = [1_700_000_000.0]
    db_path = tmp_path / "automation" / "scheduler.sqlite"
    dispatched_calls: list[tuple[str, str]] = []

    def dispatcher(spec: ScheduleSpec, idem_key: str) -> str:
        dispatched_calls.append((spec.name, idem_key))
        return f"batch-{len(dispatched_calls)}"

    sched1 = ProductionScheduler(db_path=db_path, clock=lambda: now[0])
    created = sched1.create_schedule(
        ScheduleSpec(name="hourly-mock", kind="interval", interval_seconds=3600, quantity=2, seed=7)
    )
    assert created["simulation"] is True
    assert created["mode"] == "MOCK"

    # First tick dispatches once
    r1 = sched1.tick(dispatcher)
    assert len(r1) == 1
    assert r1[0]["status"] == "DISPATCHED"
    assert len(dispatched_calls) == 1

    # Simulate process restart within the SAME 3600s window -> MUST NOT duplicate!
    now[0] += 120.0
    sched2 = ProductionScheduler(db_path=db_path, clock=lambda: now[0])
    r2 = sched2.tick(dispatcher)
    assert r2 == []
    assert len(dispatched_calls) == 1

    # Advance to NEXT window -> dispatches exactly once more
    now[0] += 3600.0
    r3 = sched2.tick(dispatcher)
    assert len(r3) == 1
    assert r3[0]["status"] == "DISPATCHED"
    assert len(dispatched_calls) == 2


def test_scheduler_daily_pause_resume_cancel_and_no_video_fields(tmp_path):
    # 2026-12-13 07:30:00 UTC
    t_before = 1797147000.0
    now = [t_before]
    sched = ProductionScheduler(db_path=tmp_path / "sched.sqlite", clock=lambda: now[0])

    # Rejects video fields (REMOVED_FROM_SCOPE)
    with pytest.raises(ValidationError):
        ScheduleSpec(name="bad-video", outputs=["16:9"])  # type: ignore[call-arg]

    created = sched.create_schedule(
        ScheduleSpec(name="daily-audio", kind="daily", daily_utc_hhmm="08:00", quantity=1, max_runs=2)
    )
    sid = created["id"]

    # Before 08:00 UTC -> does not trigger
    assert sched.tick(lambda _s, _k: "b0") == []

    # Pause schedule, then pass 08:00 UTC -> still does not trigger
    sched.set_status(sid, "PAUSED")
    now[0] += 3600.0  # 08:30 UTC
    assert sched.tick(lambda _s, _k: "b1") == []

    # Resume -> triggers once for today
    sched.set_status(sid, "ACTIVE")
    res = sched.tick(lambda _s, _k: "b1")
    assert len(res) == 1 and res[0]["batch_id"] == "b1"

    # Cancel -> terminal, cannot resume
    sched.set_status(sid, "CANCELLED")
    with pytest.raises(ValueError, match="CANCELLED"):
        sched.set_status(sid, "ACTIVE")


# ---------------------------------------------------------------------------
# Task 2: Batch Production 1–20 Spec Validation
# ---------------------------------------------------------------------------


def test_batch_production_spec_bounds_and_audio_only():
    spec_min = BatchProductionSpec(quantity=1)
    spec_max = BatchProductionSpec(quantity=20)
    assert spec_min.quantity == 1
    assert spec_max.quantity == 20
    assert spec_max.mode == "MOCK"

    for bad_qty in (0, -1, 21, 100):
        with pytest.raises(ValidationError):
            BatchProductionSpec(quantity=bad_qty)

    # Rejects video fields (Phase 6 REMOVED_FROM_SCOPE)
    with pytest.raises(ValidationError):
        BatchProductionSpec(quantity=2, video_format="mp4")  # type: ignore[call-arg]


# ---------------------------------------------------------------------------
# Task 3: Production State Machine
# ---------------------------------------------------------------------------


def test_production_state_machine_transitions_and_guards():
    # Valid happy path
    validate_transition("QUEUED", "WRITING")
    validate_transition("WRITING", "NEEDS_QUALITY_CHECK")
    validate_transition("NEEDS_QUALITY_CHECK", "QUALITY_CHECKING")
    validate_transition("QUALITY_CHECKING", "WAITING_APPROVAL")
    validate_transition("WAITING_APPROVAL", "APPROVED")
    validate_transition("APPROVED", "AUDIO_QUEUED")
    validate_transition("AUDIO_QUEUED", "AUDIO_RUNNING")
    validate_transition("AUDIO_RUNNING", "COMPLETED")
    validate_transition("COMPLETED", "AUDIO_STALE")

    # Cannot jump to audio without approval
    for src in ("QUEUED", "WRITING", "NEEDS_QUALITY_CHECK", "NEEDS_REVIEW", "WAITING_APPROVAL"):
        with pytest.raises(StateTransitionError):
            validate_transition(src, "AUDIO_QUEUED")

    # CANCELLED is terminal
    with pytest.raises(StateTransitionError):
        validate_transition("CANCELLED", "QUEUED")

    # FAILED requires explicit retry action
    with pytest.raises(StateTransitionError):
        validate_transition("FAILED", "QUEUED")
    validate_transition("FAILED", "QUEUED", action="retry")

    # Unified status mapping check
    assert (
        resolve_production_status(
            job_status="COMPLETED",
            quality_stage="UNCHECKED",
            stale_from=1,
            approved_script_id=None,
            audio_run={"status": "COMPLETED", "approved_script_id": "art-v1"},
        )
        == "AUDIO_STALE"
    )


# ---------------------------------------------------------------------------
# Task 4: Worker Pool & Concurrency Limits
# ---------------------------------------------------------------------------


def test_worker_pool_enforces_global_and_per_stage_caps():
    limits = ConcurrencyLimits(
        max_total_workers=3,
        max_story_workers=2,
        max_quality_workers=1,
        max_audio_workers=2,
        max_export_workers=2,
    )
    with WorkerPool(limits) as pool:
        def work(stage_label: str) -> str:
            time.sleep(0.02)
            return stage_label

        futures = []
        for _ in range(4):
            futures.append(pool.submit("audio", lambda: work("audio")))
        for _ in range(3):
            futures.append(pool.submit("quality", lambda: work("quality")))
        results = pool.drain(futures)
        snap = pool.snapshot()

    assert len(results) == 7
    assert snap["completed"] == 7
    assert snap["failed"] == 0
    assert snap["peak_total"] <= 3
    assert snap["peak_by_stage"]["audio"] <= 2
    assert snap["peak_by_stage"]["quality"] <= 1


# ---------------------------------------------------------------------------
# Task 5: Rate Limit & Budget Interface
# ---------------------------------------------------------------------------


def test_rate_limiter_rpm_units_and_window_reset():
    now = [100.0]
    limiter = RateLimiter(
        policies={"tts": RateLimitPolicy(requests_per_minute=2, units_per_minute=500, window_seconds=60.0)},
        clock=lambda: now[0],
    )
    limiter.acquire("tts", units=200)
    limiter.acquire("tts", units=200)

    # 3rd request in same 60s window exceeds RPM
    with pytest.raises(RateLimitExceeded) as exc_info:
        limiter.acquire("tts", units=50)
    assert exc_info.value.reason == "rpm_exceeded"
    assert exc_info.value.retry_after_s > 0

    # Advance past window -> allowed again, then units cap triggers
    now[0] += 61.0
    limiter.acquire("tts", units=450)
    with pytest.raises(RateLimitExceeded) as exc_info2:
        limiter.acquire("tts", units=100)
    assert exc_info2.value.reason == "units_exceeded"


def test_budget_guard_reserve_settle_release_and_hard_stop():
    guard = BudgetGuard(limits_microusd={"batch:1": 1000})
    r1 = guard.reserve("batch:1", 600)
    assert guard.balance("batch:1")["held"] == 600
    assert guard.balance("batch:1")["available"] == 400

    # Exceeds remaining 400 -> hard stop
    with pytest.raises(BudgetExceededError):
        guard.reserve("batch:1", 500)

    # Settle r1 for actual 450 -> available becomes 550
    settlement = guard.settle(r1.reservation_id, 450)
    assert settlement["actual_microusd"] == 450
    assert guard.balance("batch:1")["charged"] == 450
    assert guard.balance("batch:1")["held"] == 0
    assert guard.balance("batch:1")["available"] == 550

    # Reserve and release on aborted call -> funds returned
    r2 = guard.reserve("batch:1", 500)
    guard.release(r2.reservation_id)
    assert guard.balance("batch:1")["held"] == 0
    assert guard.balance("batch:1")["available"] == 550


# ---------------------------------------------------------------------------
# Task 7: Metadata (P13) & Production Export Packager
# ---------------------------------------------------------------------------


def test_production_export_package_validation_and_guards(tmp_path):
    data_root = tmp_path / "data"
    src_dir = data_root / "workspace" / "s1"
    src_dir.mkdir(parents=True)

    files_content = {
        "full_script.txt": b"Noi dung truyen mau.",
        "full_script.json": json.dumps({"simulation": True, "mode": "MOCK"}).encode(),
        "manifest.json": json.dumps({"simulation": True, "mode": "MOCK"}).encode(),
        "master.mp3": b"ID3MOCKMP3DATA",
        "subtitles.srt": b"1\n00:00:00,000 --> 00:00:02,000\nNoi dung\n",
        "subtitles.ass": b"[Script Info]\nTitle: Mock\n",
        "audio_manifest.json": b"{}",
    }
    paths: dict[str, Path] = {}
    for name, raw in files_content.items():
        p = src_dir / name
        p.write_bytes(raw)
        paths[name] = p

    h = sha256(b"x").hexdigest()
    audio_manifest = {
        "schema_version": "1.1",
        "simulation": True,
        "mode": "MOCK",
        "audio_run_id": "run123",
        "story_id": "s1",
        "script_binding": {
            "story_id": "s1",
            "script_version": 1,
            "approved_script_id": "art1",
            "script_sha256": h,
            "full_script_json_sha256": h,
        },
        "voice_profile": {
            "id": "vp1",
            "name": "Mock Voice",
            "provider": "mock_tts",
            "voice_id": "vi-VN-mock",
        },
        "chunks": [{"ordinal": 1, "chapter_ordinal": 1, "start_ms": 0, "end_ms": 2000}],
        "audio": {"duration_ms": 2000},
    }

    pkg = assemble_production_package(
        story_id="s1",
        script_version=1,
        approved_script_id="art1",
        script_files={k: paths[k] for k in ("full_script.txt", "full_script.json", "manifest.json")},
        audio_files={k: paths[k] for k in ("master.mp3", "subtitles.srt", "subtitles.ass", "audio_manifest.json")},
        audio_manifest=audio_manifest,
        story_title="Bí mật Bến Sóng",
        genre="Trinh thám",
        trope="Giải mã manh mối",
        chapters=[{"ordinal": 1, "title": "Chương 1"}],
        data_root=data_root,
        export_id="exp-v1",
    )
    assert pkg["scope"] == "audio-only"
    assert pkg["simulation"] is True
    assert pkg["mode"] == "MOCK"
    for req in AUDIO_ONLY_REQUIRED_FILES:
        assert req in pkg["checksums"]
    assert not any(f.endswith(".mp4") for f in pkg["files"])

    # Immutability: cannot overwrite existing export_id
    with pytest.raises(ExportValidationError, match="already exists"):
        assemble_production_package(
            story_id="s1",
            script_version=1,
            approved_script_id="art1",
            script_files={k: paths[k] for k in ("full_script.txt", "full_script.json", "manifest.json")},
            audio_files={k: paths[k] for k in ("master.mp3", "subtitles.srt", "subtitles.ass", "audio_manifest.json")},
            audio_manifest=audio_manifest,
            story_title="Bí mật Bến Sóng",
            genre="Trinh thám",
            trope="Giải mã manh mối",
            chapters=[{"ordinal": 1, "title": "Chương 1"}],
            data_root=data_root,
            export_id="exp-v1",
        )

    # Rejects .mp4 video artifact (REMOVED_FROM_SCOPE)
    mp4_path = src_dir / "video.mp4"
    mp4_path.write_bytes(b"fake-mp4")
    with pytest.raises(ExportValidationError, match="REMOVED_FROM_SCOPE"):
        assemble_production_package(
            story_id="s1",
            script_version=1,
            approved_script_id="art1",
            script_files={k: paths[k] for k in ("full_script.txt", "full_script.json", "manifest.json")},
            audio_files={
                **{k: paths[k] for k in ("master.mp3", "subtitles.srt", "subtitles.ass", "audio_manifest.json")},
                "video.mp4": mp4_path,
            },
            audio_manifest=audio_manifest,
            story_title="Bí mật Bến Sóng",
            genre="Trinh thám",
            trope="Giải mã manh mối",
            chapters=[{"ordinal": 1, "title": "Chương 1"}],
            data_root=data_root,
            export_id="exp-v2-bad",
        )

    # Path traversal guard & secret scanner
    with pytest.raises(ExportValidationError):
        validate_relative_path("../../etc/passwd", data_root)
    assert scan_for_secrets("api_key=sk-proj-1234567890abcdef123456") != []
    assert scan_for_secrets("normal Vietnamese story text") == []
