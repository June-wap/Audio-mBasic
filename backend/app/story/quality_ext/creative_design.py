"""Q2 Creative Story & Character Architect Extension (V1.2 SCRIPT ONLY).

Offline, deterministic creative planning models, hybrid idea selector,
Character DNA & Decision Model validator, Plot Causality Graph analyzer,
and pre-writing validators before P06.

Does NOT modify any Codex-owned modules; integrates strictly via adapters
compatible with ``backend.app.story.schemas``, ``similarity``, and
``quality_ext.contracts``.
"""

from __future__ import annotations

import math
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..context import count as chapter_count_for_duration
from ..schemas import Bible, Character, Idea, Outline
from ..similarity import canonical
from .contracts import ExtendedFinding

# ---------------------------------------------------------------------------
# 1. Creative Idea Selection (5-10 candidates, weighted rubric = 100, hybrid)
# ---------------------------------------------------------------------------

IDEA_RUBRIC_WEIGHTS: dict[str, int] = {
    "originality": 25,
    "audience_curiosity": 20,
    "conflict_potential": 20,
    "plot_twist_potential": 15,
    "emotion": 10,
    "genre_duration_fit": 10,
}

assert sum(IDEA_RUBRIC_WEIGHTS.values()) == 100


class IdeaRubricScores(BaseModel):
    """Weighted idea evaluation rubric summing to max 100."""

    model_config = ConfigDict(extra="forbid")

    originality: float = Field(ge=0.0, le=25.0)
    audience_curiosity: float = Field(ge=0.0, le=20.0)
    conflict_potential: float = Field(ge=0.0, le=20.0)
    plot_twist_potential: float = Field(ge=0.0, le=15.0)
    emotion: float = Field(ge=0.0, le=10.0)
    genre_duration_fit: float = Field(ge=0.0, le=10.0)

    def total_score(self) -> float:
        return round(
            self.originality
            + self.audience_curiosity
            + self.conflict_potential
            + self.plot_twist_potential
            + self.emotion
            + self.genre_duration_fit,
            2,
        )


class CandidateIdea(BaseModel):
    """Structured creative idea candidate for P01/P02 hybrid selection."""

    model_config = ConfigDict(extra="forbid")

    idea_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    premise: str = Field(min_length=1)
    protagonist: str = Field(min_length=1)
    main_conflict: str = Field(min_length=1)
    unique_selling_point: str = Field(min_length=1)
    emotional_promise: str = Field(min_length=1)
    plot_twist_potential: str = Field(min_length=1)
    ending_potential: str = Field(min_length=1)
    genres: list[str] = Field(min_length=1)
    tropes: list[str] = Field(default_factory=list)
    # Optional fields for richer Codex adapter mapping & AI self-scoring
    hook: str = ""
    antagonist_motive: str = ""
    stakes: str = ""
    ai_scores: IdeaRubricScores | None = None


class IdeaCandidateBatch(BaseModel):
    """Single structured request holding 5-10 candidate ideas."""

    model_config = ConfigDict(extra="forbid")

    candidates: list[CandidateIdea] = Field(min_length=5, max_length=10)

    @model_validator(mode="after")
    def _unique_ids(self) -> "IdeaCandidateBatch":
        ids = [c.idea_id for c in self.candidates]
        if len(set(ids)) != len(ids):
            raise ValueError("Danh sách candidate idea_id không được trùng lặp.")
        return self


class IdeaEvaluation(BaseModel):
    """Deterministic + hybrid evaluation result for one candidate idea."""

    model_config = ConfigDict(extra="forbid")

    idea_id: str
    ai_raw_score: float = Field(ge=0.0, le=100.0)
    completeness_score: float = Field(ge=0.0, le=100.0)
    max_similarity: float = Field(ge=0.0, le=1.0)
    most_similar_premise: str = ""
    similarity_penalty: float = Field(ge=0.0)
    final_score: float = Field(ge=0.0, le=100.0)
    status: Literal["selected", "accepted", "penalized", "rejected"]
    reasons: list[str] = Field(default_factory=list)


class IdeaSelectionResult(BaseModel):
    """Aggregate output of hybrid idea selection."""

    model_config = ConfigDict(extra="forbid")

    selected: CandidateIdea | None
    evaluations: list[IdeaEvaluation]
    rejected_ids: list[str] = Field(default_factory=list)
    findings: list[ExtendedFinding] = Field(default_factory=list)


def _ngrams(tokens: list[str], n: int) -> set[tuple[str, ...]]:
    if len(tokens) < n:
        return {tuple(tokens)} if tokens else set()
    return set(zip(*(tokens[i:] for i in range(n))))


def compute_premise_similarity(left: str, right: str) -> dict[str, float]:
    """Compute local offline similarity reusing Codex's ``similarity.canonical``."""
    norm_l = canonical(left)
    norm_r = canonical(right)
    if not norm_l or not norm_r:
        return {
            "exact_canonical": 0.0,
            "token_jaccard": 0.0,
            "ngram3_jaccard": 0.0,
            "ngram5_jaccard": 0.0,
            "combined": 0.0,
        }

    if norm_l == norm_r:
        return {
            "exact_canonical": 1.0,
            "token_jaccard": 1.0,
            "ngram3_jaccard": 1.0,
            "ngram5_jaccard": 1.0,
            "combined": 1.0,
        }

    tok_l = norm_l.split()
    tok_r = norm_r.split()
    set_l, set_r = set(tok_l), set(tok_r)
    token_jaccard = len(set_l & set_r) / max(1, len(set_l | set_r))

    g3_l, g3_r = _ngrams(tok_l, 3), _ngrams(tok_r, 3)
    ngram3_jaccard = len(g3_l & g3_r) / max(1, len(g3_l | g3_r))

    g5_l, g5_r = _ngrams(tok_l, 5), _ngrams(tok_r, 5)
    ngram5_jaccard = len(g5_l & g5_r) / max(1, len(g5_l | g5_r))

    weighted = 0.55 * token_jaccard + 0.45 * ngram3_jaccard
    combined = min(1.0, max(weighted, ngram5_jaccard))
    return {
        "exact_canonical": 0.0,
        "token_jaccard": round(token_jaccard, 4),
        "ngram3_jaccard": round(ngram3_jaccard, 4),
        "ngram5_jaccard": round(ngram5_jaccard, 4),
        "combined": round(combined, 4),
    }


def _field_substance_ratio(text: str, min_words: int) -> float:
    words = canonical(text).split()
    if not words:
        return 0.0
    return min(1.0, len(words) / float(min_words))


def _deterministic_completeness(
    candidate: CandidateIdea,
    target_genres: list[str] | None = None,
) -> tuple[float, list[str]]:
    """Score candidate completeness deterministically (0-100) using rubric weights."""
    reasons: list[str] = []
    # Map fields onto the exact IDEA_RUBRIC_WEIGHTS (sum = 100)
    orig_r = (
        0.5 * _field_substance_ratio(candidate.unique_selling_point, 5)
        + 0.5 * _field_substance_ratio(candidate.premise, 8)
    )
    curiosity_r = (
        0.4 * _field_substance_ratio(candidate.title, 3)
        + 0.6 * _field_substance_ratio(candidate.hook or candidate.premise, 6)
    )
    conflict_r = (
        0.5 * _field_substance_ratio(candidate.main_conflict, 6)
        + 0.5 * _field_substance_ratio(candidate.protagonist, 4)
    )
    twist_r = (
        0.6 * _field_substance_ratio(candidate.plot_twist_potential, 5)
        + 0.4 * _field_substance_ratio(candidate.ending_potential, 5)
    )
    emotion_r = _field_substance_ratio(candidate.emotional_promise, 5)

    if target_genres:
        target_set = {canonical(g) for g in target_genres if canonical(g)}
        cand_set = {canonical(g) for g in candidate.genres if canonical(g)}
        genre_r = len(target_set & cand_set) / max(1, len(target_set))
        if genre_r == 0.0:
            reasons.append("Thể loại không khớp mục tiêu yêu cầu.")
    else:
        genre_r = 1.0 if candidate.genres else 0.0

    score = (
        orig_r * IDEA_RUBRIC_WEIGHTS["originality"]
        + curiosity_r * IDEA_RUBRIC_WEIGHTS["audience_curiosity"]
        + conflict_r * IDEA_RUBRIC_WEIGHTS["conflict_potential"]
        + twist_r * IDEA_RUBRIC_WEIGHTS["plot_twist_potential"]
        + emotion_r * IDEA_RUBRIC_WEIGHTS["emotion"]
        + genre_r * IDEA_RUBRIC_WEIGHTS["genre_duration_fit"]
    )
    if orig_r < 0.6:
        reasons.append("Premise hoặc điểm độc đáo còn quá sơ sài.")
    if conflict_r < 0.6:
        reasons.append("Nhân vật chính hoặc xung đột trung tâm chưa đủ rõ.")
    if twist_r < 0.6:
        reasons.append("Bước ngoặt hoặc hướng kết chưa đủ cụ thể.")
    return round(score, 2), reasons


