"""Phase 7 Hardening Integration Tests covering ASF-043 through ASF-051."""

from __future__ import annotations

import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from backend.app.automation import (
    APPROVED_SAFE_LIVE_DEFAULT,
    AudioRuntimeUnavailableError,
    BatchOrchestrator,
    BatchProductionSpec,
    BudgetExceededError,
    PersistentBudgetGuard,
    PersistentRateLimiter,
    ProductionScheduler,
    RateLimitConfigError,
    RateLimitExceeded,
    RateLimitPolicy,
    RuntimeAudioAdapter,
    SchedulerRuntime,
    ScheduleSpec,
    ScriptBinding,
    automation_tx,
    ensure_wal_once,
)
from backend.app.db import DATA, transaction


# ---------------------------------------------------------------------------
# ASF-043: Runtime Audio Adapter (No MockAudioEngineFixture in runtime)
# ---------------------------------------------------------------------------


def test_asf043_runtime_audio_adapter_connects_to_service_interface(tmp_path):
    """Verify RuntimeAudioAdapter drives enqueue -> resume -> get_export_file cleanly."""
    export_dir = tmp_path / "audio_run_01"
    export_dir.mkdir(parents=True)
    files_map = {}
    for fname in RuntimeAudioAdapter.EXPORT_FILENAMES:
        p = export_dir / fname
        if fname == "audio_manifest.json":
            p.write_text(json.dumps({"audio_run_id": "run-rt-1", "cost_microusd": 0, "mode": "MOCK", "simulation": True}), encoding="utf-8")
        else:
            p.write_bytes(b"mock-bytes-" + fname.encode())
        files_map[fname] = p

    state = {"status": "QUEUED", "ticks": 0}

    class FakeAudioRunRequest:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    def fake_enqueue(story_id, req, idem_key):
        assert story_id == "story-rt-1"
        assert req.kwargs["script_version"] == 1
        assert idem_key
        return {"audio_run_id": "run-rt-1", "status": "QUEUED"}

    def fake_resume(worker_id):
        assert worker_id.startswith("asf-auto-audio-")
        state["ticks"] += 1
        state["status"] = "SYNTHESIZING" if state["ticks"] == 1 else "COMPLETED"
        return True

    def fake_get_run(run_id):
        assert run_id == "run-rt-1"
        return {
            "audio_run_id": run_id,
            "status": state["status"],
            "stale": False,
            "cost_microusd": 0,
            "manifest": {"audio_run_id": run_id, "cost_microusd": 0, "mode": "MOCK", "simulation": True},
        }

    def fake_get_export(run_id, fname):
        return files_map[fname], sha256(files_map[fname].read_bytes()).hexdigest()

    fake_svc = SimpleNamespace(
        AudioRunRequest=FakeAudioRunRequest,
        enqueue_audio_run=fake_enqueue,
        resume=fake_resume,
        get_audio_run=fake_get_run,
        get_export_file=fake_get_export,
        list_story_audio=lambda sid: {"story_id": sid, "runs": []},
        control_audio_run=lambda rid, act: {"audio_run_id": rid, "action": act},
        list_tts_usage=lambda sid=None: {"items": []},
    )

    adapter = RuntimeAudioAdapter(service_module=fake_svc)
    binding = ScriptBinding("story-rt-1", 1, "art-1", "a" * 64, "b" * 64)
    result = adapter.synthesize(binding, "mock-voice-01", "MOCK", idempotency_key="idem-rt-1")
    assert result["audio_run_id"] == "run-rt-1"
    assert state["ticks"] == 2
    assert set(result["files"].keys()) == set(RuntimeAudioAdapter.EXPORT_FILENAMES)


