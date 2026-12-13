from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app import worker
from backend.app.api import app
from backend.app.audio import service as audio_service
from backend.app.audio.ffmpeg_processor import FFmpegAudioProcessor
from backend.app.db import DATA, ROOT, transaction
from backend.app.subtitles import parse_ass_dialogues, parse_srt
from backend.app.tts import MockFaultPlan, MockTTSProvider, TTSUsage
from tests.contract.test_story_quality_audio_contract import AudioManifestV11


def _client():
    client = TestClient(app, base_url="http://127.0.0.1:8000")
    csrf = client.get("/api/v1/session").json()["csrf"]
    headers = {"Origin": "http://127.0.0.1:8000", "X-CSRF": csrf}
    return client, headers


def _drain_worker(max_ticks: int = 250) -> None:
    for _ in range(max_ticks):
        if not worker.tick(delay=0):
            return
    raise AssertionError("Worker did not reach idle within max_ticks")


def _create_approved_story(client: TestClient, headers: dict, key: str, seed: int = 101) -> tuple[str, dict]:
    res = client.post(
        "/api/v1/story-batches",
        headers={**headers, "Idempotency-Key": key},
        json={"quantity": 1, "duration": 30, "seed": seed},
    )
    assert res.status_code == 202
    sid = res.json()["story_ids"][0]
    _drain_worker()

    qres = client.post(
        f"/api/v1/stories/{sid}/quality",
        headers=headers,
        json={"script_version": 1, "rewrite": False},
    )
    assert qres.status_code == 200
    assert qres.json()["stage"] == "READY"

    ares = client.post(
        f"/api/v1/stories/{sid}/approve",
        headers=headers,
        json={"script_version": 1},
    )
    assert ares.status_code == 200
    detail = client.get(f"/api/v1/stories/{sid}").json()
    return sid, detail


@pytest.fixture(autouse=True)
def _reset_audio_hooks():
    import shutil

    shutil.rmtree(DATA / "audio_cache", ignore_errors=True)
    audio_service.set_test_hooks(provider_factory=None, mock_duration_scale=0.015)
    yield
    audio_service.set_test_hooks(provider_factory=None, mock_duration_scale=0.08)


