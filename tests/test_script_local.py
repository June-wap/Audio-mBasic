"""MOCK transport only. Exercise the production LOCAL schemas and checkpoints."""
import io
import json
import zipfile
from uuid import uuid4

import httpx
import pytest

from backend.app.ai.contracts import Fault, Model
from backend.app.ai.local_llm import LocalOpenAIProvider
from backend.app.db import transaction, DATA
from backend.app.story import local
from backend.app.story.schemas import OUTPUT
from backend.app.script_api import export
from test_story_live import fixtures, wire_value
from test_local_llm import verified_transport


def test_mock_transport_local_story(monkeypatch):
    assert Model(provider="local_llm", name="gemma3:4b", input_price=0, output_price=0)
    key = uuid4().hex
    state = local.create(key)
    sid = state["story_id"]
    assert local.create(key) == state
    data = fixtures(sid)
    calls = []

    def handler(req):
        assert req.url.path == "/v1/chat/completions"
        body = json.loads(req.content)
        assert body["model"] == "gemma3:4b" and body["response_format"]["type"] == "json_schema"
        stage = state["stage"]
        calls.append(stage)
        spec = OUTPUT[stage[:3]].model_json_schema()
        value = wire_value(data[stage], spec, spec.get("$defs", {}))
        return httpx.Response(200, json={
            "choices": [{"message": {"content": json.dumps(value, ensure_ascii=False)},
                         "finish_reason": "length" if len(calls) == 1 else "stop"}],
            "usage": {"prompt_tokens": 24, "completion_tokens": 11}})

    monkeypatch.setattr(local, "provider", lambda: LocalOpenAIProvider(transport=verified_transport(handler)))
    for _ in range(70):
        if state["stage"] == "COMPLETED":
            break
        assert state["mode"] == "LOCAL" and not state["simulation"]
        with pytest.raises(Fault):
            export(sid)
        old = state
        if state["stage"] == "WAITING_APPROVAL":
            assert state["preview"] and state["score"] >= 85
            with pytest.raises(Fault):
                local.advance(sid, state["cursor"])
            with pytest.raises(Fault):
                local.approve(sid, "0" * 64)
            state = local.approve(sid, state["cursor"])
            assert state["stage"] == "P13"
        else:
            state = local.advance(sid, state["cursor"])
        with pytest.raises(Fault):
            local.advance(sid, old["cursor"])
    assert state["stage"] == "COMPLETED" and state["score"] >= 85
    assert state["cost"]["cost_microusd"] == 0 and len(calls) == 43
    with zipfile.ZipFile(io.BytesIO(export(sid).body)) as archive:
        meta = json.loads(archive.read("metadata.json"))
        assert meta["chapters"] == 7 and meta["mode"] == "LOCAL"
        assert len(meta["attempts"]) == 43 and meta["attempts"][1]["retry_index"] == 1
        assert all(r["elapsed_ms"] >= 0 for r in meta["attempts"])
        assert meta["cost"]["input_tokens"] == 43 * 24
        text = archive.read("full_script.txt").decode()
        assert len(text.split()) == meta["units"]
        assert json.loads(archive.read("full_script.json"))["full_script"] == text
        assert archive.testzip() is None
        assert local.digest(text) == meta["sha256"]
    with transaction(True) as q:
        q("UPDATE stories SET approved_script_id=NULL WHERE id=?", sid)
    with pytest.raises(Fault) as blocked:
        export(sid)
    assert blocked.value.code == "approval_gate"


def test_corrupt_checkpoint_blocks_resume():
    state = local.create(uuid4().hex)
    sid = state["story_id"]
    state = local.advance(sid, state["cursor"])
    with transaction() as q:
        path = q("SELECT path FROM artifacts WHERE story_id=?", sid).first()["path"]
    (DATA / path).write_bytes(b"broken")
    with pytest.raises(Fault) as exc:
        local.advance(sid, state["cursor"])
    assert exc.value.code == "checkpoint"
    with pytest.raises(Fault):
        export(sid)



def test_missing_chapter_and_short_prose_rejected():
    from types import SimpleNamespace
    from backend.app.story.local_execution import check_quality

    with pytest.raises(Fault):
        check_quality("P04", SimpleNamespace(chapters=[]), (None, None, 30), 30)
    ctx = SimpleNamespace(chapter_outline=SimpleNamespace(ordinal=1))
    with pytest.raises(Fault, match="141") as short:
        check_quality("P06", SimpleNamespace(ordinal=1, text="MOCK " * 140 + "MOCK."), (ctx,), 30)
    assert short.value.code == "incomplete"
    with pytest.raises(Fault) as ordinal:
        check_quality("P06", SimpleNamespace(ordinal=2, text="MOCK."), (ctx,), 30)
    assert ordinal.value.code == "schema"
