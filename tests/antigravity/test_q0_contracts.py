"""Unit tests for Q0 shared StoryWritingContractExt and Codex compatibility."""

import pytest

from backend.app.story.quality_ext.contracts import (
    CONTRACT_SCHEMA_VERSION,
    MAX_REWRITE_ROUNDS,
    OFFICIAL_QUALITY_THRESHOLD,
    OFFICIAL_RUBRIC_WEIGHTS,
    ExtendedFinding,
    StoryWritingContractExt,
    build_story_writing_contract,
)
from backend.app.story.schemas import Finding as CodexFinding
from backend.app.story.validators import LIMITS, THRESHOLD


def test_build_contract_wraps_codex_registry():
    contract = build_story_writing_contract(
        story_id="story-001",
        genres=["Linh dị/quy tắc"],
        tropes=["Báo thù"],
        duration=30,
    )
    assert contract.schema_version == CONTRACT_SCHEMA_VERSION
    assert contract.quality_threshold == THRESHOLD == OFFICIAL_QUALITY_THRESHOLD == 85
    assert contract.quality_rubric == LIMITS == OFFICIAL_RUBRIC_WEIGHTS
    assert sum(contract.quality_rubric.values()) == 100
    assert contract.max_rewrite_rounds == MAX_REWRITE_ROUNDS == 2
    assert "U01" in contract.mandatory_rules
    assert "T01" in contract.advisory_rules
    assert len(contract.model_provenance.contract_hash) == 64
    assert contract.model_provenance.contract_hash == contract.snapshot_hash()


def test_contract_rejects_codex_conflict_pair():
    with pytest.raises(ValueError, match="xung đột"):
        build_story_writing_contract(
            story_id="story-conflict",
            genres=["Trọng sinh", "Xuyên không"],
            duration=30,
        )


def test_contract_cannot_lower_threshold_or_change_rubric_sum():
    with pytest.raises(ValueError):
        StoryWritingContractExt(
            story_id="story-bad-gate",
            selected_genres=["Linh dị/quy tắc"],
            target_length=6900,
            quality_threshold=80,
        )
    bad_rubric = dict(OFFICIAL_RUBRIC_WEIGHTS)
    bad_rubric["hook"] = 25
    with pytest.raises(ValueError, match="100"):
        StoryWritingContractExt(
            story_id="story-bad-rubric",
            selected_genres=["Linh dị/quy tắc"],
            target_length=6900,
            quality_rubric=bad_rubric,
        )


def test_extended_finding_converts_to_codex_finding_and_enforces_unverified_block():
    unverified_high = ExtendedFinding(
        finding_id="1-0",
        rule_id="LD03",
        category="logic",
        severity="high",
        confidence=0.6,
        chapter_id=1,
        evidence="Cửa kho mở khi nước đang lên.",
        expected_behavior="Cửa kho chỉ mở khi nước rút.",
        actual_behavior="Cửa kho mở lúc triều dâng.",
        root_cause="world_rule_violation",
        revision_instruction="Chỉnh thời điểm mở cửa kho sau khi nước rút.",
        verification_status="UNVERIFIED",
    )
    assert unverified_high.is_blocking() is True

    fp_high = unverified_high.model_copy(update={"verification_status": "FALSE_POSITIVE"})
    assert fp_high.is_blocking() is False

    codex_obj = CodexFinding.model_validate(unverified_high.to_codex_finding_dict())
    assert codex_obj.chapter_id == 1
    assert codex_obj.severity == "high"