def select_best_idea(
    batch: IdeaCandidateBatch,
    existing_premises: list[str] | None = None,
    *,
    reject_similarity_threshold: float = 0.72,
    penalty_similarity_threshold: float = 0.40,
    target_genres: list[str] | None = None,
) -> IdeaSelectionResult:
    """Hybrid idea selector combining deterministic completeness, similarity penalty/rejection,
    and optional AI rubric scores. NEVER selects purely by AI self-score.
    """
    library = [p for p in (existing_premises or []) if p and p.strip()]
    evaluations: list[IdeaEvaluation] = []
    rejected_ids: list[str] = []
    findings: list[ExtendedFinding] = []

    for candidate in batch.candidates:
        completeness, reasons = _deterministic_completeness(candidate, target_genres)
        ai_raw = candidate.ai_scores.total_score() if candidate.ai_scores else completeness

        # Never trust AI self-score blindly: blend with deterministic completeness
        # and cap AI inflation when deterministic fields are thin.
        if candidate.ai_scores is not None:
            capped_ai = min(ai_raw, completeness + 20.0)
            base_score = 0.45 * completeness + 0.55 * capped_ai
            if ai_raw - completeness > 25.0:
                reasons.append("AI tự chấm cao bất thường so với độ đầy đủ thực tế; đã giới hạn điểm.")
        else:
            base_score = completeness

        # Compare against existing library premises (both premise alone & combined signature)
        max_sim = 0.0
        most_similar = ""
        cand_sig = f"{candidate.title} {candidate.premise} {candidate.main_conflict}"
        for existing in library:
            sim_direct = compute_premise_similarity(candidate.premise, existing)["combined"]
            sim_sig = compute_premise_similarity(cand_sig, existing)["combined"]
            sim = max(sim_direct, sim_sig)
            if sim > max_sim:
                max_sim = sim
                most_similar = existing

        penalty = 0.0
        status: Literal["selected", "accepted", "penalized", "rejected"] = "accepted"

        if max_sim >= reject_similarity_threshold:
            status = "rejected"
            penalty = round(base_score, 2)
            final_score = 0.0
            rejected_ids.append(candidate.idea_id)
            reasons.append(
                f"Loại do trùng lặp premise với thư viện (similarity={max_sim:.2f} >= {reject_similarity_threshold:.2f})."
            )
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q2-IDEA-DUP-{candidate.idea_id}",
                    rule_id="Q2_IDEA_DUPLICATE_PREMISE",
                    category="originality",
                    severity="high",
                    confidence=round(min(1.0, max_sim), 2),
                    chapter_id=0,
                    evidence=f"{candidate.idea_id}: '{candidate.premise[:90]}' ~ '{most_similar[:70]}'",
                    expected_behavior=f"Premise mới có độ trùng < {reject_similarity_threshold:.2f}.",
                    actual_behavior=f"Độ tương đồng premise đạt {max_sim:.2f}.",
                    root_cause="Ý tưởng lặp tiền đề đã có trong thư viện.",
                    revision_instruction="Thay đổi xung đột trung tâm, bối cảnh hoặc bước ngoặt để tạo tiền đề mới.",
                    verification_status="CONFIRMED",
                    source_layer="deterministic",
                )
            )
        else:
            if max_sim >= penalty_similarity_threshold:
                span = max(0.01, reject_similarity_threshold - penalty_similarity_threshold)
                ratio = (max_sim - penalty_similarity_threshold) / span
                penalty = round(ratio * 35.0, 2)
                status = "penalized"
                reasons.append(
                    f"Phạt điểm do tương đồng một phần với thư viện (similarity={max_sim:.2f}, -{penalty:.1f} điểm)."
                )
            final_score = round(max(0.0, min(100.0, base_score - penalty)), 2)

        evaluations.append(
            IdeaEvaluation(
                idea_id=candidate.idea_id,
                ai_raw_score=round(ai_raw, 2),
                completeness_score=completeness,
                max_similarity=round(max_sim, 4),
                most_similar_premise=most_similar,
                similarity_penalty=penalty,
                final_score=final_score,
                status=status,
                reasons=reasons,
            )
        )

    viable = [ev for ev in evaluations if ev.status != "rejected"]
    selected_candidate: CandidateIdea | None = None
    if viable:
        viable.sort(
            key=lambda e: (e.final_score, -e.max_similarity, e.completeness_score, e.idea_id),
            reverse=True,
        )
        best_id = viable[0].idea_id
        for ev in evaluations:
            if ev.idea_id == best_id:
                ev.status = "selected"
                break
        selected_candidate = next(c for c in batch.candidates if c.idea_id == best_id)
    else:
        findings.append(
            ExtendedFinding(
                finding_id="Q2-IDEA-NONE-VIABLE",
                rule_id="Q2_NO_VIABLE_IDEA",
                category="originality",
                severity="critical",
                confidence=1.0,
                chapter_id=0,
                evidence=f"Tất cả {len(batch.candidates)} ý tưởng đều bị loại do trùng lặp.",
                expected_behavior="Có ít nhất 1 ý tưởng khác biệt đạt chuẩn chọn lọc.",
                actual_behavior="Không có ý tưởng hợp lệ nào sau khi lọc trùng.",
                root_cause="Toàn bộ batch ý tưởng trùng premise với thư viện hiện có.",
                revision_instruction="Tạo lại batch 5-10 ý tưởng với tiền đề và xung đột khác biệt hoàn toàn.",
                verification_status="CONFIRMED",
                source_layer="deterministic",
            )
        )

    return IdeaSelectionResult(
        selected=selected_candidate,
        evaluations=evaluations,
        rejected_ids=rejected_ids,
        findings=findings,
    )


def to_codex_idea(candidate: CandidateIdea) -> dict[str, str]:
    """Adapt ``CandidateIdea`` into a dict strictly compatible with Codex's ``schemas.Idea``."""
    payload = {
        "id": candidate.idea_id.strip(),
        "title": candidate.title.strip(),
        "hook": (candidate.hook or f"{candidate.title}: {candidate.emotional_promise}").strip(),
        "premise": candidate.premise.strip(),
        "protagonist_goal": candidate.protagonist.strip(),
        "antagonist_motive": (
            candidate.antagonist_motive or f"Cản trở mục tiêu trong xung đột: {candidate.main_conflict}"
        ).strip(),
        "central_conflict": candidate.main_conflict.strip(),
        "stakes": (candidate.stakes or candidate.emotional_promise).strip(),
        "twist": candidate.plot_twist_potential.strip(),
        "ending": candidate.ending_potential.strip(),
        "distinctive_element": candidate.unique_selling_point.strip(),
    }
    # Validate against Codex's actual Idea schema to guarantee zero drift
    Idea.model_validate(payload)
    return payload


# ---------------------------------------------------------------------------
# 2. Character DNA & Character Decision Model
# ---------------------------------------------------------------------------


class CharacterArcStage(BaseModel):
    """One milestone along a character's internal/external development arc."""

    model_config = ConfigDict(extra="forbid")

    stage: Literal["beginning", "catalyst", "midpoint", "crisis", "climax", "resolution"]
    chapter_hint: int = Field(default=1, ge=1)
    belief_or_state: str = Field(min_length=1)
    catalyst_event: str = ""
    behavioral_shift: str = ""