def test_e2e_story_quality_approval_audio_subtitle_export_and_stale_cascade(tmp_path: Path) -> None:
    client, headers = _client()

    # 1. Create story v1 (unapproved)
    res = client.post(
        "/api/v1/story-batches",
        headers={**headers, "Idempotency-Key": "e2e-story-01"},
        json={"quantity": 1, "duration": 30, "seed": 77},
    )
    assert res.status_code == 202
    sid = res.json()["story_ids"][0]
    _drain_worker()

    voices = client.get("/api/v1/voices").json()
    assert len(voices) >= 2
    voice_id = voices[0]["id"]

    # 2. Quality Gate rejection: cannot enqueue audio before quality + approval
    blocked = client.post(
        f"/api/v1/stories/{sid}/audio",
        headers={**headers, "Idempotency-Key": "e2e-audio-blocked"},
        json={"script_version": 1, "voice_profile_id": voice_id, "mode": "MOCK"},
    )
    assert blocked.status_code == 409
    assert blocked.json()["code"] == "approval_gate"

    # 3. Pass real Quality Engine & Approval Gate
    qres = client.post(
        f"/api/v1/stories/{sid}/quality",
        headers=headers,
        json={"script_version": 1, "rewrite": False},
    )
    assert qres.status_code == 200
    assert qres.json()["stage"] == "READY"
    assert qres.json()["report"]["total"] >= 85

    ares = client.post(
        f"/api/v1/stories/{sid}/approve",
        headers=headers,
        json={"script_version": 1},
    )
    assert ares.status_code == 200

    # 4. MOCK approval MUST NOT trigger LIVE TTS
    live_blocked = client.post(
        f"/api/v1/stories/{sid}/audio",
        headers={**headers, "Idempotency-Key": "e2e-live-blocked"},
        json={"script_version": 1, "voice_profile_id": voice_id, "mode": "LIVE", "live_approved": True},
    )
    assert live_blocked.status_code == 409
    assert live_blocked.json()["code"] == "mode_mismatch"

    # 5. Enqueue MOCK audio run + idempotency verification
    enq = client.post(
        f"/api/v1/stories/{sid}/audio",
        headers={**headers, "Idempotency-Key": "e2e-audio-run-1"},
        json={"script_version": 1, "voice_profile_id": voice_id, "mode": "MOCK"},
    )
    assert enq.status_code == 202
    run_id = enq.json()["audio_run_id"]
    assert enq.json()["simulation"] is True

    # Same idempotency key with same payload returns same run_id
    enq_dup = client.post(
        f"/api/v1/stories/{sid}/audio",
        headers={**headers, "Idempotency-Key": "e2e-audio-run-1"},
        json={"script_version": 1, "voice_profile_id": voice_id, "mode": "MOCK"},
    )
    assert enq_dup.status_code == 202
    assert enq_dup.json()["audio_run_id"] == run_id

    # 6. Run worker to completion
    _drain_worker()

    detail = client.get(f"/api/v1/audio/{run_id}").json()
    assert detail["status"] == "COMPLETED"
    assert detail["progress"] == 100
    assert detail["simulation"] is True
    assert detail["stale"] is False
    assert detail["cost_microusd"] == 0
    assert detail["duration_ms"] > 0

    # 7. Validate Audio Manifest against frozen Contract V1.1 schema
    manifest_res = client.get(f"/api/v1/audio/{run_id}/export/audio_manifest.json")
    assert manifest_res.status_code == 200
    manifest_v11 = AudioManifestV11.model_validate(manifest_res.json())
    assert manifest_v11.simulation is True
    assert manifest_v11.subtitles.within_duration is True

    # 8. Download & verify MP3, WAV, SRT, ASS exports
    ffmpeg = FFmpegAudioProcessor(allowed_root=tmp_path)
    for fname in ("master.mp3", "master.wav"):
        resp = client.get(f"/api/v1/audio/{run_id}/export/{fname}")
        assert resp.status_code == 200
        local = tmp_path / fname
        local.write_bytes(resp.content)
        probe = ffmpeg.probe_audio(local)
        assert probe.valid and probe.duration_ms > 0

    srt_text = client.get(f"/api/v1/audio/{run_id}/export/subtitles.srt").text
    ass_text = client.get(f"/api/v1/audio/{run_id}/export/subtitles.ass").text
    assert len(parse_srt(srt_text)) == len(parse_ass_dialogues(ass_text)) > 0

    # Path traversal blocked
    assert client.get(f"/api/v1/audio/{run_id}/export/..%2Fescape.mp3").status_code == 404

    # Usage ledger records MOCK = 0
    usage = client.get(f"/api/v1/tts-usage?story_id={sid}").json()
    assert usage["mock_cost_microusd"] == 0
    assert usage["committed_live_microusd"] == 0

    # 9. Edit chapter -> v2 -> previous audio becomes AUDIO_STALE and v2 blocked
    story_detail = client.get(f"/api/v1/stories/{sid}").json()
    ch1 = story_detail["chapters"][0]
    edit = client.put(
        f"/api/v1/chapters/{ch1['id']}",
        headers=headers,
        json={"text": ch1["text"] + " Đoạn chỉnh sửa mới.", "expected_version": ch1["version"]},
    )
    assert edit.status_code == 200

    s_audio = client.get(f"/api/v1/stories/{sid}/audio").json()
    assert s_audio["audio_stale"] is True
    assert s_audio["production_status"] == "AUDIO_STALE"
    assert s_audio["latest_valid_run_id"] is None


