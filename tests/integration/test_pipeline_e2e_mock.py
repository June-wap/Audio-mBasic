"""End-to-End Integration Tests: Story -> Quality -> Approval Gate -> Audio (MOCK) -> Export.

Clearly separates:
1. Current runtime tests (Story + Quality + Approval Gate).
2. Full Audio-Only V1.1 pipeline tests marked `@pytest.mark.integration_audio`.
"""

from __future__ import annotations

import json
from hashlib import sha256

import pytest
from fastapi.testclient import TestClient

from backend.app.api import app
from backend.app.automation import (
    AUDIO_ONLY_REQUIRED_FILES,
    BatchOrchestrator,
    BatchProductionSpec,
)
from backend.app.db import DATA
from tests.contract.test_story_quality_audio_contract import AudioManifestV11
from tests.fixtures.production_fixtures import MockAudioEngineFixture


def _make_client():
    client = TestClient(app, base_url="http://127.0.0.1:8003")
    csrf = client.get("/api/v1/session").json()["csrf"]
    headers = {"Origin": "http://127.0.0.1:8003", "X-CSRF": csrf}
    return client, headers


# ---------------------------------------------------------------------------
# 1. Current Runtime Integration (Story + Quality + Approval Gate)
# ---------------------------------------------------------------------------


def test_runtime_batch_story_quality_approval_without_audio():
    orch = BatchOrchestrator()
    # 1. Single clean story passes Quality -> APPROVED
    spec1 = BatchProductionSpec(quantity=1, duration=30, seed=101, mode="MOCK", auto_approve_mock=True)
    report1 = orch.run_batch(
        spec1,
        idempotency_key="runtime-story-only-001",
        run_audio=False,
        export_packages=False,
    )
    assert report1.simulation is True
    assert report1.mode == "MOCK"
    assert len(report1.outcomes) == 1
    assert report1.outcomes[0].production_status == "APPROVED"
    assert report1.outcomes[0].approved_script_id is not None

    # Idempotency check: same key returns same batch_id without duplicating stories
    batch_id_2, jobs_2 = orch.submit_story_batch(spec1, idempotency_key="runtime-story-only-001")
    assert batch_id_2 == report1.batch_id
    assert len(jobs_2) == 1

    # 2. Multi-story MOCK batch exercises corpus dedup guard (synthetic MOCK templates overlap -> NEEDS_REVIEW)
    spec2 = BatchProductionSpec(quantity=2, duration=30, seed=102, mode="MOCK", auto_approve_mock=True)
    report2 = orch.run_batch(
        spec2,
        idempotency_key="runtime-story-dedup-002",
        run_audio=False,
        export_packages=False,
    )
    assert len(report2.outcomes) == 2
    assert all(o.production_status == "NEEDS_REVIEW" for o in report2.outcomes)
    assert all(o.approved_script_id is None for o in report2.outcomes)


# ---------------------------------------------------------------------------
# 2. Full Audio-Only V1.1 Pipeline Integration (marked `integration_audio`)
# ---------------------------------------------------------------------------


@pytest.mark.integration_audio
def test_full_audio_only_v11_pipeline_and_contract_manifest():
    audio_fixture = MockAudioEngineFixture(data_root=DATA)
    orch = BatchOrchestrator(audio_synthesizer=audio_fixture.synthesize, data_root=DATA)
    spec = BatchProductionSpec(
        quantity=1,
        duration=30,
        seed=202,
        mode="MOCK",
        max_concurrency=2,
        auto_approve_mock=True,
    )
    report = orch.run_batch(
        spec,
        idempotency_key="full-v11-audio-001",
        run_audio=True,
        export_packages=True,
    )

    assert report.simulation is True
    assert report.mode == "MOCK"
    assert report.completed_count == 1
    assert report.status_counts == {"COMPLETED": 1}
    assert report.total_cost_microusd == 0

    # Validate generated AudioManifest against Agent C's strict AudioManifestV11 schema
    assert len(audio_fixture.synthesized_runs) == 1
    for run in audio_fixture.synthesized_runs:
        validated = AudioManifestV11.model_validate(run["manifest"])
        assert validated.simulation is True
        assert validated.mode == "MOCK"
        assert validated.subtitles.within_duration is True
        assert validated.subtitles.max_end_ms <= validated.audio.duration_ms

    # Validate every immutable Production Export Package on disk
    for outcome in report.outcomes:
        pkg = outcome.export_package
        assert pkg is not None
        assert pkg["scope"] == "audio-only"
        assert pkg["simulation"] is True
        export_dir = (DATA / pkg["export_rel_dir"]).resolve()
        assert export_dir.is_relative_to(DATA)
        for req in AUDIO_ONLY_REQUIRED_FILES:
            fpath = export_dir / req
            assert fpath.is_file()
            assert sha256(fpath.read_bytes()).hexdigest() == pkg["checksums"][req]
        # Verify P13 metadata.json carries MOCK label and audio-only scope
        meta = json.loads((export_dir / "metadata.json").read_text(encoding="utf-8"))
        assert meta["task"] == "P13"
        assert meta["scope"] == "audio-only"
        assert meta["simulation"] is True
        assert meta["title"].startswith("[MOCK] ")
        assert not any(f.endswith(".mp4") for f in pkg["files"])


@pytest.mark.integration_audio
def test_api_edit_after_audio_marks_stale_and_blocks_v2_until_reapproved():
    client, headers = _make_client()
    audio_fixture = MockAudioEngineFixture(data_root=DATA)
    orch = BatchOrchestrator(audio_synthesizer=audio_fixture.synthesize, data_root=DATA)

    report = orch.run_batch(
        BatchProductionSpec(quantity=1, duration=30, seed=303, mode="MOCK"),
        idempotency_key="stale-flow-001",
        run_audio=True,
        export_packages=True,
    )
    assert report.completed_count == 1
    sid = report.outcomes[0].story_id
    detail = client.get(f"/api/v1/stories/{sid}").json()
    assert detail["approved"] is True
    assert detail["version"] == 1

    # Edit chapter 1 via live API -> v2, approval cleared
    ch1 = detail["chapters"][0]
    edit_res = client.put(
        f"/api/v1/chapters/{ch1['id']}",
        headers=headers,
        json={"text": ch1["text"] + " Sửa đổi sau khi đã xuất audio.", "expected_version": ch1["version"]},
    )
    assert edit_res.status_code == 200
    assert edit_res.json() == {"version": 2}

    detail_v2 = client.get(f"/api/v1/stories/{sid}").json()
    assert detail_v2["approved"] is False
    assert detail_v2["version"] == 2

    # Attempting to approve v2 without re-checking quality -> 409
    app_v2 = client.post(
        f"/api/v1/stories/{sid}/approve",
        headers=headers,
        json={"script_version": 2},
    )
    assert app_v2.status_code == 409
