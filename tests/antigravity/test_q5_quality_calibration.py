"""Offline unit tests for Q5 Quality Calibration & Golden Dataset Infrastructure."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.app.story.quality_ext.contracts import (
    ExtendedFinding,
    MAX_REWRITE_ROUNDS,
    OFFICIAL_QUALITY_THRESHOLD,
    OFFICIAL_RUBRIC_WEIGHTS,
)
from backend.app.story.quality_ext.golden_dataset import (
    GoldenDatasetStore,
    GoldenSpecimen,
)
from backend.app.story.quality_ext.quality_calibration import (
    GenreRubricExtension,
    HumanFeedbackRecord,
    MultiPerspectiveReviewRequest,
    REVIEW_PERSPECTIVES,
    RewriteStateTracker,
    aggregate_findings,
    build_batched_review_prompt,
    build_targeted_rewrite_plan,
    diagnose_score_divergence,
    get_genre_rubric_subcriteria,
    merge_ai_and_human_assessment,
)


# ---------------------------------------------------------------------------
# 1. Quality Rubric Extension invariants
# ---------------------------------------------------------------------------


def test_rubric_extension_preserves_official_100_weights_for_genres() -> None:
    for genre in ("Linh dị/quy tắc", "Trọng sinh", "Mạt thế", "Thể loại mới"):
        ext = get_genre_rubric_subcriteria(genre)
        assert ext.official_weights == OFFICIAL_RUBRIC_WEIGHTS
        assert sum(ext.official_weights.values()) == 100
        assert set(ext.subcriteria.keys()).issubset(set(OFFICIAL_RUBRIC_WEIGHTS.keys()))
        assert len(ext.subcriteria) >= 1


def test_rubric_extension_rejects_modified_weights_or_overflow() -> None:
    tampered = dict(OFFICIAL_RUBRIC_WEIGHTS)
    tampered["logic"] = 25  # total = 105 > 100
    with pytest.raises(ValidationError):
        GenreRubricExtension(genre="Linh dị/quy tắc", official_weights=tampered)

    rebalanced = dict(OFFICIAL_RUBRIC_WEIGHTS)
    rebalanced["logic"] = 25
    rebalanced["hook"] = 10  # total = 100, still illegal because official weights changed
    with pytest.raises(ValidationError):
        GenreRubricExtension(genre="Linh dị/quy tắc", official_weights=rebalanced)


# ---------------------------------------------------------------------------
# 2. Finding Aggregation & Deduplication (No double-penalty)
# ---------------------------------------------------------------------------


def test_deduplication_never_double_penalizes_same_root_cause() -> None:
    # Mirrors Gốm Vong Sinh 2-5 & 2-7 (same chapter + root cause)
    f1 = ExtendedFinding(
        finding_id="2-5",
        rule_id="U05",
        category="logic",
        severity="critical",
        confidence=0.8,
        chapter_id=2,
        evidence="Nhân vật sững sờ khi gặp linh hồn.",
        root_cause="phan_ung_nhan_vat_chuong_2",
        verification_status="CONFIRMED",
    )
    f2 = ExtendedFinding(
        finding_id="2-7",
        rule_id="U05",
        category="logic",
        severity="critical",
        confidence=0.7,
        chapter_id=2,
        evidence="Nhân vật sững sờ khi gặp linh hồn lần nữa.",
        root_cause="phan_ung_nhan_vat_chuong_2",
        verification_status="CONFIRMED",
    )

    single_report = aggregate_findings([f1], story_id="s-dedup")
    dup_report = aggregate_findings([f1, f2], story_id="s-dedup")

    assert dup_report.raw_finding_count == 2
    assert dup_report.unique_finding_count == 1
    assert dup_report.duplicate_count == 1
    # Exact same deduction as 1 finding: logic 20 -> 10 (NOT 0!)
    assert dup_report.category_scores["logic"] == single_report.category_scores["logic"] == 10
    assert dup_report.total_score == single_report.total_score == 90
    assert dup_report.blocking_count == 1
    assert dup_report.passed is False


def test_deduplication_by_overlapping_evidence_and_rule() -> None:
    f1 = ExtendedFinding(
        finding_id="6-31",
        rule_id="U20",
        category="pacing",
        severity="high",
        chapter_id=6,
        evidence="Hai lượt giải thích gần như trùng lặp ý về việc giải tỏa cảm xúc tiêu cực.",
        verification_status="CONFIRMED",
    )
    f2 = ExtendedFinding(
        finding_id="6-35",
        rule_id="U20",
        category="pacing",
        severity="low",
        chapter_id=6,
        evidence="Hai lượt giải thích gần như trùng lặp ý về việc giải tỏa cảm xúc tiêu cực trong thoại.",
        verification_status="CONFIRMED",
    )

    report = aggregate_findings([f1, f2], story_id="s-overlap")
    assert report.unique_finding_count == 1
    assert report.duplicate_count == 1
    assert report.clusters[0].primary_finding_id == "6-31"


def test_unverified_high_or_critical_never_auto_confirmed_and_still_blocks() -> None:
    unverified_high = ExtendedFinding(
        finding_id="4-18",
        rule_id="U14",
        category="emotion",
        severity="high",
        confidence=0.45,
        chapter_id=4,
        evidence="Chuyển biến tâm lý cần đọc duyệt lại.",
        root_cause="tam_ly_chua_xac_minh",
        verification_status="UNVERIFIED",
    )

    report = aggregate_findings([unverified_high], story_id="s-unverified")

    # Even though total_score = 95 >= 85, UNVERIFIED High MUST block and require review
    assert report.total_score == 95
    assert report.confirmed_count == 0
    assert report.unverified_count == 1
    assert report.unverified_blocking_count == 1
    assert report.blocking_count == 1
    assert report.requires_human_review is True
    assert report.passed is False
    assert all(f.verification_status == "UNVERIFIED" for f in report.normalized_findings)


def test_aggregate_never_inflates_above_reviewer_scores() -> None:
    reviewer_scores = {
        "hook": 10,
        "logic": 15,
        "character": 8,
        "pacing": 12,
        "originality": 12,
        "emotion": 8,
        "audio_prose": 8,
        "ending": 4,
    }  # sum = 77 < 85
    report = aggregate_findings([], story_id="s-no-inflate", reviewer_scores=reviewer_scores)
    assert report.total_score == 77
    assert report.total_score < OFFICIAL_QUALITY_THRESHOLD
    assert report.passed is False


# ---------------------------------------------------------------------------
# 3. Score Calibration Diagnostics (P09=100 vs Final QC=67)
# ---------------------------------------------------------------------------


def test_diagnose_score_divergence_p09_100_vs_final_qc_67() -> None:
    p09_scores = dict(OFFICIAL_RUBRIC_WEIGHTS)  # 100/100
    final_qc_scores = {
        "hook": 15,
        "logic": 0,
        "character": 0,
        "pacing": 15,
        "originality": 15,
        "emotion": 10,
        "audio_prose": 7,
        "ending": 5,
    }  # 67/100

    sample_findings = [
        ExtendedFinding(
            finding_id="2-5",
            rule_id="U05",
            category="logic",
            severity="critical",
            chapter_id=2,
            evidence="Phản ứng nhân vật",
            root_cause="ch2_reaction",
            verification_status="FALSE_POSITIVE",
        ),
        ExtendedFinding(
            finding_id="2-7",
            rule_id="U05",
            category="logic",
            severity="critical",
            chapter_id=2,
            evidence="Phản ứng nhân vật trùng",
            root_cause="ch2_reaction",
            verification_status="DUPLICATE",
        ),
        ExtendedFinding(
            finding_id="6-36",
            rule_id="C01",
            category="character",
            severity="high",
            chapter_id=6,
            evidence="Lão Phó Thôn",
            root_cause="case_sensitive_name",
            verification_status="FALSE_POSITIVE",
        ),
        ExtendedFinding(
            finding_id="4-23",
            rule_id="U19",
            category="punctuation",
            severity="low",
            chapter_id=4,
            evidence="...hủy diệt.”",
            root_cause="punctuation_inside_quote",
            verification_status="FALSE_POSITIVE",
        ),
        ExtendedFinding(
            finding_id="2-10",
            rule_id="A04",
            category="logic",  # mis-bucketed into logic
            severity="low",
            chapter_id=2,
            evidence="Lặp lời dẫn đáp",
            actual_behavior="repetitive_phrasing",
            verification_status="CONFIRMED",
        ),
        ExtendedFinding(
            finding_id="1-45",
            rule_id="U12",
            category="logic",
            severity="high",
            chapter_id=1,
            evidence="",
            verification_status="UNVERIFIED",
        ),
    ]

    diag = diagnose_score_divergence(p09_scores, final_qc_scores, sample_findings)
    factor_codes = {f.factor_code for f in diag.factors}

    assert diag.reviewer_total == 100
    assert diag.final_qc_total == 67
    assert diag.score_gap == 33
    assert diag.category_gaps["logic"] == 20
    assert diag.category_gaps["character"] == 10
    assert diag.category_gaps["audio_prose"] == 3
    assert "REVIEWER_OVERSCORING" in factor_codes
    assert "DUPLICATE_FINDING_DOUBLE_PENALTY" in factor_codes
    assert "FALSE_POSITIVE_PENALTY" in factor_codes
    assert "SEVERITY_OR_CATEGORY_MISMATCH" in factor_codes
    assert "UNGROUNDED_OR_UNVERIFIED_EVIDENCE" in factor_codes


# ---------------------------------------------------------------------------
# 4. Multi-Perspective Review Contract (Single Batched Request)
# ---------------------------------------------------------------------------


def test_batched_review_prompt_covers_all_6_perspectives_in_one_call() -> None:
    req = MultiPerspectiveReviewRequest(
        story_id="s-batch",
        genre="Linh dị/quy tắc",
        chapter_range=(1, 2),
        chapters=[
            {"ordinal": 1, "text": "Chương 1 giả lập kiểm thử offline."},
            {"ordinal": 2, "text": "Chương 2 giả lập kiểm thử offline."},
        ],
        bible_summary={"pov": "ngôi thứ nhất", "world_rules": ["Không phá quy tắc đêm."]},
    )
    batched = build_batched_review_prompt(req)

    assert batched.call_count == 1
    assert tuple(batched.perspectives_covered) == REVIEW_PERSPECTIVES
    for perspective in REVIEW_PERSPECTIVES:
        assert perspective in batched.user_prompt
    assert set(batched.expected_json_schema["properties"]["perspectives"]["required"]) == set(
        REVIEW_PERSPECTIVES
    )


def test_batched_review_rejects_split_calls_or_missing_perspectives() -> None:
    with pytest.raises(ValidationError):
        MultiPerspectiveReviewRequest(
            story_id="s-bad",
            genre="Linh dị/quy tắc",
            chapters=[{"ordinal": 1, "text": "Test"}],
            single_call_only=False,
        )

    with pytest.raises(ValidationError):
        MultiPerspectiveReviewRequest(
            story_id="s-bad-2",
            genre="Linh dị/quy tắc",
            chapters=[{"ordinal": 1, "text": "Test"}],
            perspectives=["logic", "character"],  # missing 4 perspectives
        )


# ---------------------------------------------------------------------------
# 5. Targeted Rewrite Plan + MAX_REWRITE_ROUNDS=2 + No Counter Reset on Switch
# ---------------------------------------------------------------------------


def test_targeted_rewrite_plan_and_counter_preservation_across_model_switches() -> None:
    findings = [
        ExtendedFinding(
            finding_id="6-32",
            rule_id="U08",
            category="logic",
            severity="critical",
            chapter_id=6,
            evidence="Tiết lộ thân thế quá đột ngột.",
            revision_instruction="Gieo dấu hiệu huyết thống trước khi mở thư.",
            related_findings=["3-15"],
            verification_status="CONFIRMED",
        ),
        ExtendedFinding(
            finding_id="6-31",
            rule_id="U20",
            category="pacing",
            severity="high",
            chapter_id=6,
            evidence="Lặp giải thích.",
            revision_instruction="Lược lượt giải thích trùng.",
            verification_status="CONFIRMED",
        ),
        ExtendedFinding(
            finding_id="3-14",
            rule_id="C02",
            category="audio_prose",
            severity="high",
            chapter_id=3,
            evidence="Đổi ngôi kể ngoài thoại.",
            revision_instruction="Thống nhất ngôi thứ nhất ngoài thoại.",
            verification_status="CONFIRMED",
        ),
        ExtendedFinding(
            finding_id="6-36",
            rule_id="C01",
            category="character",
            severity="high",
            chapter_id=6,
            evidence="Lão Phó Thôn",
            verification_status="FALSE_POSITIVE",
        ),
    ]

    tracker = RewriteStateTracker(story_id="s-rw", current_provider="local_llm")
    plan1 = build_targeted_rewrite_plan(
        findings,
        tracker,
        chapter_preserve_map={6: ["Giữ nguyên phát hiện bức thư cổ trong xưởng."]},
        chapter_dependencies_map={6: ["chapter-5-climax", "chapter-7-ending"]},
    )

    assert plan1.can_rewrite is True
    assert plan1.target_chapter == 6
    assert len(plan1.instructions) == 2  # FALSE_POSITIVE 6-36 excluded
    inst0 = plan1.instructions[0]
    assert inst0.finding_id == "6-32"
    assert inst0.rule_id == "U08"
    assert inst0.affected_chapter == 6
    assert inst0.evidence == "Tiết lộ thân thế quá đột ngột."
    assert inst0.expected_correction == "Gieo dấu hiệu huyết thống trước khi mở thư."
    assert "Giữ nguyên phát hiện bức thư cổ trong xưởng." in inst0.content_to_preserve
    assert "3-15" in inst0.related_dependencies
    assert "chapter-7-ending" in inst0.related_dependencies

    # Round 1 completed on local_llm, then switch to gemini_account -> counter MUST NOT reset!
    tracker = tracker.record_rewrite_round()
    assert tracker.rounds_used == 1
    tracker = tracker.switch_model("gemini_account")
    assert tracker.rounds_used == 1
    assert tracker.current_provider == "gemini_account"
    assert tracker.provider_history == ["local_llm", "gemini_account"]

    # Round 2 completed on gemini_account, then switch to gpt_account -> still capped at 2!
    tracker = tracker.record_rewrite_round()
    assert tracker.rounds_used == MAX_REWRITE_ROUNDS == 2
    tracker = tracker.switch_model("gpt_account")
    assert tracker.rounds_used == 2
    assert tracker.provider_history == ["local_llm", "gemini_account", "gpt_account"]

    plan_blocked = build_targeted_rewrite_plan(findings, tracker)
    assert plan_blocked.can_rewrite is False
    assert plan_blocked.instructions == []
    assert "2/2" in plan_blocked.blocked_reason

    with pytest.raises(ValueError):
        tracker.record_rewrite_round()


# ---------------------------------------------------------------------------
# 6. Human Feedback Specification (Strict Separation, No Auto-Approve)
# ---------------------------------------------------------------------------


def test_human_feedback_separation_and_no_auto_approve() -> None:
    passing_ai = aggregate_findings([], story_id="s-hf")
    assert passing_ai.passed is True
    assert passing_ai.total_score == 100

    # No human feedback -> NEVER auto-approved
    pending = merge_ai_and_human_assessment(passing_ai, None)
    assert pending.ai_score == 100
    assert pending.human_score is None
    assert pending.auto_approved is False
    assert pending.export_eligible is False
    assert pending.final_status == "PENDING_HUMAN_REVIEW"

    # Human approves with score >= 85 -> export eligible, scores kept separate
    fb_approve = HumanFeedbackRecord(
        story_id="s-hf",
        reviewer_id="owner-01",
        human_score=91,
        strengths=["Nhịp mở đầu tốt"],
        weaknesses=["Có thể gọn hơn ở chương 2"],
        genre_specific_feedback={"linh_di": "Quy tắc rõ ràng"},
        revision_notes="Đạt chuẩn xuất bản thử nghiệm.",
        preferred_writing_style="Ngắn gọn, giàu hình ảnh",
        decision="approve",
    )
    approved = merge_ai_and_human_assessment(passing_ai, fb_approve)
    assert approved.ai_score == 100
    assert approved.human_score == 91
    assert approved.score_delta == -9
    assert approved.auto_approved is False
    assert approved.export_eligible is True
    assert approved.final_status == "APPROVED_BY_HUMAN"

    # Failing AI gate CANNOT be bypassed by human approve
    failing_ai = aggregate_findings(
        [
            ExtendedFinding(
                finding_id="1-0",
                rule_id="U04",
                category="logic",
                severity="critical",
                chapter_id=1,
                evidence="Lỗi logic lớn",
                verification_status="CONFIRMED",
            )
        ],
        story_id="s-hf-fail",
    )
    fb_override = fb_approve.model_copy(update={"story_id": "s-hf-fail"})
    blocked = merge_ai_and_human_assessment(failing_ai, fb_override)
    assert blocked.ai_passed is False
    assert blocked.export_eligible is False
    assert blocked.final_status == "BLOCKED_BY_AI_GATE"
    assert blocked.auto_approved is False


# ---------------------------------------------------------------------------
# 7. Golden Dataset Infrastructure (Prompt/Holdout Isolation & Rights Check)
# ---------------------------------------------------------------------------


def test_golden_dataset_split_isolation_persistence_and_rights_enforcement(
    tmp_path: Path,
) -> None:
    store_path = tmp_path / "golden_specimens.jsonl"
    store = GoldenDatasetStore(store_path)

    specimen_types = (
        "golden_story",
        "hook",
        "plot_twist",
        "dialogue",
        "ending",
        "negative_example",
    )
    for idx, stype in enumerate(specimen_types):
        store.admit(
            GoldenSpecimen(
                specimen_id=f"prompt-{idx}",
                specimen_type=stype,
                split="prompt_example",
                genre="Linh dị/quy tắc",
                title=f"Mẫu prompt {stype}",
                content=f"Nội dung mẫu hợp lệ cho {stype} số {idx}.",
                rationale="Minh họa cấu trúc tốt.",
                quality_tags=[stype],
                license_or_rights="Owner-Authored Internal License v1",
                owner_approved=True,
                approved_by="owner",
            )
        )

    holdout_item = GoldenSpecimen(
        specimen_id="holdout-001",
        specimen_type="hook",
        split="holdout_eval",
        genre="Linh dị/quy tắc",
        title="Mẫu holdout eval",
        content="Nội dung bí mật chỉ dùng đánh giá offline, cấm đưa vào prompt.",
        rationale="Kiểm thử đánh giá độc lập.",
        license_or_rights="Owner-Authored Internal License v1",
        owner_approved=True,
        approved_by="owner",
    )
    store.admit(holdout_item)

    # Reload from disk and verify strict isolation
    reloaded = GoldenDatasetStore(store_path)
    prompt_examples = reloaded.get_prompt_examples(genre="Linh dị/quy tắc", limit=20)
    holdout_examples = reloaded.get_holdout_eval_set(genre="Linh dị/quy tắc")

    assert len(prompt_examples) == 6
    assert all(item.split == "prompt_example" for item in prompt_examples)
    assert all(item.specimen_id != "holdout-001" for item in prompt_examples)
    assert [item.specimen_id for item in holdout_examples] == ["holdout-001"]

    # Reject data leakage: identical content in opposite split
    leaked = GoldenSpecimen(
        specimen_id="leak-001",
        specimen_type="hook",
        split="prompt_example",
        genre="Linh dị/quy tắc",
        title="Bản sao rò rỉ",
        content=holdout_item.content,
        rationale="Cố tình đưa holdout vào prompt.",
        license_or_rights="Owner-Authored Internal License v1",
        owner_approved=True,
        approved_by="owner",
    )
    with pytest.raises(ValueError, match="Data leakage"):
        reloaded.admit(leaked)

    # Reject unapproved specimen
    unapproved = GoldenSpecimen(
        specimen_id="unapproved-001",
        specimen_type="dialogue",
        split="prompt_example",
        genre="Trọng sinh",
        title="Chưa duyệt",
        content="Thoại chưa được owner duyệt.",
        rationale="Thiếu duyệt.",
        license_or_rights="Owner-Authored Internal License v1",
        owner_approved=False,
    )
    with pytest.raises(ValueError, match="owner_approved"):
        reloaded.admit(unapproved)

    # Reject unlicensed / placeholder rights
    with pytest.raises(ValidationError):
        GoldenSpecimen(
            specimen_id="unlicensed-001",
            specimen_type="ending",
            split="prompt_example",
            genre="Mạt thế",
            title="Không có bản quyền",
            content="Nội dung không rõ nguồn.",
            rationale="Thiếu bản quyền.",
            license_or_rights="unlicensed",
            owner_approved=True,
        )