class CharacterDNA(BaseModel):
    """Deep psychological & narrative profile for major characters."""

    model_config = ConfigDict(extra="forbid")

    character_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    role: Literal[
        "protagonist",
        "antagonist",
        "deuteragonist",
        "ally",
        "mentor",
        "foil",
        "supporting",
    ] = "protagonist"
    is_major: bool = True
    external_goal: str = Field(min_length=1)
    internal_need: str = ""
    motivation: str = Field(min_length=1)
    fear: str = ""
    emotional_wound: str = ""
    strength: str = ""
    weakness: str = ""
    moral_boundaries: list[str] = Field(default_factory=list)
    secret: str = ""
    character_arc: list[CharacterArcStage] = Field(default_factory=list)
    relationships: dict[str, str] = Field(default_factory=dict)
    speech_characteristics: str = ""

    def missing_major_fields(self) -> list[str]:
        """Return required psychological DNA fields missing for a major character."""
        if not self.is_major:
            return []
        missing: list[str] = []
        scalar_fields = (
            "internal_need",
            "fear",
            "emotional_wound",
            "strength",
            "weakness",
            "secret",
            "speech_characteristics",
        )
        for field_name in scalar_fields:
            if not getattr(self, field_name).strip():
                missing.append(field_name)
        if not [b for b in self.moral_boundaries if b.strip()]:
            missing.append("moral_boundaries")
        if not self.character_arc:
            missing.append("character_arc")
        return missing


def from_codex_character(
    character: Character | dict[str, Any],
    *,
    role: Literal[
        "protagonist",
        "antagonist",
        "deuteragonist",
        "ally",
        "mentor",
        "foil",
        "supporting",
    ] = "supporting",
    is_major: bool = True,
) -> CharacterDNA:
    """Adapt Codex's minimal ``schemas.Character`` into ``CharacterDNA``."""
    codex_char = (
        character if isinstance(character, Character) else Character.model_validate(character)
    )
    return CharacterDNA(
        character_id=codex_char.id,
        name=codex_char.name,
        role=role,
        is_major=is_major,
        external_goal=codex_char.goal,
        motivation=codex_char.motive,
    )


def to_codex_character(dna: CharacterDNA) -> dict[str, str]:
    """Adapt ``CharacterDNA`` into a dict strictly compatible with Codex's ``schemas.Character``."""
    payload = {
        "id": dna.character_id.strip(),
        "name": dna.name.strip(),
        "goal": dna.external_goal.strip(),
        "motive": dna.motivation.strip(),
    }
    Character.model_validate(payload)
    return payload


class CharacterDecision(BaseModel):
    """Structured character decision model for motivation & consistency validation."""

    model_config = ConfigDict(extra="forbid")

    decision_id: str = Field(min_length=1)
    character_id: str = Field(min_length=1)
    chapter_id: int = Field(ge=1)
    goal: str = ""
    available_knowledge: list[str] = Field(default_factory=list)
    required_knowledge: list[str] = Field(default_factory=list)
    motivation: str = ""
    options: list[str] = Field(default_factory=list)
    action: str = ""
    risk: str = ""
    consequence: str = ""
    violates_moral_boundary: bool = False
    diverges_from_initial_profile: bool = False
    arc_transition_event: str = ""
    arc_stage_ref: str = ""


def _has_justified_arc_transition(
    character: CharacterDNA,
    decision: CharacterDecision,
) -> bool:
    """Return True when behavioral change is explained by a catalyst event or arc transition."""
    if decision.arc_transition_event.strip():
        return True
    for stage in character.character_arc:
        if stage.chapter_hint <= decision.chapter_id:
            if decision.arc_stage_ref and stage.stage != decision.arc_stage_ref:
                continue
            if stage.catalyst_event.strip() and stage.behavioral_shift.strip():
                return True
    return False


def validate_character_decision(
    character: CharacterDNA,
    decision: CharacterDecision,
) -> tuple[bool, list[ExtendedFinding]]:
    """Validate a character's decision against their Character DNA.

    Explicitly permits valid character development when an arc transition or
    catalyst event explains behavioral change instead of falsely flagging growth.
    """
    findings: list[ExtendedFinding] = []

    if decision.character_id != character.character_id:
        findings.append(
            ExtendedFinding(
                finding_id=f"Q2-DEC-ID-{decision.decision_id}",
                rule_id="Q2_DECISION_CHARACTER_MISMATCH",
                category="character_motivation",
                severity="high",
                confidence=1.0,
                chapter_id=decision.chapter_id,
                evidence=f"decision.character_id={decision.character_id} != {character.character_id}",
                expected_behavior="Quyết định phải gắn đúng mã nhân vật trong Character DNA.",
                actual_behavior="Mã nhân vật không khớp.",
                root_cause="Gán sai character_id cho quyết định.",
                revision_instruction="Đối chiếu lại character_id giữa hồ sơ và quyết định.",
                verification_status="CONFIRMED",
                source_layer="deterministic",
            )
        )

    missing_core = [
        name
        for name in ("goal", "motivation", "action", "consequence")
        if not getattr(decision, name).strip()
    ]
    if missing_core:
        findings.append(
            ExtendedFinding(
                finding_id=f"Q2-DEC-CORE-{decision.decision_id}",
                rule_id="Q2_DECISION_INCOMPLETE",
                category="character_motivation",
                severity="high",
                confidence=1.0,
                chapter_id=decision.chapter_id,
                evidence=f"Thiếu trường cốt lõi: {', '.join(missing_core)}",
                expected_behavior="Mỗi quyết định lớn cần đủ goal, motivation, action và consequence.",
                actual_behavior=f"Thiếu {len(missing_core)} trường bắt buộc.",
                root_cause="Mô hình quyết định nhân vật chưa hoàn chỉnh.",
                revision_instruction="Bổ sung rõ mục tiêu, động cơ, hành động và hệ quả của quyết định.",
                verification_status="CONFIRMED",
                source_layer="deterministic",
            )
        )

    missing_context: list[str] = []
    if not [k for k in decision.available_knowledge if k.strip()]:
        missing_context.append("available_knowledge")
    if not [o for o in decision.options if o.strip()]:
        missing_context.append("options")
    if not decision.risk.strip():
        missing_context.append("risk")
    if missing_context:
        findings.append(
            ExtendedFinding(
                finding_id=f"Q2-DEC-CTX-{decision.decision_id}",
                rule_id="Q2_DECISION_WEAK_CONTEXT",
                category="character_motivation",
                severity="medium",
                confidence=0.95,
                chapter_id=decision.chapter_id,
                evidence=f"Thiếu ngữ cảnh quyết định: {', '.join(missing_context)}",
                expected_behavior="Quyết định cần nêu thông tin hiện có, các lựa chọn và rủi ro.",
                actual_behavior=f"Thiếu {', '.join(missing_context)}.",
                root_cause="Quyết định thiếu lựa chọn hoặc đánh đổi rủi ro.",
                revision_instruction="Làm rõ các lựa chọn khả dĩ, thông tin nhân vật biết và rủi ro phải chịu.",
                verification_status="CONFIRMED",
                source_layer="deterministic",
            )
        )

    # Knowledge leak check: character cannot act on facts outside available_knowledge
    if decision.required_knowledge:
        avail_norm = {canonical(k) for k in decision.available_knowledge if canonical(k)}
        unseen = [
            req
            for req in decision.required_knowledge
            if canonical(req) and canonical(req) not in avail_norm
        ]
        if unseen:
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q2-DEC-KNOW-{decision.decision_id}",
                    rule_id="Q2_DECISION_UNKNOWN_KNOWLEDGE",
                    category="continuity",
                    severity="high",
                    confidence=0.95,
                    chapter_id=decision.chapter_id,
                    evidence=f"Nhân vật dùng thông tin chưa biết: {', '.join(unseen)}",
                    expected_behavior="Nhân vật chỉ ra quyết định dựa trên available_knowledge.",
                    actual_behavior="Hành động phụ thuộc vào dữ kiện nhân vật chưa tiếp cận.",
                    root_cause="Rò rỉ góc nhìn / nhân vật biết trước thông tin.",
                    revision_instruction="Thêm cảnh hé lộ dữ kiện trước đó hoặc đổi hành động theo thông tin hiện có.",
                    verification_status="CONFIRMED",
                    source_layer="deterministic",
                )
            )

    # Behavioral shift / moral boundary check (allows justified character growth!)
    if decision.violates_moral_boundary or decision.diverges_from_initial_profile:
        if not _has_justified_arc_transition(character, decision):
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q2-DEC-OOC-{decision.decision_id}",
                    rule_id="Q2_DECISION_UNJUSTIFIED_OOC",
                    category="character_motivation",
                    severity="high",
                    confidence=0.9,
                    chapter_id=decision.chapter_id,
                    evidence=f"{character.name} hành động '{decision.action[:80]}' trái hồ sơ ban đầu nhưng không có xúc tác chuyển biến.",
                    expected_behavior="Thay đổi hành vi hoặc vượt ranh giới đạo đức phải có sự kiện xúc tác / arc transition.",
                    actual_behavior="Không tìm thấy arc_transition_event hoặc chặng arc có catalyst_event giải thích.",
                    root_cause="Nhân vật hành xử lệch tâm lý (OOC) không có bước chuyển hợp lý.",
                    revision_instruction="Bổ sung sự kiện xúc tác/chặng chuyển biến tâm lý trước quyết định hoặc giữ hành động đúng ranh giới.",
                    verification_status="CONFIRMED",
                    source_layer="deterministic",
                )
            )

    passed = not any(f.is_blocking() for f in findings)
    return passed, findings


