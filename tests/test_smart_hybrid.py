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


@pytest.mark.parametrize("failure", [None, "schema", "quota"])
def test_mock_p08_review_and_adjudication_both_accounted(monkeypatch, failure):
    from backend.app.story.schemas import SemanticAdjudication

    sid = local.create(uuid4().hex, mode="HYBRID", hybrid=config("QUALITY_FIRST"))["story_id"]
    data = fixtures(sid)
    data["P08-01"].update(passed=False, reason="MOCK review")

    class MockGemini:
        def __init__(self):
            self.attempts = []

        def run(self, task, prompt, contract, args):
            if contract is SemanticAdjudication:
                self.attempts.append((task, 0, 874, 140, .2, failure or "stop"))
                if failure:
                    raise Fault(failure, "MOCK", 429 if failure == "quota" else 502)
                return contract(verdicts=[dict(finding_id="1-0", status="DISPROVED",
                                                reason="MOCK")]), {}
            self.attempts.append((task, 0, 2835, 313, .4, "stop"))
            return contract.model_validate(data[inspect(sid)["stage"]]), dict(
                provider="gemini_free", model="fixture", request_id="mock",
                input_tokens=2835, output_tokens=313, cost_microusd=0)

    monkeypatch.setattr(route, "gemini_executor", lambda *a: MockGemini())
    for _ in range(8):
        local.advance(sid, inspect(sid)["cursor"])
    before = inspect(sid)
    assert before["stage"] == "P08-01"
    finding = dict(id="1-0", severity="high", rule_id="C03", evidence_present=True,
                   verification_status="UNVERIFIED", verification_reason="semantic_verification_needed")
    monkeypatch.setattr(gates, "chapter", lambda *a: ([finding], True))
    if failure == "schema":
        with pytest.raises(Fault) as error:
            local.advance(sid, before["cursor"])
        assert error.value.code == failure
    else:
        local.advance(sid, before["cursor"])
    after = inspect(sid)
    assert after["stage"] == ("P08-01" if failure else "P07-01")
    rows = [r for r in after["provenance"] if r["stage"] == "P08-01"]
    assert [(r["provider"], r["input_tokens"], r["output_tokens"]) for r in rows] == [
        ("gemini_free", 2835, 313), ("gemini_free", 874, 140)]
    assert rows[-1]["status"] == (failure or "ok")
    for key, delta in (("calls", 2), ("input_tokens", 3709), ("output_tokens", 453)):
        assert after["cost"][key] - before["cost"][key] == delta


@pytest.mark.parametrize("number", [1, 7])
def test_mock_memory_prompt_and_gate(monkeypatch, number):
    import json
    from backend.app.story.local_execution import check_quality

    sid = local.create(uuid4().hex)["story_id"]
    data = fixtures(sid)
    book = OUTPUT["P03"].model_validate(data["P03"])
    plan = OUTPUT["P04"].model_validate(data["P04"]).chapters[number - 1]
    chapter = OUTPUT["P06"].model_validate(data[f"P06-{number:02}"])
    prior = book.initial_state if number == 1 else OUTPUT["P07"].model_validate(data["P07-06"]).state
    args = (prior, chapter, book, plan)
    memory = OUTPUT["P07"].model_validate(data[f"P07-{number:02}"])

    class MockMemory:
        attempts = ()

        def run(self, task, prompt, contract, call_args):
            assert call_args == args
            context = json.loads(next(line for line in prompt.splitlines() if line.startswith("{")))
            assert context == dict(chapter_outline=plan.model_dump(), planned_reveals=book.planned_reveals,
                                   previously_revealed=prior.revealed, final_chapter=number == 7)
            assert "accepted_chapter.text" in prompt and "conflicts" in prompt
            check_quality(task, memory, args, 30)
            return memory, {}

    monkeypatch.setattr(route, "gemini_executor", lambda *a: MockMemory())
    cfg = dict(config("QUALITY_FIRST"), engine="story_hybrid", duration=30)
    executor = route.ScriptExecution(sid, cfg, None)
    executor.run("P07", "MOCK", OUTPUT["P07"], args)
    for field in ("conflicts", "revealed", "evidence"):
        bad = memory.model_copy(deep=True)
        if field == "conflicts":
            bad.conflicts.append("MOCK conflict")
        elif field == "revealed":
            bad.state.revealed.append("MOCK unplanned")
        else:
            bad.changes[0].evidence = "MOCK absent"
        with pytest.raises(Fault) as error:
            check_quality("P07", bad, args, 30)
        assert error.value.code == "schema"
