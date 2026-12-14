"""Independent acceptance checks. Pure fixtures and MOCK transports only."""
from copy import deepcopy
from types import SimpleNamespace
from uuid import uuid4

import pytest

from backend.app import script_queue
from backend.app.ai.contracts import Fault
from backend.app.ai.local_llm import DEFAULT_LOCAL_MODEL, LOCAL_DIGESTS
from backend.app.story import genre_rules, local, route, validators
from backend.app.story.schemas import OUTPUT
from test_story_live import fixtures


def test_pinned_chapter_contract_survives_switch(monkeypatch):
    book = genre_rules.build_contract(["Linh dị/quy tắc"], [], 30)
    frozen = deepcopy(book)
    cfg = dict(engine="story_hybrid", preset="GPT_GEMINI_FREE", production_mode="SMART_HYBRID",
               gemini_model="gemini-mock", model_digest=LOCAL_DIGESTS[DEFAULT_LOCAL_MODEL],
               duration=30, writing_contract=book)
    seen = []

    class Mock:
        def __init__(self, source):
            self.source, self.attempts = source, []

        def run(self, task, prompt, contract, args):
            seen.append((self.source, task, prompt, contract, args))
            if self.source == "Gemini":
                raise Fault("http_429", "MOCK", 429, 120)
            return object(), {"simulation": True}

    monkeypatch.setattr(route, "gemini_executor", lambda *a: Mock("Gemini"))
    monkeypatch.setattr(route, "LocalExecution", lambda *a: Mock("Local"))
    monkeypatch.setattr(genre_rules, "_registry", lambda: pytest.fail("Must use pinned snapshot"))
    router = route.ScriptExecution("mock", cfg, lambda: None)
    args = (SimpleNamespace(chapter_outline=SimpleNamespace(ordinal=2)),)
    _, usage = router.run("P06", "MOCK", OUTPUT["P06"], args)
    assert usage["simulation"] and usage["switch_reason"] == "http_429"
    assert [r[0] for r in seen] == ["Gemini", "Local"]
    assert seen[0][1:] == seen[1][1:] and book == frozen
    assert book["versions"]["registry"] in seen[0][2]
    assert "Linh dị/quy tắc" in seen[0][2]


def test_registry_all_genres_enforce_rubric_and_advisory_only():
    source = genre_rules.catalog()
    for name in source["genres"]:
        for duration in (30, 45, 60):
            contract = genre_rules.build_contract([name], [], duration)
            assert sum(contract["rubric"].values()) == 100
            assert contract["target_units"] == duration * 230
            assert all(rule["genre"] in ("", name) for rule in contract["rules"])
            with pytest.raises(ValueError):
                genre_rules.build_contract([name], [], duration, contract["mandatory_plot"][:1])
            removable = next(rule["id"] for rule in contract["rules"] if not rule["mandatory"])
            other = genre_rules.build_contract([name], [], duration, [removable])
            assert removable not in {r["id"] for r in other["rules"]}
            assert contract["mandatory_plot"] == other["mandatory_plot"]


def test_worker_respects_manual_and_local_boundaries():
    local.create(uuid4().hex, strategy="auto")
    local.create(uuid4().hex, mode="HYBRID", strategy="manual",
                 hybrid=dict(preset="GEMINI_FREE_ONLY", production_mode="SMART_HYBRID",
                             profile_id=uuid4().hex, gemini_model="gemini-mock"))
    assert script_queue.run_once("qa") is None


def test_mandatory_character_is_chapter_specific():
    data = fixtures(local.create(uuid4().hex)["story_id"])
    bible = OUTPUT["P03"].model_validate(data["P03"])
    chapter = OUTPUT["P06"].model_validate(data["P06-01"])
    plan = OUTPUT["P04"].model_validate(data["P04"]).chapters[0]
    person = bible.fixed.characters[-1]
    chapter.text = chapter.text.replace(person.name, "người bạn")
    assert person.id in plan.characters

    def missing():
        return any(i.type == "character" and i.evidence == person.name
                   for i in validators.validate(chapter, plan, bible, live=True, script=True))

    assert missing()
    plan.characters.remove(person.id)
    assert not missing()


@pytest.mark.parametrize("task", ["P01", "P05", "P09", "P10"])
def test_non_draft_stages_do_not_switch_to_local(monkeypatch, task):
    def deny(*args):
        raise Fault("quota", "MOCK", 429)

    cfg = dict(engine="story_hybrid", preset="GPT_GEMINI_FREE", production_mode="CONTINUOUS_PRODUCTION",
               gemini_model="gemini-mock", account_model="gpt-mock", duration=30,
               model_digest=LOCAL_DIGESTS[DEFAULT_LOCAL_MODEL])
    monkeypatch.setattr(route, "gemini_executor", deny)
    monkeypatch.setattr(route, "account_executor", deny)
    executor = route.ScriptExecution("mock", cfg, lambda: pytest.fail("Local forbidden here"))
    with pytest.raises(Fault) as error:
        executor.run(task, "MOCK", OUTPUT[task], ())
    assert error.value.code == "quota"
