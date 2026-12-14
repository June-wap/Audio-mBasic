"""Q0 Shared Story Writing Contract & Extension Adapters (V1.2 SCRIPT ONLY).

Reuses Codex's existing ``genre_rules``, ``schemas``, and ``validators`` without
modifying any Codex-owned production module. All extended fields are optional,
versioned, and backward-compatible with Codex's P01-P13 contracts.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..genre_rules import build_contract as codex_build_contract
from ..validators import BLOCK as CODEX_BLOCK_SEVERITIES
from ..validators import LIMITS as CODEX_LIMITS
from ..validators import THRESHOLD as CODEX_THRESHOLD

CONTRACT_SCHEMA_VERSION = "1.2.0-ext.1"
OFFICIAL_RUBRIC_WEIGHTS: dict[str, int] = dict(CODEX_LIMITS)
OFFICIAL_QUALITY_THRESHOLD: int = CODEX_THRESHOLD
BLOCKING_SEVERITIES: frozenset[str] = frozenset(CODEX_BLOCK_SEVERITIES)
MAX_REWRITE_ROUNDS: int = 2

Severity = Literal["critical", "high", "medium", "low"]
VerificationStatus = Literal[
    "CONFIRMED",
    "UNVERIFIED",
    "FALSE_POSITIVE",
    "DUPLICATE",
    "RESOLVED",
]
RuleExecutionKind = Literal["deterministic", "semantic", "advisory"]


class ExtendedFinding(BaseModel):
    """Canonical Finding contract shared across Q1-Q6 extensions.

    Compatible with Codex's ``schemas.Finding`` while adding root-cause,
    confidence, verification_status, and deduplication metadata.
    """

    model_config = ConfigDict(extra="forbid")

    finding_id: str = Field(min_length=1)
    rule_id: str = Field(min_length=1)
    category: str = Field(min_length=1)
    severity: Severity
    confidence: float = Field(ge=0.0, le=1.0, default=0.5)
    chapter_id: int = Field(ge=0)
    evidence: str = ""
    expected_behavior: str = ""
    actual_behavior: str = ""
    root_cause: str = ""
    related_findings: list[str] = Field(default_factory=list)
    revision_instruction: str = ""
    verification_status: VerificationStatus = "UNVERIFIED"
    source_layer: Literal["deterministic", "semantic", "advisory", "reviewer"] = "semantic"

    def is_blocking(self) -> bool:
        """Unverified High/Critical must still block/route to review per policy."""
        if self.verification_status in ("FALSE_POSITIVE", "DUPLICATE", "RESOLVED"):
            return False
        return self.severity in BLOCKING_SEVERITIES

    def to_codex_finding_dict(self) -> dict[str, Any]:
        """Convert to a dict compatible with Codex's ``schemas.Finding``."""
        location = f"Chương {self.chapter_id}" if self.chapter_id else "Toàn truyện"
        return {
            "id": self.finding_id,
            "chapter_id": self.chapter_id,
            "location": location,
            "type": self.category,
            "severity": self.severity,
            "description": self.actual_behavior or self.root_cause or self.rule_id,
            "evidence": self.evidence[:180],
            "required_action": self.revision_instruction or self.expected_behavior or f"Sửa lỗi {self.rule_id}",
        }


class ModelProvenance(BaseModel):
    """Tracks model provenance across GPT/Gemini/Local without breaking contracts."""

    model_config = ConfigDict(extra="forbid")

    planning_provider: str = "unassigned"
    drafting_provider: str = "unassigned"
    review_provider: str = "unassigned"
    execution_mode: Literal["MOCK", "LOCAL", "ACCOUNT", "HYBRID"] = "MOCK"
    rewrite_rounds_used: int = Field(default=0, ge=0, le=MAX_REWRITE_ROUNDS)
    contract_hash: str = ""


