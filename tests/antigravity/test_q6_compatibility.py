"""Q6 Backward Compatibility Test Suite (Wave 2).

Verifies full backward compatibility between Antigravity Q0-Q5 extensions and
Codex's immutable core modules:
- schemas (Bible, Outline, State, Context, Idea, Character, Finding, OUTPUT P01-P13)
- genre_rules (catalog, build_contract, render_contract)
- validators (LIMITS, THRESHOLD, BLOCK, mentions, validate, scoring, passed)
- Checkpoint serialization/deserialization & cross-model Gemini <-> Local handoff
- script_export (B14 package & Quality Report compatibility)
"""

from __future__ import annotations

import json

from backend.app.story import context as codex_context
from backend.app.story import genre_rules as codex_genre_rules
from backend.app.story import schemas as codex_schemas
from backend.app.story import script_export as codex_script_export
from backend.app.story import validators as codex_validators
from backend.app.story.quality_ext.contracts import (
    BLOCKING_SEVERITIES,
    OFFICIAL_QUALITY_THRESHOLD,
    OFFICIAL_RUBRIC_WEIGHTS,
    ExtendedFinding,
    build_story_writing_contract,
)
from backend.app.story.quality_ext.creative_design import (
    from_codex_character,
    to_codex_character,
    to_codex_idea,
)
from backend.app.story.quality_ext.genre_rules_ext import get_extended_registry
from backend.app.story.quality_ext.quality_calibration import aggregate_findings
from backend.app.story.quality_ext.structured_memory import (
    DynamicStoryStateExt,
    ImmutableBibleView,
    build_chapter_context,
    commit_delta,
    create_handoff_envelope,
    resume_from_checkpoint,
    serialize_checkpoint,
    verify_handoff_integrity,
)
from backend.app.story.quality_ext.writing_style import build_writing_style_fragment

from tests.antigravity.fixtures_vn import (
    build_clean_bible,
    build_clean_candidate_idea,
    build_clean_character_dnas,
    build_clean_outline,
    build_clean_vn_chapter_text,
    make_scenario_1_good_story,
)


def test_codex_schemas_output_contracts_preserved() -> None:
    expected_keys = {
        "SELECTION",
        "P01",
        "P02",
        "P03",
        "P04",
        "P05",
        "CONTEXT",
        "P06",
        "P07",
        "P08",
        "P09",
        "P10",
        "P11",
        "ASSEMBLY",
        "EXPORT",
    }
    assert expected_keys.issubset(set(codex_schemas.OUTPUT.keys()))
    assert codex_schemas.OUTPUT["P03"] is codex_schemas.Bible
    assert codex_schemas.OUTPUT["P04"] is codex_schemas.Outline
    assert codex_schemas.OUTPUT["CONTEXT"] is codex_schemas.Context
    assert codex_schemas.OUTPUT["P09"] is codex_schemas.GlobalCheck