def test_asf043_default_orchestrator_does_not_fallback_to_mock_fixture(monkeypatch):
    """RuntimeAudioAdapter never falls back to MockAudioEngineFixture:
    - Raises AudioRuntimeUnavailableError when backend.app.audio.service is absent.
    - Invokes the real integrated backend.app.audio.service when present.
    """
    import importlib
    from backend.app.ai.contracts import Fault

    binding = ScriptBinding("s1", 1, "a1", "a" * 64, "b" * 64)

    # 1. Integrated branch: invokes real backend.app.audio.service (rejects nonexistent story s1)
    adapter_live = RuntimeAudioAdapter()
    with pytest.raises(Fault) as exc_info:
        adapter_live.synthesize(binding, "vp-mock-north", "MOCK")
    assert exc_info.value.code == "not_found"

    # 2. Missing service module: fails explicitly instead of falling back to any test fixture
    real_import = importlib.import_module

    def _missing_audio(name, *args, **kwargs):
        if name == "backend.app.audio.service":
            raise ModuleNotFoundError(name)
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(importlib, "import_module", _missing_audio)
    adapter_missing = RuntimeAudioAdapter()
    with pytest.raises(AudioRuntimeUnavailableError):
        adapter_missing.synthesize(binding, "vp-mock-north", "MOCK")


def test_asf043_automation_router_mounted_on_app():
    """Verify /api/v1/automation/schedules is mounted behind session/CSRF guard."""
    from fastapi.testclient import TestClient
    from backend.app.api import app

    client = TestClient(app, base_url="http://127.0.0.1:8000")
    csrf = client.get("/api/v1/session").json()["csrf"]
    headers = {"Origin": "http://127.0.0.1:8000", "X-CSRF": csrf}

    res = client.get("/api/v1/automation/schedules")
    assert res.status_code == 200
    body = res.json()
    assert body["simulation"] is True
    assert body["mode"] == "MOCK"

    created = client.post(
        "/api/v1/automation/schedules",
        headers=headers,
        json={
            "name": "e2e-mounted-sched",
            "kind": "interval",
            "interval_seconds": 3600,
            "quantity": 1,
            "duration": 30,
            "voice_profile_id": "vp-mock-north",
            "mode": "MOCK",
        },
    )
    assert created.status_code == 201
    sid = created.json()["id"]
    paused = client.post(f"/api/v1/automation/schedules/{sid}/pause", headers=headers)
    assert paused.status_code == 200
    assert paused.json()["status"] == "PAUSED"


# ---------------------------------------------------------------------------
# ASF-044: Persistent Budget Guard (Restart, Concurrency, Unknown, Overrun, Reconcile)
# ---------------------------------------------------------------------------


def test_asf044_persistent_budget_restart_unknown_overrun_and_reconcile(tmp_path):
    db_path = tmp_path / "limits.sqlite"
    now = [1_700_000_000.0]
    guard1 = PersistentBudgetGuard(
        db_path=db_path, clock=lambda: now[0], sync_core_accounting=False, owner_id="proc-1"
    )
    guard1.set_limit("batch:p1", 1000)

    # Reserve 600, then simulate process crash (lease expires)
    r1 = guard1.reserve("batch:p1", 600, provider="openai", mode="LIVE", lease_seconds=10.0)

    # Restart after lease expiry -> new instance recovers expired pending into unknown WITHOUT releasing hold!
    now[0] += 15.0
    guard2 = PersistentBudgetGuard(
        db_path=db_path, clock=lambda: now[0], sync_core_accounting=False, owner_id="proc-2"
    )
    recovered = guard2.recover_pending()
    assert recovered == 1
    bal = guard2.balance("batch:p1")
    assert bal["held"] == 600
    assert bal["unresolved"] == 1
    assert bal["uncertain"] == 600
    assert bal["available"] == 400

    # Reserve 300, then abort with unverified_no_provider_call=False -> must NOT release!
    r2 = guard2.reserve("batch:p1", 300, provider="openai", mode="LIVE")
    guard2.release(r2.reservation_id, verified_no_provider_call=False)
    bal2 = guard2.balance("batch:p1")
    assert bal2["held"] == 900
    assert bal2["unresolved"] == 2
    assert bal2["available"] == 100

    # Reconcile r1 with overrun actual cost (1100 > 1000 limit)
    rec1 = guard2.reconcile(r1.reservation_id, actual_microusd=1100, note="invoice-confirmed")
    assert rec1["budget_excess"] == 100
    bal3 = guard2.balance("batch:p1")
    assert bal3["overrun"] == 100
    assert bal3["charged"] == 1100

    # Any new reservation MUST be blocked while overrun > 0
    with pytest.raises(BudgetExceededError) as exc_info:
        guard2.reserve("batch:p1", 1, provider="openai", mode="LIVE")
    assert exc_info.value.reason == "budget_overrun"