# ---------------------------------------------------------------------------
# 3. Plot Causality Graph
# ---------------------------------------------------------------------------


class CausalEvent(BaseModel):
    """Major plot event node in the causality graph."""

    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(min_length=1)
    cause: str = ""
    decision: str = ""
    action: str = ""
    obstacle: str = ""
    consequence: str = ""
    dependencies: list[str] = Field(default_factory=list)
    related_characters: list[str] = Field(default_factory=list)
    chapter_assignment: int = Field(ge=1)
    is_inciting_incident: bool = False
    is_coincidence: bool = False
    is_climax: bool = False
    is_ending: bool = False


class PlotCausalityGraph(BaseModel):
    """Directed acyclic causality graph of major story events."""

    model_config = ConfigDict(extra="forbid")

    events: list[CausalEvent] = Field(default_factory=list)
    max_coincidence_ratio: float = Field(default=0.15, ge=0.0, le=1.0)
    max_coincidence_count: int = Field(default=1, ge=0)


class CausalityReport(BaseModel):
    """Deterministic analysis output for a PlotCausalityGraph."""

    model_config = ConfigDict(extra="forbid")

    passed: bool
    event_count: int
    coincidence_count: int
    coincidence_ratio: float
    climax_event_ids: list[str] = Field(default_factory=list)
    ending_event_ids: list[str] = Field(default_factory=list)
    findings: list[ExtendedFinding] = Field(default_factory=list)


def _find_cycles(event_map: dict[str, CausalEvent]) -> list[list[str]]:
    """Detect directed cycles in dependency graph via 3-color DFS."""
    color: dict[str, int] = {eid: 0 for eid in event_map}
    stack: list[str] = []
    cycles: list[list[str]] = []

    def dfs(node: str) -> None:
        color[node] = 1
        stack.append(node)
        for dep in event_map[node].dependencies:
            if dep not in event_map:
                continue
            if color[dep] == 1:
                idx = stack.index(dep)
                cycles.append(stack[idx:] + [dep])
            elif color[dep] == 0:
                dfs(dep)
        stack.pop()
        color[node] = 2

    for eid in event_map:
        if color[eid] == 0:
            dfs(eid)
    return cycles


def _ancestors(event_id: str, event_map: dict[str, CausalEvent]) -> set[str]:
    visited: set[str] = set()
    queue = list(event_map[event_id].dependencies)
    while queue:
        curr = queue.pop()
        if curr in visited or curr not in event_map:
            continue
        visited.add(curr)
        queue.extend(event_map[curr].dependencies)
    return visited


