import json
from uuid import uuid4
import httpx
import pytest
import test_gateway
from backend.app.ai import api
from backend.app.ai.contracts import Fault
from backend.app.db import transaction
from backend.app.story import live, quality, storage, simulation as sim, validators
from backend.app.story.binding import approved_binding
from backend.app.story.schemas import Selection, OUTPUT

ai = test_gateway.ai


def wire_value(value, spec, defs):
    if "$ref" in spec:
        return wire_value(value, defs[spec["$ref"].split("/")[-1]], defs)
    if isinstance(spec.get("additionalProperties"), dict):
        return [{"key": k, "value": v} for k, v in value.items()]
    if isinstance(value, list):
        return [wire_value(x, spec["items"], defs) for x in value]
    if isinstance(value, dict):
        return {k: wire_value(v, spec["properties"][k], defs) for k, v in value.items()}
    return value


def fixtures(sid):
    with transaction() as q:
        choice = Selection.model_validate(storage.get_story(q, sid)["selection"])
    ideas = sim.ideas(choice)
    rank = sim.rank(ideas, choice.seed)
    idea = next(x for x in ideas.ideas if x.id == rank.recommended_id)
    book = sim.bible(choice, idea)
    outline = sim.outline(book, idea, 30)
    hooks = sim.hooks(idea)
    values = dict(P01=ideas, P02=rank, P03=book, P04=outline, P05=hooks)
    prior = book.initial_state
    ch = None
    for p in outline.chapters:
        ch = sim.write(sim.context(book, p, prior, ch, hooks.hooks[0].text))
        n = f"-{p.ordinal:02}"
        values["P06" + n] = ch
        values["P08" + n] = sim.inspect_chapter(ch, p, book)
        memory = sim.remember(prior, ch, book, p)
        values["P07" + n] = memory
        prior = memory.state
    data = {k: v.model_dump() for k, v in values.items()}
    data["P09"] = dict(
        scores=validators.LIMITS, issues=[], passed=True, coverage="full"
    )
    data["P11"] = dict(
        decision="distinct", similarities=[], differences=[], reason="fixture"
    )
    return data


class Run:
    def __init__(self, ai, kind, budget=10):
        self.ai = ai
        self.kind = kind
        self.mid = ai.setup(kind, budget=10, rpm=500)
        self.state = live.create(live.Create(budget_usd=budget), uuid4().hex)
        self.sid = self.state["story_id"]
        self.data = fixtures(self.sid)
        self.options = dict(
            approved=True,
            model_id=self.mid,
            max_tokens=8192,
            context_tokens=300000,
            max_microusd=1000000,
        )

    def step(self, response=None):
        stage = self.state["stage"]
        task = stage[:3]
        payload = dict(stage=stage, cursor=self.state["cursor"])
        if task.startswith("P"):
            payload["consent"] = self.options
            if response is None:
                spec = OUTPUT[task].model_json_schema()
                value = wire_value(self.data[stage], spec, spec.get("$defs", {}))
                response = getattr(test_gateway, self.kind)(
                    json.dumps(value, ensure_ascii=False)
                )
            self.ai.responses.append(response)
        self.state = live.advance(self.sid, live.Advance(**payload))

    def until(self, target):
        for _ in range(65):
            if self.state["stage"] == target:
                return
            self.step()
        pytest.fail("stage not reached")

    def review(self):
        assert self.state["stage"] == "CHECK"
        self.step()
        self.until("P11")
        self.step()


@pytest.mark.parametrize("kind", ["openai", "gemini"])
def test_pipeline_and_review(ai, kind):
    run = Run(ai, kind)
    run.until("CHECK")
    assert run.state["cost"]["calls"] == 26
    run.review()
    assert run.state["quality"] == "READY"
    assert run.state["cost"]["calls"] == len(ai.calls) == 42
    assert run.state["cost"]["cost_microusd"] > 0
    with transaction() as q:
        report = quality.view(q, run.sid, 1)["report"]
        assert report["mode"] == "LIVE" and report["version"] == 1
        assert run.state["script_sha256"] == report["fingerprint"]["sha256"]
        with pytest.raises(Fault):
            approved_binding(q, run.sid, 1, mode="LIVE")
    for request in ai.calls:
        body = json.loads(request.content)
        schema = (
            body["text"]["format"]["schema"]
            if kind == "openai"
            else body["generationConfig"]["responseJsonSchema"]
        )
        assert schema["additionalProperties"] is False and "$ref" not in json.dumps(
            schema
        )
    assert (
        ai.post("stories/" + run.sid + "/approve", script_version=1).status_code == 200
    )
    with transaction(True) as q:
        binding = approved_binding(q, run.sid, 1, mode="LIVE")
        assert binding["script_sha256"] == run.state["script_sha256"]
        c = storage.get_story(q, run.sid)["chapters"][0]
        storage.edit(q, c["id"], c["text"] + " Sửa.", 1)
        with pytest.raises(Fault, match="Kịch bản"):
            approved_binding(q, run.sid, 1, mode="LIVE")


