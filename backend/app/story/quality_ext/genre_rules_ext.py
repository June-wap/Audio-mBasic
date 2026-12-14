"""Q1 Extended Genre, Trope & Compatibility Rule Registry (V1.2 SCRIPT ONLY).

Wraps Codex's immutable ``backend.app.story.genre_rules`` registry without
modifying any Codex-owned file. Adds structured trope packs, deep genre rules,
compatibility/synergy matrix, immutable versioned snapshots, and token-efficient
stage/chapter rule filtering.
"""

from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal, Sequence

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..genre_rules import build_contract as codex_build_contract
from ..genre_rules import catalog as codex_catalog
from .contracts import (
    CONTRACT_SCHEMA_VERSION,
    OFFICIAL_RUBRIC_WEIGHTS,
    ModelProvenance,
    RuleExecutionKind,
    Severity,
    StoryWritingContractExt,
)

DATA_DIR = Path(__file__).resolve().parent / "data"
TROPE_PACKS_PATH = DATA_DIR / "trope_rule_packs.json"
GENRE_DEPTH_PACKS_PATH = DATA_DIR / "genre_depth_packs.json"
COMPATIBILITY_MATRIX_PATH = DATA_DIR / "compatibility_matrix.json"

EXTENSION_SNAPSHOT_VERSION = "1.2.0-q1.1"
PRECEDENCE_ORDER: tuple[str, str, str] = (
    "mandatory_deterministic",
    "mandatory_semantic",
    "advisory",
)

Text = Annotated[str, Field(min_length=1)]
SemVer = Annotated[str, Field(pattern=r"^\d+\.\d+\.\d+$")]
StageCode = Annotated[str, Field(pattern=r"^P(0[1-9]|10)$")]
ChapterScope = Literal["all", "opening", "middle", "climax", "ending"]
ValidationMethod = Literal[
    "review",
    "sentence_length",
    "paragraph_repeat",
    "name_presence",
    "similarity",
    "rule_ledger",
    "timeline_check",
    "inventory_check",
    "state_machine",
]

_SEVERITY_RANK: dict[str, int] = {
    "critical": 0,
    "high": 1,
    "medium": 2,
    "low": 3,
}
_PRECEDENCE_RANK: dict[str, int] = {
    "mandatory_deterministic": 0,
    "mandatory_semantic": 1,
    "advisory": 2,
}
_DETERMINISTIC_CODEX_METHODS = frozenset(
    {"sentence_length", "paragraph_repeat", "name_presence", "similarity"}
)