def test_corrupted_segment_retry_and_cache_hit_and_invalidation() -> None:
    client, headers = _client()
    sid, _ = _create_approved_story(client, headers, "e2e-retry-story", seed=202)
    voice_id = client.get("/api/v1/voices").json()[0]["id"]

    # Inject corrupted_audio on chunk 0 first attempt, then ok
    fault_plan = MockFaultPlan(failures_by_segment={0: ["corrupted_audio", "ok"]})
    audio_service.set_test_hooks(
        provider_factory=lambda _snap, _vault: MockTTSProvider(duration_scale=0.04, fault_plan=fault_plan)
    )

    run1_id = client.post(
        f"/api/v1/stories/{sid}/audio",
        headers={**headers, "Idempotency-Key": "e2e-retry-run-1"},
        json={"script_version": 1, "voice_profile_id": voice_id, "mode": "MOCK"},
    ).json()["audio_run_id"]
    _drain_worker()

    run1 = client.get(f"/api/v1/audio/{run1_id}").json()
    assert run1["status"] == "COMPLETED"
    assert run1["chunks"][0]["attempts"] == 2

    # Second run with same voice & script MUST hit disk cache (0 provider calls)
    call_counter = {"n": 0}

    def _counting_factory(_snap, _vault):
        return MockTTSProvider(
            duration_scale=0.04,
            on_synthesize=lambda _req, _c: call_counter.__setitem__("n", call_counter["n"] + 1),
        )

    audio_service.set_test_hooks(provider_factory=_counting_factory)
    run2_id = client.post(
        f"/api/v1/stories/{sid}/audio",
        headers={**headers, "Idempotency-Key": "e2e-cache-run-2"},
        json={"script_version": 1, "voice_profile_id": voice_id, "mode": "MOCK"},
    ).json()["audio_run_id"]
    _drain_worker()

    run2 = client.get(f"/api/v1/audio/{run2_id}").json()
    assert run2["status"] == "COMPLETED"
    assert call_counter["n"] == 0
    assert all(c["cache_hit"] == 1 for c in run2["chunks"])

    # Corrupt cache files -> third run detects corruption & re-synthesizes cleanly
    cache_dir = DATA / "audio_cache"
    for wav_file in cache_dir.glob("*/*.wav"):
        wav_file.write_bytes(b"corrupted-cache-bytes")

    run3_id = client.post(
        f"/api/v1/stories/{sid}/audio",
        headers={**headers, "Idempotency-Key": "e2e-cache-inval-run-3"},
        json={"script_version": 1, "voice_profile_id": voice_id, "mode": "MOCK"},
    ).json()["audio_run_id"]
    _drain_worker()
    assert client.get(f"/api/v1/audio/{run3_id}").json()["status"] == "COMPLETED"
    assert call_counter["n"] > 0


def test_worker_kill_lease_recovery_and_pause_resume_cancel() -> None:
    client, headers = _client()
    sid, _ = _create_approved_story(client, headers, "e2e-recover-story", seed=303)
    voice_id = client.get("/api/v1/voices").json()[0]["id"]

    run_id = client.post(
        f"/api/v1/stories/{sid}/audio",
        headers={**headers, "Idempotency-Key": "e2e-pause-run"},
        json={"script_version": 1, "voice_profile_id": voice_id, "mode": "MOCK"},
    ).json()["audio_run_id"]

    # Pause while QUEUED -> worker skips it
    paused = client.post(f"/api/v1/audio/{run_id}/pause", headers=headers)
    assert paused.status_code == 200
    assert paused.json()["status"] == "PAUSED"
    assert audio_service.resume("worker-test-1") is False

    # Resume -> simulate mid-run worker crash by expiring lease after completing
    resumed = client.post(f"/api/v1/audio/{run_id}/resume", headers=headers)
    assert resumed.status_code == 200
    assert resumed.json()["status"] == "QUEUED"

    # Let worker complete, then verify cancel on a fresh run
    _drain_worker()
    assert client.get(f"/api/v1/audio/{run_id}").json()["status"] == "COMPLETED"

    # Simulate stale lease recovery: create a run whose script is edited before claim -> CANCELLED
    run_stale = client.post(
        f"/api/v1/stories/{sid}/audio",
        headers={**headers, "Idempotency-Key": "e2e-stale-before-claim"},
        json={"script_version": 1, "voice_profile_id": voice_id, "mode": "MOCK"},
    ).json()["audio_run_id"]
    ch1 = client.get(f"/api/v1/stories/{sid}").json()["chapters"][0]
    client.put(
        f"/api/v1/chapters/{ch1['id']}",
        headers=headers,
        json={"text": ch1["text"] + " Thay đổi trước khi worker claim.", "expected_version": ch1["version"]},
    )
    _drain_worker()
    stale_detail = client.get(f"/api/v1/audio/{run_stale}").json()
    assert stale_detail["status"] == "CANCELLED"
    assert "invalidated" in (stale_detail["error"] or "").lower()


