"""Fault Injection & Checkpoint Recovery Tests (Tasks 6 & 10, Contract V1.1 §3.2)."""

from __future__ import annotations

import sqlite3
from hashlib import sha256
from time import time

import pytest
from fastapi.testclient import TestClient

from backend.app import queue, worker
from backend.app.api import app
from backend.app.automation import (
    ApprovalGateError,
    BatchOrchestrator,
    BatchProductionSpec,
    InjectedFault,
    RecoveryOrchestrator,
    RetryPolicy,
    decide_retry,
    is_audio_stale,
    verify_audio_entry_gate,
)
from backend.app.db import DATA, transaction
from backend.app.story import catalog, quality as story_quality
from tests.fixtures.production_fixtures import MockAudioEngineFixture, make_fault


# ---------------------------------------------------------------------------
# 1. Fault Classification & Retry Policy Matrix
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "fault_kind,expected_retryable,expected_status",
    [
        ("401", False, "FAILED"),
        ("429", True, "WAITING_RETRY"),
        ("timeout", True, "WAITING_RETRY"),
        ("invalid_json", False, "FAILED"),
        ("out_of_budget", False, "FAILED"),
        ("disk_full", False, "FAILED"),
        ("worker_killed", True, "WAITING_RETRY"),
    ],
)
def test_fault_injection_classification_matrix(fault_kind, expected_retryable, expected_status):
    exc = make_fault(fault_kind)
    decision = decide_retry(exc, attempt=1, policy=RetryPolicy(max_attempts=3))
    assert decision.retryable is expected_retryable
    assert decision.next_status == expected_status
    if expected_retryable:
        assert decision.delay_seconds > 0
    else:
        assert decision.delay_seconds == 0.0


def test_recovery_orchestrator_recovers_transient_429_and_timeout_but_stops_on_401():
    rec = RecoveryOrchestrator(policy=RetryPolicy(max_attempts=3, base_delay_s=0.01, seed=7))

    # Transient 429 then timeout then success on attempt 3
    calls = []

    def flaky(attempt: int) -> str:
        calls.append(attempt)
        if attempt == 1:
            raise make_fault("429")
        if attempt == 2:
            raise make_fault("timeout")
        return "recovered-ok"

    res = rec.execute_with_recovery(flaky)
    assert res.succeeded is True
    assert res.attempts == 3
    assert res.value == "recovered-ok"
    assert len(res.delays or []) == 2

    # Non-retryable 401 stops immediately on attempt 1
    auth_calls = []

    def bad_auth(attempt: int) -> str:
        auth_calls.append(attempt)
        raise make_fault("401")

    res_auth = rec.execute_with_recovery(bad_auth)
    assert res_auth.succeeded is False
    assert res_auth.attempts == 1
    assert res_auth.last_decision is not None
    assert res_auth.last_decision.code == "http_401"
    assert res_auth.last_decision.next_status == "FAILED"


# ---------------------------------------------------------------------------
# 2. Worker-Kill Mid-Story Writing -> Lease Expiry & Checkpoint Recovery
# ---------------------------------------------------------------------------


def test_worker_kill_mid_story_recovers_from_checkpoint_without_overwriting():
    bid = queue.submit(catalog.StoryBatch(quantity=1, duration=30, seed=55), "kill-story-001")
    with transaction() as q:
        job_row = q("SELECT id, story_id FROM jobs WHERE batch_id=?", bid).first()
    jid, sid = job_row["id"], job_row["story_id"]

    # Complete first 2 steps normally
    assert worker.tick(delay=0)
    assert worker.tick(delay=0)
    with transaction() as q:
        arts_before = [
            dict(r)
            for r in q("SELECT id, path, sha256 FROM artifacts WHERE story_id=? ORDER BY created_at", sid).all()
        ]
    assert len(arts_before) == 2

    # Claim step 3 with a worker that gets "killed" before finishing (lease expires)
    claimed = queue.claim("dying-worker-01")
    assert claimed is not None
    with transaction(True) as q:
        q("UPDATE steps SET lease_until=? WHERE id=?", time() - 10, claimed["id"])

    # Healthy worker reclaims expired lease and finishes remaining steps
    for _ in range(100):
        if not worker.tick(delay=0):
            break

    with transaction() as q:
        job_after = q("SELECT status, progress FROM jobs WHERE id=?", jid).first()
        arts_after = {
            r["id"]: (r["path"], r["sha256"])
            for r in q("SELECT id, path, sha256 FROM artifacts WHERE story_id=?", sid).all()
        }
    assert job_after["status"] == "COMPLETED"
    assert job_after["progress"] == 100
    # Prior immutable artifacts were preserved untouched (same path & sha256 on disk)
    for art in arts_before:
        assert art["id"] in arts_after
        assert arts_after[art["id"]] == (art["path"], art["sha256"])
        assert sha256((DATA / art["path"]).read_bytes()).hexdigest() == art["sha256"]