class RuleApplicability(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    stages: tuple[StageCode, ...] = Field(min_length=1)
    chapter_scope: ChapterScope = "all"


class ExtendedRule(BaseModel):
    """Strict schema for Q1 extended genre/trope rules."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    id: str = Field(pattern=r"^[A-Z]{2,4}_[A-Z0-9]{2,4}_\d{2}$")
    version: SemVer
    name: Text
    description: Text
    genre: str
    trope: str
    applicability: RuleApplicability
    mandatory: bool
    execution_kind: RuleExecutionKind
    severity: Severity
    rubric: Text
    validation_method: ValidationMethod
    positive_examples: tuple[Text, ...] = Field(min_length=1)
    negative_examples: tuple[Text, ...] = Field(min_length=1)
    evidence_requirements: Text
    rewrite_instructions: Text
    conflict_resolution: Literal["block", "defer_to_mandatory"]

    @model_validator(mode="after")
    def _validate_invariants(self) -> "ExtendedRule":
        if self.rubric not in OFFICIAL_RUBRIC_WEIGHTS:
            raise ValueError(f"Rubric '{self.rubric}' không thuộc Codex LIMITS ({self.id}).")
        if bool(self.genre) == bool(self.trope):
            raise ValueError(f"Quy tắc mở rộng {self.id} phải gắn đúng một thể loại hoặc một mô típ.")
        if self.mandatory != (self.conflict_resolution == "block"):
            raise ValueError(f"Mức bắt buộc và conflict_resolution không khớp ở {self.id}.")
        if self.execution_kind == "advisory":
            if self.mandatory:
                raise ValueError(f"Quy tắc advisory {self.id} không được đặt mandatory=True.")
            if self.severity in ("critical", "high"):
                raise ValueError(f"Quy tắc advisory/style {self.id} không được có severity '{self.severity}'.")
        elif not self.mandatory:
            raise ValueError(f"Quy tắc {self.id} không bắt buộc phải có execution_kind='advisory'.")
        else:
            if self.severity not in ("critical", "high"):
                raise ValueError(f"Quy tắc mandatory {self.id} phải có severity 'high' hoặc 'critical'.")
        return self


class RulePack(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    version: SemVer
    pack_type: Literal["trope_rule_packs", "genre_depth_packs"]
    rules: tuple[ExtendedRule, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_pack(self) -> "RulePack":
        seen_ids: set[str] = set()
        for rule in self.rules:
            if rule.id in seen_ids:
                raise ValueError(f"Trùng ID quy tắc trong pack {self.pack_type}: {rule.id}")
            seen_ids.add(rule.id)
            if rule.version != self.version:
                raise ValueError(f"Phiên bản quy tắc {rule.id} không khớp phiên bản pack {self.version}.")
            if self.pack_type == "trope_rule_packs" and not rule.trope:
                raise ValueError(f"Pack trope chứa quy tắc thiếu trường trope: {rule.id}")
            if self.pack_type == "genre_depth_packs" and not rule.genre:
                raise ValueError(f"Pack genre_depth chứa quy tắc thiếu trường genre: {rule.id}")
        return self


class HardConflict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    pair: tuple[Text, Text]
    reason: Text
    resolution: Text

    @model_validator(mode="after")
    def _distinct_pair(self) -> "HardConflict":
        if self.pair[0] == self.pair[1]:
            raise ValueError("Cặp xung đột cứng phải gồm hai mục khác nhau.")
        return self


class ConditionalConstraint(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    id: str = Field(pattern=r"^COND_[A-Z0-9_]+$")
    pair: tuple[Text, Text]
    status: Literal["active", "blocked_by_codex_unless_cr_approved"]
    condition: Text
    required_rule_ids: tuple[Text, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _distinct_pair(self) -> "ConditionalConstraint":
        if self.pair[0] == self.pair[1]:
            raise ValueError(f"Cặp điều kiện {self.id} phải gồm hai mục khác nhau.")
        return self


class SynergyEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    pair: tuple[Text, Text]
    strength: Literal["high", "medium", "low"]
    guidance: Text
    recommended_rule_ids: tuple[Text, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _distinct_pair(self) -> "SynergyEntry":
        if self.pair[0] == self.pair[1]:
            raise ValueError("Cặp cộng hưởng phải gồm hai mục khác nhau.")
        return self


class CompatibilityMatrix(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    version: SemVer
    precedence_order: tuple[str, ...]
    hard_conflicts: tuple[HardConflict, ...]
    conditional_rules: tuple[ConditionalConstraint, ...]
    synergies: tuple[SynergyEntry, ...]

    @model_validator(mode="after")
    def _validate_precedence(self) -> "CompatibilityMatrix":
        if self.precedence_order != PRECEDENCE_ORDER:
            raise ValueError(f"precedence_order phải đúng thứ tự {PRECEDENCE_ORDER}.")
        return self


class ResolvedRule(BaseModel):
    """Unified immutable rule view combining Codex base rules and Q1 extensions."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: Text
    source: Literal["codex", "extension"]
    version: SemVer
    name: Text
    description: Text
    category: str
    genre: str
    trope: str
    applicability: RuleApplicability
    mandatory: bool
    execution_kind: RuleExecutionKind
    severity: Severity
    rubric: Text
    validation_method: ValidationMethod
    positive_examples: tuple[Text, ...] = Field(min_length=1)
    negative_examples: tuple[Text, ...] = Field(min_length=1)
    evidence_requirements: Text
    rewrite_instructions: Text
    conflict_resolution: Literal["block", "defer_to_mandatory"]

    @property
    def precedence_bucket(self) -> str:
        if not self.mandatory or self.execution_kind == "advisory":
            return "advisory"
        if self.execution_kind == "deterministic":
            return "mandatory_deterministic"
        return "mandatory_semantic"


class CompatibilityReport(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    selected_genres: tuple[str, ...]
    selected_tropes: tuple[str, ...]
    is_compatible: bool
    hard_conflicts: tuple[HardConflict, ...]
    conditional_rules: tuple[ConditionalConstraint, ...]
    synergies: tuple[SynergyEntry, ...]
    precedence_order: tuple[str, ...] = PRECEDENCE_ORDER


class RuleSnapshot(BaseModel):
    """Immutable versioned rule snapshot pinned to a story job."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    snapshot_version: str = EXTENSION_SNAPSHOT_VERSION
    codex_registry_version: SemVer
    extension_versions: dict[str, str]
    genres: tuple[str, ...] = Field(min_length=1)
    tropes: tuple[str, ...] = ()
    duration: Literal[30, 45, 60]
    disabled_advisory: tuple[str, ...] = ()
    codex_contract: dict[str, Any]
    rules: tuple[ResolvedRule, ...] = Field(min_length=1)
    compatibility: CompatibilityReport
    snapshot_hash: str

    def to_story_writing_contract(
        self,
        story_id: str,
        prompt_versions: dict[str, int] | None = None,
        execution_mode: Literal["MOCK", "LOCAL", "ACCOUNT", "HYBRID"] = "MOCK",
    ) -> StoryWritingContractExt:
        """Convert this immutable snapshot into a Wave 0 ``StoryWritingContractExt``."""
        mandatory_ids = [r.id for r in self.rules if r.mandatory]
        advisory_ids = [r.id for r in self.rules if not r.mandatory]
        merged_versions = {
            **dict(self.codex_contract["versions"]),
            **{f"ext.{k}": v for k, v in self.extension_versions.items()},
        }
        contract = StoryWritingContractExt(
            schema_version=CONTRACT_SCHEMA_VERSION,
            story_id=story_id,
            selected_genres=list(self.genres),
            selected_tropes=list(self.tropes),
            rule_pack_versions=merged_versions,
            prompt_versions=dict(prompt_versions or {}),
            duration=self.duration,
            target_length=int(self.codex_contract["target_units"]),
            structure=dict(self.codex_contract["structure"]),
            codex_contract=json.loads(json.dumps(self.codex_contract, ensure_ascii=False)),
            mandatory_rules=mandatory_ids,
            advisory_rules=advisory_ids,
            quality_rubric=dict(self.codex_contract["rubric"]),
            model_provenance=ModelProvenance(execution_mode=execution_mode),
        )
        contract.model_provenance.contract_hash = contract.snapshot_hash()
        return contract


def _adapt_codex_rule(raw: dict[str, Any]) -> ResolvedRule:
    mandatory = bool(raw["mandatory"])
    method = raw["validation_method"]
    if not mandatory:
        exec_kind: RuleExecutionKind = "advisory"
    elif method in _DETERMINISTIC_CODEX_METHODS:
        exec_kind = "deterministic"
    else:
        exec_kind = "semantic"

    rubric = raw["rubric"]
    if rubric == "hook":
        scope: ChapterScope = "opening"
    elif rubric == "ending":
        scope = "ending"
    else:
        scope = "all"

    return ResolvedRule(
        id=raw["id"],
        source="codex",
        version=raw["version"],
        name=raw["name"],
        description=raw["description"],
        category=raw["category"],
        genre=raw["genre"],
        trope=raw["trope"],
        applicability=RuleApplicability(stages=tuple(raw["stages"]), chapter_scope=scope),
        mandatory=mandatory,
        execution_kind=exec_kind,
        severity=raw["severity"],
        rubric=rubric,
        validation_method=method,
        positive_examples=tuple(raw["positive_examples"]),
        negative_examples=tuple(raw["negative_examples"]),
        evidence_requirements=raw["evidence_requirements"],
        rewrite_instructions=raw["rewrite_instructions"],
        conflict_resolution=raw["conflict_resolution"],
    )


def _adapt_extended_rule(rule: ExtendedRule) -> ResolvedRule:
    return ResolvedRule(
        id=rule.id,
        source="extension",
        version=rule.version,
        name=rule.name,
        description=rule.description,
        category="genre" if rule.genre else "trope",
        genre=rule.genre,
        trope=rule.trope,
        applicability=rule.applicability,
        mandatory=rule.mandatory,
        execution_kind=rule.execution_kind,
        severity=rule.severity,
        rubric=rule.rubric,
        validation_method=rule.validation_method,
        positive_examples=rule.positive_examples,
        negative_examples=rule.negative_examples,
        evidence_requirements=rule.evidence_requirements,
        rewrite_instructions=rule.rewrite_instructions,
        conflict_resolution=rule.conflict_resolution,
    )


def _compute_snapshot_hash(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _resolve_chapter_phase(
    chapter_ordinal: int,
    total_chapters: int,
    climax_ordinal: int | None = None,
) -> ChapterScope:
    if chapter_ordinal < 1 or total_chapters < 1 or chapter_ordinal > total_chapters:
        raise ValueError(f"Thứ tự chương không hợp lệ: {chapter_ordinal}/{total_chapters}.")
    if chapter_ordinal == 1:
        return "opening"
    if chapter_ordinal == total_chapters:
        return "ending"
    effective_climax = climax_ordinal if climax_ordinal is not None else max(2, total_chapters - 1)
    if chapter_ordinal == effective_climax:
        return "climax"
    return "middle"


class ExtendedRuleRegistry:
    """Loads and validates Codex base rules + Q1 Antigravity extension packs."""

    def __init__(
        self,
        *,
        trope_packs_path: Path = TROPE_PACKS_PATH,
        genre_depth_packs_path: Path = GENRE_DEPTH_PACKS_PATH,
        compatibility_matrix_path: Path = COMPATIBILITY_MATRIX_PATH,
    ) -> None:
        self._codex_data: dict[str, Any] = codex_catalog()
        self.codex_version: str = self._codex_data["version"]
        self.genres: tuple[str, ...] = tuple(self._codex_data["genres"])
        self.tropes: tuple[str, ...] = tuple(self._codex_data["tropes"])
        self._known_names: frozenset[str] = frozenset(self.genres) | frozenset(self.tropes)

        self.trope_pack: RulePack = RulePack.model_validate_json(trope_packs_path.read_bytes())
        self.genre_depth_pack: RulePack = RulePack.model_validate_json(
            genre_depth_packs_path.read_bytes()
        )
        self.compatibility_matrix: CompatibilityMatrix = CompatibilityMatrix.model_validate_json(
            compatibility_matrix_path.read_bytes()
        )

        self.codex_rules: tuple[ResolvedRule, ...] = tuple(
            _adapt_codex_rule(r) for r in self._codex_data["rules"]
        )
        self.extension_rules: tuple[ResolvedRule, ...] = tuple(
            _adapt_extended_rule(r)
            for r in (*self.trope_pack.rules, *self.genre_depth_pack.rules)
        )
        self.all_rules: tuple[ResolvedRule, ...] = self.codex_rules + self.extension_rules
        self._rule_by_id: dict[str, ResolvedRule] = {}

        self._verify_cross_registry_integrity()

    def _verify_cross_registry_integrity(self) -> None:
        # 1. Zero duplicate IDs across Codex + Extension
        for rule in self.all_rules:
            if rule.id in self._rule_by_id:
                raise ValueError(f"Trùng ID quy tắc giữa Codex và Extension: {rule.id}")
            self._rule_by_id[rule.id] = rule

        # 2. Validate every extended rule references a known Codex genre or trope
        for rule in self.extension_rules:
            if rule.genre and rule.genre not in self.genres:
                raise ValueError(f"Thể loại không hợp lệ trong extension {rule.id}: {rule.genre}")
            if rule.trope and rule.trope not in self.tropes:
                raise ValueError(f"Mô típ không hợp lệ trong extension {rule.id}: {rule.trope}")

        # 3. Verify every genre & trope has extension coverage
        covered_tropes = {r.trope for r in self.trope_pack.rules}
        if covered_tropes != set(self.tropes):
            missing = set(self.tropes) - covered_tropes
            raise ValueError(f"Thiếu trope rule pack cho: {sorted(missing)}")
        covered_genres = {r.genre for r in self.genre_depth_pack.rules}
        if covered_genres != set(self.genres):
            missing = set(self.genres) - covered_genres
            raise ValueError(f"Thiếu genre depth pack cho: {sorted(missing)}")

        # 4. Sync hard conflicts with Codex
        codex_conflict_sets = {frozenset(pair) for pair in self._codex_data["conflicts"]}
        ext_conflict_sets = {frozenset(c.pair) for c in self.compatibility_matrix.hard_conflicts}
        if codex_conflict_sets != ext_conflict_sets:
            raise ValueError("hard_conflicts trong compatibility_matrix.json phải đồng bộ với Codex.")

        # 5. Verify all compatibility matrix names and rule references exist
        for item in self.compatibility_matrix.hard_conflicts:
            if not set(item.pair) <= self._known_names:
                raise ValueError(f"Cặp hard_conflict chứa tên không hợp lệ: {item.pair}")
        for item in self.compatibility_matrix.conditional_rules:
            if not set(item.pair) <= self._known_names:
                raise ValueError(f"Cặp conditional_rule chứa tên không hợp lệ: {item.pair}")
            missing_ids = [rid for rid in item.required_rule_ids if rid not in self._rule_by_id]
            if missing_ids:
                raise ValueError(f"Conditional rule {item.id} tham chiếu ID không tồn tại: {missing_ids}")
        for item in self.compatibility_matrix.synergies:
            if not set(item.pair) <= self._known_names:
                raise ValueError(f"Cặp synergy chứa tên không hợp lệ: {item.pair}")
            missing_ids = [rid for rid in item.recommended_rule_ids if rid not in self._rule_by_id]
            if missing_ids:
                raise ValueError(f"Synergy {item.pair} tham chiếu ID không tồn tại: {missing_ids}")

    @property
    def extension_versions(self) -> dict[str, str]:
        return {
            "trope_rule_packs": self.trope_pack.version,
            "genre_depth_packs": self.genre_depth_pack.version,
            "compatibility_matrix": self.compatibility_matrix.version,
        }

    def get_rule(self, rule_id: str) -> ResolvedRule:
        if rule_id not in self._rule_by_id:
            raise KeyError(f"Không tìm thấy quy tắc: {rule_id}")
        return self._rule_by_id[rule_id]

    def count_by_genre(self) -> dict[str, dict[str, int]]:
        summary: dict[str, dict[str, int]] = {}
        for genre in self.genres:
            codex_cnt = sum(1 for r in self.codex_rules if r.genre == genre)
            ext_cnt = sum(1 for r in self.extension_rules if r.genre == genre)
            summary[genre] = {"codex": codex_cnt, "extension": ext_cnt, "total": codex_cnt + ext_cnt}
        return summary

    def count_by_trope(self) -> dict[str, dict[str, int]]:
        summary: dict[str, dict[str, int]] = {}
        for trope in self.tropes:
            codex_cnt = sum(1 for r in self.codex_rules if r.trope == trope)
            ext_cnt = sum(1 for r in self.extension_rules if r.trope == trope)
            summary[trope] = {"codex": codex_cnt, "extension": ext_cnt, "total": codex_cnt + ext_cnt}
        return summary

    def detect_compatibility(
        self,
        genres: Sequence[str],
        tropes: Sequence[str] = (),
    ) -> CompatibilityReport:
        """Analyze hard conflicts, conditional constraints, and synergies."""
        genres_tuple = tuple(genres)
        tropes_tuple = tuple(tropes)
        if not set(genres_tuple) <= set(self.genres) or not set(tropes_tuple) <= set(self.tropes):
            raise ValueError("Danh sách thể loại hoặc mô típ chứa tên không hợp lệ.")
        selected = set(genres_tuple) | set(tropes_tuple)

        hard = tuple(
            c for c in self.compatibility_matrix.hard_conflicts if set(c.pair) <= selected
        )
        conditional = tuple(
            c for c in self.compatibility_matrix.conditional_rules if set(c.pair) <= selected
        )
        synergies = tuple(
            s for s in self.compatibility_matrix.synergies if set(s.pair) <= selected
        )
        return CompatibilityReport(
            selected_genres=genres_tuple,
            selected_tropes=tropes_tuple,
            is_compatible=len(hard) == 0,
            hard_conflicts=hard,
            conditional_rules=conditional,
            synergies=synergies,
            precedence_order=self.compatibility_matrix.precedence_order,
        )

    def resolve_rules(
        self,
        genres: Sequence[str],
        tropes: Sequence[str] = (),
        duration: Literal[30, 45, 60] = 30,
        disabled_advisory: Sequence[str] = (),
    ) -> RuleSnapshot:
        """Resolve an immutable versioned RuleSnapshot wrapping Codex ``build_contract``."""
        genres_list = list(genres)
        tropes_list = list(tropes)
        disabled_list = list(disabled_advisory)
        if len(set(disabled_list)) != len(disabled_list):
            raise ValueError("Danh sách disabled_advisory chứa ID trùng lặp.")

        codex_ids = {r.id for r in self.codex_rules}
        ext_ids = {r.id for r in self.extension_rules}
        unknown_disabled = [rid for rid in disabled_list if rid not in codex_ids and rid not in ext_ids]
        if unknown_disabled:
            raise ValueError(f"Không tồn tại quy tắc trong disabled_advisory: {unknown_disabled}")

        codex_disabled = [rid for rid in disabled_list if rid in codex_ids]
        ext_disabled = [rid for rid in disabled_list if rid in ext_ids]

        # Delegate base validation, conflict enforcement, and duration structure to Codex
        codex_contract = codex_build_contract(
            genres_list, tropes_list, duration, disabled=tuple(codex_disabled)
        )
        compatibility = self.detect_compatibility(genres_list, tropes_list)

        active_codex = tuple(_adapt_codex_rule(r) for r in codex_contract["rules"])
        active_ext_candidates = [
            r
            for r in self.extension_rules
            if (not r.genre or r.genre in genres_list) and (not r.trope or r.trope in tropes_list)
        ]
        disableable_ext_ids = {r.id for r in active_ext_candidates if not r.mandatory}
        if not set(ext_disabled) <= disableable_ext_ids:
            raise ValueError("Chỉ được tắt quy tắc khuyến nghị (advisory) đang áp dụng.")

        active_ext = tuple(r for r in active_ext_candidates if r.id not in ext_disabled)
        all_active = active_codex + active_ext
        ext_versions = self.extension_versions

        hash_payload = {
            "snapshot_version": EXTENSION_SNAPSHOT_VERSION,
            "codex_registry_version": self.codex_version,
            "extension_versions": ext_versions,
            "genres": genres_list,
            "tropes": tropes_list,
            "duration": duration,
            "disabled_advisory": disabled_list,
            "rule_ids": [r.id for r in all_active],
        }
        return RuleSnapshot(
            snapshot_version=EXTENSION_SNAPSHOT_VERSION,
            codex_registry_version=self.codex_version,
            extension_versions=ext_versions,
            genres=tuple(genres_list),
            tropes=tuple(tropes_list),
            duration=duration,
            disabled_advisory=tuple(disabled_list),
            codex_contract=codex_contract,
            rules=all_active,
            compatibility=compatibility,
            snapshot_hash=_compute_snapshot_hash(hash_payload),
        )

    def select_relevant_rules(
        self,
        snapshot: RuleSnapshot,
        stage: str,
        chapter_ordinal: int | None = None,
        total_chapters: int | None = None,
        max_rules: int | None = None,
    ) -> list[ResolvedRule]:
        """Select only stage- and chapter-relevant rules sorted by precedence.

        Never dumps the full rule library into a single prompt.
        """
        if stage in ("P11", "P12", "P13"):
            return []
        if max_rules is not None and max_rules <= 0:
            raise ValueError("max_rules phải lớn hơn 0.")

        stage_rules = [r for r in snapshot.rules if stage in r.applicability.stages]

        if chapter_ordinal is not None:
            structure = snapshot.codex_contract["structure"]
            effective_total = total_chapters if total_chapters is not None else int(structure["chapters"])
            climax_ord = int(structure["climax"]) if total_chapters is None else max(2, effective_total - 1)
            phase = _resolve_chapter_phase(chapter_ordinal, effective_total, climax_ord)
            stage_rules = [
                r
                for r in stage_rules
                if r.applicability.chapter_scope == "all"
                or r.applicability.chapter_scope == phase
            ]

        stage_rules.sort(
            key=lambda r: (
                _PRECEDENCE_RANK[r.precedence_bucket],
                _SEVERITY_RANK[r.severity],
                0 if r.source == "codex" else 1,
                r.id,
            )
        )
        if max_rules is not None:
            return stage_rules[:max_rules]
        return stage_rules

    def render_relevant_rules(
        self,
        snapshot: RuleSnapshot,
        stage: str,
        chapter_ordinal: int | None = None,
        total_chapters: int | None = None,
        max_rules: int | None = None,
    ) -> str:
        """Render a compact, token-efficient rule block for a specific stage/chapter."""
        selected = self.select_relevant_rules(
            snapshot,
            stage,
            chapter_ordinal=chapter_ordinal,
            total_chapters=total_chapters,
            max_rules=max_rules,
        )
        if not selected:
            return ""
        header = (
            f"Quy tắc {snapshot.snapshot_version} (Codex {snapshot.codex_registry_version}) · "
            f"{stage}"
            + (f" · Chương {chapter_ordinal}" if chapter_ordinal is not None else "")
        )
        lines = [header, "! bắt buộc (deterministic > semantic), ? khuyến nghị (advisory)."]
        for rule in selected:
            mark = "!" if rule.mandatory else "?"
            tag = "DET" if rule.execution_kind == "deterministic" else ("SEM" if rule.execution_kind == "semantic" else "ADV")
            lines.append(f"{mark}[{tag}] {rule.id} ({rule.rubric}): {rule.description}")
        return "\n".join(lines)


@lru_cache(maxsize=1)
def get_extended_registry() -> ExtendedRuleRegistry:
    """Return cached singleton instance of ``ExtendedRuleRegistry``."""
    return ExtendedRuleRegistry()
