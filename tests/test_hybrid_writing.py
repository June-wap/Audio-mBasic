"""MOCK only. No network or owner data."""
from types import SimpleNamespace as NS

import pytest

from backend.app.story import validators
from backend.app.story.live_execution import instructions
from backend.app.story.live_review import evaluate, library_decision, reusable_prefix, rewrite_target
from backend.app.story.similarity import digest


def test_script_names_and_dialogue():
    person = NS(id="a", name="Lão Phó Thôn")
    book = NS(fixed=NS(characters=[person], world_rules=[]))
    plan = NS(ordinal=1, characters=["a"])
    chapter = NS(text="MOCK. " * 800 + "“lão phó thôn.”")

    def errors():
        return {f.type for f in validators.validate(chapter, plan, book, live=True, script=True)}

    assert not errors()
    chapter.text = "MOCK. " * 800 + "“lão phó thôna”"
    assert errors() == {"character", "punctuation"}
    plan.characters = []
    assert errors() == {"punctuation"}


def test_immutable_prefix():
    chapters = [dict(ordinal=i, version=1, text=str(i)) for i in [1, 2]]
    data = {f"P06-{i:02}": NS(text=str(i)) for i in [1, 2]}
    assert reusable_prefix(chapters, data, 2)
    chapters[0]["version"] = 2
    assert not reusable_prefix(chapters, data, 2)
    chapters[0].update(version=1, text="changed")
    assert not reusable_prefix(chapters, data, 2)


@pytest.mark.parametrize("decision", ["reject", "review", "distinct"])
def test_deterministic_decision(decision):
    matches = [dict(decision=d, reasons=[]) for d in ["distinct", decision]]
    assert library_decision(matches).decision == decision


def test_contract_and_rewrite_order():
    assert "pov" in instructions("P06", 30)
    assert "evidence" in instructions("P08", 30)
    assert "pov" not in instructions("P06", 30, script=False)
    assert rewrite_target([dict(chapter_id=1, severity="low"),
                           dict(chapter_id=2, severity="critical")]) == 2


def test_hybrid_p09_caps_and_blocks_clean_self_review():
    story = dict(mode="HYBRID", chapters=[dict(ordinal=1, text="MOCK")], duration=30)
    report = dict(fingerprint=dict(sha256=digest("MOCK")), calls=[], matches=[],
                  states=[dict(open_threads=[], revealed=[])],
                  issues=[validators.finding(1, "logic", "high", "MOCK", "MOCK", "repair").model_dump()])
    data = dict(P03=NS(model_dump=dict, planned_reveals=[]), P04=NS(model_dump=dict, chapters=[1]))
    result = NS(scores=validators.LIMITS.copy(), coverage="full", issues=[], passed=True)
    executor = NS(mode="HYBRID", config=dict(preset="GPT_GEMINI_FREE"), run=lambda *args: (result, {}))
    prompts = {"P09": dict(template="MOCK", version=1)}
    review = evaluate(story, report, "P09", data, prompts, executor)
    assert sum(review["raw_reviewer_scores"].values()) == 100
    assert sum(review["reviewer_scores"].values()) == 90
    executor.run = lambda *args: pytest.fail("No provider expected for P11")
    final = evaluate(story, review, "P11", data, prompts, executor)
    assert final["total"] == 90 and not final["passed"]


def test_p08_checks_due_reveals_by_chapter():
    prompt = instructions("P08", 30)
    assert "open_threads" in prompt and "planned_reveals" in prompt
    assert "outline.thread_updates" in prompt and "thiếu sự kiện bắt buộc" in prompt


def test_near_copy_does_not_block_a_targeted_edit():
    from backend.app.story.gates import rewrite_echo

    words = [f"MOCK-{i}" for i in range(1000)]
    original = " ".join(words)
    issues = [dict(severity="high", evidence="MOCK-50 MOCK-51")]
    assert rewrite_echo(original, " ".join(words[:-2]), issues)
    words[50] = "MOCK-repaired"
    assert not rewrite_echo(original, " ".join(words), issues)