class StoryWritingContractExt(BaseModel):
    """Immutable, versioned Story Writing Contract extending Codex's ``build_contract``.

    All Q2-Q5 fields are optional with valid defaults for full backward compatibility.
    """

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(default=CONTRACT_SCHEMA_VERSION)
    story_id: str = Field(min_length=1)
    selected_genres: list[str] = Field(min_length=1)
    selected_tropes: list[str] = Field(default_factory=list)
    rule_pack_versions: dict[str, str] = Field(default_factory=dict)
    prompt_versions: dict[str, int] = Field(default_factory=dict)
    duration: Literal[30, 45, 60] = 30
    target_length: int = Field(gt=0)
    structure: dict[str, int] = Field(default_factory=dict)
    codex_contract: dict[str, Any] = Field(default_factory=dict)
    mandatory_rules: list[str] = Field(default_factory=list)
    advisory_rules: list[str] = Field(default_factory=list)
    quality_rubric: dict[str, int] = Field(default_factory=lambda: dict(OFFICIAL_RUBRIC_WEIGHTS))
    quality_threshold: int = Field(default=OFFICIAL_QUALITY_THRESHOLD, ge=85, le=100)
    max_rewrite_rounds: int = Field(default=MAX_REWRITE_ROUNDS, ge=1, le=MAX_REWRITE_ROUNDS)
    # Optional Q2-Q5 extension payloads (serialized dicts for loose coupling)
    character_dna: list[dict[str, Any]] = Field(default_factory=list)
    story_bible_ref: dict[str, Any] = Field(default_factory=dict)
    plot_causality_graph: dict[str, Any] = Field(default_factory=dict)
    outline_ref: dict[str, Any] = Field(default_factory=dict)
    chapter_objectives: list[dict[str, Any]] = Field(default_factory=list)
    foreshadowing_ledger: list[dict[str, Any]] = Field(default_factory=list)
    emotion_plan: list[dict[str, Any]] = Field(default_factory=list)
    writing_style_profile: dict[str, Any] = Field(default_factory=dict)
    model_provenance: ModelProvenance = Field(default_factory=ModelProvenance)

    @model_validator(mode="after")
    def _validate_rubric_and_gate(self) -> "StoryWritingContractExt":
        if sum(self.quality_rubric.values()) != 100:
            raise ValueError("Official quality rubric weights must sum to exactly 100.")
        if set(self.quality_rubric.keys()) != set(OFFICIAL_RUBRIC_WEIGHTS.keys()):
            raise ValueError("Quality rubric keys must match Codex's official LIMITS.")
        if self.quality_threshold < OFFICIAL_QUALITY_THRESHOLD:
            raise ValueError(f"Quality threshold cannot be lowered below {OFFICIAL_QUALITY_THRESHOLD}.")
        return self

    def snapshot_hash(self) -> str:
        """Deterministic SHA-256 hash of the immutable contract snapshot."""
        payload = self.model_dump(mode="json", exclude={"model_provenance"})
        raw = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()


def build_story_writing_contract(
    story_id: str,
    genres: list[str],
    tropes: list[str] | None = None,
    duration: Literal[30, 45, 60] = 30,
    disabled_advisory: tuple[str, ...] = (),
    prompt_versions: dict[str, int] | None = None,
    execution_mode: Literal["MOCK", "LOCAL", "ACCOUNT", "HYBRID"] = "MOCK",
) -> StoryWritingContractExt:
    """Build a versioned StoryWritingContractExt wrapping Codex's ``build_contract``."""
    tropes_list = list(tropes or [])
    base = codex_build_contract(genres, tropes_list, duration, disabled=disabled_advisory)
    mandatory_ids = [r["id"] for r in base["rules"] if r["mandatory"]]
    advisory_ids = [r["id"] for r in base["rules"] if not r["mandatory"]]
    contract = StoryWritingContractExt(
        story_id=story_id,
        selected_genres=list(base["genres"]),
        selected_tropes=list(base["tropes"]),
        rule_pack_versions=dict(base["versions"]),
        prompt_versions=dict(prompt_versions or {}),
        duration=duration,
        target_length=int(base["target_units"]),
        structure=dict(base["structure"]),
        codex_contract=base,
        mandatory_rules=mandatory_ids,
        advisory_rules=advisory_ids,
        quality_rubric=dict(base["rubric"]),
        model_provenance=ModelProvenance(execution_mode=execution_mode),
    )
    contract.model_provenance.contract_hash = contract.snapshot_hash()
    return contract