def analyze_plot_causality(
    graph: PlotCausalityGraph,
    *,
    known_character_ids: set[str] | None = None,
    total_chapters: int | None = None,
) -> CausalityReport:
    """Deterministically analyze a PlotCausalityGraph for structural plot defects."""
    findings: list[ExtendedFinding] = []
    events = graph.events

    if not events:
        findings.append(
            ExtendedFinding(
                finding_id="Q2-GRAPH-EMPTY",
                rule_id="Q2_CAUSALITY_EMPTY",
                category="plot_causality",
                severity="high",
                confidence=1.0,
                chapter_id=0,
                evidence="PlotCausalityGraph không có sự kiện nào.",
                expected_behavior="Đồ thị nhân quả phải chứa các sự kiện cốt truyện chính.",
                actual_behavior="Danh sách sự kiện rỗng.",
                root_cause="Chưa lập đồ thị nhân quả trước khi viết.",
                revision_instruction="Bổ sung chuỗi sự kiện nhân quả từ biến cố mở đầu đến cao trào và kết cục.",
                verification_status="CONFIRMED",
                source_layer="deterministic",
            )
        )
        return CausalityReport(
            passed=False,
            event_count=0,
            coincidence_count=0,
            coincidence_ratio=0.0,
            findings=findings,
        )

    event_map: dict[str, CausalEvent] = {}
    for ev in events:
        if ev.event_id in event_map:
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q2-GRAPH-DUP-{ev.event_id}",
                    rule_id="Q2_CAUSALITY_DUPLICATE_EVENT",
                    category="plot_causality",
                    severity="high",
                    confidence=1.0,
                    chapter_id=ev.chapter_assignment,
                    evidence=f"Trùng mã sự kiện {ev.event_id}.",
                    expected_behavior="Mỗi sự kiện có event_id duy nhất.",
                    actual_behavior=f"event_id '{ev.event_id}' xuất hiện nhiều lần.",
                    root_cause="Đặt trùng ID sự kiện trong đồ thị.",
                    revision_instruction="Đổi event_id thành duy nhất và cập nhật dependencies.",
                    verification_status="CONFIRMED",
                    source_layer="deterministic",
                )
            )
        event_map[ev.event_id] = ev

    min_chapter = min(ev.chapter_assignment for ev in events)
    climax_ids = [ev.event_id for ev in events if ev.is_climax]
    ending_ids = [ev.event_id for ev in events if ev.is_ending]

    # 1. Cycle detection
    for idx, cycle in enumerate(_find_cycles(event_map), start=1):
        findings.append(
            ExtendedFinding(
                finding_id=f"Q2-GRAPH-CYCLE-{idx}",
                rule_id="Q2_PLOT_HOLE_CYCLE",
                category="plot_causality",
                severity="critical",
                confidence=1.0,
                chapter_id=event_map[cycle[0]].chapter_assignment,
                evidence=" -> ".join(cycle),
                expected_behavior="Đồ thị nhân quả phải phi chu trình (DAG).",
                actual_behavior=f"Phát hiện vòng lặp nhân quả: {' -> '.join(cycle)}.",
                root_cause="Quan hệ phụ thuộc tạo vòng lặp thời gian/nguyên nhân.",
                revision_instruction="Phá vỡ vòng lặp phụ thuộc để nguyên nhân luôn đi trước hệ quả.",
                verification_status="CONFIRMED",
                source_layer="deterministic",
            )
        )

    # 2. Per-event checks
    for ev in events:
        # Missing/unknown dependencies & temporal breaks
        valid_deps: list[CausalEvent] = []
        for dep_id in ev.dependencies:
            if dep_id not in event_map:
                findings.append(
                    ExtendedFinding(
                        finding_id=f"Q2-HOLE-DEP-{ev.event_id}-{dep_id}",
                        rule_id="Q2_PLOT_HOLE_MISSING_DEPENDENCY",
                        category="plot_causality",
                        severity="high",
                        confidence=1.0,
                        chapter_id=ev.chapter_assignment,
                        evidence=f"Sự kiện {ev.event_id} phụ thuộc '{dep_id}' không tồn tại.",
                        expected_behavior="Mọi dependency phải trỏ tới event_id đã định nghĩa.",
                        actual_behavior=f"Không tìm thấy sự kiện '{dep_id}'.",
                        root_cause="Lỗ hổng cốt truyện do thiếu sự kiện tiền đề.",
                        revision_instruction=f"Thêm sự kiện '{dep_id}' hoặc sửa dependencies của {ev.event_id}.",
                        verification_status="CONFIRMED",
                        source_layer="deterministic",
                    )
                )
            else:
                dep_ev = event_map[dep_id]
                valid_deps.append(dep_ev)
                if dep_ev.chapter_assignment > ev.chapter_assignment:
                    findings.append(
                        ExtendedFinding(
                            finding_id=f"Q2-HOLE-TIME-{ev.event_id}-{dep_id}",
                            rule_id="Q2_PLOT_HOLE_TEMPORAL_BREAK",
                            category="plot_causality",
                            severity="high",
                            confidence=1.0,
                            chapter_id=ev.chapter_assignment,
                            evidence=f"{ev.event_id} (ch.{ev.chapter_assignment}) phụ thuộc {dep_id} (ch.{dep_ev.chapter_assignment}).",
                            expected_behavior="Sự kiện tiền đề phải xảy ra trước hoặc cùng chương với hệ quả.",
                            actual_behavior="Hệ quả xảy ra ở chương sớm hơn nguyên nhân.",
                            root_cause="Đảo ngược trình tự thời gian nhân quả.",
                            revision_instruction="Sắp xếp lại chapter_assignment hoặc điều chỉnh quan hệ phụ thuộc.",
                            verification_status="CONFIRMED",
                            source_layer="deterministic",
                        )
                    )

        # Unsupported event (empty cause & not opening inciting incident)
        if not ev.cause.strip() and not ev.is_inciting_incident:
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q2-UNSUP-{ev.event_id}",
                    rule_id="Q2_UNSUPPORTED_EVENT",
                    category="plot_causality",
                    severity="high",
                    confidence=1.0,
                    chapter_id=ev.chapter_assignment,
                    evidence=f"Sự kiện {ev.event_id} (ch.{ev.chapter_assignment}) thiếu nguyên nhân (cause).",
                    expected_behavior="Mọi sự kiện ngoài biến cố mở đầu phải có nguyên nhân rõ ràng.",
                    actual_behavior="Trường cause rỗng.",
                    root_cause="Sự kiện xuất hiện đột ngột không có nguyên nhân dẫn dắt.",
                    revision_instruction="Bổ sung nguyên nhân trực tiếp và liên kết với sự kiện trước đó.",
                    verification_status="CONFIRMED",
                    source_layer="deterministic",
                )
            )
        elif ev.chapter_assignment > min_chapter and not ev.dependencies and not ev.is_inciting_incident:
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q2-ISOLATED-{ev.event_id}",
                    rule_id="Q2_PLOT_HOLE_DISCONNECTED_EVENT",
                    category="plot_causality",
                    severity="high",
                    confidence=0.95,
                    chapter_id=ev.chapter_assignment,
                    evidence=f"Sự kiện {ev.event_id} ở chương {ev.chapter_assignment} không liên kết với bất kỳ sự kiện trước nào.",
                    expected_behavior="Sự kiện sau chương mở đầu phải nối mạch nhân quả với ít nhất 1 sự kiện trước.",
                    actual_behavior="dependencies rỗng.",
                    root_cause="Đứt gãy mạch nhân quả giữa các chương.",
                    revision_instruction="Liên kết sự kiện này với sự kiện tiền đề phù hợp.",
                    verification_status="CONFIRMED",
                    source_layer="deterministic",
                )
            )

        # Deus ex machina: climax with no prior setup or resolved purely by coincidence
        if ev.is_climax:
            all_deps_coincidence = bool(valid_deps) and all(d.is_coincidence for d in valid_deps)
            if not valid_deps or ev.is_coincidence or all_deps_coincidence:
                findings.append(
                    ExtendedFinding(
                        finding_id=f"Q2-DEM-{ev.event_id}",
                        rule_id="Q2_DEUS_EX_MACHINA",
                        category="plot_causality",
                        severity="critical",
                        confidence=1.0,
                        chapter_id=ev.chapter_assignment,
                        evidence=f"Cao trào {ev.event_id} thiếu thiết lập trước hoặc giải quyết bằng trùng hợp.",
                        expected_behavior="Cao trào phải được chuẩn bị bởi các sự kiện tiền đề có nhân quả.",
                        actual_behavior="Cao trào không có dependency hợp lệ hoặc dựa vào sự kiện trùng hợp.",
                        root_cause="Deus ex machina phá vỡ tính thuyết phục của cao trào.",
                        revision_instruction="Gieo chi tiết chuẩn bị ở các chương trước và nối dependency tới cao trào.",
                        verification_status="CONFIRMED",
                        source_layer="deterministic",
                    )
                )

        # Weak conflict (missing obstacle or consequence)
        missing_conflict_parts: list[str] = []
        if not ev.obstacle.strip() and not ev.is_ending:
            missing_conflict_parts.append("obstacle")
        if not ev.consequence.strip():
            missing_conflict_parts.append("consequence")
        if missing_conflict_parts:
            sev: Literal["high", "medium"] = (
                "high" if (ev.is_climax or len(missing_conflict_parts) == 2) else "medium"
            )
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q2-WEAK-CONF-{ev.event_id}",
                    rule_id="Q2_WEAK_CONFLICT",
                    category="conflict",
                    severity=sev,
                    confidence=0.95,
                    chapter_id=ev.chapter_assignment,
                    evidence=f"Sự kiện {ev.event_id} thiếu {', '.join(missing_conflict_parts)}.",
                    expected_behavior="Mỗi sự kiện lớn cần có trở ngại (obstacle) và hệ quả (consequence).",
                    actual_behavior=f"Thiếu {', '.join(missing_conflict_parts)}.",
                    root_cause="Xung đột yếu, thiếu ma sát kịch tính hoặc thiếu hệ quả đẩy truyện đi tiếp.",
                    revision_instruction="Bổ sung lực cản cụ thể và hệ quả làm thay đổi trạng thái câu chuyện.",
                    verification_status="CONFIRMED",
                    source_layer="deterministic",
                )
            )

        # Unsupported ending
        if ev.is_ending:
            anc = _ancestors(ev.event_id, event_map)
            linked_to_climax = (not climax_ids) or bool(anc & set(climax_ids))
            if not valid_deps or not linked_to_climax:
                findings.append(
                    ExtendedFinding(
                        finding_id=f"Q2-UNSUP-END-{ev.event_id}",
                        rule_id="Q2_UNSUPPORTED_ENDING",
                        category="ending_payoff",
                        severity="high",
                        confidence=1.0,
                        chapter_id=ev.chapter_assignment,
                        evidence=f"Kết cục {ev.event_id} không nối nhân quả với cao trào/sự kiện trước.",
                        expected_behavior="Kết cục phải là hệ quả trực tiếp hoặc gián tiếp từ cao trào và các sự kiện trước.",
                        actual_behavior="Ending đứng tách rời hoặc không có đường dẫn từ climax.",
                        root_cause="Kết truyện thiếu nền tảng nhân quả (unsupported ending).",
                        revision_instruction="Liên kết sự kiện kết cục với hệ quả của cao trào.",
                        verification_status="CONFIRMED",
                        source_layer="deterministic",
                    )
                )

        # Optional known character validation
        if known_character_ids is not None:
            unknown_chars = [c for c in ev.related_characters if c not in known_character_ids]
            if unknown_chars:
                findings.append(
                    ExtendedFinding(
                        finding_id=f"Q2-EVT-CHAR-{ev.event_id}",
                        rule_id="Q2_UNKNOWN_EVENT_CHARACTER",
                        category="continuity",
                        severity="high",
                        confidence=1.0,
                        chapter_id=ev.chapter_assignment,
                        evidence=f"Sự kiện {ev.event_id} nhắc nhân vật ngoài hồ sơ: {', '.join(unknown_chars)}.",
                        expected_behavior="Mọi nhân vật trong đồ thị nhân quả phải thuộc danh sách nhân vật đã khai báo.",
                        actual_behavior=f"Nhân vật không xác định: {', '.join(unknown_chars)}.",
                        root_cause="Nhân vật chưa có trong Story Bible / Character DNA.",
                        revision_instruction="Bổ sung nhân vật vào hồ sơ hoặc sửa related_characters.",
                        verification_status="CONFIRMED",
                        source_layer="deterministic",
                    )
                )

        # Optional chapter bounds check
        if total_chapters is not None and ev.chapter_assignment > total_chapters:
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q2-EVT-CHAP-{ev.event_id}",
                    rule_id="Q2_EVENT_CHAPTER_OUT_OF_RANGE",
                    category="timeline",
                    severity="high",
                    confidence=1.0,
                    chapter_id=ev.chapter_assignment,
                    evidence=f"Sự kiện {ev.event_id} gán chương {ev.chapter_assignment} > tổng {total_chapters} chương.",
                    expected_behavior=f"chapter_assignment nằm trong khoảng 1..{total_chapters}.",
                    actual_behavior=f"chapter_assignment={ev.chapter_assignment}.",
                    root_cause="Sự kiện vượt quá số chương của dàn ý.",
                    revision_instruction="Điều chỉnh chapter_assignment về trong phạm vi dàn ý.",
                    verification_status="CONFIRMED",
                    source_layer="deterministic",
                )
            )

    # 3. Excessive coincidences
    coincidence_count = sum(1 for ev in events if ev.is_coincidence)
    coincidence_ratio = round(coincidence_count / len(events), 4)
    if coincidence_count > graph.max_coincidence_count or (
        coincidence_count > 0 and coincidence_ratio > graph.max_coincidence_ratio
    ):
        findings.append(
            ExtendedFinding(
                finding_id="Q2-EXCESS-COINCIDENCE",
                rule_id="Q2_EXCESSIVE_COINCIDENCES",
                category="plot_causality",
                severity="high",
                confidence=1.0,
                chapter_id=0,
                evidence=(
                    f"Có {coincidence_count}/{len(events)} sự kiện trùng hợp "
                    f"(tỷ lệ {coincidence_ratio:.2%}, ngưỡng <= {graph.max_coincidence_ratio:.0%} và <= {graph.max_coincidence_count})."
                ),
                expected_behavior="Cốt truyện vận hành bằng lựa chọn nhân vật và nhân quả, không dựa vào trùng hợp.",
                actual_behavior=f"Tỷ lệ trùng hợp vượt ngưỡng ({coincidence_count} sự kiện).",
                root_cause="Lạm dụng sự kiện ngẫu nhiên để đẩy cốt truyện.",
                revision_instruction="Thay các sự kiện trùng hợp bằng quyết định chủ động hoặc hệ quả đã gieo trước.",
                verification_status="CONFIRMED",
                source_layer="deterministic",
            )
        )

    passed = not any(f.is_blocking() for f in findings)
    return CausalityReport(
        passed=passed,
        event_count=len(events),
        coincidence_count=coincidence_count,
        coincidence_ratio=coincidence_ratio,
        climax_event_ids=climax_ids,
        ending_event_ids=ending_ids,
        findings=findings,
    )