def test_q0_q2_q3_adapters_validate_against_codex_schemas() -> None:
    # Q0 ExtendedFinding -> Codex schemas.Finding
    ext_finding = ExtendedFinding(
        finding_id="Q6-COMPAT-F1",
        rule_id="Q3_TIMELINE_ORDER",
        category="timeline",
        severity="high",
        confidence=0.95,
        chapter_id=2,
        evidence="Ngày 4 xuất hiện ở chương 2.",
        expected_behavior="Chương 2 phải ghi Ngày 2.",
        actual_behavior="Mốc ngày sai thứ tự.",
        root_cause="Lệch mốc thời gian.",
        revision_instruction="Sửa thành Ngày 2.",
        verification_status="CONFIRMED",
        source_layer="deterministic",
    )
    codex_finding = codex_schemas.Finding.model_validate(ext_finding.to_codex_finding_dict())
    assert codex_finding.id == "Q6-COMPAT-F1"
    assert codex_finding.chapter_id == 2
    assert codex_finding.severity == "high"

    # Q2 CandidateIdea -> Codex schemas.Idea
    idea_dict = to_codex_idea(build_clean_candidate_idea())
    codex_idea = codex_schemas.Idea.model_validate(idea_dict)
    assert codex_idea.id == "Q6-IDEA-01"

    # Q2 CharacterDNA <-> Codex schemas.Character
    dna = build_clean_character_dnas()[0]
    codex_char = codex_schemas.Character.model_validate(to_codex_character(dna))
    assert codex_char.id == dna.character_id
    roundtrip_dna = from_codex_character(codex_char, role="protagonist", is_major=False)
    assert roundtrip_dna.character_id == dna.character_id
    assert roundtrip_dna.name == dna.name

    # Q3 DynamicStoryStateExt <-> Codex schemas.State
    bible = build_clean_bible()
    state_ext = DynamicStoryStateExt.from_codex_state(bible.initial_state, genres=["Linh dị/quy tắc"])
    codex_state = codex_schemas.State.model_validate(state_ext.to_codex_state().model_dump())
    assert isinstance(codex_state, codex_schemas.State)
    assert codex_state.world_rules == bible.initial_state.world_rules

    # Q3 ChapterContextPacket -> Codex schemas.Context
    bible_view = ImmutableBibleView.from_bible(bible)
    plan1 = build_clean_outline(30).chapters[0]
    packet = build_chapter_context(
        bible_view,
        state_ext,
        plan1,
        previous_summary=bible.initial_state.summary,
        token_budget=1800,
        approved_hook_if_first="Ai đã treo tấm bảng nội quy mới lúc 0h15?",
    )
    codex_ctx = codex_schemas.Context.model_validate(packet.to_codex_context_dict(bible_view))
    assert codex_ctx.chapter_outline.ordinal == 1
    assert codex_ctx.target_units == plan1.target_units


def test_genre_rules_catalog_build_and_render_compatibility() -> None:
    cat = codex_genre_rules.catalog()
    reg = get_extended_registry()

    assert tuple(cat["genres"]) == reg.genres
    assert tuple(cat["tropes"]) == reg.tropes
    assert cat["version"] == reg.codex_version

    # Base build_contract and Q0/Q1 contract wrappers produce aligned structures
    base = codex_genre_rules.build_contract(["Linh dị/quy tắc"], ["Thay đổi số phận"], 30)
    q0_contract = build_story_writing_contract("q6-compat-c", ["Linh dị/quy tắc"], ["Thay đổi số phận"], 30)
    q1_snap = reg.resolve_rules(["Linh dị/quy tắc"], ["Thay đổi số phận"], duration=30)
    q1_contract = q1_snap.to_story_writing_contract("q6-compat-c")

    assert q0_contract.codex_contract == base
    assert q1_contract.target_length == base["target_units"]
    assert q1_contract.structure == base["structure"]
    assert q1_contract.quality_rubric == base["rubric"]

    # Codex render_contract works directly on snapshot's embedded codex_contract
    rendered_p09 = codex_genre_rules.render_contract(q1_snap.codex_contract, "P09")
    assert "Quy tắc" in rendered_p09
    assert codex_genre_rules.render_contract(q1_snap.codex_contract, "P13") == ""


def test_validators_constants_and_scoring_alignment() -> None:
    assert OFFICIAL_RUBRIC_WEIGHTS == codex_validators.LIMITS
    assert sum(codex_validators.LIMITS.values()) == 100
    assert OFFICIAL_QUALITY_THRESHOLD == codex_validators.THRESHOLD == 85
    assert BLOCKING_SEVERITIES == frozenset(codex_validators.BLOCK)

    s1 = make_scenario_1_good_story()
    issues = codex_validators.validate(s1["chapter1"], s1["plan1"], s1["bible"], live=False, script=True)
    scores = codex_validators.scoring(issues)
    assert codex_validators.passed(scores, issues) is True
    assert sum(scores.values()) == 100

    # Codex context builder still works with clean Bible/Plan/State
    ctx = codex_context.context(
        s1["bible"],
        s1["plan1"],
        s1["bible"].initial_state,
        previous=None,
        opening="Ai đã treo tấm bảng nội quy thép gỉ?",
    )
    assert isinstance(ctx, codex_schemas.Context)


