"""Regression test suite for ASF-079: Story LIVE Production Status mapping.

Covers all required scenarios without making any paid external API calls:
1. LIVE P01 missing consent (reproduction case): WAITING_APPROVAL + AI_COST_CONSENT, 0 usage, worker idle.
2. LIVE P01 consented but provider disabled: rejected safely, 0 HTTP requests, job stays WAITING_APPROVAL.
3. LIVE P01 succeeds via HTTPX MockTransport: advances to P02, cursor fencing intact, stays WAITING_APPROVAL.
4. Story in Quality Review (NEEDS_QUALITY_CHECK, NEEDS_REVIEW, WAITING_APPROVAL final script).
5. Approved Story (APPROVED + START_AUDIO).
6. Script edit makes approval stale (APPROVAL_STALE / AUDIO_STALE).
7. MOCK Story lifecycle unaffected.
8. Zero provider requests when consent is missing.
"""

from __future__ import annotations

import json
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

import test_gateway
import test_story_live
from backend.app import worker
from backend.app.ai.contracts import Fault
from backend.app.api import app
from backend.app.audio import service as audio_service
from backend.app.automation.state_machine import (
    resolve_production_status as resolve_automation_status,
)
from backend.app.db import transaction
from backend.app.story import live
from backend.app.story.schemas import OUTPUT

ai = test_gateway.ai


def _client():
    client = TestClient(app, base_url="http://127.0.0.1:8000")
    csrf = client.get("/api/v1/session").json()["csrf"]
    headers = {"Origin": "http://127.0.0.1:8000", "X-CSRF": csrf}
    return client, headers


def _drain_worker(max_ticks: int = 200) -> None:
    for _ in range(max_ticks):
        if not worker.tick(delay=0):
            return
    raise AssertionError("Worker did not reach idle")


def test_asf079_live_p01_missing_consent_maps_waiting_approval_and_zero_usage(ai) -> None:
    """Exact reproduction of ASF-079: LIVE Story after SELECTION without P01 consent."""
    # Create Story LIVE with budget_usd=1 and NO real API key
    state0 = live.create(live.Create(budget_usd=1, duration=30), "asf079-live-create-1")
    sid = state0["story_id"]
    assert state0["stage"] == "SELECTION"

    # Before advancing SELECTION: WAITING_APPROVAL + LIVE_STEP_SELECTION
    audio0 = ai.get(f"stories/{sid}/audio").json()
    assert audio0["production_status"] == "WAITING_APPROVAL"
    assert audio0["production_stage"] == "SELECTION"
    assert audio0["waiting_reason"] == "LIVE_STEP_SELECTION"
    assert audio0["next_action"] == "ADVANCE_SELECTION"

    # Advance SELECTION with valid cursor (no AI call)
    state1 = live.advance(sid, live.Advance(stage="SELECTION", cursor=state0["cursor"]))
    assert state1["stage"] == "P01"

    # DB state: job WAITING_APPROVAL at stage P01, 0 usage
    with transaction() as q:
        job = q("SELECT status, stage FROM jobs WHERE story_id=?", sid).first()
        usage_n = q("SELECT COUNT(*) AS c FROM usage WHERE story_id=?", sid).first()["c"]
    assert job["status"] == "WAITING_APPROVAL"
    assert job["stage"] == "P01"
    assert usage_n == 0

    # Worker MUST NOT auto-execute a WAITING_APPROVAL job
    assert worker.tick(delay=0) is False

    # Attempt to advance P01 without consent -> 403 Fault, 0 HTTP calls
    with pytest.raises(Fault) as exc_nc:
        live.advance(sid, live.Advance(stage="P01", cursor=state1["cursor"]))
    assert exc_nc.value.status == 403
    assert len(ai.calls) == 0

    # API production_status MUST be WAITING_APPROVAL (NOT NEEDS_QUALITY_CHECK!)
    audio1 = ai.get(f"stories/{sid}/audio").json()
    assert audio1["production_status"] == "WAITING_APPROVAL"
    assert audio1["production_status"] != "NEEDS_QUALITY_CHECK"
    assert audio1["production_stage"] == "P01"
    assert audio1["waiting_reason"] == "AI_COST_CONSENT"
    assert audio1["next_action"] == "CONFIRM_AI_COST"
    assert "P01" in (audio1["action_label"] or "")

    # Automation state machine mapper MUST agree
    assert (
        resolve_automation_status(
            job_status="WAITING_APPROVAL",
            quality_stage="UNCHECKED",
            stale_from=None,
            approved_script_id=None,
        )
        == "WAITING_APPROVAL"
    )

    # Confirm job was NEVER converted to QUEUED and 0 usage recorded
    with transaction() as q:
        job_after = q("SELECT status, stage FROM jobs WHERE story_id=?", sid).first()
        usage_after = q("SELECT COUNT(*) AS c FROM usage WHERE story_id=?", sid).first()["c"]
    assert job_after["status"] == "WAITING_APPROVAL"
    assert job_after["stage"] == "P01"
    assert usage_after == 0
    assert len(ai.calls) == 0


