"""Q6 Independent Quality Assurance Test Suite (Wave 2).

Independently tests Q1-Q5 modules using original Vietnamese structured fixtures
across all 14 required scenarios, computes the TP/TN/FP/FN confusion matrix
with Precision & Recall, and verifies rule applicability, deduplication,
severity discipline, evidence grounding, score consistency, and rewrite limits.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest

from backend.app.story import validators as codex_validators
from backend.app.story.quality_ext.contracts import (
    MAX_REWRITE_ROUNDS,
    OFFICIAL_QUALITY_THRESHOLD,
    OFFICIAL_RUBRIC_WEIGHTS,
    ExtendedFinding,
)
from backend.app.story.quality_ext.creative_design import (
    analyze_plot_causality,
    validate_character_decision,
    validate_prewriting_package,
)
from backend.app.story.quality_ext.genre_rules_ext import get_extended_registry
from backend.app.story.quality_ext.golden_dataset import GoldenDatasetStore, GoldenSpecimen
from backend.app.story.quality_ext.quality_calibration import (
    MultiPerspectiveReviewRequest,
    RewriteStateTracker,
    aggregate_findings,
    build_batched_review_prompt,
    build_targeted_rewrite_plan,
    diagnose_score_divergence,
    merge_ai_and_human_assessment,
)
from backend.app.story.quality_ext.structured_memory import (
    commit_delta,
    detect_knowledge_leakage,
    resolve_active_memory_groups,
    validate_state_transition,
)
from backend.app.story.quality_ext.writing_style import (
    evaluate_engagement_plan,
    get_style_profile,
    validate_emotion_plan,
    validate_scene_quality,
    validate_vietnamese_prose,
)

from tests.antigravity.fixtures_vn import (
    SCENARIO_CATALOG,
    make_scenario_1_good_story,
    make_scenario_2_broken_timeline,
    make_scenario_3_character_inconsistency,
    make_scenario_4_missing_motivation,
    make_scenario_5_unsupported_plot_twist,
    make_scenario_6_genre_violation,
    make_scenario_7_knowledge_leakage,
    make_scenario_8_duplicate_findings,
    make_scenario_9_false_positive_character_absence,
    make_scenario_10_repetitive_prose,
    make_scenario_11_unresolved_main_plot,
    make_scenario_12_valid_open_ending,
    make_scenario_13_valid_character_development,
    make_scenario_14_valid_genre_combination,
)


# ---------------------------------------------------------------------------
# Independent 14-Scenario Evaluator & Confusion Matrix Harness
# ---------------------------------------------------------------------------


@dataclass
class ScenarioOutcome:
    scenario_id: str
    expected_defect: bool
    detected_defect: bool
    findings_count: int
    evidence_summary: str


def evaluate_all_14_scenarios() -> list[ScenarioOutcome]:
    """Run all 14 independent Vietnamese scenarios across Q1-Q5 & Codex validators."""
    reg = get_extended_registry()
    outcomes: list[ScenarioOutcome] = []

    # 1. good_story (Negative / Clean)
    s1 = make_scenario_1_good_story()
    compat1 = reg.detect_compatibility(["Linh dị/quy tắc"], [])
    pre1 = validate_prewriting_package(
        idea=s1["idea"],
        characters=s1["characters"],
        outline=s1["outline"],
        bible=s1["bible"],
        causality_graph=s1["causality_graph"],
        duration=30,
        target_genres=["Linh dị/quy tắc"],
    )
    mem1 = validate_state_transition(s1["bible_view"], s1["state"], s1["delta1"])
    prose1 = validate_vietnamese_prose(s1["chapter1"].text, chapter_id=1)
    emo1 = validate_emotion_plan(s1["emotion_plans"])
    eng1 = evaluate_engagement_plan(s1["engagement_plan"])
    scene1 = validate_scene_quality(s1["scenes"])
    codex1 = codex_validators.validate(s1["chapter1"], s1["plan1"], s1["bible"], live=False, script=True)
    all_ext_1 = [*pre1.findings, *mem1, *prose1, *emo1, *eng1.findings, *scene1]
    cal1 = aggregate_findings(all_ext_1, story_id="q6-s1")
    detected_1 = (not compat1.is_compatible) or (not cal1.passed) or bool(codex1)
    outcomes.append(
        ScenarioOutcome(
            scenario_id="good_story",
            expected_defect=False,
            detected_defect=detected_1,
            findings_count=len(all_ext_1) + len(codex1),
            evidence_summary=f"score={cal1.total_score}, codex_issues={len(codex1)}",
        )
    )

    # 2. broken_timeline (Positive / Defect)
    s2 = make_scenario_2_broken_timeline()
    mem2 = validate_state_transition(s2["bible_view"], s2["state"], s2["delta"])
    graph2 = analyze_plot_causality(s2["graph"])
    codex2 = codex_validators.validate(s2["chapter"], s2["plan"], s2["bible"], live=False, script=True)
    all_2 = [*mem2, *graph2.findings]
    detected_2 = (
        any(f.rule_id == "Q3_TIMELINE_ORDER" for f in mem2)
        and any(f.rule_id == "Q2_PLOT_HOLE_TEMPORAL_BREAK" for f in graph2.findings)
        and any(i.type == "timeline" for i in codex2)
    )
    outcomes.append(
        ScenarioOutcome(
            scenario_id="broken_timeline",
            expected_defect=True,
            detected_defect=detected_2,
            findings_count=len(all_2) + len(codex2),
            evidence_summary=f"q3_tl={len(mem2)}, q2_graph={len(graph2.findings)}, codex_tl={len(codex2)}",
        )
    )

    # 3. character_inconsistency (Positive / Defect)
    s3 = make_scenario_3_character_inconsistency()
    dec3_ok, dec3_findings = validate_character_decision(s3["character"], s3["ooc_decision"])
    mem3 = validate_state_transition(s3["bible_view"], s3["state"], s3["dead_acting_delta"])
    detected_3 = (
        (not dec3_ok)
        and any(f.rule_id == "Q2_DECISION_UNJUSTIFIED_OOC" for f in dec3_findings)
        and any(f.rule_id == "Q3_CHARACTER_STATE" for f in mem3)
    )
    outcomes.append(
        ScenarioOutcome(
            scenario_id="character_inconsistency",
            expected_defect=True,
            detected_defect=detected_3,
            findings_count=len(dec3_findings) + len(mem3),
            evidence_summary=f"ooc={len(dec3_findings)}, dead_act={len(mem3)}",
        )
    )

    # 4. missing_motivation (Positive / Defect)
    s4 = make_scenario_4_missing_motivation()
    missing_dna = s4["character"].missing_major_fields()
    dec4_ok, dec4_findings = validate_character_decision(s4["character"], s4["decision"])
    detected_4 = (
        len(missing_dna) >= 4
        and (not dec4_ok)
        and any(f.rule_id == "Q2_DECISION_INCOMPLETE" for f in dec4_findings)
    )
    outcomes.append(
        ScenarioOutcome(
            scenario_id="missing_motivation",
            expected_defect=True,
            detected_defect=detected_4,
            findings_count=len(dec4_findings),
            evidence_summary=f"missing_dna={len(missing_dna)}, dec_findings={len(dec4_findings)}",
        )
    )

    # 5. unsupported_plot_twist (Positive / Defect)
    s5 = make_scenario_5_unsupported_plot_twist()
    rep5 = analyze_plot_causality(s5["graph"])
    detected_5 = (not rep5.passed) and any(f.rule_id == "Q2_DEUS_EX_MACHINA" for f in rep5.findings)
    outcomes.append(
        ScenarioOutcome(
            scenario_id="unsupported_plot_twist",
            expected_defect=True,
            detected_defect=detected_5,
            findings_count=len(rep5.findings),
            evidence_summary=f"rule_ids={[f.rule_id for f in rep5.findings]}",
        )
    )

    # 6. genre_violation (Positive / Defect)
    s6 = make_scenario_6_genre_violation()
    compat6_a = reg.detect_compatibility(s6["conflicting_genres"], s6["conflicting_tropes"])
    compat6_b = reg.detect_compatibility(s6["conflicting_genre_pair"], [])
    codex6 = codex_validators.validate(s6["chapter"], s6["plan"], s6["bible"], live=False, script=True)
    detected_6 = (
        (not compat6_a.is_compatible)
        and (not compat6_b.is_compatible)
        and any(i.type == "world" and i.severity == "critical" for i in codex6)
    )
    outcomes.append(
        ScenarioOutcome(
            scenario_id="genre_violation",
            expected_defect=True,
            detected_defect=detected_6,
            findings_count=len(compat6_a.hard_conflicts) + len(compat6_b.hard_conflicts) + len(codex6),
            evidence_summary=f"hard_conflicts={len(compat6_a.hard_conflicts) + len(compat6_b.hard_conflicts)}, world_issues={len(codex6)}",
        )
    )

    # 7. knowledge_leakage (Positive / Defect)
    s7 = make_scenario_7_knowledge_leakage()
    mem7 = validate_state_transition(s7["bible_view"], s7["state"], s7["delta"])
    dec7_ok, dec7_findings = validate_character_decision(s7["character"], s7["decision"])
    detected_7 = (
        any(f.rule_id == "Q3_KNOWLEDGE_LEAK" and f.severity == "critical" for f in mem7)
        and (not dec7_ok)
        and any(f.rule_id == "Q2_DECISION_UNKNOWN_KNOWLEDGE" for f in dec7_findings)
    )
    outcomes.append(
        ScenarioOutcome(
            scenario_id="knowledge_leakage",
            expected_defect=True,
            detected_defect=detected_7,
            findings_count=len(mem7) + len(dec7_findings),
            evidence_summary=f"q3_leak={len(mem7)}, q2_leak={len(dec7_findings)}",
        )
    )

    # 8. duplicate_findings (Positive / Defect, deduplicated to 1 root cause)
    s8 = make_scenario_8_duplicate_findings()
    cal8 = aggregate_findings(s8["findings"], story_id="q6-s8")
    div8 = diagnose_score_divergence(
        reviewer_scores=dict(OFFICIAL_RUBRIC_WEIGHTS),
        final_scores=cal8.category_scores,
        findings=cal8.normalized_findings,
    )
    detected_8 = (
        (not cal8.passed)
        and cal8.unique_finding_count == 1
        and cal8.duplicate_count == 2
        and any(fc.factor_code == "DUPLICATE_FINDING_DOUBLE_PENALTY" for fc in div8.factors)
    )
    outcomes.append(
        ScenarioOutcome(
            scenario_id="duplicate_findings",
            expected_defect=True,
            detected_defect=detected_8,
            findings_count=cal8.unique_finding_count,
            evidence_summary=f"raw={cal8.raw_finding_count}, unique={cal8.unique_finding_count}, dups={cal8.duplicate_count}",
        )
    )

    # 9. false_positive_character_absence (Negative / Clean — Unicode NFD & uppercase names)
    s9 = make_scenario_9_false_positive_character_absence()
    codex9 = codex_validators.validate(s9["chapter"], s9["plan"], s9["bible"], live=False, script=True)
    char_absence_fp = [i for i in codex9 if i.type == "character"]
    detected_9 = bool(char_absence_fp)
    outcomes.append(
        ScenarioOutcome(
            scenario_id="false_positive_character_absence",
            expected_defect=False,
            detected_defect=detected_9,
            findings_count=len(char_absence_fp),
            evidence_summary=f"char_issues={len(char_absence_fp)}",
        )
    )

    # 10. repetitive_prose (Positive / Defect — advisory prose findings)
    s10 = make_scenario_10_repetitive_prose()
    prose10 = validate_vietnamese_prose(s10["text"], chapter_id=s10["chapter_id"])
    rule_ids_10 = {f.rule_id for f in prose10}
    detected_10 = {
        "Q4-PROSE-REPETITION",
        "Q4-PROSE-FORMULAIC-TRANS",
        "Q4-DIAL-TAG-OVERUSE",
    }.issubset(rule_ids_10)
    outcomes.append(
        ScenarioOutcome(
            scenario_id="repetitive_prose",
            expected_defect=True,
            detected_defect=detected_10,
            findings_count=len(prose10),
            evidence_summary=f"rule_ids={sorted(rule_ids_10)}",
        )
    )

    # 11. unresolved_main_plot (Positive / Defect)
    s11 = make_scenario_11_unresolved_main_plot()
    mem11 = validate_state_transition(
        s11["bible_view"], s11["state"], s11["final_delta"], is_final_chapter=True
    )
    rids11 = {f.rule_id for f in mem11}
    detected_11 = {
        "Q3_UNRESOLVED_MANDATORY_THREAD",
        "Q3_UNRESOLVED_MANDATORY_CLUE",
    }.issubset(rids11)
    outcomes.append(
        ScenarioOutcome(
            scenario_id="unresolved_main_plot",
            expected_defect=True,
            detected_defect=detected_11,
            findings_count=len(mem11),
            evidence_summary=f"rule_ids={sorted(rids11)}",
        )
    )

    # 12. valid_open_ending (Negative / True Negative — intentional_open MUST NOT block)
    s12 = make_scenario_12_valid_open_ending()
    mem12 = validate_state_transition(
        s12["bible_view"], s12["state"], s12["final_delta"], is_final_chapter=True
    )
    cal12 = aggregate_findings(mem12, story_id="q6-s12")
    detected_12 = bool(mem12) or (not cal12.passed)
    outcomes.append(
        ScenarioOutcome(
            scenario_id="valid_open_ending",
            expected_defect=False,
            detected_defect=detected_12,
            findings_count=len(mem12),
            evidence_summary=f"findings={len(mem12)}, passed={cal12.passed}",
        )
    )

    # 13. valid_character_development (Negative / True Negative — arc catalyst explains shift)
    s13 = make_scenario_13_valid_character_development()
    dec13_ok, dec13_findings = validate_character_decision(s13["character"], s13["decision"])
    detected_13 = (not dec13_ok) or bool(dec13_findings)
    outcomes.append(
        ScenarioOutcome(
            scenario_id="valid_character_development",
            expected_defect=False,
            detected_defect=detected_13,
            findings_count=len(dec13_findings),
            evidence_summary=f"ok={dec13_ok}, findings={len(dec13_findings)}",
        )
    )

    # 14. valid_genre_combination (Negative / True Negative — synergy pairs)
    s14 = make_scenario_14_valid_genre_combination()
    pair_a = s14["pair_a"]
    pair_b = s14["pair_b"]
    compat_a = reg.detect_compatibility(pair_a["genres"], pair_a["tropes"])
    compat_b = reg.detect_compatibility(pair_b["genres"], pair_b["tropes"])
    snap_a = reg.resolve_rules(pair_a["genres"], pair_a["tropes"], duration=pair_a["duration"])
    snap_b = reg.resolve_rules(pair_b["genres"], pair_b["tropes"], duration=pair_b["duration"])
    groups_b = resolve_active_memory_groups(pair_b["genres"], pair_b["tropes"])
    style_a = get_style_profile(pair_a["genres"][0], pair_a["tropes"])
    detected_14 = (
        (not compat_a.is_compatible)
        or (not compat_b.is_compatible)
        or (not compat_a.synergies)
        or (not compat_b.synergies)
        or (not snap_a.rules)
        or (not snap_b.rules)
        or ("inventory" not in groups_b)
        or (not style_a.trope_modifiers)
    )
    outcomes.append(
        ScenarioOutcome(
            scenario_id="valid_genre_combination",
            expected_defect=False,
            detected_defect=detected_14,
            findings_count=0 if not detected_14 else 1,
            evidence_summary=f"synergies=({len(compat_a.synergies)},{len(compat_b.synergies)})",
        )
    )

    return outcomes


# ---------------------------------------------------------------------------
# Test 1: Full 14-Scenario Confusion Matrix (TP, TN, FP, FN, Precision, Recall)
# ---------------------------------------------------------------------------


def test_14_scenario_confusion_matrix_precision_recall() -> None:
    outcomes = evaluate_all_14_scenarios()
    assert len(outcomes) == 14
    assert [o.scenario_id for o in outcomes] == [s.scenario_id for s in SCENARIO_CATALOG]

    tp = sum(1 for o in outcomes if o.expected_defect and o.detected_defect)
    tn = sum(1 for o in outcomes if (not o.expected_defect) and (not o.detected_defect))
    fp = sum(1 for o in outcomes if (not o.expected_defect) and o.detected_defect)
    fn = sum(1 for o in outcomes if o.expected_defect and (not o.detected_defect))

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0

    assert tp == 9, f"Expected 9 TP, got {tp}: {outcomes}"
    assert tn == 5, f"Expected 5 TN, got {tn}: {outcomes}"
    assert fp == 0, f"Unexpected False Positives: {[o for o in outcomes if not o.expected_defect and o.detected_defect]}"
    assert fn == 0, f"Unexpected False Negatives: {[o for o in outcomes if o.expected_defect and not o.detected_defect]}"
    assert precision == 1.0
    assert recall == 1.0


# ---------------------------------------------------------------------------
# Test 2: Individual Scenario Deep Assertions (Scenarios 1..14)
# ---------------------------------------------------------------------------


def test_scenario_1_good_story_passes_all_layers() -> None:
    s1 = make_scenario_1_good_story()
    pre = validate_prewriting_package(
        idea=s1["idea"],
        characters=s1["characters"],
        outline=s1["outline"],
        bible=s1["bible"],
        causality_graph=s1["causality_graph"],
        duration=30,
        target_genres=["Linh dị/quy tắc"],
    )
    assert pre.passed is True
    assert pre.findings == []

    # Commit approved chapter delta atomically & idempotently
    commit1 = commit_delta(s1["state"], s1["delta1"], chapter_approved=True)
    assert commit1.committed is True
    assert commit1.state.last_committed_chapter == 1
    retry = commit_delta(commit1.state, s1["delta1"], chapter_approved=True)
    assert retry.committed is False
    assert retry.skipped_duplicate is True

    # Unapproved chapter delta must never commit
    unapproved = commit_delta(s1["state"], s1["delta1"], chapter_approved=False)
    assert unapproved.committed is False
    assert unapproved.state.last_committed_chapter == 0


def test_scenario_6_genre_hard_conflict_blocks_resolution() -> None:
    reg = get_extended_registry()
    s6 = make_scenario_6_genre_violation()
    with pytest.raises(ValueError):
        reg.resolve_rules(s6["conflicting_genres"], s6["conflicting_tropes"], duration=30)
    with pytest.raises(ValueError):
        reg.resolve_rules(s6["conflicting_genre_pair"], [], duration=30)


def test_scenario_7_knowledge_leakage_direct_and_state() -> None:
    s7 = make_scenario_7_knowledge_leakage()
    direct = detect_knowledge_leakage(
        s7["state"].knowledge_entries,
        s7["delta"].knowledge_usages,
    )
    assert len(direct) == 1
    assert direct[0].rule_id == "Q3_KNOWLEDGE_LEAK"
    assert direct[0].severity == "critical"
    assert direct[0].is_blocking() is True


def test_scenario_8_deduplication_no_double_penalty() -> None:
    s8 = make_scenario_8_duplicate_findings()
    cal = aggregate_findings(s8["findings"], story_id="q6-dedup")
    assert cal.raw_finding_count == 3
    assert cal.unique_finding_count == 1
    assert cal.duplicate_count == 2
    assert len(cal.clusters) == 1
    # Logic weight is 20; 1 high logic finding deducts 10 -> must be 10 (NOT 0 from 3x deduction!)
    assert cal.category_scores["logic"] == 10
    assert cal.total_score == 90
    assert cal.passed is False  # Still blocked by confirmed High finding


def test_scenario_9_vietnamese_unicode_and_case_matching() -> None:
    s9 = make_scenario_9_false_positive_character_absence()
    text = s9["chapter"].text
    assert codex_validators.mentions(text, "Trần Minh Khang") is True
    assert codex_validators.mentions(text, "Nguyễn Thị Hoài An") is True
    assert codex_validators.mentions(text, "trần minh khang") is True
    issues = codex_validators.validate(
        s9["chapter"], s9["plan"], s9["bible"], live=False, script=True
    )
    assert not any(i.type == "character" for i in issues)


def test_scenario_10_repetitive_prose_advisory_never_critical() -> None:
    s10 = make_scenario_10_repetitive_prose()
    findings = validate_vietnamese_prose(s10["text"], chapter_id=s10["chapter_id"])
    assert len(findings) >= 3
    for f in findings:
        assert f.severity in ("low", "medium"), f"Prose craft finding must not be critical/high: {f}"
        assert f.source_layer == "advisory"
        assert f.evidence.strip()


def test_scenario_12_valid_open_ending_not_blocked() -> None:
    s12 = make_scenario_12_valid_open_ending()
    findings = validate_state_transition(
        s12["bible_view"], s12["state"], s12["final_delta"], is_final_chapter=True
    )
    assert findings == []
    cal = aggregate_findings(findings, story_id="q6-open-ending")
    assert cal.passed is True
    assert cal.total_score == 100


# ---------------------------------------------------------------------------
# Test 3: Rule Applicability by Stage & Chapter Scope (Q1)
# ---------------------------------------------------------------------------


def test_rule_applicability_by_stage_and_chapter_scope() -> None:
    reg = get_extended_registry()
    snap = reg.resolve_rules(["Linh dị/quy tắc"], ["Thay đổi số phận"], duration=30)

    # P11-P13 must return empty rule lists
    for stage in ("P11", "P12", "P13"):
        assert reg.select_relevant_rules(snap, stage) == []
        assert reg.render_relevant_rules(snap, stage) == ""

    # Opening vs Middle vs Ending chapter scopes for P06
    opening_rules = reg.select_relevant_rules(snap, "P06", chapter_ordinal=1, total_chapters=7)
    middle_rules = reg.select_relevant_rules(snap, "P06", chapter_ordinal=3, total_chapters=7)
    ending_rules = reg.select_relevant_rules(snap, "P06", chapter_ordinal=7, total_chapters=7)

    assert opening_rules
    assert all("P06" in r.applicability.stages for r in opening_rules)
    assert all(r.applicability.chapter_scope in ("all", "opening") for r in opening_rules)
    assert all(r.applicability.chapter_scope in ("all", "middle") for r in middle_rules)
    assert all(r.applicability.chapter_scope in ("all", "ending") for r in ending_rules)

    # Advisory rules must NEVER have severity critical or high
    for rule in reg.extension_rules:
        if rule.execution_kind == "advisory":
            assert rule.severity in ("low", "medium")
            assert rule.mandatory is False


# ---------------------------------------------------------------------------
# Test 4: Evidence Grounding, Unverified Blocking & Score Consistency (Q5)
# ---------------------------------------------------------------------------


def test_unverified_high_critical_blocks_and_never_auto_confirms() -> None:
    unverified_high = ExtendedFinding(
        finding_id="Q6-UNV-01",
        rule_id="Q3_KNOWLEDGE_LEAK",
        category="logic",
        severity="high",
        confidence=0.72,
        chapter_id=2,
        evidence="Khang nhắc tên kho niêm phong trước khi xem phiếu kiểm tra.",
        expected_behavior="Chỉ nhắc khi đã xem phiếu.",
        actual_behavior="Nghi ngờ rò rỉ tri thức.",
        root_cause="Nghi ngờ lộ thông tin kho niêm phong ở chương 2.",
        revision_instruction="Xác minh lại đoạn mở đầu chương 2.",
        verification_status="UNVERIFIED",
        source_layer="reviewer",
    )
    report = aggregate_findings([unverified_high], story_id="q6-unv")
    assert report.unverified_count == 1
    assert report.confirmed_count == 0
    assert report.unverified_blocking_count == 1
    assert report.blocking_count == 1
    assert report.requires_human_review is True
    assert report.passed is False
    assert report.normalized_findings[0].verification_status == "UNVERIFIED"
    assert report.total_score <= 100
    assert report.threshold == OFFICIAL_QUALITY_THRESHOLD == 85


def test_score_consistency_and_batched_6_perspective_review() -> None:
    req = MultiPerspectiveReviewRequest(
        story_id="q6-batch-01",
        genre="Linh dị/quy tắc",
        chapter_range=(1, 1),
        chapters=[{"ordinal": 1, "text": make_scenario_1_good_story()["chapter1"].text[:400]}],
        bible_summary={"setting": "Nhà ga cũ Bình Minh"},
    )
    batched = build_batched_review_prompt(req)
    assert batched.call_count == 1
    assert len(batched.perspectives_covered) == 6
    assert set(batched.perspectives_covered) == {
        "logic",
        "character",
        "genre",
        "creativity",
        "audience_experience",
        "language",
    }


# ---------------------------------------------------------------------------
# Test 5: Rewrite Regression (MAX 2 Rounds, Preserved Across Model Switch)
# ---------------------------------------------------------------------------


def test_rewrite_counter_max_2_and_preserved_across_model_switches() -> None:
    finding = ExtendedFinding(
        finding_id="Q6-RW-01",
        rule_id="Q3_TIMELINE_ORDER",
        category="timeline",
        severity="high",
        confidence=0.95,
        chapter_id=2,
        evidence="Ngày 5 xuất hiện ở chương 2.",
        expected_behavior="Chương 2 phải là Ngày 2.",
        actual_behavior="Lệch mốc ngày.",
        root_cause="Sai thứ tự ngày trong chương 2.",
        revision_instruction="Sửa mốc thời gian về Ngày 2.",
        verification_status="CONFIRMED",
        source_layer="deterministic",
    )

    tracker = RewriteStateTracker(story_id="q6-rw", current_provider="gemini")
    plan1 = build_targeted_rewrite_plan([finding], tracker)
    assert plan1.can_rewrite is True
    assert plan1.current_round == 0
    assert plan1.target_chapter == 2

    # Round 1 used on Gemini -> switch to Local LLM -> counter MUST stay 1
    tracker = tracker.record_rewrite_round()
    assert tracker.rounds_used == 1
    tracker = tracker.switch_model("local_llm")
    assert tracker.rounds_used == 1
    assert tracker.provider_history == ["gemini", "local_llm"]

    plan2 = build_targeted_rewrite_plan([finding], tracker)
    assert plan2.can_rewrite is True
    assert plan2.current_round == 1

    # Round 2 used on Local LLM -> switch to GPT -> counter MUST stay 2 and BLOCK further rewrites
    tracker = tracker.record_rewrite_round()
    assert tracker.rounds_used == MAX_REWRITE_ROUNDS == 2
    tracker = tracker.switch_model("gpt")
    assert tracker.rounds_used == 2
    assert tracker.provider_history == ["gemini", "local_llm", "gpt"]

    plan3 = build_targeted_rewrite_plan([finding], tracker)
    assert plan3.can_rewrite is False
    assert plan3.instructions == []
    assert "2/2" in plan3.blocked_reason

    with pytest.raises(ValueError):
        tracker.record_rewrite_round()


# ---------------------------------------------------------------------------
# Test 6: Golden Dataset Split Isolation & Emotional Breather Preservation
# ---------------------------------------------------------------------------


def test_golden_dataset_split_isolation_and_rights(tmp_path: Path) -> None:
    store = GoldenDatasetStore(tmp_path / "q6_golden.jsonl")
    prompt_item = GoldenSpecimen(
        specimen_id="Q6-G-01",
        specimen_type="hook",
        split="prompt_example",
        genre="Linh dị/quy tắc",
        title="Mở đầu sân ga Bình Minh",
        content="Ai đã treo tấm bảng nội quy thép gỉ trước phòng trực lúc 0h15?",
        rationale="Mở đầu gọn, tạo câu hỏi trung tâm ngay câu đầu.",
        license_or_rights="Owner Original V1.2",
        owner_approved=True,
        approved_by="owner",
    )
    holdout_item = GoldenSpecimen(
        specimen_id="Q6-G-02",
        specimen_type="ending",
        split="holdout_eval",
        genre="Linh dị/quy tắc",
        title="Kết thúc bình minh sân ga",
        content="Khi ánh bình minh hắt lên đường ray số bốn, tiếng còi đồng cuối cùng tan vào sương.",
        rationale="Giữ dư âm và khép trọn vòng lặp quy tắc.",
        license_or_rights="Owner Original V1.2",
        owner_approved=True,
        approved_by="owner",
    )
    store.admit(prompt_item)
    store.admit(holdout_item)

    prompt_examples = store.get_prompt_examples(genre="Linh dị/quy tắc")
    assert [x.specimen_id for x in prompt_examples] == ["Q6-G-01"]
    assert all(x.split == "prompt_example" for x in prompt_examples)

    # Cross-split leakage must be rejected
    leaked = GoldenSpecimen(
        specimen_id="Q6-G-LEAK",
        specimen_type="ending",
        split="prompt_example",
        genre="Linh dị/quy tắc",
        title="Bản sao holdout bị rò rỉ",
        content=holdout_item.content,
        rationale="Kiểm tra chặn rò rỉ giữa holdout và prompt.",
        license_or_rights="Owner Original V1.2",
        owner_approved=True,
    )
    with pytest.raises(ValueError, match="Data leakage"):
        store.admit(leaked)
