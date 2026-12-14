"""Offline MOCK fixtures for targeted Local P10, separate from the benchmark."""
from types import SimpleNamespace as NS
from uuid import uuid4

import pytest

from backend.app.ai.contracts import Fault
from backend.app.db import transaction
from backend.app.story import gates, local, patch_validation
from backend.app.story.genre_rules import build_extended_contract
from backend.app.story.schemas import Chapter, ParagraphPatch
from backend.app.story.similarity import digest


PLAN = NS(ordinal=1, events=["MOCK event"], thread_updates=[])
TARGET = dict(
    id="mock-1", chapter_id=1, type="timeline", severity="high", rule_id="U06",
    evidence="MOCK motion happened early", required_action="Move the event to its planned chapter.",
    verification_status="VERIFIED", preserve="Preserve the remaining chapter.",
)
OPENING = " ".join(["MOCK"] * 440) + ".\r\n\r\n"
END = "\r\n\r\n" + " ".join(["MOCK"] * 440) + "."
PARAGRAPH = "MOCK motion happened early. Mai kept reading."
BEFORE = OPENING + PARAGRAPH + END


def executor(replacement, *, index=2):
    def run(task, prompt, contract, args):
        assert task == "P10" and contract is ParagraphPatch and args == (2,)
        assert '"finding_id": "mock-1"' in prompt
        assert OPENING not in prompt and END not in prompt
        return ParagraphPatch(target_paragraph_index=index, patched_text=replacement), {"input_tokens": 10}
    return NS(run=run)


def test_patch_has_verified_span_and_preserves_everything_outside_it():
    correction = "Mai kept reading and waited for the scheduled event."
    patched, usage = gates.patch_paragraph(BEFORE, [TARGET], executor(correction), PLAN, verified_only=True)
    assert patched == OPENING + correction + END
    assert usage["patch"] == {
        "finding_id": TARGET["id"],
        "target_span": {"paragraph_index": 2, "start": len(OPENING), "end": len(OPENING) + len(PARAGRAPH)},
        "original_span_hash": digest(PARAGRAPH), "original_chapter_hash": digest(BEFORE),
        "replacement_text": correction, "expected_correction": TARGET["required_action"],
        "preservation_constraints": TARGET["preserve"],
    }


@pytest.mark.parametrize(("text", "issue"), [
    (BEFORE, dict(TARGET, verification_status="UNVERIFIED")),
    (BEFORE, dict(TARGET, verification_status="FALSE_POSITIVE")),
    (BEFORE, dict(TARGET, verification_status=None)),
    (BEFORE, dict(TARGET, chapter_id=2)),
    (BEFORE, dict(TARGET, evidence="MOCK absent quotation")),
    (OPENING + PARAGRAPH + " " + PARAGRAPH + END, TARGET),
    (OPENING + PARAGRAPH + "\n\n" + PARAGRAPH + END, TARGET),
    (OPENING + PARAGRAPH + "\r\n\r\n " + PARAGRAPH + END, TARGET),
])
def test_invalid_or_ambiguous_anchor_consumes_no_provider_call(text, issue):
    def should_not_run(*args):
        pytest.fail("An invalid anchor must be rejected before inference")

    with pytest.raises(Fault) as exc:
        gates.patch_paragraph(text, [issue], NS(run=should_not_run), PLAN, verified_only=True)
    assert exc.value.code == "rewrite_anchor"


def test_stale_hash_span_and_wrong_paragraph_index_fail_closed():
    span, _ = patch_validation.choose_target(BEFORE, [TARGET], 1, verified_only=True)
    for text, index in ((BEFORE + " ", 2), (BEFORE, 1)):
        with pytest.raises(Fault) as exc:
            patch_validation.apply_patch(text, span, index, "MOCK replacement.")
        assert exc.value.code == "rewrite_patch"


def test_patch_rejects_second_paragraph_or_chapter_below_minimum():
    with pytest.raises(Fault) as exc:
        gates.patch_paragraph(BEFORE, [TARGET], executor("MOCK.\n\nMOCK."), PLAN, verified_only=True)
    assert exc.value.code == "rewrite_patch"
    near_minimum = " ".join(["MOCK"] * 795) + ".\n\n" + PARAGRAPH
    with pytest.raises(Fault, match="800–1.200") as exc:
        gates.patch_paragraph(near_minimum, [TARGET], executor("Mai waited."), PLAN, verified_only=True)
    assert exc.value.code == "rewrite_patch"


def test_exact_and_near_echo_keep_original_draft_and_a_small_fix_can_pass():
    words = [f"w{i}" for i in range(180)]
    words[40:44] = TARGET["evidence"].split()
    paragraph = " ".join(words) + "."
    chapter = OPENING + paragraph + END
    near = paragraph.replace("w170", "MOCK")
    corrected = paragraph.replace(TARGET["evidence"], "MOCK motion was postponed")
    for replacement in (paragraph, near):
        unchanged, _ = gates.patch_paragraph(chapter, [TARGET], executor(replacement), PLAN, verified_only=True)
        assert unchanged == chapter
    patched, _ = gates.patch_paragraph(chapter, [TARGET], executor(corrected), PLAN, verified_only=True)
    assert patched == OPENING + corrected + END