# ---------------------------------------------------------------------------
# 4. Pre-writing Validators (callable by Codex before P06)
# ---------------------------------------------------------------------------


class PrewritingValidationResult(BaseModel):
    """Structured result returned by ``validate_prewriting_package`` before P06."""

    model_config = ConfigDict(extra="forbid")

    passed: bool
    findings: list[ExtendedFinding] = Field(default_factory=list)
    checks_run: list[str] = Field(default_factory=list)


def _filled_str(value: str | None) -> bool:
    return bool(value and value.strip())


def validate_prewriting_package(
    *,
    idea: CandidateIdea | Idea | dict[str, Any],
    characters: list[CharacterDNA] | list[Character] | list[dict[str, Any]],
    outline: Outline | dict[str, Any],
    bible: Bible | dict[str, Any] | None = None,
    causality_graph: PlotCausalityGraph | None = None,
    decisions: list[CharacterDecision] | None = None,
    duration: Literal[30, 45, 60] = 30,
    target_genres: list[str] | None = None,
    existing_premises: list[str] | None = None,
    reject_similarity_threshold: float = 0.72,
) -> PrewritingValidationResult:
    """Comprehensive deterministic pre-writing gate callable by Codex before P06.

    Validates: idea quality, character motivation, outline structure, timeline
    ordering, genre fit, chapter objectives, conflict progression, climax
    placement, and ending payoff.
    """
    findings: list[ExtendedFinding] = []
    checks_run: list[str] = []

    # Normalize inputs
    outline_obj = outline if isinstance(outline, Outline) else Outline.model_validate(outline)
    bible_obj = (
        None
        if bible is None
        else (bible if isinstance(bible, Bible) else Bible.model_validate(bible))
    )

    dna_list: list[CharacterDNA] = []
    for ch in characters:
        if isinstance(ch, CharacterDNA):
            dna_list.append(ch)
        else:
            dna_list.append(from_codex_character(ch, is_major=False))
    dna_map = {c.character_id: c for c in dna_list}

    # --- 1. Idea quality ---
    checks_run.append("idea_quality")
    if isinstance(idea, CandidateIdea):
        idea_premise = idea.premise
        idea_fields = {
            "title": idea.title,
            "premise": idea.premise,
            "protagonist": idea.protagonist,
            "main_conflict": idea.main_conflict,
            "unique_selling_point": idea.unique_selling_point,
            "plot_twist_potential": idea.plot_twist_potential,
            "ending_potential": idea.ending_potential,
        }
        idea_genres = idea.genres
    else:
        idea_obj = idea if isinstance(idea, Idea) else Idea.model_validate(idea)
        idea_premise = idea_obj.premise
        idea_fields = {
            "title": idea_obj.title,
            "premise": idea_obj.premise,
            "protagonist_goal": idea_obj.protagonist_goal,
            "central_conflict": idea_obj.central_conflict,
            "twist": idea_obj.twist,
            "ending": idea_obj.ending,
            "distinctive_element": idea_obj.distinctive_element,
        }
        idea_genres = []

    empty_idea_fields = [k for k, v in idea_fields.items() if not _filled_str(v)]
    if empty_idea_fields:
        findings.append(
            ExtendedFinding(
                finding_id="Q2-PRE-IDEA-EMPTY",
                rule_id="Q2_PREWRITING_IDEA_INCOMPLETE",
                category="idea_quality",
                severity="high",
                confidence=1.0,
                chapter_id=0,
                evidence=f"Ý tưởng thiếu trường: {', '.join(empty_idea_fields)}.",
                expected_behavior="Ý tưởng đã chọn phải đầy đủ premise, xung đột, bước ngoặt và kết.",
                actual_behavior=f"Thiếu {', '.join(empty_idea_fields)}.",
                root_cause="Dữ liệu P01 chưa hoàn thiện.",
                revision_instruction="Hoàn thiện các trường bị trống của ý tưởng trước khi viết.",
                verification_status="CONFIRMED",
                source_layer="deterministic",
            )
        )

    if existing_premises:
        for existing in existing_premises:
            sim = compute_premise_similarity(idea_premise, existing)["combined"]
            if sim >= reject_similarity_threshold:
                findings.append(
                    ExtendedFinding(
                        finding_id="Q2-PRE-IDEA-DUP",
                        rule_id="Q2_IDEA_DUPLICATE_PREMISE",
                        category="idea_quality",
                        severity="high",
                        confidence=round(sim, 2),
                        chapter_id=0,
                        evidence=f"Premise trùng với thư viện (similarity={sim:.2f}).",
                        expected_behavior=f"Độ tương đồng premise < {reject_similarity_threshold:.2f}.",
                        actual_behavior=f"Độ tương đồng đạt {sim:.2f}.",
                        root_cause="Ý tưởng được chọn lặp tiền đề cũ.",
                        revision_instruction="Chọn ý tưởng khác hoặc làm mới tiền đề.",
                        verification_status="CONFIRMED",
                        source_layer="deterministic",
                    )
                )
                break

    # --- 2. Genre fit ---
    checks_run.append("genre_fit")
    if target_genres and idea_genres:
        t_set = {canonical(g) for g in target_genres if canonical(g)}
        i_set = {canonical(g) for g in idea_genres if canonical(g)}
        if not (t_set & i_set):
            findings.append(
                ExtendedFinding(
                    finding_id="Q2-PRE-GENRE-MISMATCH",
                    rule_id="Q2_PREWRITING_GENRE_MISMATCH",
                    category="genre_fit",
                    severity="high",
                    confidence=1.0,
                    chapter_id=0,
                    evidence=f"Ý tưởng thuộc {idea_genres} nhưng yêu cầu {target_genres}.",
                    expected_behavior="Thể loại của ý tưởng phải khớp với thể loại mục tiêu.",
                    actual_behavior="Không có giao nhau giữa thể loại ý tưởng và thể loại yêu cầu.",
                    root_cause="Lệch thể loại giữa bước chọn thể loại và ý tưởng.",
                    revision_instruction="Chỉnh lại ý tưởng hoặc chọn ý tưởng đúng thể loại đã khóa.",
                    verification_status="CONFIRMED",
                    source_layer="deterministic",
                )
            )

    # --- 3. Character motivation & DNA ---
    checks_run.append("character_motivation")
    if len(dna_list) < 2:
        findings.append(
            ExtendedFinding(
                finding_id="Q2-PRE-CHAR-COUNT",
                rule_id="Q2_PREWRITING_TOO_FEW_CHARACTERS",
                category="character_motivation",
                severity="high",
                confidence=1.0,
                chapter_id=0,
                evidence=f"Chỉ có {len(dna_list)} nhân vật.",
                expected_behavior="Truyện phải có ít nhất 2 nhân vật để tạo xung đột.",
                actual_behavior=f"Số nhân vật hiện tại: {len(dna_list)}.",
                root_cause="Hồ sơ nhân vật quá mỏng.",
                revision_instruction="Bổ sung ít nhất 1 nhân vật đối trọng hoặc đồng hành.",
                verification_status="CONFIRMED",
                source_layer="deterministic",
            )
        )

    for dna in dna_list:
        missing_dna = dna.missing_major_fields()
        if missing_dna:
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q2-PRE-DNA-{dna.character_id}",
                    rule_id="Q2_CHARACTER_DNA_INCOMPLETE",
                    category="character_motivation",
                    severity="high" if len(missing_dna) >= 4 else "medium",
                    confidence=1.0,
                    chapter_id=0,
                    evidence=f"Nhân vật chính {dna.name} ({dna.character_id}) thiếu: {', '.join(missing_dna)}.",
                    expected_behavior="Nhân vật chính phải có đủ Character DNA (internal_need, fear, wound, strength/weakness, moral_boundaries, secret, arc, speech).",
                    actual_behavior=f"Thiếu {len(missing_dna)} trường Character DNA.",
                    root_cause="Hồ sơ tâm lý nhân vật chính chưa đầy đủ trước khi viết.",
                    revision_instruction="Hoàn thiện các trường Character DNA còn thiếu cho nhân vật chính.",
                    verification_status="CONFIRMED",
                    source_layer="deterministic",
                )
            )

    if decisions:
        for dec in decisions:
            if dec.character_id in dna_map:
                _, dec_findings = validate_character_decision(dna_map[dec.character_id], dec)
                findings.extend(dec_findings)
            else:
                findings.append(
                    ExtendedFinding(
                        finding_id=f"Q2-PRE-DEC-UNKNOWN-{dec.decision_id}",
                        rule_id="Q2_DECISION_UNKNOWN_CHARACTER",
                        category="character_motivation",
                        severity="high",
                        confidence=1.0,
                        chapter_id=dec.chapter_id,
                        evidence=f"Quyết định {dec.decision_id} tham chiếu nhân vật '{dec.character_id}' không có trong hồ sơ.",
                        expected_behavior="Mọi quyết định phải gắn với nhân vật tồn tại trong hồ sơ.",
                        actual_behavior="Không tìm thấy character_id.",
                        root_cause="Nhân vật chưa được khai báo.",
                        revision_instruction="Khai báo nhân vật hoặc sửa character_id của quyết định.",
                        verification_status="CONFIRMED",
                        source_layer="deterministic",
                    )
                )

    # --- 4. Outline structure & 5. Timeline ordering ---
    checks_run.extend(["outline_structure", "timeline_ordering"])
    chapters = outline_obj.chapters
    expected_chapters = chapter_count_for_duration(duration)
    if not chapters:
        findings.append(
            ExtendedFinding(
                finding_id="Q2-PRE-OUTLINE-EMPTY",
                rule_id="Q2_PREWRITING_OUTLINE_EMPTY",
                category="outline_structure",
                severity="critical",
                confidence=1.0,
                chapter_id=0,
                evidence="Dàn ý không có chương nào.",
                expected_behavior=f"Dàn ý cho thời lượng {duration} phút cần {expected_chapters} chương.",
                actual_behavior="0 chương.",
                root_cause="Thiếu dàn ý P04.",
                revision_instruction="Lập dàn ý đầy đủ trước khi viết chương.",
                verification_status="CONFIRMED",
                source_layer="deterministic",
            )
        )
        return PrewritingValidationResult(passed=False, findings=findings, checks_run=checks_run)

    ordinals = [p.ordinal for p in chapters]
    if ordinals != list(range(1, len(chapters) + 1)):
        findings.append(
            ExtendedFinding(
                finding_id="Q2-PRE-TIMELINE-ORD",
                rule_id="Q2_PREWRITING_TIMELINE_ORDER",
                category="timeline",
                severity="high",
                confidence=1.0,
                chapter_id=0,
                evidence=f"Thứ tự chương không liên tục: {ordinals}.",
                expected_behavior=f"Thứ tự chương phải tăng dần 1..{len(chapters)}.",
                actual_behavior=f"Nhận được {ordinals}.",
                root_cause="Lỗi đánh số hoặc đảo thứ tự chương trong dàn ý.",
                revision_instruction="Sắp xếp lại thứ tự chương liên tục từ 1.",
                verification_status="CONFIRMED",
                source_layer="deterministic",
            )
        )

    if len(chapters) != expected_chapters:
        findings.append(
            ExtendedFinding(
                finding_id="Q2-PRE-CHAP-COUNT",
                rule_id="Q2_PREWRITING_CHAPTER_COUNT",
                category="outline_structure",
                severity="high",
                confidence=1.0,
                chapter_id=0,
                evidence=f"Có {len(chapters)} chương, kỳ vọng {expected_chapters} chương cho {duration} phút.",
                expected_behavior=f"Số chương khớp chuẩn {expected_chapters} chương.",
                actual_behavior=f"{len(chapters)} chương.",
                root_cause="Dàn ý lệch quy mô so với thời lượng đã chọn.",
                revision_instruction=f"Điều chỉnh dàn ý về đúng {expected_chapters} chương.",
                verification_status="CONFIRMED",
                source_layer="deterministic",
            )
        )

    total_units = sum(p.target_units for p in chapters)
    target_total = duration * 230
    if abs(total_units - target_total) > target_total * 0.10:
        findings.append(
            ExtendedFinding(
                finding_id="Q2-PRE-LENGTH",
                rule_id="Q2_PREWRITING_TARGET_LENGTH",
                category="outline_structure",
                severity="high",
                confidence=1.0,
                chapter_id=0,
                evidence=f"Tổng độ dài {total_units} lệch quá 10% so với chuẩn {target_total}.",
                expected_behavior=f"Tổng target_units trong khoảng ±10% của {target_total}.",
                actual_behavior=f"Tổng target_units = {total_units}.",
                root_cause="Phân bổ dung lượng chương không khớp thời lượng.",
                revision_instruction="Cân đối lại target_units giữa các chương.",
                verification_status="CONFIRMED",
                source_layer="deterministic",
            )
        )

    if bible_obj is not None and not _filled_str(bible_obj.fixed.timeline_constraints):
        findings.append(
            ExtendedFinding(
                finding_id="Q2-PRE-TIMELINE-CONST",
                rule_id="Q2_PREWRITING_MISSING_TIMELINE",
                category="timeline",
                severity="high",
                confidence=1.0,
                chapter_id=0,
                evidence="Story Bible thiếu timeline_constraints.",
                expected_behavior="Story Bible phải khóa mốc/ràng buộc thời gian.",
                actual_behavior="timeline_constraints rỗng.",
                root_cause="Chưa định nghĩa trục thời gian câu chuyện.",
                revision_instruction="Bổ sung timeline_constraints vào P03.",
                verification_status="CONFIRMED",
                source_layer="deterministic",
            )
        )

    # --- 6. Chapter objectives & 7. Conflict progression ---
    checks_run.extend(["chapter_objectives", "conflict_progression"])
    seen_goals: set[str] = set()
    for plan in chapters:
        missing_plan_parts: list[str] = []
        if not _filled_str(plan.goal):
            missing_plan_parts.append("goal")
        if not [e for e in plan.events if _filled_str(e)]:
            missing_plan_parts.append("events")
        if not [c for c in plan.characters if _filled_str(c)]:
            missing_plan_parts.append("characters")
        if not _filled_str(plan.transition):
            missing_plan_parts.append("transition")
        if missing_plan_parts:
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q2-PRE-CH-OBJ-{plan.ordinal}",
                    rule_id="Q2_PREWRITING_CHAPTER_OBJECTIVE",
                    category="chapter_objectives",
                    severity="high",
                    confidence=1.0,
                    chapter_id=plan.ordinal,
                    evidence=f"Chương {plan.ordinal} thiếu: {', '.join(missing_plan_parts)}.",
                    expected_behavior="Mỗi chương cần có goal, events, characters và transition.",
                    actual_behavior=f"Thiếu {', '.join(missing_plan_parts)}.",
                    root_cause="Kế hoạch chương chưa đầy đủ.",
                    revision_instruction="Hoàn thiện mục tiêu, sự kiện, nhân vật và cầu nối chuyển chương.",
                    verification_status="CONFIRMED",
                    source_layer="deterministic",
                )
            )
        norm_goal = canonical(plan.goal)
        if norm_goal and norm_goal in seen_goals:
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q2-PRE-GOAL-DUP-{plan.ordinal}",
                    rule_id="Q2_PREWRITING_FLAT_CONFLICT",
                    category="conflict_progression",
                    severity="high",
                    confidence=0.95,
                    chapter_id=plan.ordinal,
                    evidence=f"Chương {plan.ordinal} lặp lại mục tiêu chương trước: '{plan.goal[:80]}'.",
                    expected_behavior="Mục tiêu từng chương phải đẩy xung đột tiến triển rõ rệt.",
                    actual_behavior="Mục tiêu chương bị trùng lặp.",
                    root_cause="Xung đột dậm chân tại chỗ.",
                    revision_instruction="Đổi mục tiêu chương để tạo nấc thang xung đột mới.",
                    verification_status="CONFIRMED",
                    source_layer="deterministic",
                )
            )
        if norm_goal:
            seen_goals.add(norm_goal)

    # --- 8. Climax placement & Causality Graph ---
    checks_run.append("climax_placement")
    if causality_graph is not None:
        report = analyze_plot_causality(
            causality_graph,
            known_character_ids=set(dna_map.keys()) if dna_map else None,
            total_chapters=len(chapters),
        )
        findings.extend(report.findings)

        climax_events = [e for e in causality_graph.events if e.is_climax]
        if not climax_events:
            findings.append(
                ExtendedFinding(
                    finding_id="Q2-PRE-NO-CLIMAX",
                    rule_id="Q2_PREWRITING_MISSING_CLIMAX",
                    category="climax_placement",
                    severity="high",
                    confidence=1.0,
                    chapter_id=0,
                    evidence="Đồ thị nhân quả không đánh dấu sự kiện cao trào (is_climax=True).",
                    expected_behavior="Cốt truyện phải có ít nhất 1 sự kiện cao trào đặt ở 1/3 cuối.",
                    actual_behavior="Không có sự kiện cao trào.",
                    root_cause="Thiếu điểm bùng nổ kịch tính.",
                    revision_instruction="Xác định sự kiện cao trào và đặt vào 1/3 cuối dàn ý.",
                    verification_status="CONFIRMED",
                    source_layer="deterministic",
                )
            )
        else:
            min_climax_ch = max(2, math.ceil(len(chapters) * 0.6)) if len(chapters) >= 3 else 1
            for clx in climax_events:
                if clx.chapter_assignment < min_climax_ch:
                    findings.append(
                        ExtendedFinding(
                            finding_id=f"Q2-PRE-CLIMAX-EARLY-{clx.event_id}",
                            rule_id="Q2_PREWRITING_CLIMAX_TOO_EARLY",
                            category="climax_placement",
                            severity="high",
                            confidence=0.95,
                            chapter_id=clx.chapter_assignment,
                            evidence=f"Cao trào {clx.event_id} đặt ở chương {clx.chapter_assignment}/{len(chapters)} (quá sớm, nên >= chương {min_climax_ch}).",
                            expected_behavior=f"Cao trào nên nằm từ chương {min_climax_ch} trở đi.",
                            actual_behavior=f"Cao trào nằm ở chương {clx.chapter_assignment}.",
                            root_cause="Cấu trúc nhịp truyện mất cân đối, đỉnh kịch tính đến quá sớm.",
                            revision_instruction="Lùi cao trào về 1/3 cuối truyện và tăng dần xung đột các chương giữa.",
                            verification_status="CONFIRMED",
                            source_layer="deterministic",
                        )
                    )

    # --- 9. Ending payoff ---
    checks_run.append("ending_payoff")
    if not [p for p in outline_obj.ending_payoffs if _filled_str(p)]:
        findings.append(
            ExtendedFinding(
                finding_id="Q2-PRE-NO-PAYOFF",
                rule_id="Q2_PREWRITING_MISSING_ENDING_PAYOFF",
                category="ending_payoff",
                severity="high",
                confidence=1.0,
                chapter_id=len(chapters),
                evidence="Dàn ý thiếu ending_payoffs.",
                expected_behavior="Dàn ý phải xác định rõ các nút thắt và cảm xúc được giải đáp ở kết truyện.",
                actual_behavior="ending_payoffs rỗng.",
                root_cause="Kết truyện chưa có kế hoạch trả nợ chi tiết.",
                revision_instruction="Bổ sung danh sách ending_payoffs tương ứng với các nút thắt mở đầu.",
                verification_status="CONFIRMED",
                source_layer="deterministic",
            )
        )

    if bible_obj is not None and bible_obj.initial_state.open_threads:
        has_updates = any(
            [u for u in p.thread_updates if _filled_str(u)] for p in chapters
        )
        if not has_updates:
            findings.append(
                ExtendedFinding(
                    finding_id="Q2-PRE-THREADS-UNRESOLVED",
                    rule_id="Q2_PREWRITING_UNRESOLVED_THREADS",
                    category="ending_payoff",
                    severity="high",
                    confidence=1.0,
                    chapter_id=len(chapters),
                    evidence="Story Bible có open_threads nhưng không chương nào cập nhật thread_updates.",
                    expected_behavior="Các nút thắt mở đầu phải được theo dõi và khép lại trong dàn ý.",
                    actual_behavior="Tất cả thread_updates trong dàn ý đều rỗng.",
                    root_cause="Bỏ quên nút thắt câu chuyện.",
                    revision_instruction="Phân bổ thread_updates vào các chương để giải quyết nút thắt trước kết truyện.",
                    verification_status="CONFIRMED",
                    source_layer="deterministic",
                )
            )

    if causality_graph is not None and not any(e.is_ending for e in causality_graph.events):
        findings.append(
            ExtendedFinding(
                finding_id="Q2-PRE-NO-ENDING-NODE",
                rule_id="Q2_PREWRITING_MISSING_ENDING_EVENT",
                category="ending_payoff",
                severity="high",
                confidence=1.0,
                chapter_id=len(chapters),
                evidence="Đồ thị nhân quả không có sự kiện kết cục (is_ending=True).",
                expected_behavior="Đồ thị nhân quả cần có nút sự kiện kết cục nối từ cao trào.",
                actual_behavior="Thiếu sự kiện kết cục.",
                root_cause="Chưa khép mạch nhân quả ở chương cuối.",
                revision_instruction="Thêm sự kiện kết cục có dependency từ cao trào.",
                verification_status="CONFIRMED",
                source_layer="deterministic",
            )
        )

    passed = not any(f.is_blocking() for f in findings)
    return PrewritingValidationResult(passed=passed, findings=findings, checks_run=checks_run)