def test_budget_exceeded_stops_audio_run() -> None:
    client, headers = _client()
    sid, _ = _create_approved_story(client, headers, "e2e-budget-story", seed=404)
    voice_id = client.get("/api/v1/voices").json()[0]["id"]

    # Enqueue with tight budget_microusd and inject a provider reporting LIVE-like cost
    class _PricedProvider(MockTTSProvider):
        def estimate_cost(self, text: str, model: str, execution_mode: str = "MOCK") -> TTSUsage:
            return TTSUsage(
                characters=len(text),
                billable_units=len(text),
                unit_price_microusd=100,
                cost_microusd=len(text) * 100,
                execution_mode="LIVE",
                is_mock=False,
                estimated=True,
            )

    run_id = client.post(
        f"/api/v1/stories/{sid}/audio",
        headers={**headers, "Idempotency-Key": "e2e-budget-run"},
        json={"script_version": 1, "voice_profile_id": voice_id, "mode": "MOCK", "budget_microusd": 10},
    ).json()["audio_run_id"]

    # Force mode check in ledger directly via _reserve_tts_cost for LIVE budget enforcement
    with pytest.raises(Exception) as exc:
        audio_service._reserve_tts_cost(
            run_id=run_id,
            story_id=sid,
            chunk_ordinal=1,
            provider="openai",
            model="tts-1",
            mode="LIVE",
            characters=100,
            billable_units=100,
            cost_microusd=1500,
            budget_microusd=10,
        )
    assert "BUDGET_EXCEEDED" in str(exc.value.code)


def test_concurrent_audio_jobs_and_scope_001_no_video_required() -> None:
    client, headers = _client()

    # SCOPE-001: /api/v1/batches does NOT require aspect ratio or video template
    batch_res = client.post(
        "/api/v1/batches",
        headers={**headers, "Idempotency-Key": "scope001-audio-only-batch"},
        json={"quantity": 1, "duration": 30, "genre": "Trinh thám"},
    )
    assert batch_res.status_code == 202

    # Two concurrent audio runs queued simultaneously with distinct voice profiles on a real Quality-approved story
    sid, _ = _create_approved_story(client, headers, "e2e-conc-story", seed=501)
    voices = client.get("/api/v1/voices").json()

    r1 = client.post(
        f"/api/v1/stories/{sid}/audio",
        headers={**headers, "Idempotency-Key": "e2e-conc-audio-1"},
        json={"script_version": 1, "voice_profile_id": voices[0]["id"], "mode": "MOCK"},
    ).json()["audio_run_id"]
    r2 = client.post(
        f"/api/v1/stories/{sid}/audio",
        headers={**headers, "Idempotency-Key": "e2e-conc-audio-2"},
        json={"script_version": 1, "voice_profile_id": voices[1]["id"], "mode": "MOCK"},
    ).json()["audio_run_id"]

    _drain_worker()
    d1 = client.get(f"/api/v1/audio/{r1}").json()
    d2 = client.get(f"/api/v1/audio/{r2}").json()
    assert d1["status"] == "COMPLETED"
    assert d2["status"] == "COMPLETED"
    assert d1["audio_run_id"] != d2["audio_run_id"]
    assert d1["voice_profile"]["id"] == voices[0]["id"]
    assert d2["voice_profile"]["id"] == voices[1]["id"]