# ---------------------------------------------------------------------------
# 3. Worker-Kill Mid-TTS Chunk -> Resumes Without Overwriting Completed Chunks
# ---------------------------------------------------------------------------


@pytest.mark.integration_audio
def test_worker_kill_mid_tts_chunk_resumes_without_overwriting_completed_chunks():
    orch = BatchOrchestrator(data_root=DATA)
    spec = BatchProductionSpec(quantity=1, duration=30, seed=77, mode="MOCK", auto_approve_mock=True)
    report = orch.run_batch(spec, idempotency_key="kill-tts-001", run_audio=False, export_packages=False)
    sid = report.outcomes[0].story_id

    with transaction() as q:
        binding = verify_audio_entry_gate(q, sid, 1, requested_mode="MOCK", data_root=DATA)

    killed_once = [False]

    def kill_on_chunk_2(chunk_ordinal: int, _run_id: str) -> None:
        if chunk_ordinal == 2 and not killed_once[0]:
            killed_once[0] = True
            raise make_fault("worker_killed")

    fixture = MockAudioEngineFixture(data_root=DATA, on_chunk=kill_on_chunk_2)
    run_id = "resumable-run-001"

    # Attempt 1: chunk 1 completes & writes 0001.wav, then worker dies on chunk 2
    with pytest.raises(InjectedFault, match="worker_killed"):
        fixture.synthesize(binding, audio_run_id=run_id)

    chunk1_path = DATA / "workspace" / sid / "audio" / run_id / "chunks" / "0001.wav"
    assert chunk1_path.is_file()
    chunk1_sha_before = sha256(chunk1_path.read_bytes()).hexdigest()
    chunk1_mtime_before = chunk1_path.stat().st_mtime_ns

    # Attempt 2: resumes same run_id, reuses chunk 1 without overwriting, finishes remaining chunks
    result = fixture.synthesize(binding, audio_run_id=run_id)
    assert result["manifest"]["chunks"][0]["cache_hit"] is True
    assert sha256(chunk1_path.read_bytes()).hexdigest() == chunk1_sha_before
    assert chunk1_path.stat().st_mtime_ns == chunk1_mtime_before
    assert all(c["status"] == "COMPLETED" for c in result["manifest"]["chunks"])


# ---------------------------------------------------------------------------
# 4. Edit Chapter During In-Flight TTS -> Pre-Publish Gate Blocks & Marks audio_stale
# ---------------------------------------------------------------------------


@pytest.mark.integration_audio
def test_edit_chapter_during_inflight_tts_blocks_publish_and_marks_audio_stale():
    client = TestClient(app, base_url="http://127.0.0.1:8003")
    csrf = client.get("/api/v1/session").json()["csrf"]
    headers = {"Origin": "http://127.0.0.1:8003", "X-CSRF": csrf}

    orch_prep = BatchOrchestrator(data_root=DATA)
    prep = orch_prep.run_batch(
        BatchProductionSpec(quantity=1, duration=30, seed=88, mode="MOCK"),
        idempotency_key="edit-during-tts-001",
        run_audio=False,
        export_packages=False,
    )
    sid = prep.outcomes[0].story_id
    detail = client.get(f"/api/v1/stories/{sid}").json()
    ch1 = detail["chapters"][0]

    with transaction() as q:
        binding = verify_audio_entry_gate(q, sid, 1, requested_mode="MOCK", data_root=DATA)

    def edit_mid_flight(_binding) -> None:
        res = client.put(
            f"/api/v1/chapters/{ch1['id']}",
            headers=headers,
            json={"text": ch1["text"] + " Thay đổi giữa lúc TTS đang chạy.", "expected_version": ch1["version"]},
        )
        assert res.status_code == 200

    fixture = MockAudioEngineFixture(data_root=DATA, before_publish=edit_mid_flight)

    # Pre-publish Tier-2 Approval Gate MUST reject publishing stale audio!
    with pytest.raises(ApprovalGateError) as exc_info:
        fixture.synthesize(binding)
    assert exc_info.value.code in ("not_approved", "stale_script", "binding_invalidated")

    # Verify master.mp3 was NOT published and audio_stale is True
    assert len(fixture.synthesized_runs) == 0
    with transaction() as q:
        st = q("SELECT approved_script_id, stale_from FROM stories WHERE id=?", sid).first()
    assert is_audio_stale(
        current_approved_script_id=st["approved_script_id"],
        stale_from=st["stale_from"],
        audio_run_approved_script_id=binding.approved_script_id,
    ) is True
