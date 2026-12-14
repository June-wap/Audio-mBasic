"""MOCK providers only. Real SQLite checkpoints and script queue."""
from time import time
from uuid import uuid4

import pytest

from backend.app import script_queue as queue
from backend.app.ai.contracts import Fault
from backend.app.db import transaction
from backend.app.story import gates, local, route
from backend.app.story.schemas import OUTPUT
from test_story_live import fixtures


def config(mode="SMART_HYBRID"):
    return dict(preset="GEMINI_FREE_ONLY", production_mode=mode, profile_id=uuid4().hex,
                gemini_model="fixture", manual_plan=None)


def inspect(sid):
    with transaction() as q:
        return local.status(q, sid)


def test_plan_preflight():
    sid = local.create(uuid4().hex)["story_id"]
    data = {t: OUTPUT[t].model_validate(v) for t, v in fixtures(sid).items() if t in OUTPUT}
    gates.preflight(data, 30)
    data["P03"].fixed.characters[0].motive = " "
    with pytest.raises(Fault, match="P03"):
        gates.preflight(data, 30)


@pytest.mark.parametrize(("mode", "echo"), [
    ("QUALITY_FIRST", False), ("SMART_HYBRID", False),
    ("CONTINUOUS_PRODUCTION", False), ("SMART_HYBRID", True),
])
def test_quota_cross_model_checkpoint(monkeypatch, mode, echo):
    cfg = config(mode)
    sid = local.create(uuid4().hex, mode="HYBRID", strategy="auto", hybrid=cfg)["story_id"]
    with pytest.raises(Fault, match="phê duyệt"):
        local.create(uuid4().hex, mode="HYBRID", hybrid=cfg)
    data = fixtures(sid)
    calls = []

    class Adapter:
        def __init__(self, provider):
            self.provider = provider
            self.attempts = []

        def run(self, task, prompt, contract, args):
            stage = inspect(sid)["stage"]
            calls.append((self.provider, stage))
            if task == "P08":
                assert "planned_reveals" in prompt
                assert all(reveal in prompt for reveal in args[2].planned_reveals)
            if self.provider == "gemini_free" and stage == "P06-01":
                self.attempts.append((task, 0, None, None, .1, "quota"))
                raise Fault("quota", "MOCK", 429, 5400)
            self.attempts.append((task, 0, 100, 20, .1, "stop"))
            return contract.model_validate(data[stage]), dict(
                provider=self.provider, model="fixture", request_id="mock",
                input_tokens=100, output_tokens=20, cost_microusd=0)

    monkeypatch.setattr(route, "gemini_executor", lambda *a: Adapter("gemini_free"))
    monkeypatch.setattr(route, "LocalExecution", lambda *a: Adapter("local_llm"))
    monkeypatch.setattr(local, "provider", lambda: None)
    for _ in range(8):
        assert queue.run_once("worker")["state"] != "FAILED"
    state = inspect(sid)
    if mode == "QUALITY_FIRST":
        assert state["queue_state"] == "WAITING_QUOTA" and state["run_at"] >= time() + 5300
        assert queue.run_once("worker") is None
        with pytest.raises(Fault, match="thời điểm"):
            local.advance(sid, state["cursor"])
        assert state["stage"] == "P06-01"
        assert all(p == "gemini_free" for p, _ in calls)
        return
    assert state["stage"] == "P08-01"
    assert [r["provider"] for r in state["provenance"][-2:]] == ["gemini_free", "local_llm"]
    assert state["switch_reason"] == "quota"
    data["P08-01"]["passed"] = False
    data["P08-01"]["reason"] = "MOCK"
    queue.run_once("worker")
    assert inspect(sid)["stage"] == "P10-01"
    data["P10-01"] = dict(text=data["P06-01"]["text"] + " Đã sửa.", resolved_issue_ids=["1-0"],
                         remaining_issues=[])
    if echo:
        data["P10-01"]["text"] = data["P06-01"]["text"]
        for stage in ("P10-01", "BLOCKED"):
            queue.run_once("worker")
            assert inspect(sid)["stage"] == stage
        with transaction() as q:
            assert q("SELECT rounds FROM quality_runs WHERE story_id=?", sid).first()["rounds"] == 2
            assert q("SELECT COUNT(*) n FROM artifacts WHERE story_id=? AND kind='P06-01'", sid).first()["n"] == 1
            assert q("SELECT COUNT(*) n FROM usage WHERE story_id=? AND status='p10_echo'", sid).first()["n"] == 2
        return
    queue.run_once("worker")
    assert inspect(sid)["stage"] == "P08-01"
    data["P08-01"]["passed"] = True
    queue.run_once("worker")
    assert inspect(sid)["stage"] == "P07-01"
    assert not any(stage == "P07-01" for _, stage in calls)
    assert sum(stage == "P01" for _, stage in calls) == 1
    with transaction() as q:
        assert q("SELECT rounds FROM quality_runs WHERE story_id=?", sid).first()["rounds"] == 1
        assert q("SELECT COUNT(*) n FROM artifacts WHERE story_id=? AND kind='P06-01'", sid).first()["n"] == 2


def test_no_fallback_on_billing_or_review(monkeypatch):
    cfg = dict(config(), engine="story_hybrid", duration=30)
    executor = route.ScriptExecution("MOCK", cfg, lambda: pytest.fail("No local fallback"))
    def blocked(*args):
        raise Fault("billing", "MOCK", 403)
    monkeypatch.setattr(route, "gemini_executor", blocked)
    with pytest.raises(Fault) as exc:
        executor.run("P06", "", OUTPUT["P06"], ())
    assert exc.value.code == "billing"
    cfg["preset"] = "GPT_MANUAL_GEMINI_FREE"
    with pytest.raises(Fault) as exc:
        executor.run("P09", "", OUTPUT["P09"], ())
    assert exc.value.code == "waiting_review"