def test_asf044_persistent_budget_concurrent_workers(tmp_path):
    db_path = tmp_path / "concurrent_budget.sqlite"
    guard = PersistentBudgetGuard(db_path=db_path, sync_core_accounting=False)
    guard.set_limit("batch:conc", 300)

    def try_reserve(_i: int) -> bool:
        try:
            guard.reserve("batch:conc", 100, provider="mock_tts", mode="MOCK")
            return True
        except BudgetExceededError:
            return False

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(try_reserve, range(8)))

    assert sum(results) == 3
    bal = guard.balance("batch:conc")
    assert bal["held"] == 300
    assert bal["available"] == 0


# ---------------------------------------------------------------------------
# ASF-045: Synchronized Persistent Rate Limiter & Fail-Closed LIVE Policy
# ---------------------------------------------------------------------------


def test_asf045_rate_limiter_blocks_unconfigured_live_and_syncs_core_gateway(tmp_path):
    db_path = tmp_path / "rl.sqlite"
    now = [1_700_000_000.0]

    # 1. Fail-closed for unconfigured LIVE provider
    limiter_strict = PersistentRateLimiter(
        db_path=db_path, clock=lambda: now[0], allow_safe_live_default=False, sync_core_gateway=False
    )
    with pytest.raises(RateLimitConfigError):
        limiter_strict.acquire("openai_live_unconfigured", units=1, mode="LIVE")

    # 2. Approved safe default when explicitly opted in
    limiter_safe = PersistentRateLimiter(
        db_path=db_path, clock=lambda: now[0], allow_safe_live_default=True, sync_core_gateway=False
    )
    for _ in range(APPROVED_SAFE_LIVE_DEFAULT.requests_per_minute):
        limiter_safe.acquire("openai_safe_default", units=100, mode="LIVE")
    with pytest.raises(RateLimitExceeded):
        limiter_safe.acquire("openai_safe_default", units=100, mode="LIVE")

    # 3. Cross-instance persistence & Core AI Gateway providers.rpm sync
    with transaction(True) as q:
        q(
            "INSERT INTO providers(id,kind,enabled,rpm,budget) VALUES('openai','openai',1,2,1000000)"
        )
    limiter_a = PersistentRateLimiter(db_path=db_path, clock=lambda: now[0], sync_core_gateway=True)
    limiter_b = PersistentRateLimiter(db_path=db_path, clock=lambda: now[0], sync_core_gateway=True)
    limiter_a.acquire("openai", units=1, mode="LIVE")
    limiter_b.acquire("openai", units=1, mode="LIVE")
    with pytest.raises(RateLimitExceeded):
        limiter_a.acquire("openai", units=1, mode="LIVE")


# ---------------------------------------------------------------------------
# ASF-047: Scheduler Runtime (Asia/Ho_Chi_Minh, Missed, Crash Recovery, Multi-Process Lease)
# ---------------------------------------------------------------------------


def test_asf047_scheduler_asia_hcm_timezone_and_missed_grace(tmp_path):
    db_path = tmp_path / "sched_tz.sqlite"
    # 2026-12-13 00:30:00 UTC == 07:30:00 Asia/Ho_Chi_Minh
    t_0730_vn = datetime(2026, 12, 13, 0, 30, 0, tzinfo=timezone.utc).timestamp()
    now = [t_0730_vn]

    sched = ProductionScheduler(db_path=db_path, clock=lambda: now[0])
    sched.create_schedule(
        ScheduleSpec(
            name="vn-morning",
            kind="daily",
            daily_hhmm="08:00",
            timezone="Asia/Ho_Chi_Minh",
            misfire_grace_seconds=900,  # 15 min grace
            duration=45,
        )
    )
    # 07:30 VN -> not yet 08:00
    assert sched.tick(lambda _s, _k: "b-early") == []

    # 08:05 VN (within 15 min grace) -> dispatches once!
    now[0] = datetime(2026, 12, 13, 1, 5, 0, tzinfo=timezone.utc).timestamp()
    res = sched.tick(lambda _s, _k: "b-ontime")
    assert len(res) == 1 and res[0]["status"] == "DISPATCHED"

    # Next day at 09:00 VN (60 min late > 15 min grace) -> SKIPPED_MISSED!
    now[0] = datetime(2026, 12, 14, 2, 0, 0, tzinfo=timezone.utc).timestamp()
    res_missed = sched.tick(lambda _s, _k: "b-late-should-not-run")
    assert len(res_missed) == 1 and res_missed[0]["status"] == "SKIPPED_MISSED"