# ---------------------------------------------------------------------------
# 5. Compact Planning Prompt Fragments (Token-efficient Vietnamese snippets)
# ---------------------------------------------------------------------------

PLANNING_PROMPT_FRAGMENTS: dict[str, str] = {
    "P01": (
        "[Q2-P01] Tạo 5-10 ý tưởng khác biệt rõ về tiền đề, xung đột và bước ngoặt; "
        "mỗi ý tưởng đủ: tiêu đề, tiền đề, nhân vật chính, xung đột trung tâm, điểm độc đáo, "
        "hứa hẹn cảm xúc, tiềm năng twist và hướng kết. Cấm lặp tiền đề cũ."
    ),
    "P02": (
        "[Q2-P02] Chấm từng ý tưởng theo thang 100 điểm: độc đáo(25), tò mò(20), "
        "xung đột(20), twist(15), cảm xúc(10), hợp thể loại-thời lượng(10). "
        "Đối chiếu thư viện để phạt/loại tiền đề trùng lặp, không chọn theo cảm tính."
    ),
    "P03": (
        "[Q2-P03] Lập Character DNA cho nhân vật chính: mục tiêu bên ngoài, nhu cầu nội tâm, "
        "động cơ, nỗi sợ, vết thương tâm lý, điểm mạnh/yếu, ranh giới đạo đức, bí mật, "
        "tuyến phát triển (arc) và khẩu khí riêng. Mọi thay đổi tính cách cần sự kiện xúc tác."
    ),
    "P04": (
        "[Q2-P04] Dựng mạch nhân quả cho từng sự kiện lớn: nguyên nhân -> quyết định -> "
        "hành động -> cản trở -> hệ quả. Cấm deus ex machina, hạn chế trùng hợp, "
        "đặt cao trào ở 1/3 cuối và nối kết cục trực tiếp từ hệ quả cao trào."
    ),
}


def get_planning_prompt_fragment(step: str) -> str:
    """Return compact Vietnamese planning prompt fragment for P01-P04."""
    key = step.strip().upper()
    if key not in PLANNING_PROMPT_FRAGMENTS:
        raise KeyError(f"Không có planning prompt fragment cho bước '{step}'.")
    return PLANNING_PROMPT_FRAGMENTS[key]