def test_mechanical_chronology_reuses_planned_assertions_without_story_names():
    from backend.app.story import gates

    late = "Đội thợ tháo cánh cổng thành."
    outline = NS(chapters=[NS(ordinal=1, events=["Đội thợ đến quảng trường."], transition=""),
                           NS(ordinal=2, events=[late], transition="")])
    book = NS(initial_state=NS(known_facts=[]))
    assert [i["type"] for i in gates.mechanical_findings(late, outline, book, 1)] == ["timeline"]
    assert not list(gates.mechanical_findings(late, outline, book, 2))
    assert not list(gates.mechanical_findings("“Tôi chỉ kể lại. " + late + "”", outline, book, 1))
    assert not list(gates.mechanical_findings("— " + late, outline, book, 1))
    assert not list(gates.mechanical_findings(
        "Nếu đội thợ tháo cánh cổng thành.", outline, book, 1))
    assert not list(gates.mechanical_findings(
        late, outline, book, 1, prior=NS(known_facts=[], timeline=[late])))
    assert "beats" not in gates.draft_constraints(outline, 1)


def test_local_span_patch_preserves_other_paragraphs():
    from backend.app.story import gates
    from backend.app.story.schemas import ParagraphPatch

    prefix = " ".join(["MOCK"] * 450) + ".\n\n"
    suffix = "\n\n" + " ".join(["MOCK"] * 450) + "."
    evidence = "Hồi chuông thứ hai vừa vang"
    paragraph = evidence + ". Mai nhìn sổ."
    issue = dict(severity="high", evidence=evidence, required_action="Giữ hồi chuông thứ nhất.")
    plan = NS(ordinal=1, events=["MOCK"], thread_updates=[])

    def run(task, prompt, contract, args):
        assert task == "P10" and contract is ParagraphPatch and args == (2,)
        assert len(prompt) < len(prefix)
        return ParagraphPatch(target_paragraph_index=2,
                              patched_text="Hồi chuông thứ nhất vừa vang. Mai nhìn sổ."), {}

    text, _ = gates.patch_paragraph(prefix+paragraph+suffix, [issue], NS(run=run), plan)
    assert text == prefix + "Hồi chuông thứ nhất vừa vang. Mai nhìn sổ." + suffix

def test_opt_in_qwen_review_separates_findings_and_uses_backend_verdict(monkeypatch):
    from backend.app.ai.local_llm import DEFAULT_LOCAL_MODEL, LOCAL_DIGESTS
    from backend.app.story import route
    from backend.app.story.schemas import ChapterCheck, LocalChapterReview, LocalStyleNote
    from pydantic import ValidationError

    qwen = "qwen2.5:7b-instruct-q4_K_M"
    selected = []

    class Reviewer:
        attempts = []
        def __init__(self, provider, duration, model):
            selected.append((provider, duration, model))

        def run(self, task, prompt, contract, args):
            assert "planned_reveals" in prompt
            assert contract is LocalChapterReview
            return contract(
                rule_violations=[dict(rule_id="U06", plan_reference="P04 chương 2",
                    type="timeline", evidence="Hồi chuông thứ hai vừa vang", severity="high",
                    required_action="Chuyển hồi hai về chương 2.")],
                style_notes=[dict(type="style", evidence="MOCK", severity="low", required_action="Rà nhịp.")],
                reason="MOCK",
            ), {}

    monkeypatch.setattr(route, "LocalExecution", Reviewer)
    config = dict(engine="story_local", duration=30, model_digest=LOCAL_DIGESTS[DEFAULT_LOCAL_MODEL],
                  local_review_model=qwen, local_review_digest=LOCAL_DIGESTS[qwen])
    executor = route.ScriptExecution("mock", config, lambda *, num_ctx: num_ctx)
    review, _ = executor.run("P08", "MOCK", ChapterCheck, (None, None, NS(planned_reveals=[])))
    assert selected == [(8192, 30, qwen)]
    assert not review.passed and review.issues[0].required_action.startswith("U06")
    with pytest.raises(ValidationError):
        LocalStyleNote(type="style", evidence="MOCK", severity="critical", required_action="MOCK")