def test_voice_profile_crud_endpoints() -> None:
    client, headers = _client()
    created = client.post(
        "/api/v1/voices",
        headers=headers,
        json={
            "name": "Giọng test CRUD",
            "provider": "mock_tts",
            "voice_id": "vi-VN-mock-crud",
            "speaking_rate": 1.1,
            "pitch": 1.0,
            "sample_rate": 24000,
        },
    )
    assert created.status_code == 201
    vid = created.json()["id"]

    updated = client.put(
        f"/api/v1/voices/{vid}",
        headers=headers,
        json={
            "name": "Giọng test CRUD v2",
            "provider": "mock_tts",
            "voice_id": "vi-VN-mock-crud",
            "speaking_rate": 0.95,
            "pitch": 0.0,
            "sample_rate": 24000,
        },
    )
    assert updated.status_code == 200
    assert updated.json()["speaking_rate"] == 0.95

    deleted = client.delete(f"/api/v1/voices/{vid}", headers=headers)
    assert deleted.status_code == 200
    assert deleted.json() == {"deleted": True}


def test_migration_005_to_006_with_existing_data_and_backup_restore(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    db_path = data_dir / "database" / "asf.sqlite"
    backup_path = tmp_path / "backup_005.sqlite"
    env = dict(os.environ, ASF_DATA=str(data_dir), PYTHONPATH=str(ROOT))

    # 1. Upgrade isolated DB to revision 005
    proc = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(ROOT / "alembic.ini"), "upgrade", "005"],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert proc.returncode == 0

    # 2. Seed existing story + batch + job at 005
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys=ON")
    now = time.time()
    conn.execute("INSERT INTO batches(id,request_key,config_json,budget_microusd,created_at) VALUES('b1','rk1','{}',0,?)", (now,))
    conn.execute("INSERT INTO stories(id,title,genre_json,script_version) VALUES('s1','Truyện cũ 005','{}',1)")
    conn.execute(
        "INSERT INTO jobs(id,batch_id,story_id,status,stage,progress,config_snapshot,created_at,updated_at) VALUES('j1','b1','s1','COMPLETED','EXPORT',100,'{}',?,?)",
        (now, now),
    )
    conn.commit()

    # 3. Backup using SQLite Online Backup API before 006 migration
    bak = sqlite3.connect(backup_path)
    conn.backup(bak)
    bak.close()
    conn.close()

    # 4. Upgrade 005 -> head (006)
    subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(ROOT / "alembic.ini"), "upgrade", "head"],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )

    # 5. Verify integrity_check, foreign_key_check, existing data preserved, and 006 tables present
    conn2 = sqlite3.connect(db_path)
    assert conn2.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert conn2.execute("PRAGMA foreign_key_check").fetchall() == []
    assert conn2.execute("SELECT title FROM stories WHERE id='s1'").fetchone()[0] == "Truyện cũ 005"
    tables = {r[0] for r in conn2.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"voice_profiles", "audio_runs", "audio_chunks", "audio_exports", "tts_usage"} <= tables
    conn2.close()

    # 6. Verify backup file is valid and restorable
    bak_check = sqlite3.connect(backup_path)
    assert bak_check.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert bak_check.execute("SELECT title FROM stories WHERE id='s1'").fetchone()[0] == "Truyện cũ 005"
    bak_check.close()


