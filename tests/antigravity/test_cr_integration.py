"""End-to-end integration tests for CR-Q1-001 through CR-Q6-001 wired into Codex story modules."""

import pytest

from backend.app.ai.contracts import Fault
from backend.app.story import context as story_context
from backend.app.story import gates, genre_rules, live_review, validators, writing_contract
from backend.app.story.schemas import Bible, Chapter, Character, Fixed, Plan, State


def _sample_bible_and_plan():
    char1 = Character(id="c1", name="Lê Minh", goal="Tìm sự thật", motive="Giữ lời hứa với mẹ")
    char2 = Character(id="c2", name="Trần Hòa", goal="Bảo vệ xưởng gốm", motive="Giữ bí mật dòng họ")
    fixed = Fixed(
        characters=[char1, char2],
        world_rules=["Không chạm vào lò nung sau nửa đêm."],
        setting="Làng gốm cổ ven sông",
        pov="Ngôi thứ ba",
        timeline_constraints="Mỗi ngày một chặng theo thứ tự tăng dần",
    )
    state = State(
        character_states={"c1": "đến làng", "c2": "trông xưởng"},
        relationships={"c1-c2": "nghi ngờ"},
        known_facts=["Lò nung tắt lúc 0 giờ."],
        resources=["đèn pin"],
        open_threads=["Ai đổi bảng nội quy?"],
        timeline=[],
        revealed=[],
        summary="Mở đầu tại làng gốm.",
        world_rules=fixed.world_rules,
    )
    bible = Bible(fixed=fixed, initial_state=state, planned_reveals=["Người đổi bảng là Trần Hòa"])
    plan = Plan(
        ordinal=1,
        target_units=950,
        goal="Khám phá lò nung",
        events=["Ngày 1, Lê Minh đọc bảng nội quy."],
        characters=["c1", "c2"],
        required_facts=["Lò nung tắt lúc 0 giờ."],
        thread_updates=[],
        transition="Tiếng bước chân vang lên phía sau.",
    )
    return bible, plan


def test_cr_q1_001_extended_contract_and_render():
    contract = genre_rules.build_extended_contract(
        genres=["Linh dị/quy tắc"],
        tropes=["Báo thù"],
        duration=30,
    )
    assert len(contract["extension_snapshot_hash"]) == 64
    assert "extension_versions" in contract
    rendered = genre_rules.render_contract(contract, "P06")
    assert "Quy tắc" in rendered
    assert "DET" in rendered or "SEM" in rendered


def test_cr_q3_001_build_budgeted_context_compatible_with_codex_schema():
    bible, plan = _sample_bible_and_plan()
    ctx = story_context.build_budgeted_context(
        bible,
        plan,
        bible.initial_state,
        previous=None,
        opening="Bức thư kỳ lạ gửi tới lúc nửa đêm?",
        genres=("Linh dị/quy tắc",),
        token_budget=2000,
    )
    assert ctx.target_units == 950
    assert ctx.approved_hook_if_first.startswith("Bức thư")
    assert len(ctx.fixed_bible.characters) >= 2


def test_cr_q4_001_style_direction_and_chapter_gate_contamination():
    gpt_frag = writing_contract.style_direction("Linh dị/quy tắc", ("Báo thù",), provider="gpt")
    local_frag = writing_contract.style_direction("Linh dị/quy tắc", ("Báo thù",), provider="local")
    assert gpt_frag == local_frag
    assert writing_contract.STYLE.strip() in gpt_frag

    bible, plan = _sample_bible_and_plan()
    contaminated = Chapter(
        ordinal=1,
        text="Dưới đây là chương 1 theo yêu cầu của bạn:\n" + ("Ngày 1, Lê Minh và Trần Hòa kiểm tra lò nung cũ. " * 90),
        summary="Kiểm tra lò",
        proposed_state_delta={},
        thread_updates=[],
    )
    data = {
        "P03": bible,
        "P04": type("O", (), {"chapters": [plan]})(),
        "P06-01": contaminated,
    }
    findings, blocked = gates.chapter(
        data,
        "01",
        {"passed": True, "issues": [], "reason": "ok"},
        contract=genre_rules.build_contract(["Linh dị/quy tắc"], [], 30),
    )
    assert blocked is True
    assert any(f["type"] == "audio_prose" and f["severity"] == "high" for f in findings)


def test_cr_q5_001_issue_category_aliases_avoid_logic_collapse():
    f_voice = live_review.issue(1, "narrative_voice", "medium", "Đổi ngôi kể", "Hắn bước vào", "Giữ ngôi kể")
    f_rep = live_review.issue(1, "repetition", "medium", "Lặp cụm từ", "một cách kỳ lạ", "Giảm lặp")
    f_char = live_review.issue(1, "character_motivation", "high", "Thiếu động cơ", "bỏ đi", "Bổ sung động cơ")
    f_end = live_review.issue(7, "ending_payoff", "high", "Thiếu kết", "hết", "Khép nút thắt")
    assert f_voice["type"] == "audio_prose"
    assert f_rep["type"] == "pacing"
    assert f_char["type"] == "character"
    assert f_end["type"] == "ending"


def test_cr_q6_001_validators_mentions_unified_in_non_script_mode():
    bible, plan = _sample_bible_and_plan()
    # Lowercase variant "lê minh" and "trần hòa" in prose should NOT trigger false-positive missing character
    body = ("Ngày 1, Lê Minh đọc bảng nội quy. " + "Sương phủ quanh xưởng gốm, lê minh nhìn trần hòa im lặng. " * 75).strip()
    ch = Chapter(ordinal=1, text=body, summary="ok", proposed_state_delta={}, thread_updates=[])
    issues = validators.validate(ch, plan, bible, live=True, script=False, unicode_names=True)
    assert not any(x.type == "character" and "Thiếu nhân vật" in x.description for x in issues)

def test_pinned_extensions_do_not_reload_registry(monkeypatch):
    from backend.app.story.quality_ext import genre_rules_ext
    from backend.app.story import production
    frozen = production.Selection(genres=["Linh dị/quy tắc"], tropes=["Báo thù"]).contract()
    assert len(genre_rules.extended_catalog()["rules"]) == 244
    before = genre_rules.render_contract(frozen, "P06")
    assert len(frozen["extension_snapshot_hash"]) == 64
    assert before.count("!U01 ") == 1
    monkeypatch.setattr(genre_rules_ext, "get_extended_registry", lambda: pytest.fail("snapshot drift"))
    assert genre_rules.render_contract(frozen, "P06") == before


def test_q2_real_hook_called_with_codex_schema(monkeypatch):
    from uuid import uuid4
    from backend.app.story import local, production
    from backend.app.story.quality_ext import creative_design
    from test_story_live import fixtures

    stages = fixtures(local.create(uuid4().hex)["story_id"])
    plan = production.ManualPlan.model_validate({k: stages[k] for k in production.ManualPlan.model_fields})
    observed = []
    original = creative_design.validate_prewriting_package

    def verify_kwargs(**kwargs):
        observed.append(kwargs["idea"].id)
        return original(**kwargs)

    monkeypatch.setattr(creative_design, "validate_prewriting_package", verify_kwargs)
    plan.check(30, {"genres": ["Đô thị"]})
    assert observed == [plan.P02.recommended_id]