def test_asf079_live_p01_consented_but_provider_disabled_blocks_cleanly(ai) -> None:
    """LIVE P01 with explicit consent but disabled provider must fail cleanly with 0 HTTP calls."""
    mid = ai.setup("openai", budget=5, enabled=False)

    created = live.create(live.Create(budget_usd=1, duration=30), "asf079-disabled-prov")
    sid = created["story_id"]

    sel = live.advance(sid, live.Advance(stage="SELECTION", cursor=created["cursor"]))
    assert sel["stage"] == "P01"

    with pytest.raises(Fault) as exc_dis:
        live.advance(
            sid,
            live.Advance(
                stage="P01",
                cursor=sel["cursor"],
                consent=live.Consent(
                    approved=True,
                    model_id=mid,
                    max_tokens=4096,
                    context_tokens=200000,
                    max_microusd=500000,
                ),
            ),
        )
    assert exc_dis.value.status in (403, 409)
    assert len(ai.calls) == 0

    audio_state = ai.get(f"stories/{sid}/audio").json()
    assert audio_state["production_status"] == "WAITING_APPROVAL"
    assert audio_state["production_stage"] == "P01"
    assert audio_state["waiting_reason"] == "AI_COST_CONSENT"


def test_asf079_live_p01_succeeds_via_httpx_mocktransport_and_preserves_fencing(ai) -> None:
    """LIVE P01 succeeds via HTTPX MockTransport, advances to P02, and old cursor is rejected."""
    mid = ai.setup("openai", budget=10, rpm=500)

    created = live.create(live.Create(budget_usd=1, duration=30), "asf079-p01-ok")
    sid = created["story_id"]

    sel = live.advance(sid, live.Advance(stage="SELECTION", cursor=created["cursor"]))
    assert sel["stage"] == "P01"

    # Prepare offline MockTransport response for P01
    fix = test_story_live.fixtures(sid)
    spec = OUTPUT["P01"].model_json_schema()
    wire = test_story_live.wire_value(fix["P01"], spec, spec.get("$defs", {}))
    ai.responses.append(test_gateway.openai(json.dumps(wire, ensure_ascii=False)))

    p01 = live.advance(
        sid,
        live.Advance(
            stage="P01",
            cursor=sel["cursor"],
            consent=live.Consent(
                approved=True,
                model_id=mid,
                max_tokens=8192,
                context_tokens=300000,
                max_microusd=1000000,
            ),
        ),
    )
    assert p01["stage"] == "P02"
    assert len(ai.calls) == 1

    # Old P01 cursor MUST be rejected by cursor fencing (409)
    with pytest.raises(Fault) as exc_stale:
        live.advance(sid, live.Advance(stage="P01", cursor=sel["cursor"]))
    assert exc_stale.value.status == 409

    # Production status now waits for P02 AI cost consent
    audio2 = ai.get(f"stories/{sid}/audio").json()
    assert audio2["production_status"] == "WAITING_APPROVAL"
    assert audio2["production_stage"] == "P02"
    assert audio2["waiting_reason"] == "AI_COST_CONSENT"
    assert audio2["next_action"] == "CONFIRM_AI_COST"