@pytest.mark.parametrize("correction", ["MOCK motion happened early, still. Mai reads.",
                                      "MOCK timeline now breaks. Mai reads.",
                                      "A MOCK stranger supplants Mai."])
def test_patch_revalidation_rejects_residual_timeline_or_new_violation(correction):
    def inspect(text):
        if TARGET["evidence"] in text:
            yield TARGET
        if "MOCK timeline now breaks" in text:
            yield dict(type="timeline", severity="high", evidence="MOCK timeline now breaks")
        if "MOCK stranger supplants" in text:
            yield dict(type="character", severity="high", evidence="MOCK stranger supplants")

    with pytest.raises(Fault) as exc:
        gates.patch_paragraph(BEFORE, [TARGET], executor(correction), PLAN,
                              verified_only=True, inspect=inspect)
    assert exc.value.code == "rewrite_patch"


def test_attempted_local_p10_fault_consumes_one_round_and_preserves_checkpoint(monkeypatch):
    contract = build_extended_contract(["Linh dị/quy tắc"], [], 30)
    state = local.create(uuid4().hex, genre="Linh dị/quy tắc", writing_contract=contract)
    sid = state["story_id"]

    with transaction(True) as q:
        story = local.storage.get_story(q, sid)
        local.reject_draft(q, story, "01", [TARGET])
        state = local.status(q, sid)

    chapter = Chapter(ordinal=1, text=BEFORE, summary="", proposed_state_delta={}, thread_updates=[])
    records = {"P06-01": dict(mode="LOCAL", simulation=False, stage="P06-01", data=chapter.model_dump())}
    monkeypatch.setattr(local.queue, "checkpoint", lambda *args, **kwargs: (records, ["mock-artifact"]))

    def timeout(data, number, report, source, runner):
        runner.source = "local_llm"
        runner.model = "mock"
        runner.attempts.append(("P10", 0, None, None, 0.03, "error"))
        raise Fault("timeout", "MOCK timeout", 502)

    monkeypatch.setattr(gates, "revise", timeout)
    original_cursor = state["cursor"]
    state = local.advance(sid, state["cursor"])
    assert original_cursor != state["cursor"]
    assert (state["stage"], len(state["rewrite_history"])) == ("P10-01", 1)
    state = local.advance(sid, state["cursor"])
    assert (state["stage"], len(state["rewrite_history"])) == ("BLOCKED", 2)
    assert [row["details"]["outcome"] for row in state["rewrite_history"]] == ["timeout", "timeout"]
    assert records["P06-01"]["data"]["text"] == BEFORE



def test_patch_stays_pending_until_p08_review_and_keeps_old_artifact():
    contract = build_extended_contract(["Linh dị/quy tắc"], [], 30)
    sid = local.create(uuid4().hex, genre="Linh dị/quy tắc", writing_contract=contract)["story_id"]
    chapter = Chapter(ordinal=1, text=BEFORE, summary="", proposed_state_delta={}, thread_updates=[])
    records = {"P06-01": dict(mode="LOCAL", simulation=False, stage="P06-01",
                             data=chapter.model_dump(), usage=None)}
    with transaction(True) as q:
        story = local.storage.get_story(q, sid)
        cfg = q("SELECT config_snapshot FROM jobs WHERE id=?", story["job_id"]).first()["config_snapshot"]
        local.storage.save_step(q, dict(story_id=sid, job_id=story["job_id"], stage="P06-01",
                                        unit_index=7, config_snapshot=cfg), records["P06-01"], [])
        original = q("SELECT artifact_id FROM chapters WHERE story_id=?", sid).first()["artifact_id"]
        local.reject_draft(q, story, "01", [TARGET])
        report = local.quality.view(q, sid, 0)["report"]
        fixed, usage = gates.patch_paragraph(BEFORE, [TARGET], executor("Mai waited."), PLAN, verified_only=True)
        local.replace_draft(q, story, "01", records, [original],
                            (chapter.model_copy(update=dict(text=fixed)).model_dump(), usage), report)
        view = local.quality.view(q, sid, 0)
        assert view["history"][0]["details"]["outcome"] == "pending_revalidation"
        assert local.status(q, sid)["stage"] == "P08-01"
        assert q("SELECT sha256 FROM artifacts WHERE id=?", original).first()
        assert q("SELECT state_artifact_id FROM chapters WHERE story_id=?", sid).first()["state_artifact_id"] is None

        recheck = view["report"]["patch_recheck"]
        remaining = dict(TARGET, id="1-7", severity="low", evidence="MOCK motion happened early!")
        assert local.reported_patch_target(recheck, [remaining]) is remaining
        assert local.reported_patch_target(recheck, [dict(remaining, verification_status="FALSE_POSITIVE")]) is None
        local.finish_patch_revalidation(q, sid, recheck, [], True)
        assert local.quality.view(q, sid, 0)["history"][0]["details"]["outcome"] == "verified"