def test_asf047_scheduler_interrupted_reserved_trigger_recovery_and_multiprocess_lease(tmp_path):
    db_path = tmp_path / "sched_crash.sqlite"
    now = [1_700_000_000.0]

    sched1 = ProductionScheduler(
        db_path=db_path,
        clock=lambda: now[0],
        owner_id="proc-1",
        lease_seconds=30.0,
        reserved_recovery_seconds=10.0,
    )
    created = sched1.create_schedule(
        ScheduleSpec(name="crash-recover", kind="interval", interval_seconds=3600, duration=45)
    )

    # Multi-process lease check: proc-1 holds lease -> proc-2 MUST NOT start or tick
    rt1 = SchedulerRuntime(sched1, lambda _s, k: f"batch-{k[:8]}", poll_interval_s=60.0)
    sched2 = ProductionScheduler(
        db_path=db_path,
        clock=lambda: now[0],
        owner_id="proc-2",
        lease_seconds=30.0,
        reserved_recovery_seconds=10.0,
    )
    rt2 = SchedulerRuntime(sched2, lambda _s, k: "dup-proc-2", poll_interval_s=60.0)

    assert rt1.start() is True
    assert rt2.start() is False
    assert sched2.tick(lambda _s, _k: "dup-proc-2", require_lease=True) == []
    rt1.stop()

    # Simulate crash RIGHT AFTER inserting RESERVED trigger and BEFORE marking DISPATCHED
    with automation_tx(db_path, write=True) as conn:
        conn.execute(
            """INSERT INTO schedule_triggers(
                id, schedule_id, window_key, idempotency_key, batch_id, status, error, triggered_at
            ) VALUES('trig-crash', ?, 'interval:3600:472221', 'idem-exact-same-key', NULL, 'RESERVED', NULL, ?)""",
            (created["id"], now[0] - 20.0),
        )

    # After proc-1 stops and releases lease, proc-2 recovers RESERVED trigger with SAME idempotency_key!
    seen_keys: list[str] = []

    def idempotent_dispatch(_spec: ScheduleSpec, key: str) -> str:
        seen_keys.append(key)
        return "batch-recovered-01"

    recovered = sched2.tick(idempotent_dispatch, require_lease=True)
    assert any(r.get("recovered") is True and r["idempotency_key"] == "idem-exact-same-key" for r in recovered)
    assert "idem-exact-same-key" in seen_keys


# ---------------------------------------------------------------------------
# ASF-048: Duration 30–60 Minutes Boundary Tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("duration,valid", [(29, False), (30, True), (45, True), (60, True), (61, False)])
def test_asf048_duration_boundaries_30_to_60(duration: int, valid: bool):
    if valid:
        b = BatchProductionSpec(quantity=1, duration=duration)
        s = ScheduleSpec(name=f"sched-{duration}", duration=duration)
        assert b.duration == duration
        assert s.duration == duration
    else:
        with pytest.raises(ValidationError):
            BatchProductionSpec(quantity=1, duration=duration)
        with pytest.raises(ValidationError):
            ScheduleSpec(name=f"sched-bad-{duration}", duration=duration)


# ---------------------------------------------------------------------------
# ASF-049: SQLite WAL Once & Concurrent Transactions
# ---------------------------------------------------------------------------


def test_asf049_automation_sqlite_wal_once_and_concurrent_writes(tmp_path):
    db_path = tmp_path / "wal_conc.sqlite"
    ensure_wal_once(db_path, "CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v INTEGER);")

    def write_item(i: int) -> None:
        with automation_tx(db_path, write=True) as conn:
            conn.execute("INSERT INTO kv VALUES(?, ?)", (f"k{i}", i))

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(write_item, range(40)))

    with sqlite3.connect(db_path) as conn:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
        assert conn.execute("SELECT COUNT(*) FROM kv").fetchone()[0] == 40