def test_asf079_distinguishes_quality_review_final_approval_approved_stale_and_mock() -> None:
    """Verify MOCK lifecycle, Quality Review, Final Script Approval, Approved, and Stale Edit."""
    client, headers = _client()

    # Create MOCK story
    res = client.post(
        "/api/v1/story-batches",
        headers={**headers, "Idempotency-Key": "asf079-mock-story"},
        json={"quantity": 1, "duration": 30, "seed": 82},
    )
    assert res.status_code == 202
    sid = res.json()["story_ids"][0]

    # Before worker completes: QUEUED
    s_queued = client.get(f"/api/v1/stories/{sid}/audio").json()
    assert s_queued["production_status"] == "QUEUED"

    _drain_worker()

    # After EXPORT, before Quality Check: NEEDS_QUALITY_CHECK
    s_qc = client.get(f"/api/v1/stories/{sid}/audio").json()
    assert s_qc["production_status"] == "NEEDS_QUALITY_CHECK"
    assert s_qc["waiting_reason"] == "QUALITY_CHECK_REQUIRED"
    assert s_qc["next_action"] == "RUN_QUALITY_CHECK"

    # Run Quality Check -> READY -> WAITING_APPROVAL with FINAL_SCRIPT_APPROVAL (distinct from AI_COST_CONSENT!)
    qres = client.post(
        f"/api/v1/stories/{sid}/quality",
        headers=headers,
        json={"script_version": 1, "rewrite": False},
    )
    assert qres.status_code == 200
    assert qres.json()["stage"] == "READY"

    s_final = client.get(f"/api/v1/stories/{sid}/audio").json()
    assert s_final["production_status"] == "WAITING_APPROVAL"
    assert s_final["production_stage"] == "FINAL_APPROVAL"
    assert s_final["waiting_reason"] == "FINAL_SCRIPT_APPROVAL"
    assert s_final["next_action"] == "APPROVE_FINAL_SCRIPT"

    # Approve final script -> APPROVED + START_AUDIO
    ares = client.post(
        f"/api/v1/stories/{sid}/approve",
        headers=headers,
        json={"script_version": 1},
    )
    assert ares.status_code == 200
    s_app = client.get(f"/api/v1/stories/{sid}/audio").json()
    assert s_app["production_status"] == "APPROVED"
    assert s_app["production_stage"] == "AUDIO_READY"
    assert s_app["next_action"] == "START_AUDIO"

    # Edit chapter -> approval becomes stale -> NEEDS_QUALITY_CHECK with APPROVAL_STALE
    detail = client.get(f"/api/v1/stories/{sid}").json()
    ch1 = detail["chapters"][0]
    edit = client.put(
        f"/api/v1/chapters/{ch1['id']}",
        headers=headers,
        json={"text": ch1["text"] + " Sửa chương làm mất duyệt.", "expected_version": ch1["version"]},
    )
    assert edit.status_code == 200
    s_stale = client.get(f"/api/v1/stories/{sid}/audio").json()
    assert s_stale["approved_script_id"] is None
    assert s_stale["production_status"] == "NEEDS_QUALITY_CHECK"
    assert s_stale["waiting_reason"] == "APPROVAL_STALE"
    assert s_stale["next_action"] == "RUN_QUALITY_CHECK"

    # Check NEEDS_REVIEW action metadata directly
    review_meta = audio_service.resolve_production_action(
        production_status="NEEDS_REVIEW",
        job_status="COMPLETED",
        job_stage="EXPORT",
        quality_stage="NEEDS_REVIEW",
        stale_from=None,
        approved_script_id=None,
    )
    assert review_meta["waiting_reason"] == "QUALITY_REVIEW_REQUIRED"
    assert review_meta["next_action"] == "REVIEW_QUALITY"
