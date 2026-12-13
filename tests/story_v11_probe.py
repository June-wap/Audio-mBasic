"""Explicit pytest probes for a disposable integration checkout with Audio and DB 006."""

from uuid import uuid4

import pytest

from backend.app import worker
from backend.app.ai.contracts import Fault
from backend.app.audio import service
from backend.app.db import transaction
from backend.app.story import live, storage
from backend.app.story.binding import approved_binding
from story_audio_fixture import build_approved_mock


def test_live_waits_for_explicit_consent(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("No request is authorized")

    monkeypatch.setattr(live.gateway, "run", forbidden)
    initial = live.create(live.Create(budget_usd=1), uuid4().hex)
    sid = initial["story_id"]
    pending = live.advance(
        sid, live.Advance(stage="SELECTION", cursor=initial["cursor"])
    )
    assert pending["stage"] == "P01"
    assert not worker.tick()
    with pytest.raises(Fault) as error:
        live.advance(sid, live.Advance(stage="P01", cursor=pending["cursor"]))
    assert error.value.code == "consent"
    assert live.inspect(sid) == pending and pending["cost"]["calls"] == 0


def test_story_binding_three_gates(monkeypatch):
    sample = build_approved_mock()
    expected = sample["script_binding"]
    sid = expected["story_id"]
    voice = next(
        v for v in service.list_voices() if v["provider"] in ("mock", "mock_tts")
    )
    with transaction() as q:
        binding, script = service.verify_approval_gate(
            q, sid, 1, "MOCK", expected_binding=expected
        )
        assert binding == expected and script["chapters"] == sample["chapters"]
        with pytest.raises(Fault) as error:
            service.verify_approval_gate(q, sid, 1, "LIVE")
        assert error.value.code == "mode_mismatch"

    checked = []
    actual = service.approved_binding

    def trace(q, story_id, version, *, mode, expected=None):
        checked.append(expected)
        return actual(q, story_id, version, mode=mode, expected=expected)

    monkeypatch.setattr(service, "approved_binding", trace)
    request = service.AudioRunRequest(
        script_version=1, mode="MOCK", voice_profile_id=voice["id"]
    )
    run = service.enqueue_audio_run(sid, request, uuid4().hex)["audio_run_id"]
    write = service._atomic_write_bytes
    edits = []

    def edit_before_publication(path, data):
        write(path, data)
        if path.name == "audio_manifest.json":
            c = sample["chapters"][0]
            with transaction(True) as q:
                edits.append(
                    storage.edit(
                        q, c["id"], c["text"] + " Sửa trước công bố.", c["version"]
                    )
                )

    monkeypatch.setattr(service, "_atomic_write_bytes", edit_before_publication)
    monkeypatch.setattr(service, "_MOCK_DURATION_SCALE", 0.015)
    assert worker.tick()
    assert edits == [2]
    assert len(checked) == 3 and checked[-1] == expected
    with transaction() as q:
        row = q("SELECT status FROM audio_runs WHERE id=?", run).first()
        assert row["status"] in ("CANCELLED", "FAILED")
        assert not q("SELECT 1 FROM audio_exports WHERE audio_run_id=?", run).first()
        assert not q(
            "SELECT 1 FROM artifacts WHERE story_id=? AND kind='audio_manifest.json'",
            sid,
        ).first()
        with pytest.raises(Fault) as error:
            approved_binding(q, sid, 1, mode="MOCK", expected=expected)
        assert error.value.code == "approval_gate"