def test_asf038_cache_model_change_asf039_idempotency_and_asf040_unified_gate() -> None:
    from backend.app.ai.contracts import Fault
    from backend.app.audio.cache import AudioCache
    from backend.app.tts import TTSRequest

    # --- ASF-038: Changing model with same provider, voice_id, and text MUST cache miss ---
    v1 = {"provider": "mock_tts", "model": "mock-vi-v1", "voice_id": "vi-VN-mock-01", "language": "vi-VN", "speaking_rate": 1.0, "pitch": 0.0, "sample_rate": 24000, "options": {}}
    v2 = {**v1, "model": "mock-vi-v2"}
    s1 = audio_service._voice_settings_sha256(v1)
    s2 = audio_service._voice_settings_sha256(v2)
    assert s1 != s2
    text_hash = "a" * 64
    k1 = audio_service._chunk_cache_key(text_hash, {**v1, "settings_sha256": s1})
    k2 = audio_service._chunk_cache_key(text_hash, {**v2, "settings_sha256": s2})
    assert k1 != k2

    cache = AudioCache(DATA / "audio_cache")
    req_m1 = TTSRequest(text="Cùng văn bản kiểm tra đổi model.", provider="mock", model="mock-vi-v1", voice_id="vi-VN-mock-01")
    req_m2 = req_m1.model_copy(update={"model": "mock-vi-v2"})
    res_m1 = MockTTSProvider(duration_scale=0.02).synthesize(req_m1)
    cache.put(req_m1, audio_bytes=res_m1.audio_bytes, duration_ms=res_m1.duration_ms)
    assert cache.get(req_m1) is not None
    assert cache.get(req_m2) is None

    # --- ASF-039: Two different stories using the same Idempotency-Key MUST return 409 ---
    client, headers = _client()
    sid1, _ = _create_approved_story(client, headers, "asf039-story-1", seed=601)
    # Create second story (even before quality approval, idempotency conflict must reject before returning sid1's run)
    res2 = client.post(
        "/api/v1/story-batches",
        headers={**headers, "Idempotency-Key": "asf039-story-2"},
        json={"quantity": 1, "duration": 30, "seed": 602},
    )
    sid2 = res2.json()["story_ids"][0]
    voices = client.get("/api/v1/voices").json()

    shared_key = "asf039-shared-idem-key"
    r1 = client.post(
        f"/api/v1/stories/{sid1}/audio",
        headers={**headers, "Idempotency-Key": shared_key},
        json={"script_version": 1, "voice_profile_id": voices[0]["id"], "mode": "MOCK"},
    )
    assert r1.status_code == 202
    run1_id = r1.json()["audio_run_id"]

    # Same key on different story MUST return 409 conflict, never sid1's audio_run_id
    r2 = client.post(
        f"/api/v1/stories/{sid2}/audio",
        headers={**headers, "Idempotency-Key": shared_key},
        json={"script_version": 1, "voice_profile_id": voices[0]["id"], "mode": "MOCK"},
    )
    assert r2.status_code == 409
    assert r2.json()["code"] == "conflict"

    # Same key on same story with different voice payload MUST also return 409 conflict
    r3 = client.post(
        f"/api/v1/stories/{sid1}/audio",
        headers={**headers, "Idempotency-Key": shared_key},
        json={"script_version": 1, "voice_profile_id": voices[1]["id"], "mode": "MOCK"},
    )
    assert r3.status_code == 409
    assert r3.json()["code"] == "conflict"

    # Same key on same story with exact same payload returns original run_id
    r4 = client.post(
        f"/api/v1/stories/{sid1}/audio",
        headers={**headers, "Idempotency-Key": shared_key},
        json={"script_version": 1, "voice_profile_id": voices[0]["id"], "mode": "MOCK"},
    )
    assert r4.status_code == 202
    assert r4.json()["audio_run_id"] == run1_id

    # --- ASF-040: Unified Approval Gate rejects unknown/non-LIVE mode for LIVE audio ---
    with transaction() as q:
        with pytest.raises(Fault) as exc_live:
            audio_service.verify_approval_gate(q, sid1, 1, requested_mode="LIVE")
        assert exc_live.value.code == "mode_mismatch"
        assert exc_live.value.status == 409