def test_timeout_resume(ai):
    run = Run(ai, "gemini")
    run.until("P02")
    with pytest.raises(Fault) as err:
        run.step(httpx.ReadTimeout("fixture"))
    assert err.value.code == "timeout"
    state = live.inspect(run.sid)
    assert state["stage"] == "P02"
    row = ai.get("usage?story_id=" + run.sid).json()[0]
    assert row["reserved"] > 0 and row["status"] == "unknown:timeout"
    run.state = state
    with pytest.raises(Fault) as err:
        run.step()
    assert err.value.code == "pending" and len(ai.calls) == 2
    ai.responses.clear()
    assert ai.post(
        "usage/reconcile", attempt_id=row["attempt_id"], cost_usd=0
    ).is_success
    run.step()
    assert run.state["stage"] == "P03" and len(ai.calls) == 3


@pytest.mark.parametrize(
    "field,limit,reason",
    [
        ("context_tokens", 512, "context"),
        ("max_microusd", 1, "budget"),
        ("story", 0.000001, "budget"),
    ],
)
def test_limits(ai, field, limit, reason):
    run = Run(ai, "openai", budget=limit if field == "story" else 10)
    run.step()
    if field != "story":
        run.options[field] = limit
    with pytest.raises(Fault) as err:
        run.step()
    assert err.value.code == reason and not ai.calls


def test_denied_and_bad_schema(ai):
    run = Run(ai, "openai")
    run.step()
    with pytest.raises(Fault) as err:
        live.advance(run.sid, live.Advance(cursor=run.state["cursor"], stage="P01"))
    assert err.value.code == "consent" and not ai.calls
    with pytest.raises(Fault) as err:
        run.step(test_gateway.openai('{"ideas":[]}'))
    assert err.value.code == "schema"
    assert live.inspect(run.sid)["stage"] == "P01"
    with pytest.raises(Fault) as err:
        run.step()
    assert err.value.code == "version" and len(ai.calls) == 1


def test_late_review(ai, monkeypatch):
    run = Run(ai, "openai")
    run.until("P08-01")
    run.until("CHECK")
    run.step()
    original = api.registry.transport

    def race(request):
        with transaction(True) as q:
            c = storage.get_story(q, run.sid)["chapters"][0]
            storage.edit(q, c["id"], "Nội dung mới.", 1)
        return original.handle_request(request)

    monkeypatch.setattr(api.registry, "transport", httpx.MockTransport(race))
    with pytest.raises(Fault) as err:
        run.step()
    assert err.value.code == "version"
    with transaction() as q:
        assert storage.get_story(q, run.sid)["chapters"][0]["text"] == "Nội dung mới."
        assert quality.view(q, run.sid, 2)["report"] is None


def test_rewrite_bound(ai):
    run = Run(ai, "gemini")
    run.until("CHECK")
    run.data["P08-01"]["issues"] = [
        dict(
            type="character",
            severity="critical",
            evidence="fixture",
            required_action="sửa tên",
        )
    ]
    for i in range(2):
        run.review()
        assert run.state["stage"] == "P10-01" and run.state["quality"] == "NEEDS_REVIEW"
        run.data["P10-01"] = dict(
            text=run.data["P06-01"]["text"] + f" Sửa {i}.",
            resolved_issue_ids=[],
            remaining_issues=["1-0"],
        )
        run.step()
        assert run.state["script_version"] == i + 2
    run.review()
    assert run.state["stage"] == "CHECK" and run.state["quality"] == "NEEDS_REVIEW"
    assert (
        ai.post("stories/" + run.sid + "/approve", script_version=3).status_code == 409
    )
    with transaction() as q:
        assert len(quality.view(q, run.sid, 3)["history"]) == 2


def test_bad_rewrites_also_consume_limit(ai):
    run = Run(ai, "openai")
    run.until("CHECK")
    run.data["P08-02"]["passed"] = False
    run.review()
    assert run.state["stage"] == "P10-02"
    for _ in range(2):
        with pytest.raises(Fault) as err:
            run.step(test_gateway.openai("{}"))
        assert err.value.code == "schema"
        run.state = live.inspect(run.sid)
    assert run.state["stage"] == "CHECK"
    assert run.state["quality"] == "NEEDS_REVIEW"
    assert run.state["script_version"] == 1


def test_memory_rejects_unsubstantiated_change(ai):
    run = Run(ai, "gemini")
    run.until("P07-01")
    run.data["P07-01"]["changes"][0]["evidence"] = "Không có trong văn bản."
    with pytest.raises(Fault) as err:
        run.step()
    assert err.value.code == "schema" and live.inspect(run.sid)["stage"] == "P07-01"
    with transaction() as q:
        story = storage.get_story(q, run.sid)
        assert len(story["chapters"]) == 1 and not story["state"]["timeline"]
