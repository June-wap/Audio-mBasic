"""Q5 Quality Calibration, Multi-Perspective Review, Targeted Rewrite & Human Feedback.

Extension module built on top of Q0 ``contracts.py`` and Codex's official rubric
in ``validators.py`` without modifying any Codex-owned file.

Key guarantees:
- Official 100-point rubric weights are immutable (sum == 100, never > 100).
- Quality gate threshold is never lowered below 85.
- Findings sharing the same root cause / chapter are deduplicated so the same
  root cause is NEVER penalized twice.
- UNVERIFIED findings are NEVER auto-marked CONFIRMED; UNVERIFIED High/Critical
  findings still block export and route to human review.
- Multi-perspective review covers all 6 perspectives in ONE batched request.
- Rewrite counter is capped at MAX_REWRITE_ROUNDS = 2 and NEVER resets when
  switching models/providers.
- AI score and Human score remain strictly separated; auto-approval is forbidden.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .contracts import (
    BLOCKING_SEVERITIES,
    ExtendedFinding,
    MAX_REWRITE_ROUNDS,
    OFFICIAL_QUALITY_THRESHOLD,
    OFFICIAL_RUBRIC_WEIGHTS,
    Severity,
    VerificationStatus,
)

# ---------------------------------------------------------------------------
# 1. Quality Rubric Extension (Official 100-point weights preserved verbatim)
# ---------------------------------------------------------------------------

REVIEW_PERSPECTIVES: tuple[str, ...] = (
    "logic",
    "character",
    "genre",
    "creativity",
    "audience_experience",
    "language",
)

PerspectiveName = Literal[
    "logic",
    "character",
    "genre",
    "creativity",
    "audience_experience",
    "language",
]

HumanDecision = Literal["approve", "revise", "reject"]

SEVERITY_PRIORITY: dict[str, int] = {
    "critical": 0,
    "high": 1,
    "medium": 2,
    "low": 3,
}

STATUS_PRIORITY: dict[str, int] = {
    "CONFIRMED": 0,
    "UNVERIFIED": 1,
    "DUPLICATE": 2,
    "FALSE_POSITIVE": 3,
    "RESOLVED": 4,
}

# Category -> (official rubric bucket, base deduction per unique root cause)
CATEGORY_RUBRIC_DEDUCTIONS: dict[str, tuple[str, int]] = {
    "logic": ("logic", 10),
    "timeline": ("logic", 10),
    "world": ("logic", 10),
    "event": ("logic", 6),
    "state": ("logic", 10),
    "character": ("character", 10),
    "pacing": ("pacing", 7),
    "length": ("pacing", 10),
    "repeat": ("pacing", 7),
    "originality": ("originality", 15),
    "duplicate": ("originality", 15),
    "similarity": ("originality", 15),
    "hook": ("hook", 12),
    "emotion": ("emotion", 5),
    "audio_prose": ("audio_prose", 6),
    "punctuation": ("audio_prose", 1),
    "style": ("audio_prose", 4),
    "ending": ("ending", 5),
    "thread": ("ending", 5),
    # Q2/Q3 explicit category mappings (closes Q6-OBS-01)
    "character_motivation": ("character", 10),
    "character_state": ("character", 10),
    "knowledge_state": ("logic", 10),
    "foreshadowing": ("logic", 8),
    "plot_threads": ("ending", 5),
    "ending_payoff": ("ending", 5),
}

SEVERITY_DEDUCTION_FACTOR: dict[str, float] = {
    "critical": 1.0,
    "high": 1.0,
    "medium": 0.6,
    "low": 0.3,
}


class SubCriterion(BaseModel):
    """Genre-specific subcriterion nested under an official rubric bucket."""

    model_config = ConfigDict(extra="forbid")

    criterion_id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    description: str = Field(min_length=1)
    checklist: list[str] = Field(default_factory=list)


class GenreRubricExtension(BaseModel):
    """Extends the official 100-point rubric with genre-specific subcriteria.

    Official weights are strictly immutable and always sum to 100.
    """

    model_config = ConfigDict(extra="forbid")

    genre: str = Field(min_length=1)
    official_weights: dict[str, int] = Field(
        default_factory=lambda: dict(OFFICIAL_RUBRIC_WEIGHTS)
    )
    subcriteria: dict[str, list[SubCriterion]] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_official_weights(self) -> "GenreRubricExtension":
        if self.official_weights != OFFICIAL_RUBRIC_WEIGHTS:
            raise ValueError(
                "GenreRubricExtension must preserve OFFICIAL_RUBRIC_WEIGHTS verbatim."
            )
        if sum(self.official_weights.values()) != 100:
            raise ValueError("Official rubric weights must sum to exactly 100.")
        invalid_keys = set(self.subcriteria.keys()) - set(OFFICIAL_RUBRIC_WEIGHTS.keys())
        if invalid_keys:
            raise ValueError(
                f"Subcriteria contain unknown rubric categories: {sorted(invalid_keys)}"
            )
        return self


def _normalize_text(value: str) -> str:
    nfkc = unicodedata.normalize("NFC", value or "").casefold()
    cleaned = re.sub(r"[^\w\s]", " ", nfkc)
    return " ".join(cleaned.split())


_GENRE_RUBRIC_CATALOG: dict[str, dict[str, list[SubCriterion]]] = {
    "linh_di_quy_tac": {
        "hook": [
            SubCriterion(
                criterion_id="LD_HOOK_01",
                label="Tín hiệu dị thường & quy tắc mở đầu",
                description="Mở đầu thiết lập bầu không khí bất an và dấu hiệu quy tắc/dị tượng rõ ràng.",
                checklist=[
                    "Có sự kiện dị thường hoặc quy tắc cảnh báo xuất hiện sớm.",
                    "Đặt câu hỏi trung tâm dẫn dắt điều tra.",
                ],
            )
        ],
        "logic": [
            SubCriterion(
                criterion_id="LD_LOGIC_01",
                label="Tính nhất quán của hệ thống quy tắc",
                description="Quy tắc linh dị có điều kiện kích hoạt, phạm vi và hậu quả nhất quán, không tự ý đổi luật.",
                checklist=[
                    "Điều kiện kích hoạt quy tắc được gợi mở công bằng trước khi giải quyết.",
                    "Cách hóa giải tuân thủ đúng cơ chế đã thiết lập, không deus ex machina.",
                ],
            )
        ],
        "emotion": [
            SubCriterion(
                criterion_id="LD_EMO_01",
                label="Căng thẳng tâm lý & nhịp rùng rợn",
                description="Cảm giác bất an leo thang có kiểm soát thông qua chi tiết giác quan.",
                checklist=[
                    "Thể hiện nỗi sợ bằng hành động/giác quan thay vì chỉ kể tên cảm xúc.",
                ],
            )
        ],
        "ending": [
            SubCriterion(
                criterion_id="LD_END_01",
                label="Khép vòng quy tắc & dư âm",
                description="Lời nguyền/quy tắc được hóa giải hợp lý hoặc để lại dư âm có căn cứ.",
                checklist=[
                    "Tất cả open_threads chính liên quan đến quy tắc đã được giải đáp.",
                ],
            )
        ],
    },
    "trong_sinh": {
        "hook": [
            SubCriterion(
                criterion_id="TS_HOOK_01",
                label="Động lực trọng sinh & điểm quay lại",
                description="Mốc thời gian quay lại và nỗi hối hận/mục tiêu sống lại rõ ràng ngay từ đầu.",
                checklist=[
                    "Nêu rõ bi kịch kiếp trước và lợi thế thông tin của kiếp này.",
                ],
            )
        ],
        "logic": [
            SubCriterion(
                criterion_id="TS_LOGIC_01",
                label="Hiệu ứng cánh bướm & giới hạn ký ức",
                description="Thay đổi của nhân vật chính phải tạo phản ứng nhân quả từ thế giới/phản diện.",
                checklist=[
                    "Không giữ nguyên diễn biến kiếp trước một cách vô lý sau khi đã can thiệp lớn.",
                    "Ký ức kiếp trước có giới hạn hợp lý, không biết mọi thứ ngoài tầm nhìn.",
                ],
            )
        ],
        "character": [
            SubCriterion(
                criterion_id="TS_CHAR_01",
                label="Chuyển biến tâm lý sau trọng sinh",
                description="Nhân vật mang độ chín/cảnh giác của người từng trải nhưng vẫn nhất quán nhân cách.",
                checklist=[
                    "Phản diện có trí thông minh tương xứng, không bị hạ IQ để nhân vật chính thắng dễ.",
                ],
            )
        ],
    },
    "mat_the": {
        "hook": [
            SubCriterion(
                criterion_id="MT_HOOK_01",
                label="Áp lực sinh tồn tức thời",
                description="Thiết lập hiểm họa mạt thế và khan hiếm tài nguyên ngay từ chương mở đầu.",
                checklist=[
                    "Rủi ro sinh tử và giới hạn tài nguyên hiện rõ trong cảnh đầu.",
                ],
            )
        ],
        "logic": [
            SubCriterion(
                criterion_id="MT_LOGIC_01",
                label="Kế toán tài nguyên & quy luật hiểm họa",
                description="Lương thực, vũ khí, năng lượng và quy luật quái vật/dịch bệnh được theo dõi nhất quán.",
                checklist=[
                    "Không xuất hiện vật tư/năng lực bất ngờ chưa từng gieo.",
                    "Quy luật sinh tồn áp dụng công bằng cho cả phe chính và phe phụ.",
                ],
            )
        ],
        "pacing": [
            SubCriterion(
                criterion_id="MT_PACE_01",
                label="Nhịp hiểm họa - nghỉ ngơi - leo thang",
                description="Xen kẽ xung đột sinh tồn với khoảnh khắc tính toán chiến lược để tránh mệt mỏi.",
                checklist=[
                    "Mỗi chương có ít nhất một quyết định sinh tồn mang hệ quả rõ rệt.",
                ],
            )
        ],
    },
    "default": {
        "hook": [
            SubCriterion(
                criterion_id="GEN_HOOK_01",
                label="Mở đầu có xung đột & câu hỏi dẫn dắt",
                description="Thiết lập bối cảnh, nhân vật và biến cố mở đầu trong nhịp hợp lý.",
                checklist=["Có vấn đề trung tâm rõ ràng ngay chương 1."],
            )
        ],
        "logic": [
            SubCriterion(
                criterion_id="GEN_LOGIC_01",
                label="Nhân quả & nhất quán thiết lập",
                description="Hành động, mốc thời gian và kiến thức nhân vật nhất quán giữa các chương.",
                checklist=["Không mâu thuẫn Story Bible hoặc chuỗi sự kiện trước đó."],
            )
        ],
        "audio_prose": [
            SubCriterion(
                criterion_id="GEN_AUDIO_01",
                label="Văn phong tự nhiên khi đọc thành tiếng",
                description="Câu văn mạch lạc, tách biệt lời dẫn và lời thoại, hạn chế lặp tag hội thoại.",
                checklist=["Không lặp lời dẫn đáp liên tục; giữ ngôi kể nhất quán ngoài thoại."],
            )
        ],
    },
}

_GENRE_ALIASES: dict[str, str] = {
    "linh di": "linh_di_quy_tac",
    "linh di quy tac": "linh_di_quy_tac",
    "linh dị quy tắc": "linh_di_quy_tac",
    "linh dị/quy tắc": "linh_di_quy_tac",
    "quy tac": "linh_di_quy_tac",
    "trong sinh": "trong_sinh",
    "trọng sinh": "trong_sinh",
    "mat the": "mat_the",
    "mạt thế": "mat_the",
}


def _strip_accents(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", value)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def get_genre_rubric_subcriteria(genre: str) -> GenreRubricExtension:
    """Return a GenreRubricExtension preserving official 100-point weights."""
    normalized = _normalize_text(genre)
    ascii_key = _normalize_text(_strip_accents(genre))
    catalog_key = (
        _GENRE_ALIASES.get(normalized)
        or _GENRE_ALIASES.get(ascii_key)
        or (ascii_key.replace(" ", "_") if ascii_key.replace(" ", "_") in _GENRE_RUBRIC_CATALOG else "default")
    )
    subcriteria = {
        bucket: [item.model_copy(deep=True) for item in items]
        for bucket, items in _GENRE_RUBRIC_CATALOG[catalog_key].items()
    }
    return GenreRubricExtension(
        genre=genre.strip() or "default",
        official_weights=dict(OFFICIAL_RUBRIC_WEIGHTS),
        subcriteria=subcriteria,
    )


# ---------------------------------------------------------------------------
# 2. Finding Aggregation & Deduplication (No double-penalty, strict UNVERIFIED)
# ---------------------------------------------------------------------------


class FindingCluster(BaseModel):
    """Represents a deduplicated root-cause group penalized at most once."""

    model_config = ConfigDict(extra="forbid")

    cluster_key: str
    primary_finding_id: str
    member_finding_ids: list[str]
    chapter_id: int = Field(ge=0)
    root_cause: str
    category: str
    effective_severity: Severity
    effective_status: VerificationStatus
    rubric_bucket: str
    deduction_applied: int = Field(ge=0)


class CalibratedScoreReport(BaseModel):
    """Calibrated QC report with deduplicated root-cause deductions."""

    model_config = ConfigDict(extra="forbid")

    story_id: str
    raw_finding_count: int = Field(ge=0)
    unique_finding_count: int = Field(ge=0)
    duplicate_count: int = Field(ge=0)
    false_positive_count: int = Field(ge=0)
    resolved_count: int = Field(ge=0)
    confirmed_count: int = Field(ge=0)
    unverified_count: int = Field(ge=0)
    unverified_blocking_count: int = Field(ge=0)
    blocking_count: int = Field(ge=0)
    requires_human_review: bool
    category_scores: dict[str, int]
    total_score: int = Field(ge=0, le=100)
    threshold: int = Field(default=OFFICIAL_QUALITY_THRESHOLD, ge=85, le=100)
    passed: bool
    clusters: list[FindingCluster] = Field(default_factory=list)
    normalized_findings: list[ExtendedFinding] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_invariants(self) -> "CalibratedScoreReport":
        if set(self.category_scores.keys()) != set(OFFICIAL_RUBRIC_WEIGHTS.keys()):
            raise ValueError("category_scores keys must match OFFICIAL_RUBRIC_WEIGHTS.")
        for key, limit in OFFICIAL_RUBRIC_WEIGHTS.items():
            val = self.category_scores[key]
            if not (0 <= val <= limit):
                raise ValueError(
                    f"Score for '{key}' ({val}) out of bounds [0, {limit}]."
                )
        expected_total = sum(self.category_scores.values())
        if self.total_score != expected_total or self.total_score > 100:
            raise ValueError(
                f"total_score ({self.total_score}) must equal sum(category_scores) ({expected_total}) <= 100."
            )
        if self.threshold < OFFICIAL_QUALITY_THRESHOLD:
            raise ValueError(
                f"Quality gate threshold cannot be lowered below {OFFICIAL_QUALITY_THRESHOLD}."
            )
        expected_passed = (
            self.total_score >= self.threshold
            and self.blocking_count == 0
            and self.unverified_blocking_count == 0
        )
        if self.passed != expected_passed:
            raise ValueError(
                f"passed={self.passed} violates invariant (total={self.total_score}, "
                f"threshold={self.threshold}, blocking={self.blocking_count}, "
                f"unverified_blocking={self.unverified_blocking_count})."
            )
        return self


def _token_set(text: str) -> set[str]:
    return {tok for tok in _normalize_text(text).split() if len(tok) >= 2}


def _evidence_overlaps(a: str, b: str) -> bool:
    na, nb = _normalize_text(a), _normalize_text(b)
    if not na or not nb:
        return False
    if na == nb or (len(na) >= 16 and na in nb) or (len(nb) >= 16 and nb in na):
        return True
    ta, tb = _token_set(na), _token_set(nb)
    if not ta or not tb:
        return False
    jaccard = len(ta & tb) / len(ta | tb)
    return jaccard >= 0.55


def _findings_share_root_cause(a: ExtendedFinding, b: ExtendedFinding) -> bool:
    if b.finding_id in a.related_findings or a.finding_id in b.related_findings:
        return True
    if a.chapter_id != b.chapter_id:
        return False
    ra, rb = _normalize_text(a.root_cause), _normalize_text(b.root_cause)
    if ra and rb and ra == rb:
        return True
    if a.rule_id == b.rule_id and _evidence_overlaps(a.evidence, b.evidence):
        return True
    return False


def _choose_primary(group: list[ExtendedFinding]) -> ExtendedFinding:
    return min(
        group,
        key=lambda f: (
            STATUS_PRIORITY[f.verification_status],
            SEVERITY_PRIORITY[f.severity],
            -f.confidence,
            f.finding_id,
        ),
    )


def _compute_deduction(category: str, severity: Severity) -> tuple[str, int]:
    bucket, base = CATEGORY_RUBRIC_DEDUCTIONS.get(category, ("logic", 10))
    factor = SEVERITY_DEDUCTION_FACTOR[severity]
    amount = max(1, int(round(base * factor))) if base > 0 else 0
    return bucket, min(amount, OFFICIAL_RUBRIC_WEIGHTS[bucket])


def aggregate_findings(
    findings: list[ExtendedFinding],
    *,
    story_id: str = "unknown",
    reviewer_scores: dict[str, int] | None = None,
) -> CalibratedScoreReport:
    """Deduplicate findings by root cause and compute calibrated scores.

    Policy guarantees:
    - Same (chapter_id, root_cause) or overlapping (chapter_id, rule_id, evidence)
      is penalized AT MOST ONCE.
    - UNVERIFIED findings are NEVER auto-promoted to CONFIRMED.
    - UNVERIFIED High/Critical findings still count as blocking and set
      requires_human_review=True, passed=False.
    - Never inflates reviewer_scores above calibrated ceilings or > 100.
    """
    copies = [f.model_copy(deep=True) for f in findings]

    # Connected-component clustering for transitive deduplication
    n = len(copies)
    visited = [False] * n
    groups: list[list[ExtendedFinding]] = []
    for idx in range(n):
        if visited[idx]:
            continue
        stack = [idx]
        visited[idx] = True
        component: list[ExtendedFinding] = []
        while stack:
            cur = stack.pop()
            component.append(copies[cur])
            for nxt in range(n):
                if not visited[nxt] and _findings_share_root_cause(copies[cur], copies[nxt]):
                    visited[nxt] = True
                    stack.append(nxt)
        groups.append(component)

    scores = dict(OFFICIAL_RUBRIC_WEIGHTS)
    clusters: list[FindingCluster] = []
    normalized_findings: list[ExtendedFinding] = []

    duplicate_count = 0
    false_positive_count = 0
    resolved_count = 0
    confirmed_count = 0
    unverified_count = 0
    unverified_blocking_count = 0
    blocking_count = 0

    for group in groups:
        primary = _choose_primary(group)
        member_ids = [f.finding_id for f in group]

        for member in group:
            if member.finding_id != primary.finding_id:
                if member.verification_status not in ("FALSE_POSITIVE", "RESOLVED"):
                    member.verification_status = "DUPLICATE"
                if primary.finding_id not in member.related_findings:
                    member.related_findings.append(primary.finding_id)
                if member.finding_id not in primary.related_findings:
                    primary.related_findings.append(member.finding_id)

        # Count statuses across normalized findings (never auto-confirm UNVERIFIED)
        for member in group:
            if member.verification_status == "DUPLICATE":
                duplicate_count += 1
            elif member.verification_status == "FALSE_POSITIVE":
                false_positive_count += 1
            elif member.verification_status == "RESOLVED":
                resolved_count += 1
            elif member.verification_status == "CONFIRMED":
                confirmed_count += 1
            elif member.verification_status == "UNVERIFIED":
                unverified_count += 1
            normalized_findings.append(member)

        # Apply deduction AT MOST ONCE per active cluster
        bucket, raw_deduction = _compute_deduction(primary.category, primary.severity)
        deduction_applied = 0
        if primary.verification_status in ("CONFIRMED", "UNVERIFIED"):
            deduction_applied = raw_deduction
            scores[bucket] = max(0, scores[bucket] - deduction_applied)
            if primary.is_blocking():
                blocking_count += 1
                if primary.verification_status == "UNVERIFIED":
                    unverified_blocking_count += 1

        cluster_root = primary.root_cause or f"{primary.rule_id}:{primary.category}"
        clusters.append(
            FindingCluster(
                cluster_key=f"ch{primary.chapter_id}::{_normalize_text(cluster_root)}",
                primary_finding_id=primary.finding_id,
                member_finding_ids=member_ids,
                chapter_id=primary.chapter_id,
                root_cause=cluster_root,
                category=primary.category,
                effective_severity=primary.severity,
                effective_status=primary.verification_status,
                rubric_bucket=bucket,
                deduction_applied=deduction_applied,
            )
        )

    # If reviewer_scores are provided, never inflate above calibrated ceiling OR reviewer score
    if reviewer_scores is not None:
        for key, limit in OFFICIAL_RUBRIC_WEIGHTS.items():
            rev_val = max(0, min(limit, int(reviewer_scores.get(key, limit))))
            scores[key] = min(scores[key], rev_val)

    total_score = sum(scores.values())
    requires_human_review = (
        unverified_blocking_count > 0
        or blocking_count > 0
        or total_score < OFFICIAL_QUALITY_THRESHOLD
    )
    passed = (
        total_score >= OFFICIAL_QUALITY_THRESHOLD
        and blocking_count == 0
        and unverified_blocking_count == 0
    )

    return CalibratedScoreReport(
        story_id=story_id,
        raw_finding_count=len(findings),
        unique_finding_count=len(clusters),
        duplicate_count=duplicate_count,
        false_positive_count=false_positive_count,
        resolved_count=resolved_count,
        confirmed_count=confirmed_count,
        unverified_count=unverified_count,
        unverified_blocking_count=unverified_blocking_count,
        blocking_count=blocking_count,
        requires_human_review=requires_human_review,
        category_scores=scores,
        total_score=total_score,
        threshold=OFFICIAL_QUALITY_THRESHOLD,
        passed=passed,
        clusters=clusters,
        normalized_findings=normalized_findings,
    )


# ---------------------------------------------------------------------------
# 3. Score Calibration Diagnostics (e.g., P09=100 vs Final QC=67)
# ---------------------------------------------------------------------------


class DivergenceFactor(BaseModel):
    """Explains one concrete driver behind reviewer vs Final QC score divergence."""

    model_config = ConfigDict(extra="forbid")

    factor_code: Literal[
        "REVIEWER_OVERSCORING",
        "DUPLICATE_FINDING_DOUBLE_PENALTY",
        "FALSE_POSITIVE_PENALTY",
        "SEVERITY_OR_CATEGORY_MISMATCH",
        "UNGROUNDED_OR_UNVERIFIED_EVIDENCE",
    ]
    severity: Severity
    description: str
    affected_finding_ids: list[str] = Field(default_factory=list)
    estimated_score_impact: int = Field(ge=0)


class ScoreDivergenceReport(BaseModel):
    """Structured diagnostic explaining discrepancy between reviewer and Final QC."""

    model_config = ConfigDict(extra="forbid")

    reviewer_total: int = Field(ge=0, le=100)
    final_qc_total: int = Field(ge=0, le=100)
    score_gap: int
    category_gaps: dict[str, int]
    factors: list[DivergenceFactor] = Field(default_factory=list)
    summary: str


def diagnose_score_divergence(
    reviewer_scores: dict[str, int],
    final_scores: dict[str, int],
    findings: list[ExtendedFinding],
) -> ScoreDivergenceReport:
    """Diagnose why reviewer raw score (e.g., P09=100) diverges from Final QC (e.g., 67)."""
    rev_total = sum(
        max(0, min(limit, int(reviewer_scores.get(k, 0))))
        for k, limit in OFFICIAL_RUBRIC_WEIGHTS.items()
    )
    final_total = sum(
        max(0, min(limit, int(final_scores.get(k, 0))))
        for k, limit in OFFICIAL_RUBRIC_WEIGHTS.items()
    )
    score_gap = rev_total - final_total
    category_gaps = {
        k: int(reviewer_scores.get(k, 0)) - int(final_scores.get(k, 0))
        for k in OFFICIAL_RUBRIC_WEIGHTS
    }

    factors: list[DivergenceFactor] = []

    # 1. Reviewer over-scoring while High/Critical findings exist
    blocking_ids = [
        f.finding_id for f in findings if f.severity in BLOCKING_SEVERITIES
    ]
    if rev_total >= OFFICIAL_QUALITY_THRESHOLD and blocking_ids:
        factors.append(
            DivergenceFactor(
                factor_code="REVIEWER_OVERSCORING",
                severity="critical" if rev_total == 100 else "high",
                description=(
                    f"Reviewer chấm {rev_total}/100 dù còn {len(blocking_ids)} finding "
                    "mức High/Critical chưa được phản ánh vào điểm thành phần."
                ),
                affected_finding_ids=blocking_ids,
                estimated_score_impact=max(0, score_gap),
            )
        )

    # 2. Duplicate findings causing penalty double-counting
    dup_ids = [f.finding_id for f in findings if f.verification_status == "DUPLICATE"]
    # Also detect implicit duplicates sharing (chapter_id, root_cause)
    seen_roots: dict[tuple[int, str], str] = {}
    for f in findings:
        rc = _normalize_text(f.root_cause)
        if not rc:
            continue
        key = (f.chapter_id, rc)
        if key in seen_roots and f.finding_id not in dup_ids:
            dup_ids.append(f.finding_id)
        else:
            seen_roots[key] = f.finding_id
    if dup_ids:
        dup_impact = sum(
            _compute_deduction(f.category, f.severity)[1]
            for f in findings
            if f.finding_id in dup_ids
        )
        factors.append(
            DivergenceFactor(
                factor_code="DUPLICATE_FINDING_DOUBLE_PENALTY",
                severity="high",
                description=(
                    f"Có {len(dup_ids)} finding trùng lặp root cause/cảnh dẫn đến trừ điểm lặp "
                    "khi cộng dồn độc lập."
                ),
                affected_finding_ids=dup_ids,
                estimated_score_impact=min(100, dup_impact),
            )
        )

    # 3. False positive penalties (e.g., case-sensitivity name check, dialogue punctuation)
    fp_findings = [f for f in findings if f.verification_status == "FALSE_POSITIVE"]
    if fp_findings:
        fp_impact = sum(
            _compute_deduction(f.category, f.severity)[1] for f in fp_findings
        )
        factors.append(
            DivergenceFactor(
                factor_code="FALSE_POSITIVE_PENALTY",
                severity="high" if any(f.severity in BLOCKING_SEVERITIES for f in fp_findings) else "medium",
                description=(
                    f"Có {len(fp_findings)} finding báo sai (FALSE_POSITIVE) trực tiếp "
                    "gây trừ điểm ở Final QC."
                ),
                affected_finding_ids=[f.finding_id for f in fp_findings],
                estimated_score_impact=min(100, fp_impact),
            )
        )

    # 4. Category collapse / severity mismatch (non-logic findings bucketed into 'logic')
    non_logic_rule_prefixes = ("A", "C", "U14", "U19", "U20")
    mismatched_ids = [
        f.finding_id
        for f in findings
        if f.category == "logic"
        and (
            f.rule_id.startswith(non_logic_rule_prefixes)
            or any(
                kw in _normalize_text(f.actual_behavior)
                for kw in ("style", "narrative", "repetition", "voice", "văn phong", "lặp")
            )
        )
    ]
    if mismatched_ids:
        factors.append(
            DivergenceFactor(
                factor_code="SEVERITY_OR_CATEGORY_MISMATCH",
                severity="high",
                description=(
                    f"{len(mismatched_ids)} finding thuộc văn phong/ngôi kể/lặp từ bị dồn "
                    "vào bucket 'logic', khiến điểm logic tụt về 0 bất cân xứng."
                ),
                affected_finding_ids=mismatched_ids,
                estimated_score_impact=max(0, category_gaps.get("logic", 0)),
            )
        )

    # 5. Evidence grounding / unverified findings
    ungrounded_ids = [
        f.finding_id
        for f in findings
        if f.verification_status == "UNVERIFIED" or not f.evidence.strip()
    ]
    if ungrounded_ids:
        factors.append(
            DivergenceFactor(
                factor_code="UNGROUNDED_OR_UNVERIFIED_EVIDENCE",
                severity="medium",
                description=(
                    f"{len(ungrounded_ids)} finding ở trạng thái UNVERIFIED hoặc thiếu bằng chứng "
                    "trích dẫn nguyên văn; cần xác minh thủ công trước khi sửa."
                ),
                affected_finding_ids=ungrounded_ids,
                estimated_score_impact=min(100, len(ungrounded_ids) * 2),
            )
        )

    summary = (
        f"Chênh lệch điểm: Reviewer={rev_total}/100 vs Final QC={final_total}/100 "
        f"(gap={score_gap:+d}). Phát hiện {len(factors)} nhóm nguyên nhân hiệu chỉnh."
    )
    return ScoreDivergenceReport(
        reviewer_total=rev_total,
        final_qc_total=final_total,
        score_gap=score_gap,
        category_gaps=category_gaps,
        factors=factors,
        summary=summary,
    )


# ---------------------------------------------------------------------------
# 4. Multi-Perspective Review Contract (6 perspectives in ONE single request)
# ---------------------------------------------------------------------------


class MultiPerspectiveReviewRequest(BaseModel):
    """Structured request covering all 6 review perspectives in a single AI call."""

    model_config = ConfigDict(extra="forbid")

    story_id: str = Field(min_length=1)
    genre: str = Field(min_length=1)
    chapter_range: tuple[int, int] = (1, 1)
    chapters: list[dict[str, Any]] = Field(min_length=1)
    bible_summary: dict[str, Any] = Field(default_factory=dict)
    perspectives: list[PerspectiveName] = Field(
        default_factory=lambda: list(REVIEW_PERSPECTIVES)  # type: ignore[arg-type]
    )
    single_call_only: bool = True
    max_findings_per_perspective: int = Field(default=5, ge=1, le=20)

    @model_validator(mode="after")
    def _validate_batched_contract(self) -> "MultiPerspectiveReviewRequest":
        if not self.single_call_only:
            raise ValueError(
                "Multi-perspective review MUST execute in ONE batched request (single_call_only=True)."
            )
        if set(self.perspectives) != set(REVIEW_PERSPECTIVES):
            missing = sorted(set(REVIEW_PERSPECTIVES) - set(self.perspectives))
            raise ValueError(
                f"MultiPerspectiveReviewRequest must include all 6 perspectives; missing: {missing}"
            )
        start, end = self.chapter_range
        if start < 1 or end < start:
            raise ValueError("chapter_range must satisfy 1 <= start <= end.")
        return self


class BatchedReviewPrompt(BaseModel):
    """Single-call prompt payload returned by build_batched_review_prompt."""

    model_config = ConfigDict(extra="forbid")

    call_count: Literal[1] = 1
    perspectives_covered: list[PerspectiveName]
    system_instruction: str
    user_prompt: str
    expected_json_schema: dict[str, Any]


def build_batched_review_prompt(
    request: MultiPerspectiveReviewRequest,
) -> BatchedReviewPrompt:
    """Build ONE token-efficient batched review prompt covering all 6 perspectives."""
    rubric_ext = get_genre_rubric_subcriteria(request.genre)
    perspective_directives = {
        "logic": "Kiểm tra nhân quả, timeline, điều kiện thế giới/quy tắc và mâu thuẫn kiến thức nhân vật.",
        "character": "Kiểm tra nhất quán tính cách, động cơ, danh xưng và phân biệt rõ người nói trong thoại.",
        "genre": f"Kiểm tra đúng kỳ vọng thể loại '{request.genre}' và hệ thống quy tắc đặc thù.",
        "creativity": "Kiểm tra tính bất ngờ, tránh lặp mô-típ/câu giải thích trùng ý giữa các cảnh.",
        "audience_experience": "Kiểm tra nhịp điệu, độ cuốn hút mở đầu, leo thang cảm xúc và độ thỏa mãn kết thúc.",
        "language": "Kiểm tra văn phong đọc thành tiếng, tách biệt ngôi kể ngoài thoại với đại từ trong thoại, giảm tag thừa.",
    }
    subcriteria_lines: list[str] = []
    for bucket, items in rubric_ext.subcriteria.items():
        for sc in items:
            subcriteria_lines.append(f"- [{bucket}/{sc.criterion_id}] {sc.label}: {sc.description}")

    chapter_blocks = []
    for ch in request.chapters:
        ordinal = ch.get("ordinal", ch.get("chapter_id", "?"))
        text = str(ch.get("text", "")).strip()
        chapter_blocks.append(f"### Chương {ordinal}\n{text}")

    system_instruction = (
        "Bạn là bộ kiểm duyệt kịch bản truyện chuyên sâu (SCRIPT ONLY). "
        "Thực hiện đánh giá ĐỒNG THỜI cả 6 góc nhìn trong DUY NHẤT 1 phản hồi JSON. "
        "BẮT BUỘC trích dẫn bằng chứng nguyên văn, tách biệt phần kể và phần thoại, "
        "KHÔNG báo trùng cùng một root_cause, KHÔNG chấm 100/100 khi vẫn còn lỗi High/Critical."
    )
    user_prompt = "\n".join(
        [
            f"Story ID: {request.story_id}",
            f"Thể loại: {request.genre}",
            f"Phạm vi chương: {request.chapter_range[0]}..{request.chapter_range[1]}",
            f"Giới hạn tối đa: {request.max_findings_per_perspective} findings / góc nhìn.",
            "",
            "## 6 Góc Nhìn Bắt Buộc (Single Batched Request)",
            *[f"- {p}: {perspective_directives[p]}" for p in REVIEW_PERSPECTIVES],
            "",
            "## Tiêu Chí Con Theo Thể Loại (Trọng số chính thức giữ nguyên 100 điểm)",
            *(subcriteria_lines or ["- Áp dụng rubric chuẩn 100 điểm."]),
            "",
            "## Tóm Tắt Story Bible",
            str(request.bible_summary),
            "",
            "## Nội Dung Cần Duyệt",
            "\n\n".join(chapter_blocks),
        ]
    )
    expected_schema: dict[str, Any] = {
        "type": "object",
        "required": ["story_id", "scores", "perspectives", "findings"],
        "properties": {
            "story_id": {"type": "string"},
            "scores": {
                "type": "object",
                "required": list(OFFICIAL_RUBRIC_WEIGHTS.keys()),
            },
            "perspectives": {
                "type": "object",
                "required": list(REVIEW_PERSPECTIVES),
            },
            "findings": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": [
                        "finding_id",
                        "rule_id",
                        "category",
                        "perspective",
                        "severity",
                        "chapter_id",
                        "evidence",
                        "root_cause",
                        "revision_instruction",
                    ],
                },
            },
        },
    }
    return BatchedReviewPrompt(
        call_count=1,
        perspectives_covered=list(REVIEW_PERSPECTIVES),  # type: ignore[arg-type]
        system_instruction=system_instruction,
        user_prompt=user_prompt,
        expected_json_schema=expected_schema,
    )


# ---------------------------------------------------------------------------
# 5. Targeted Rewrite Instructions & Rewrite Counter Preservation
# ---------------------------------------------------------------------------


class RewriteInstruction(BaseModel):
    """Targeted revision instruction scoped to an affected chapter."""

    model_config = ConfigDict(extra="forbid")

    finding_id: str = Field(min_length=1)
    rule_id: str = Field(min_length=1)
    affected_chapter: int = Field(ge=1)
    evidence: str
    expected_correction: str = Field(min_length=1)
    content_to_preserve: list[str] = Field(default_factory=list)
    related_dependencies: list[str] = Field(default_factory=list)
    priority_rank: int = Field(ge=1)


class RewriteStateTracker(BaseModel):
    """Tracks rewrite rounds across model switches; counter NEVER resets."""

    model_config = ConfigDict(extra="forbid")

    story_id: str = Field(min_length=1)
    rounds_used: int = Field(default=0, ge=0, le=MAX_REWRITE_ROUNDS)
    max_rounds: int = Field(default=MAX_REWRITE_ROUNDS, ge=1, le=MAX_REWRITE_ROUNDS)
    current_provider: str = Field(default="local_llm", min_length=1)
    provider_history: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _ensure_history(self) -> "RewriteStateTracker":
        if not self.provider_history:
            self.provider_history = [self.current_provider]
        return self

    def switch_model(self, new_provider: str) -> "RewriteStateTracker":
        """Switch execution provider while STRICTLY preserving rounds_used."""
        clean_provider = new_provider.strip()
        if not clean_provider:
            raise ValueError("new_provider must be non-empty.")
        updated_history = list(self.provider_history)
        if not updated_history or updated_history[-1] != clean_provider:
            updated_history.append(clean_provider)
        return self.model_copy(
            update={
                "current_provider": clean_provider,
                "provider_history": updated_history,
                # Explicitly preserved; never reset on model switch:
                "rounds_used": self.rounds_used,
            }
        )

    def record_rewrite_round(self) -> "RewriteStateTracker":
        """Increment rewrite counter up to MAX_REWRITE_ROUNDS (2)."""
        if self.rounds_used >= self.max_rounds:
            raise ValueError(
                f"Đã đạt giới hạn tối đa {self.max_rounds} vòng sửa (MAX_REWRITE_ROUNDS={MAX_REWRITE_ROUNDS})."
            )
        return self.model_copy(update={"rounds_used": self.rounds_used + 1})


class RewritePlan(BaseModel):
    """Targeted rewrite plan for a single chapter under MAX_REWRITE_ROUNDS."""

    model_config = ConfigDict(extra="forbid")

    story_id: str
    current_round: int = Field(ge=0, le=MAX_REWRITE_ROUNDS)
    max_rounds: int = Field(default=MAX_REWRITE_ROUNDS, ge=1, le=MAX_REWRITE_ROUNDS)
    can_rewrite: bool
    blocked_reason: str = ""
    active_model_provider: str
    model_switch_history: list[str] = Field(default_factory=list)
    target_chapter: int | None = None
    instructions: list[RewriteInstruction] = Field(default_factory=list)


def build_targeted_rewrite_plan(
    findings: list[ExtendedFinding],
    tracker: RewriteStateTracker,
    *,
    chapter_preserve_map: dict[int, list[str]] | None = None,
    chapter_dependencies_map: dict[int, list[str]] | None = None,
) -> RewritePlan:
    """Build targeted rewrite instructions for the highest-priority affected chapter.

    Enforces MAX_REWRITE_ROUNDS=2 and preserves rewrite counter across model switches.
    """
    if tracker.rounds_used >= tracker.max_rounds:
        return RewritePlan(
            story_id=tracker.story_id,
            current_round=tracker.rounds_used,
            max_rounds=tracker.max_rounds,
            can_rewrite=False,
            blocked_reason=(
                f"Đã dùng hết {tracker.rounds_used}/{tracker.max_rounds} vòng sửa "
                f"(lịch sử model: {' -> '.join(tracker.provider_history)}). "
                "Chặn tự động sửa tiếp và chuyển duyệt thủ công."
            ),
            active_model_provider=tracker.current_provider,
            model_switch_history=list(tracker.provider_history),
            target_chapter=None,
            instructions=[],
        )

    actionable = [
        f
        for f in findings
        if f.chapter_id >= 1
        and f.verification_status in ("CONFIRMED", "UNVERIFIED")
    ]
    if not actionable:
        return RewritePlan(
            story_id=tracker.story_id,
            current_round=tracker.rounds_used,
            max_rounds=tracker.max_rounds,
            can_rewrite=False,
            blocked_reason="Không có finding hợp lệ theo chương cần sửa.",
            active_model_provider=tracker.current_provider,
            model_switch_history=list(tracker.provider_history),
            target_chapter=None,
            instructions=[],
        )

    # Pick chapter with highest-priority finding (critical > high > medium > low, then lowest chapter_id)
    top_finding = min(
        actionable,
        key=lambda f: (SEVERITY_PRIORITY[f.severity], f.chapter_id, f.finding_id),
    )
    target_ch = top_finding.chapter_id

    chapter_findings = sorted(
        [f for f in actionable if f.chapter_id == target_ch],
        key=lambda f: (SEVERITY_PRIORITY[f.severity], f.finding_id),
    )
    preserve_defaults = list((chapter_preserve_map or {}).get(target_ch, []))
    dep_defaults = list((chapter_dependencies_map or {}).get(target_ch, []))

    instructions: list[RewriteInstruction] = []
    for rank, item in enumerate(chapter_findings, start=1):
        preserve = list(preserve_defaults) or [
            f"Giữ nguyên các sự kiện chính đã khóa của Chương {target_ch} ngoài phạm vi lỗi {item.rule_id}."
        ]
        deps = list(dict.fromkeys([*dep_defaults, *item.related_findings]))
        instructions.append(
            RewriteInstruction(
                finding_id=item.finding_id,
                rule_id=item.rule_id,
                affected_chapter=target_ch,
                evidence=item.evidence,
                expected_correction=(
                    item.revision_instruction
                    or item.expected_behavior
                    or f"Khắc phục lỗi {item.rule_id} tại Chương {target_ch}."
                ),
                content_to_preserve=preserve,
                related_dependencies=deps,
                priority_rank=rank,
            )
        )

    return RewritePlan(
        story_id=tracker.story_id,
        current_round=tracker.rounds_used,
        max_rounds=tracker.max_rounds,
        can_rewrite=True,
        blocked_reason="",
        active_model_provider=tracker.current_provider,
        model_switch_history=list(tracker.provider_history),
        target_chapter=target_ch,
        instructions=instructions,
    )


# ---------------------------------------------------------------------------
# 6. Human Feedback Specification (Strict AI vs Human separation, no auto-approve)
# ---------------------------------------------------------------------------


class HumanFeedbackRecord(BaseModel):
    """Structured human reviewer assessment strictly separated from AI scores."""

    model_config = ConfigDict(extra="forbid")

    story_id: str = Field(min_length=1)
    reviewer_id: str = Field(min_length=1)
    human_score: int = Field(ge=0, le=100)
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    genre_specific_feedback: dict[str, str] = Field(default_factory=dict)
    revision_notes: str = ""
    preferred_writing_style: str = ""
    decision: HumanDecision


class MergedAssessment(BaseModel):
    """Combined governance view keeping AI score and Human score strictly separate."""

    model_config = ConfigDict(extra="forbid")

    story_id: str
    ai_score: int = Field(ge=0, le=100)
    ai_passed: bool
    human_score: int | None = Field(default=None, ge=0, le=100)
    human_decision: HumanDecision | None = None
    score_delta: int | None = None
    auto_approved: Literal[False] = False
    export_eligible: bool
    final_status: Literal[
        "PENDING_HUMAN_REVIEW",
        "APPROVED_BY_HUMAN",
        "REVISION_REQUESTED",
        "REJECTED",
        "BLOCKED_BY_AI_GATE",
    ]
    notes: list[str] = Field(default_factory=list)


def merge_ai_and_human_assessment(
    ai_report: CalibratedScoreReport,
    human_feedback: HumanFeedbackRecord | None,
) -> MergedAssessment:
    """Combine AI calibrated report and Human feedback without conflating scores.

    Guarantees:
    - ai_score and human_score are ALWAYS stored separately.
    - auto_approved is ALWAYS False; missing human feedback NEVER approves export.
    - Human approval CANNOT bypass a failing AI Quality Gate (< 85 or blocking issues).
    """
    notes: list[str] = []
    if human_feedback is None:
        status: Literal[
            "PENDING_HUMAN_REVIEW",
            "APPROVED_BY_HUMAN",
            "REVISION_REQUESTED",
            "REJECTED",
            "BLOCKED_BY_AI_GATE",
        ] = "PENDING_HUMAN_REVIEW" if ai_report.passed else "BLOCKED_BY_AI_GATE"
        notes.append(
            "Chưa có nghiệm thu của người duyệt; hệ thống tuyệt đối không tự duyệt (auto_approved=False)."
        )
        return MergedAssessment(
            story_id=ai_report.story_id,
            ai_score=ai_report.total_score,
            ai_passed=ai_report.passed,
            human_score=None,
            human_decision=None,
            score_delta=None,
            auto_approved=False,
            export_eligible=False,
            final_status=status,
            notes=notes,
        )

    if human_feedback.story_id != ai_report.story_id:
        raise ValueError(
            f"story_id mismatch: ai_report='{ai_report.story_id}' vs human_feedback='{human_feedback.story_id}'."
        )

    delta = human_feedback.human_score - ai_report.total_score
    if human_feedback.decision == "reject":
        notes.append("Người duyệt từ chối bản thảo.")
        return MergedAssessment(
            story_id=ai_report.story_id,
            ai_score=ai_report.total_score,
            ai_passed=ai_report.passed,
            human_score=human_feedback.human_score,
            human_decision="reject",
            score_delta=delta,
            auto_approved=False,
            export_eligible=False,
            final_status="REJECTED",
            notes=notes,
        )

    if human_feedback.decision == "revise":
        notes.append("Người duyệt yêu cầu chỉnh sửa thêm.")
        return MergedAssessment(
            story_id=ai_report.story_id,
            ai_score=ai_report.total_score,
            ai_passed=ai_report.passed,
            human_score=human_feedback.human_score,
            human_decision="revise",
            score_delta=delta,
            auto_approved=False,
            export_eligible=False,
            final_status="REVISION_REQUESTED",
            notes=notes,
        )

    # human_feedback.decision == "approve"
    if not ai_report.passed:
        notes.append(
            "AI Quality Gate chưa đạt (>=85 và 0 blocking findings); không mở xuất bản."
        )
        return MergedAssessment(
            story_id=ai_report.story_id,
            ai_score=ai_report.total_score,
            ai_passed=False,
            human_score=human_feedback.human_score,
            human_decision="approve",
            score_delta=delta,
            auto_approved=False,
            export_eligible=False,
            final_status="BLOCKED_BY_AI_GATE",
            notes=notes,
        )

    if human_feedback.human_score < OFFICIAL_QUALITY_THRESHOLD:
        notes.append(
            f"Điểm người duyệt ({human_feedback.human_score}) dưới ngưỡng {OFFICIAL_QUALITY_THRESHOLD}; yêu cầu chỉnh sửa."
        )
        return MergedAssessment(
            story_id=ai_report.story_id,
            ai_score=ai_report.total_score,
            ai_passed=True,
            human_score=human_feedback.human_score,
            human_decision="approve",
            score_delta=delta,
            auto_approved=False,
            export_eligible=False,
            final_status="REVISION_REQUESTED",
            notes=notes,
        )

    notes.append("Đạt cả AI Quality Gate và nghiệm thu thủ công của người duyệt.")
    return MergedAssessment(
        story_id=ai_report.story_id,
        ai_score=ai_report.total_score,
        ai_passed=True,
        human_score=human_feedback.human_score,
        human_decision="approve",
        score_delta=delta,
        auto_approved=False,
        export_eligible=True,
        final_status="APPROVED_BY_HUMAN",
        notes=notes,
    )