def test_checkpoint_serialization_and_cross_model_gemini_local_handoff() -> None:
    s1 = make_scenario_1_good_story()
    committed = commit_delta(s1["state"], s1["delta1"], chapter_approved=True)
    assert committed.committed is True

    # Gemini -> Local LLM handoff envelope
    envelope_before = create_handoff_envelope(
        s1["contract"],
        s1["bible_view"],
        committed.state,
        source_provider="gemini",
        target_provider="local_llm",
    )
    serialized = serialize_checkpoint(envelope_before)
    assert isinstance(json.loads(serialized), dict)

    envelope_after, resumed_bible, resumed_state = resume_from_checkpoint(
        serialized,
        expected_contract_hash=s1["contract"].snapshot_hash(),
        expected_bible_hash=s1["bible_view"].integrity_hash,
    )
    integrity = verify_handoff_integrity(envelope_before, envelope_after)
    assert integrity["passed"] is True, f"Handoff integrity failed: {integrity}"
    assert resumed_bible.verify_integrity() is True
    assert resumed_state.last_committed_chapter == 1
    assert resumed_state.state_version == committed.state.state_version

    # Q4 writing style prompt fragment is byte-for-byte identical across Gemini, Local, and GPT
    frag_gemini = build_writing_style_fragment(
        "Linh dị/quy tắc",
        pov=s1["bible"].fixed.pov,
        character_names=["Trần Minh Khang", "Nguyễn Thị Hoài An"],
        provider="gemini",
    )
    frag_local = build_writing_style_fragment(
        "Linh dị/quy tắc",
        pov=s1["bible"].fixed.pov,
        character_names=["Trần Minh Khang", "Nguyễn Thị Hoài An"],
        provider="local",
    )
    frag_gpt = build_writing_style_fragment(
        "Linh dị/quy tắc",
        pov=s1["bible"].fixed.pov,
        character_names=["Trần Minh Khang", "Nguyễn Thị Hoài An"],
        provider="gpt",
    )
    assert frag_gemini == frag_local == frag_gpt


def test_codex_script_export_b14_compatibility_with_calibrated_report() -> None:
    bible = build_clean_bible()
    outline = build_clean_outline(30)
    chapters = [
        {
            "id": f"ch-{p.ordinal:02d}",
            "ordinal": p.ordinal,
            "version": 1,
            "text": build_clean_vn_chapter_text(p.ordinal, required_events=p.events),
        }
        for p in outline.chapters
    ]
    story_payload = {
        "id": "q6-export-compat-001",
        "title": "Bảng Nội Quy Lúc Không Giờ Mười Lăm",
        "genre": "Linh dị/quy tắc",
        "trope": "",
        "duration": 30,
        "version": 1,
        "mode": "MOCK",
        "simulation": True,
        "approved": True,
        "stale_from": None,
        "bible": bible.model_dump(mode="json"),
        "chapters": chapters,
        "cost": {"cost_microusd": 0},
    }

    # Bridge Q5 CalibratedScoreReport -> Codex B14 quality_report.json format
    cal_report = aggregate_findings([], story_id=story_payload["id"])
    quality_report_payload = {
        "scores": cal_report.category_scores,
        "reviewer_scores": cal_report.category_scores,
        "total": cal_report.total_score,
        "passed": cal_report.passed,
        "state_valid": True,
        "issues": [f.to_codex_finding_dict() for f in cal_report.normalized_findings],
    }

    pkg = codex_script_export.build_b14_package(
        story=story_payload,
        outline=outline.model_dump(mode="json"),
        quality_report=quality_report_payload,
        model="offline-mock",
        require_approved=True,
    )
    verified = codex_script_export.verify_b14_package(pkg.zip_bytes, expected_chapters=7)
    assert verified["ok"] is True
    assert verified["score"] == 100
    assert verified["chapters"] == 7
    assert not any(
        f.lower().endswith(codex_script_export.FORBIDDEN_MEDIA_EXTENSIONS)
        for f in verified["files"]
    )
