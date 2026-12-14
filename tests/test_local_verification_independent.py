"""Independent checkpoint invariants using synthetic reviewer output only."""
from uuid import uuid4

import pytest

from backend.app import queue
from backend.app.ai.contracts import Fault
from backend.app.db import transaction
from backend.app.story import local, production, route
from test_story_live import fixtures


def test_unverified_high_cannot_rewrite_or_commit_story_memory(monkeypatch):
    contract = production.Selection(genres=["Linh dị/quy tắc"]).contract()
    state = local.create(
        uuid4().hex, genre="Linh dị/quy tắc", mode="LOCAL", writing_contract=contract,
    )
    sid = state["story_id"]
    values = fixtures(sid)
    marker = "MOCK-BẰNG-CHỨNG-KHÔNG-XUẤT-HIỆN"
    values["P08-01"] = dict(
        passed=True,
        reason="MOCK mâu thuẫn giữa phán quyết và mức độ",
        issues=[dict(type="timeline", severity="high", evidence=marker,
                     required_action="U06 Kiểm tra mốc đã ghi trong dàn ý.")],
    )
    calls = []

    class OfflineAdapter:
        def __init__(self, provider, duration, **kwargs):
            self.attempts = []

        def run(self, task, prompt, schema, args):
            with transaction() as q:
                stage = local.status(q, sid)["stage"]
            calls.append(stage)
            assert task not in ("P07", "P10")
            self.attempts.append((task, 0, 10, 2, .1, "stop"))
            return schema.model_validate(values[stage]), dict(
                provider="local_llm", model="MOCK", request_id="mock",
                input_tokens=10, output_tokens=2, cost_microusd=0,
            )

    monkeypatch.setattr(route, "LocalExecution", OfflineAdapter)
    monkeypatch.setattr(local, "provider", lambda **_: None)
    for _ in range(8):
        state = local.advance(sid, state["cursor"])
    assert state["stage"] == "P08-01"
    with transaction() as q:
        job = q("SELECT id FROM jobs WHERE story_id=?", sid).first()["id"]
    before = queue.checkpoint(job, all_steps=True)

    status = local.advance(sid, state["cursor"])
    assert status["stage"] == "BLOCKED"
    finding = next(f for f in status["issues"] if f["evidence"] == marker)
    assert finding["severity"] == "high" and finding["unverified"]
    assert finding.get("verification_status", "UNVERIFIED") == "UNVERIFIED"
    assert not status["rewrite_history"] and status["score"] is None
    assert queue.checkpoint(job, all_steps=True) == before

    with pytest.raises(Fault) as retry:
        local.advance(sid, status["cursor"])
    assert retry.value.code == "version"
    with pytest.raises(Fault) as approval:
        local.approve(sid, status["cursor"])
    assert approval.value.code == "approval_gate"
    assert calls.count("P08-01") == 1
