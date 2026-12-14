"""Offline regressions for finding source, evidence and disposition."""
import pytest

from backend.app.story.evidence import verify_finding


CONTRACT = dict(
    structure={"chapters": 7, "climax": 6},
    rules=[{"id": "U04", "stages": ["P08"]}],
    extension_rules=[{"id":"LD_WH_01", "applicability":
                     {"stages": ["P08"], "chapter_scope": "ending"}}],
)
TEXT = "Chiếc chìa khóa nằm dưới ngưỡng cửa."
ITEM = dict(
    id="1-1", type="logic", severity="high", chapter_id=1,
    evidence="chìa khóa nằm dưới ngưỡng cửa",
    required_action="U04 Đối chiếu chỗ cất chìa khóa.",
)


def test_anchored_model_claim_is_not_proof():
    item = dict(ITEM, verification_status="VERIFIED", unverified=False)
    result = verify_finding(item, TEXT, CONTRACT, chapter_id=1)
    assert result["severity"] == "high"
    assert result["evidence_present"] is True
    assert result["rule_origin"] == "explicit"
    assert result["candidate_rule_id"] == "U04"
    assert result["rule_in_snapshot"] is True
    assert result["verification_status"] == "UNVERIFIED"
    assert result["verification_reason"] == "semantic_verification_needed"
    assert result["unverified"] is True


def test_deterministic_proof_requires_matching_chapter_span_and_rule():
    result = verify_finding(ITEM, TEXT, CONTRACT, chapter_id=1, deterministic=True)
    assert result["verification_status"] == "VERIFIED"
    assert result["unverified"] is False
    cases = [
        (dict(ITEM, evidence="Đoạn không có trong bản thảo."), 1, "evidence_not_anchored"),
        (ITEM, 2, "chapter_mismatch"),
        (dict(ITEM, required_action="ZZ99 Kiểm tra khóa."), 1, "unknown_rule"),
        (dict(ITEM, required_action="LD_WH_01 Kiểm tra kết truyện."), 1, "rule_scope_mismatch"),
    ]
    for item, chapter, reason in cases:
        result = verify_finding(item, TEXT, CONTRACT, chapter_id=chapter, deterministic=True)
        assert result["verification_status"] == "UNVERIFIED"
        assert result["verification_reason"] == reason


def test_inferred_rule_and_out_of_scope_remain_distinct():
    result = verify_finding(dict(ITEM, required_action="Đối chiếu vị trí."), TEXT, CONTRACT)
    assert result["rule_origin"] == "inferred"
    assert result["candidate_rule_id"] == "U04"
    assert verify_finding(dict(result, rule_id="U04"), TEXT, CONTRACT)["rule_origin"] == "inferred"
    result = verify_finding(ITEM, TEXT, CONTRACT, stage="P10")
    assert result["rule_applicable"] is False
    assert result["verification_status"] == "UNVERIFIED"


@pytest.mark.parametrize("resolution", ["FALSE_POSITIVE", "DUPLICATE", "NOT_APPLICABLE"])
def test_trusted_disposition_preserves_original_severity(resolution):
    result = verify_finding(ITEM, TEXT, CONTRACT, resolution=resolution)
    assert result["verification_status"] == resolution
    assert result["severity"] == "high"
    assert result["unverified"] is False


def test_semantic_verification_cannot_promote_missing_evidence():
    result = verify_finding(ITEM, "Chìa khóa rơi.", CONTRACT, resolution="VERIFIED")
    assert result["verification_status"] == "UNVERIFIED"
    assert result["unverified"] is True
