"""Q3 Structured Memory & Narrative Consistency Extension (V1.2 SCRIPT ONLY).

Implements four-layer memory separation, genre-activated structured memory groups,
knowledge-state leakage detection, foreshadowing ledger with intentional open-ending
support, deterministic state transition validation, token-budgeted chapter context
building, and cross-model checkpoint/handoff preservation.

Read-only with respect to Codex's production modules (``schemas.py``, ``context.py``,
``genre_rules.py``). All operations are 100% offline/deterministic.
"""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..schemas import Bible, Character, Context, Fixed, Plan, State
from .contracts import (
    CONTRACT_SCHEMA_VERSION,
    ExtendedFinding,
    StoryWritingContractExt,
)

MEMORY_SCHEMA_VERSION = "1.2.0-q3.1"

MemoryGroupName = Literal[
    "character_state",
    "relationship_state",
    "timeline",
    "knowledge_state",
    "inventory",
    "power_progression",
    "location",
    "plot_threads",
    "foreshadowing",
    "emotional_state",
]

ALL_MEMORY_GROUPS: tuple[MemoryGroupName, ...] = (
    "character_state",
    "relationship_state",
    "timeline",
    "knowledge_state",
    "inventory",
    "power_progression",
    "location",
    "plot_threads",
    "foreshadowing",
    "emotional_state",
)

# Genre-activated structured memory groups.
# Only activates the groups each genre genuinely needs to avoid unnecessary overhead.
ACTIVE_GROUPS_BY_GENRE: dict[str, tuple[MemoryGroupName, ...]] = {
    "Trọng sinh": (
        "character_state",
        "relationship_state",
        "timeline",
        "knowledge_state",
        "plot_threads",
        "foreshadowing",
        "emotional_state",
    ),
    "Xuyên không": (
        "character_state",
        "relationship_state",
        "timeline",
        "knowledge_state",
        "location",
        "plot_threads",
        "foreshadowing",
    ),
    "Xuyên sách": (
        "character_state",
        "relationship_state",
        "timeline",
        "knowledge_state",
        "plot_threads",
        "foreshadowing",
        "emotional_state",
    ),
    "Hệ thống": (
        "character_state",
        "timeline",
        "knowledge_state",
        "inventory",
        "power_progression",
        "plot_threads",
    ),
    "Mạt thế": (
        "character_state",
        "relationship_state",
        "timeline",
        "inventory",
        "location",
        "plot_threads",
    ),
    "Tu tiên": (
        "character_state",
        "relationship_state",
        "timeline",
        "inventory",
        "power_progression",
        "location",
        "plot_threads",
        "foreshadowing",
    ),
    "Linh dị/quy tắc": (
        "character_state",
        "timeline",
        "knowledge_state",
        "location",
        "plot_threads",
        "foreshadowing",
    ),
    "Đô thị": (
        "character_state",
        "relationship_state",
        "timeline",
        "plot_threads",
        "emotional_state",
    ),
    "Ngôn tình": (
        "character_state",
        "relationship_state",
        "timeline",
        "plot_threads",
        "emotional_state",
    ),
    # Trope alias allowed directly when callers pass tropes alongside genres.
    "Tích trữ": (
        "character_state",
        "timeline",
        "inventory",
        "location",
        "plot_threads",
    ),
}

ACTIVE_GROUPS_BY_TROPE: dict[str, tuple[MemoryGroupName, ...]] = {
    "Báo thù": ("relationship_state", "knowledge_state", "plot_threads"),
    "Tích trữ": ("inventory", "location"),
    "Thiên kim thật giả": ("relationship_state", "knowledge_state", "emotional_state"),
    "Nữ phụ thức tỉnh": ("character_state", "knowledge_state", "emotional_state"),
    "Đọc tâm": ("knowledge_state", "relationship_state"),
    "Truy thê hỏa táng tràng": ("relationship_state", "emotional_state"),
    "Thay đổi số phận": ("timeline", "plot_threads", "foreshadowing"),
    "Giả heo ăn thịt hổ": ("knowledge_state", "power_progression"),
}

DEFAULT_MEMORY_GROUPS: tuple[MemoryGroupName, ...] = (
    "character_state",
    "relationship_state",
    "timeline",
    "plot_threads",
)


def resolve_active_memory_groups(
    genres: list[str],
    tropes: list[str] | None = None,
) -> list[MemoryGroupName]:
    """Return deterministically ordered active memory groups for genres + tropes."""
    activated: set[MemoryGroupName] = set()
    for genre in genres:
        groups = ACTIVE_GROUPS_BY_GENRE.get(genre)
        if groups:
            activated.update(groups)
        elif genre in ACTIVE_GROUPS_BY_TROPE:
            activated.update(ACTIVE_GROUPS_BY_TROPE[genre])
    for trope in tropes or []:
        groups = ACTIVE_GROUPS_BY_TROPE.get(trope)
        if groups:
            activated.update(groups)
    if not activated:
        activated.update(DEFAULT_MEMORY_GROUPS)
    return [g for g in ALL_MEMORY_GROUPS if g in activated]


def _sha256_json(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def estimate_tokens(text: str) -> int:
    """Offline deterministic token estimator suitable for Vietnamese + JSON text."""
    if not text:
        return 0
    word_est = math.ceil(len(text.split()) * 1.35)
    char_est = math.ceil(len(text) / 4)
    return max(1, word_est, char_est)


# ---------------------------------------------------------------------------
# Layer 1: Immutable Story Bible View
# ---------------------------------------------------------------------------


class ImmutableBibleView(BaseModel):
    """Read-only wrapper over Codex ``schemas.Bible`` with SHA-256 integrity hash."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    bible: Bible
    integrity_hash: str = Field(min_length=64, max_length=64)

    @classmethod
    def from_bible(cls, bible: Bible) -> "ImmutableBibleView":
        snapshot = Bible.model_validate(bible.model_dump(mode="json"))
        digest = _sha256_json(snapshot.model_dump(mode="json"))
        return cls(bible=snapshot, integrity_hash=digest)

    @property
    def fixed(self) -> Fixed:
        return self.bible.fixed

    @property
    def initial_state(self) -> State:
        return self.bible.initial_state

    @property
    def planned_reveals(self) -> tuple[str, ...]:
        return tuple(self.bible.planned_reveals)

    def character_ids(self) -> set[str]:
        return {c.id for c in self.bible.fixed.characters}

    def get_character(self, character_id: str) -> Character | None:
        for ch in self.bible.fixed.characters:
            if ch.id == character_id:
                return ch
        return None

    def world_rules(self) -> tuple[str, ...]:
        return tuple(self.bible.fixed.world_rules)

    def verify_integrity(self) -> bool:
        current = _sha256_json(self.bible.model_dump(mode="json"))
        return current == self.integrity_hash

    def verify_against(self, bible: Bible) -> bool:
        candidate = _sha256_json(bible.model_dump(mode="json"))
        return candidate == self.integrity_hash


# ---------------------------------------------------------------------------
# Structured Memory Records (Knowledge, Foreshadowing, Timeline, Entities)
# ---------------------------------------------------------------------------


DisclosureStatus = Literal["hidden", "known", "disclosed", "misled"]
ClueResolutionStatus = Literal[
    "setup",
    "developed",
    "paid_off",
    "intentional_open",
    "abandoned",
]
CharacterVitalStatus = Literal[
    "alive",
    "injured",
    "unconscious",
    "missing",
    "sealed",
    "dead",
]
ThreadStatus = Literal["open", "escalated", "resolved", "intentional_open"]


class KnowledgeEntry(BaseModel):
    """Tracks what each character knows, when they learned it, and how."""

    model_config = ConfigDict(extra="forbid")

    character_id: str = Field(min_length=1)
    fact_id: str = Field(min_length=1)
    learned_chapter: int = Field(ge=0)
    source: str = ""
    disclosure_status: DisclosureStatus = "hidden"


class KnowledgeUsage(BaseModel):
    """Records a character acting on or disclosing a fact inside a chapter."""

    model_config = ConfigDict(extra="forbid")

    character_id: str = Field(min_length=1)
    fact_id: str = Field(min_length=1)
    chapter: int = Field(ge=1)
    action_type: Literal["act_on", "reveal", "deduce"] = "act_on"
    evidence: str = ""


class ForeshadowingClue(BaseModel):
    """Structured foreshadowing clue supporting intentional open endings."""

    model_config = ConfigDict(extra="forbid")

    clue_id: str = Field(min_length=1)
    description: str = Field(min_length=1)
    setup_chapter: int = Field(ge=1)
    development_chapter: int | None = Field(default=None, ge=1)
    payoff_chapter: int | None = Field(default=None, ge=1)
    related_plot_thread: str = ""
    characters_aware: list[str] = Field(default_factory=list)
    resolution_status: ClueResolutionStatus = "setup"
    mandatory: bool = False
    evidence: str = ""

    @model_validator(mode="after")
    def _validate_chapters(self) -> "ForeshadowingClue":
        if self.development_chapter is not None and self.development_chapter < self.setup_chapter:
            raise ValueError("development_chapter cannot precede setup_chapter.")
        if self.payoff_chapter is not None and self.payoff_chapter < self.setup_chapter:
            raise ValueError("payoff_chapter cannot precede setup_chapter.")
        return self


class ForeshadowingLedger(BaseModel):
    """Ledger of planted clues across the story.

    Explicitly supports ``intentional_open`` endings and does NOT force every
    non-mandatory/minor detail to be paid off.
    """

    model_config = ConfigDict(extra="forbid")

    clues: dict[str, ForeshadowingClue] = Field(default_factory=dict)

    def register(self, clue: ForeshadowingClue) -> None:
        self.clues[clue.clue_id] = clue

    def update_status(
        self,
        clue_id: str,
        *,
        resolution_status: ClueResolutionStatus,
        chapter: int | None = None,
        characters_aware: list[str] | None = None,
        evidence: str | None = None,
    ) -> ForeshadowingClue:
        if clue_id not in self.clues:
            raise KeyError(f"Unknown clue_id: {clue_id}")
        clue = self.clues[clue_id].model_copy(deep=True)
        clue.resolution_status = resolution_status
        if resolution_status == "developed" and chapter is not None:
            clue.development_chapter = chapter
        elif resolution_status == "paid_off" and chapter is not None:
            clue.payoff_chapter = chapter
        if characters_aware:
            merged = list(dict.fromkeys([*clue.characters_aware, *characters_aware]))
            clue.characters_aware = merged
        if evidence:
            clue.evidence = evidence
        self.clues[clue_id] = ForeshadowingClue.model_validate(clue.model_dump())
        return self.clues[clue_id]

    def active_clues(
        self,
        *,
        plot_threads: set[str] | None = None,
        character_ids: set[str] | None = None,
    ) -> list[ForeshadowingClue]:
        result: list[ForeshadowingClue] = []
        for clue in self.clues.values():
            if clue.resolution_status not in ("setup", "developed"):
                continue
            if plot_threads is None and character_ids is None:
                result.append(clue)
                continue
            match_thread = bool(
                plot_threads and clue.related_plot_thread and clue.related_plot_thread in plot_threads
            )
            match_char = bool(character_ids and set(clue.characters_aware) & character_ids)
            if match_thread or match_char or clue.mandatory:
                result.append(clue)
        return sorted(result, key=lambda c: (not c.mandatory, c.setup_chapter, c.clue_id))

    def unresolved_mandatory_clues(self) -> list[ForeshadowingClue]:
        return [
            clue
            for clue in self.clues.values()
            if clue.mandatory and clue.resolution_status not in ("paid_off", "intentional_open")
        ]

    def validate_at_ending(self, final_chapter: int) -> list[ExtendedFinding]:
        findings: list[ExtendedFinding] = []
        for clue in self.unresolved_mandatory_clues():
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q3-CLUE-{clue.clue_id}",
                    rule_id="Q3_UNRESOLVED_MANDATORY_CLUE",
                    category="foreshadowing",
                    severity="high",
                    confidence=0.95,
                    chapter_id=final_chapter,
                    evidence=clue.evidence or f"Clue {clue.clue_id}: {clue.description}",
                    expected_behavior=(
                        f"Manh mối bắt buộc '{clue.clue_id}' phải đạt trạng thái paid_off hoặc intentional_open."
                    ),
                    actual_behavior=(
                        f"Manh mối bắt buộc '{clue.clue_id}' vẫn ở trạng thái '{clue.resolution_status}' ở chương cuối."
                    ),
                    root_cause="Mandatory foreshadowing clue was not resolved before story ending.",
                    revision_instruction=(
                        f"Hoàn tất lời giải cho manh mối '{clue.clue_id}' hoặc đánh dấu intentional_open có chủ đích."
                    ),
                    verification_status="CONFIRMED",
                    source_layer="deterministic",
                )
            )
        return findings


class CharacterStateRecord(BaseModel):
    """Structured state for a single character."""

    model_config = ConfigDict(extra="forbid")

    character_id: str = Field(min_length=1)
    vital_status: CharacterVitalStatus = "alive"
    status_note: str = ""
    location: str = ""
    emotional_state: str = ""
    resurrection_allowed: bool = False


class TimelineEvent(BaseModel):
    """Single chronological event recorded in story state."""

    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(min_length=1)
    chapter: int = Field(ge=1)
    timestamp_order: int = Field(ge=0)
    label: str = Field(min_length=1)
    location: str = ""
    participants: list[str] = Field(default_factory=list)
    is_flashback: bool = False


class PowerProgressRecord(BaseModel):
    """Tracks power tier progression for cultivation/system genres."""

    model_config = ConfigDict(extra="forbid")

    character_id: str = Field(min_length=1)
    tier: str = Field(min_length=1)
    rank_index: int = Field(ge=0)
    milestones: list[str] = Field(default_factory=list)


class PlotThreadRecord(BaseModel):
    """Tracks lifecycle of a narrative plot thread."""

    model_config = ConfigDict(extra="forbid")

    thread_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    status: ThreadStatus = "open"
    mandatory: bool = False
    opened_chapter: int = Field(ge=0, default=1)
    closed_chapter: int | None = Field(default=None, ge=1)
    involved_characters: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Layer 3: Chapter Summary Record
# ---------------------------------------------------------------------------


class ChapterSummaryRecord(BaseModel):
    """Per-chapter summary and dependency metadata for selective invalidation."""

    model_config = ConfigDict(extra="forbid")

    chapter_ordinal: int = Field(ge=1)
    summary: str = ""
    tail_excerpt: str = ""
    delta_id: str = ""
    characters_present: list[str] = Field(default_factory=list)
    facts_introduced: list[str] = Field(default_factory=list)
    facts_used: list[str] = Field(default_factory=list)
    threads_opened: list[str] = Field(default_factory=list)
    threads_closed: list[str] = Field(default_factory=list)
    clues_touched: list[str] = Field(default_factory=list)
    approved: bool = False
    contract_hash: str = ""


# ---------------------------------------------------------------------------
# Layer 2: Dynamic Story State Extension
# ---------------------------------------------------------------------------


class DynamicStoryStateExt(BaseModel):
    """Extends Codex ``schemas.State`` with versioned, genre-activated structured memory."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(default=MEMORY_SCHEMA_VERSION)
    state_version: int = Field(default=0, ge=0)
    last_committed_chapter: int = Field(default=0, ge=0)
    committed_delta_ids: list[str] = Field(default_factory=list)
    base_state: State
    active_groups: list[MemoryGroupName] = Field(
        default_factory=lambda: list(DEFAULT_MEMORY_GROUPS)
    )
    character_records: dict[str, CharacterStateRecord] = Field(default_factory=dict)
    relationships: dict[str, str] = Field(default_factory=dict)
    timeline_events: list[TimelineEvent] = Field(default_factory=list)
    knowledge_entries: list[KnowledgeEntry] = Field(default_factory=list)
    inventory: dict[str, dict[str, int]] = Field(default_factory=dict)
    inventory_capacities: dict[str, int] = Field(default_factory=dict)
    power_tiers_order: list[str] = Field(default_factory=list)
    power_progression: dict[str, PowerProgressRecord] = Field(default_factory=dict)
    locations: dict[str, str] = Field(default_factory=dict)
    location_graph: dict[str, list[str]] = Field(default_factory=dict)
    plot_threads: dict[str, PlotThreadRecord] = Field(default_factory=dict)
    foreshadowing: ForeshadowingLedger = Field(default_factory=ForeshadowingLedger)
    emotional_states: dict[str, str] = Field(default_factory=dict)
    chapter_summaries: dict[int, ChapterSummaryRecord] = Field(default_factory=dict)

    @classmethod
    def from_codex_state(
        cls,
        state: State,
        *,
        genres: list[str] | None = None,
        tropes: list[str] | None = None,
        power_tiers_order: list[str] | None = None,
        location_graph: dict[str, list[str]] | None = None,
    ) -> "DynamicStoryStateExt":
        active_groups = resolve_active_memory_groups(genres or [], tropes)
        char_records: dict[str, CharacterStateRecord] = {}
        for cid, note in state.character_states.items():
            lowered = note.lower()
            vital: CharacterVitalStatus = "dead" if ("chết" in lowered or "dead" in lowered) else "alive"
            char_records[cid] = CharacterStateRecord(
                character_id=cid,
                vital_status=vital,
                status_note=note,
            )
        threads: dict[str, PlotThreadRecord] = {}
        for idx, title in enumerate(state.open_threads, start=1):
            tid = f"thread_{idx}"
            threads[tid] = PlotThreadRecord(
                thread_id=tid,
                title=title,
                status="open",
                mandatory=True,
                opened_chapter=0,
            )
        return cls(
            base_state=State.model_validate(state.model_dump(mode="json")),
            active_groups=active_groups,
            character_records=char_records,
            relationships=dict(state.relationships),
            power_tiers_order=list(power_tiers_order or []),
            location_graph={k: list(v) for k, v in (location_graph or {}).items()},
            plot_threads=threads,
        )

    def to_codex_state(self) -> State:
        """Project structured state back into Codex's ``schemas.State``."""
        char_states = dict(self.base_state.character_states)
        for cid, rec in self.character_records.items():
            parts = [rec.vital_status]
            if rec.status_note:
                parts.append(rec.status_note)
            if rec.location:
                parts.append(f"@{rec.location}")
            char_states[cid] = " | ".join(parts)

        relationships = {**self.base_state.relationships, **self.relationships}

        known_facts = list(self.base_state.known_facts)
        for entry in self.knowledge_entries:
            if entry.disclosure_status in ("known", "disclosed") and entry.fact_id not in known_facts:
                known_facts.append(entry.fact_id)

        resources = list(self.base_state.resources)
        for owner_id, bag in self.inventory.items():
            for item_name, qty in bag.items():
                if qty > 0:
                    label = f"{owner_id}:{item_name}x{qty}"
                    if label not in resources:
                        resources.append(label)

        open_threads = [
            t.title
            for t in self.plot_threads.values()
            if t.status in ("open", "escalated")
        ]
        if not open_threads and self.base_state.open_threads and not self.plot_threads:
            open_threads = list(self.base_state.open_threads)

        timeline = list(self.base_state.timeline)
        for ev in self.timeline_events:
            entry_str = f"C{ev.chapter}:{ev.label}"
            if entry_str not in timeline:
                timeline.append(entry_str)

        revealed = list(self.base_state.revealed)
        for clue in self.foreshadowing.clues.values():
            if clue.resolution_status == "paid_off" and clue.clue_id not in revealed:
                revealed.append(clue.clue_id)

        summary = self.base_state.summary
        if self.last_committed_chapter in self.chapter_summaries:
            summary = self.chapter_summaries[self.last_committed_chapter].summary or summary

        return State(
            character_states=char_states,
            relationships=relationships,
            known_facts=known_facts,
            resources=resources,
            open_threads=open_threads,
            timeline=timeline,
            revealed=revealed,
            summary=summary,
            world_rules=list(self.base_state.world_rules),
        )


# ---------------------------------------------------------------------------
# Layer 4: Pending State Delta & Atomic / Idempotent Commit
# ---------------------------------------------------------------------------


class InventoryChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    owner_id: str = Field(min_length=1)
    item_name: str = Field(min_length=1)
    delta_qty: int
    reason: str = ""


class LocationMove(BaseModel):
    model_config = ConfigDict(extra="forbid")

    character_id: str = Field(min_length=1)
    from_location: str = ""
    to_location: str = Field(min_length=1)
    via_teleport_or_rule: bool = False
    travel_explained: bool = True


class PowerUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    character_id: str = Field(min_length=1)
    new_tier: str = Field(min_length=1)
    new_rank_index: int = Field(ge=0)
    milestone_evidence: str = ""


class PlotThreadUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    thread_id: str = Field(min_length=1)
    title: str = ""
    status: ThreadStatus
    mandatory: bool | None = None
    involved_characters: list[str] = Field(default_factory=list)


class ForeshadowingUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    clue_id: str = Field(min_length=1)
    description: str = ""
    related_plot_thread: str = ""
    characters_aware: list[str] = Field(default_factory=list)
    resolution_status: ClueResolutionStatus
    mandatory: bool = False
    evidence: str = ""


class PendingStateDelta(BaseModel):
    """Staged per-chapter delta. Never committed unless chapter_approved is True."""

    model_config = ConfigDict(extra="forbid")

    delta_id: str = Field(min_length=1)
    chapter_ordinal: int = Field(ge=1)
    summary_record: ChapterSummaryRecord | None = None
    character_updates: dict[str, CharacterStateRecord] = Field(default_factory=dict)
    relationship_updates: dict[str, str] = Field(default_factory=dict)
    timeline_additions: list[TimelineEvent] = Field(default_factory=list)
    knowledge_additions: list[KnowledgeEntry] = Field(default_factory=list)
    knowledge_usages: list[KnowledgeUsage] = Field(default_factory=list)
    inventory_changes: list[InventoryChange] = Field(default_factory=list)
    location_moves: list[LocationMove] = Field(default_factory=list)
    power_updates: list[PowerUpdate] = Field(default_factory=list)
    plot_thread_updates: list[PlotThreadUpdate] = Field(default_factory=list)
    foreshadowing_updates: list[ForeshadowingUpdate] = Field(default_factory=list)
    emotional_updates: dict[str, str] = Field(default_factory=dict)


class CommitResult(BaseModel):
    """Outcome of attempting to commit a PendingStateDelta."""

    model_config = ConfigDict(extra="forbid")

    committed: bool
    skipped_duplicate: bool = False
    reason: str
    state: DynamicStoryStateExt


def _apply_delta_in_place(state: DynamicStoryStateExt, delta: PendingStateDelta) -> None:
    for cid, rec in delta.character_updates.items():
        state.character_records[cid] = rec.model_copy(deep=True)
        if rec.location:
            state.locations[cid] = rec.location
        if rec.emotional_state:
            state.emotional_states[cid] = rec.emotional_state

    state.relationships.update(delta.relationship_updates)

    for ev in delta.timeline_additions:
        state.timeline_events.append(ev.model_copy(deep=True))

    for k_entry in delta.knowledge_additions:
        replaced = False
        for idx, existing in enumerate(state.knowledge_entries):
            if existing.character_id == k_entry.character_id and existing.fact_id == k_entry.fact_id:
                state.knowledge_entries[idx] = k_entry.model_copy(deep=True)
                replaced = True
                break
        if not replaced:
            state.knowledge_entries.append(k_entry.model_copy(deep=True))

    for inv in delta.inventory_changes:
        bag = state.inventory.setdefault(inv.owner_id, {})
        new_qty = bag.get(inv.item_name, 0) + inv.delta_qty
        if new_qty < 0:
            raise ValueError(
                f"Inventory underflow for {inv.owner_id}:{inv.item_name} ({new_qty})."
            )
        if new_qty == 0:
            bag.pop(inv.item_name, None)
        else:
            bag[inv.item_name] = new_qty

    for move in delta.location_moves:
        state.locations[move.character_id] = move.to_location
        if move.character_id in state.character_records:
            state.character_records[move.character_id].location = move.to_location

    for p_upd in delta.power_updates:
        existing_p = state.power_progression.get(p_upd.character_id)
        milestones = list(existing_p.milestones) if existing_p else []
        if p_upd.milestone_evidence and p_upd.milestone_evidence not in milestones:
            milestones.append(p_upd.milestone_evidence)
        state.power_progression[p_upd.character_id] = PowerProgressRecord(
            character_id=p_upd.character_id,
            tier=p_upd.new_tier,
            rank_index=p_upd.new_rank_index,
            milestones=milestones,
        )

    for t_upd in delta.plot_thread_updates:
        existing_t = state.plot_threads.get(t_upd.thread_id)
        if existing_t is None:
            state.plot_threads[t_upd.thread_id] = PlotThreadRecord(
                thread_id=t_upd.thread_id,
                title=t_upd.title or t_upd.thread_id,
                status=t_upd.status,
                mandatory=bool(t_upd.mandatory),
                opened_chapter=delta.chapter_ordinal,
                closed_chapter=delta.chapter_ordinal
                if t_upd.status in ("resolved", "intentional_open")
                else None,
                involved_characters=list(t_upd.involved_characters),
            )
        else:
            existing_t.status = t_upd.status
            if t_upd.title:
                existing_t.title = t_upd.title
            if t_upd.mandatory is not None:
                existing_t.mandatory = t_upd.mandatory
            if t_upd.status in ("resolved", "intentional_open"):
                existing_t.closed_chapter = delta.chapter_ordinal
            if t_upd.involved_characters:
                existing_t.involved_characters = list(
                    dict.fromkeys([*existing_t.involved_characters, *t_upd.involved_characters])
                )

    for f_upd in delta.foreshadowing_updates:
        if f_upd.clue_id in state.foreshadowing.clues:
            state.foreshadowing.update_status(
                f_upd.clue_id,
                resolution_status=f_upd.resolution_status,
                chapter=delta.chapter_ordinal,
                characters_aware=f_upd.characters_aware,
                evidence=f_upd.evidence,
            )
        else:
            state.foreshadowing.register(
                ForeshadowingClue(
                    clue_id=f_upd.clue_id,
                    description=f_upd.description or f_upd.clue_id,
                    setup_chapter=delta.chapter_ordinal,
                    development_chapter=delta.chapter_ordinal
                    if f_upd.resolution_status == "developed"
                    else None,
                    payoff_chapter=delta.chapter_ordinal
                    if f_upd.resolution_status == "paid_off"
                    else None,
                    related_plot_thread=f_upd.related_plot_thread,
                    characters_aware=list(f_upd.characters_aware),
                    resolution_status=f_upd.resolution_status,
                    mandatory=f_upd.mandatory,
                    evidence=f_upd.evidence,
                )
            )

    state.emotional_states.update(delta.emotional_updates)
    for cid, emotion in delta.emotional_updates.items():
        if cid in state.character_records:
            state.character_records[cid].emotional_state = emotion

    if delta.summary_record is not None:
        rec = delta.summary_record.model_copy(deep=True)
        rec.approved = True
        rec.delta_id = delta.delta_id
        state.chapter_summaries[delta.chapter_ordinal] = rec

    state.last_committed_chapter = max(state.last_committed_chapter, delta.chapter_ordinal)
    state.state_version += 1
    state.committed_delta_ids.append(delta.delta_id)
    state.base_state = state.to_codex_state()


def commit_delta(
    state: DynamicStoryStateExt,
    delta: PendingStateDelta,
    chapter_approved: bool,
) -> CommitResult:
    """Atomically and idempotently commit a staged chapter delta.

    - Never commits when ``chapter_approved`` is False.
    - Deduplicates by ``delta.delta_id`` so retries are safe and idempotent.
    - Operates on a deep copy so partial failures never corrupt ``state``.
    """
    if not chapter_approved:
        return CommitResult(
            committed=False,
            skipped_duplicate=False,
            reason="chapter_not_approved",
            state=state,
        )
    if delta.delta_id in state.committed_delta_ids:
        return CommitResult(
            committed=False,
            skipped_duplicate=True,
            reason="duplicate_delta_id",
            state=state,
        )
    candidate = state.model_copy(deep=True)
    _apply_delta_in_place(candidate, delta)
    return CommitResult(
        committed=True,
        skipped_duplicate=False,
        reason="committed",
        state=candidate,
    )


def find_affected_chapters(
    history: list[ChapterSummaryRecord],
    rewritten_chapter: int,
) -> list[int]:
    """Find downstream chapters invalidated when rewriting an older chapter.

    Computes transitive causal dependencies over introduced facts, opened/closed
    threads, touched clues, and shared characters. If the rewritten chapter has
    no recorded metadata in ``history``, conservatively returns all chapters
    strictly after ``rewritten_chapter``.
    """
    ordered = sorted(history, key=lambda r: r.chapter_ordinal)
    by_ordinal = {r.chapter_ordinal: r for r in ordered}
    downstream = [r for r in ordered if r.chapter_ordinal > rewritten_chapter]
    if not downstream:
        return []

    origin = by_ordinal.get(rewritten_chapter)
    if origin is None:
        return [r.chapter_ordinal for r in downstream]

    tainted_facts = set(origin.facts_introduced)
    tainted_threads = set(origin.threads_opened) | set(origin.threads_closed)
    tainted_clues = set(origin.clues_touched)
    tainted_chars = set(origin.characters_present)

    # If the rewritten chapter has no dependency metadata at all, conservatively invalidate all downstream.
    if not (tainted_facts or tainted_threads or tainted_clues or tainted_chars):
        return [r.chapter_ordinal for r in downstream]

    affected: list[int] = []
    for rec in downstream:
        depends_on_facts = bool(set(rec.facts_used) & tainted_facts)
        depends_on_threads = bool(
            (set(rec.threads_opened) | set(rec.threads_closed)) & tainted_threads
        )
        depends_on_clues = bool(set(rec.clues_touched) & tainted_clues)
        depends_on_chars = bool(set(rec.characters_present) & tainted_chars)
        if depends_on_facts or depends_on_threads or depends_on_clues or depends_on_chars:
            affected.append(rec.chapter_ordinal)
            # Propagate transitive dependencies introduced by this affected chapter.
            tainted_facts.update(rec.facts_introduced)
            tainted_threads.update(rec.threads_opened)
            tainted_threads.update(rec.threads_closed)
            tainted_clues.update(rec.clues_touched)
            tainted_chars.update(rec.characters_present)
    return affected


# ---------------------------------------------------------------------------
# Knowledge Leakage Detector
# ---------------------------------------------------------------------------


def detect_knowledge_leakage(
    knowledge_entries: list[KnowledgeEntry],
    usages: list[KnowledgeUsage],
    *,
    public_facts: set[str] | None = None,
) -> list[ExtendedFinding]:
    """Detect when a character acts on or reveals a fact before learning it or without valid source."""
    public = public_facts or set()
    by_pair: dict[tuple[str, str], list[KnowledgeEntry]] = {}
    for entry in knowledge_entries:
        by_pair.setdefault((entry.character_id, entry.fact_id), []).append(entry)

    findings: list[ExtendedFinding] = []
    for idx, usage in enumerate(usages, start=1):
        if usage.fact_id in public:
            continue
        entries = by_pair.get((usage.character_id, usage.fact_id), [])
        if not entries:
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q3-LEAK-{usage.chapter}-{idx}",
                    rule_id="Q3_KNOWLEDGE_LEAK",
                    category="knowledge_state",
                    severity="critical",
                    confidence=0.95,
                    chapter_id=usage.chapter,
                    evidence=usage.evidence
                    or f"{usage.character_id} {usage.action_type} '{usage.fact_id}' ở chương {usage.chapter}",
                    expected_behavior=(
                        f"Nhân vật '{usage.character_id}' phải học dữ kiện '{usage.fact_id}' từ nguồn hợp lệ trước khi sử dụng."
                    ),
                    actual_behavior=(
                        f"Nhân vật '{usage.character_id}' sử dụng/tiết lộ '{usage.fact_id}' nhưng không có bản ghi tri thức."
                    ),
                    root_cause="Character acted on or disclosed a fact without any prior knowledge entry (C02).",
                    revision_instruction=(
                        f"Bổ sung nguồn tiếp nhận dữ kiện '{usage.fact_id}' cho '{usage.character_id}' hoặc bỏ chi tiết lộ tri thức."
                    ),
                    verification_status="CONFIRMED",
                    source_layer="deterministic",
                )
            )
            continue

        valid_entry = None
        for entry in entries:
            if (
                entry.disclosure_status in ("known", "disclosed")
                and entry.learned_chapter <= usage.chapter
                and bool(entry.source.strip())
            ):
                valid_entry = entry
                break
        if valid_entry is not None:
            continue

        # Determine the most specific violation reason.
        earliest = min(entries, key=lambda e: e.learned_chapter)
        if earliest.learned_chapter > usage.chapter:
            actual = (
                f"Nhân vật '{usage.character_id}' dùng '{usage.fact_id}' ở chương {usage.chapter} "
                f"nhưng chỉ biết từ chương {earliest.learned_chapter}."
            )
            severity: Literal["critical", "high"] = "critical"
            root_cause = "Premature knowledge leakage before learned_chapter."
        elif earliest.disclosure_status in ("hidden", "misled"):
            actual = (
                f"Nhân vật '{usage.character_id}' dùng '{usage.fact_id}' khi trạng thái tri thức là "
                f"'{earliest.disclosure_status}'."
            )
            severity = "high"
            root_cause = f"Character knowledge status is '{earliest.disclosure_status}', not known/disclosed."
        else:
            actual = (
                f"Nhân vật '{usage.character_id}' dùng '{usage.fact_id}' nhưng không có nguồn tiếp nhận (source rỗng)."
            )
            severity = "high"
            root_cause = "Knowledge entry lacks a valid acquisition source."

        findings.append(
            ExtendedFinding(
                finding_id=f"Q3-LEAK-{usage.chapter}-{idx}",
                rule_id="Q3_KNOWLEDGE_LEAK",
                category="knowledge_state",
                severity=severity,
                confidence=0.95,
                chapter_id=usage.chapter,
                evidence=usage.evidence
                or f"{usage.character_id} {usage.action_type} '{usage.fact_id}' ở chương {usage.chapter}",
                expected_behavior=(
                    f"Dữ kiện '{usage.fact_id}' chỉ được '{usage.character_id}' sử dụng từ chương "
                    f"{earliest.learned_chapter} trở đi với nguồn hợp lệ và trạng thái known/disclosed."
                ),
                actual_behavior=actual,
                root_cause=root_cause,
                revision_instruction=(
                    f"Chỉnh lại mốc tiết lộ hoặc bổ sung nguồn hợp lệ cho '{usage.fact_id}' trước chương {usage.chapter}."
                ),
                verification_status="CONFIRMED",
                source_layer="deterministic",
            )
        )
    return findings


# ---------------------------------------------------------------------------
# Deterministic State Transition Validator
# ---------------------------------------------------------------------------


def validate_state_transition(
    bible: ImmutableBibleView,
    current_state: DynamicStoryStateExt,
    pending_delta: PendingStateDelta,
    *,
    is_final_chapter: bool = False,
    resurrection_rule_enabled: bool = False,
) -> list[ExtendedFinding]:
    """Validate a staged PendingStateDelta against ImmutableBibleView and DynamicStoryStateExt.

    Detects:
    1. Timeline contradictions (out-of-order chapter, reversed timestamps).
    2. Invalid character state (dead character acting or reviving without resurrection rule).
    3. Knowledge leakage (acting/revealing before learned_chapter or without valid source).
    4. Inventory inconsistency (consuming missing item, negative quantity, capacity overflow).
    5. Invalid location jump (mismatched origin or unreachable jump without travel/rule).
    6. Unsupported power jump (skipping tiers without milestone evidence).
    7. Unresolved mandatory plot threads and mandatory foreshadowing clues at final chapter.
    """
    findings: list[ExtendedFinding] = []
    chap = pending_delta.chapter_ordinal

    # 1. Timeline contradictions
    expected_next = current_state.last_committed_chapter + 1
    if chap != expected_next:
        findings.append(
            ExtendedFinding(
                finding_id=f"Q3-TL-ORD-{chap}",
                rule_id="Q3_TIMELINE_ORDER",
                category="timeline",
                severity="high",
                confidence=0.98,
                chapter_id=chap,
                evidence=f"last_committed_chapter={current_state.last_committed_chapter}, pending={chap}",
                expected_behavior=f"Chương kế tiếp phải là chương {expected_next}.",
                actual_behavior=f"Nhận delta cho chương {chap} không khớp thứ tự tuyến thời gian.",
                root_cause="Chapter ordinal out of sequence relative to committed timeline.",
                revision_instruction=f"Đồng bộ lại thứ tự chương để nối tiếp chương {current_state.last_committed_chapter}.",
                verification_status="CONFIRMED",
                source_layer="deterministic",
            )
        )

    max_ts = max((ev.timestamp_order for ev in current_state.timeline_events), default=-1)
    running_ts = max_ts
    for idx, ev in enumerate(pending_delta.timeline_additions, start=1):
        if ev.chapter != chap:
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q3-TL-CH-{chap}-{idx}",
                    rule_id="Q3_TIMELINE_ORDER",
                    category="timeline",
                    severity="high",
                    confidence=0.95,
                    chapter_id=chap,
                    evidence=f"event={ev.event_id}, event.chapter={ev.chapter}, pending={chap}",
                    expected_behavior=f"Sự kiện trong delta chương {chap} phải ghi chapter={chap}.",
                    actual_behavior=f"Sự kiện '{ev.event_id}' ghi chapter={ev.chapter}.",
                    root_cause="Timeline event chapter mismatch.",
                    revision_instruction="Sửa chapter của sự kiện thời gian khớp với chương hiện tại.",
                    verification_status="CONFIRMED",
                    source_layer="deterministic",
                )
            )
        if not ev.is_flashback and ev.timestamp_order < running_ts:
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q3-TL-TS-{chap}-{idx}",
                    rule_id="Q3_TIMELINE_ORDER",
                    category="timeline",
                    severity="high",
                    confidence=0.95,
                    chapter_id=chap,
                    evidence=f"event={ev.event_id}, timestamp={ev.timestamp_order} < previous={running_ts}",
                    expected_behavior=f"Mốc thời gian phải >= {running_ts} (trừ hồi tưởng có đánh dấu).",
                    actual_behavior=f"Sự kiện '{ev.event_id}' đi ngược dòng thời gian ({ev.timestamp_order} < {running_ts}).",
                    root_cause="Non-flashback timeline event regresses before committed timestamp.",
                    revision_instruction="Chỉnh lại thứ tự thời gian hoặc đánh dấu rõ là hồi tưởng.",
                    verification_status="CONFIRMED",
                    source_layer="deterministic",
                )
            )
        elif not ev.is_flashback:
            running_ts = max(running_ts, ev.timestamp_order)

    # 2. Invalid character state (dead character acting or reviving without resurrection rule)
    bible_allows_resurrection = resurrection_rule_enabled or any(
        any(kw in rule.lower() for kw in ("hồi sinh", "trọng sinh", "resurrect"))
        for rule in bible.world_rules()
    )
    dead_chars = {
        cid
        for cid, rec in current_state.character_records.items()
        if rec.vital_status == "dead" and not rec.resurrection_allowed
    }

    acting_chars: dict[str, str] = {}
    for ev in pending_delta.timeline_additions:
        if not ev.is_flashback:
            for cid in ev.participants:
                acting_chars.setdefault(cid, f"tham gia sự kiện '{ev.label}'")
    for usage in pending_delta.knowledge_usages:
        acting_chars.setdefault(usage.character_id, f"sử dụng tri thức '{usage.fact_id}'")
    for move in pending_delta.location_moves:
        acting_chars.setdefault(move.character_id, f"di chuyển tới '{move.to_location}'")
    for inv in pending_delta.inventory_changes:
        acting_chars.setdefault(inv.owner_id, f"thao tác vật phẩm '{inv.item_name}'")

    for cid in sorted(dead_chars):
        if bible_allows_resurrection:
            continue
        upd = pending_delta.character_updates.get(cid)
        if upd is not None and upd.vital_status != "dead" and not upd.resurrection_allowed:
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q3-CHAR-REVIVE-{chap}-{cid}",
                    rule_id="Q3_CHARACTER_STATE",
                    category="character_state",
                    severity="critical",
                    confidence=0.98,
                    chapter_id=chap,
                    evidence=f"{cid}: dead -> {upd.vital_status}",
                    expected_behavior=f"Nhân vật '{cid}' đã chết không thể sống lại khi không có luật hồi sinh.",
                    actual_behavior=f"Nhân vật '{cid}' chuyển từ dead sang {upd.vital_status} không có căn cứ.",
                    root_cause="Dead character transitioned back to active vital status without resurrection rule.",
                    revision_instruction=f"Giữ trạng thái dead cho '{cid}' hoặc thiết lập luật hồi sinh rõ trong Bible.",
                    verification_status="CONFIRMED",
                    source_layer="deterministic",
                )
            )
        elif cid in acting_chars:
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q3-CHAR-DEAD-{chap}-{cid}",
                    rule_id="Q3_CHARACTER_STATE",
                    category="character_state",
                    severity="critical",
                    confidence=0.98,
                    chapter_id=chap,
                    evidence=f"{cid} (dead) {acting_chars[cid]}",
                    expected_behavior=f"Nhân vật '{cid}' đã chết không thể hành động ở hiện tại.",
                    actual_behavior=f"Nhân vật '{cid}' đã chết nhưng vẫn {acting_chars[cid]} ở chương {chap}.",
                    root_cause="Dead character performed an action without resurrection rule or flashback tag.",
                    revision_instruction=f"Loại bỏ hành động hiện tại của '{cid}' hoặc chuyển thành cảnh hồi tưởng.",
                    verification_status="CONFIRMED",
                    source_layer="deterministic",
                )
            )

    # 3. Knowledge leakage
    combined_knowledge = [*current_state.knowledge_entries, *pending_delta.knowledge_additions]
    findings.extend(
        detect_knowledge_leakage(
            combined_knowledge,
            pending_delta.knowledge_usages,
        )
    )

    # 4. Inventory inconsistency
    simulated_inv: dict[str, dict[str, int]] = {
        owner: dict(bag) for owner, bag in current_state.inventory.items()
    }
    for idx, change in enumerate(pending_delta.inventory_changes, start=1):
        bag = simulated_inv.setdefault(change.owner_id, {})
        before_qty = bag.get(change.item_name, 0)
        after_qty = before_qty + change.delta_qty
        if after_qty < 0:
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q3-INV-NEG-{chap}-{idx}",
                    rule_id="Q3_INVENTORY_INCONSISTENCY",
                    category="inventory",
                    severity="high",
                    confidence=0.98,
                    chapter_id=chap,
                    evidence=(
                        f"{change.owner_id}:{change.item_name} before={before_qty}, delta={change.delta_qty}"
                    ),
                    expected_behavior=(
                        f"Số lượng '{change.item_name}' của '{change.owner_id}' phải đủ trước khi tiêu thụ."
                    ),
                    actual_behavior=(
                        f"'{change.owner_id}' dùng/trừ {abs(change.delta_qty)} '{change.item_name}' "
                        f"khi chỉ có {before_qty} (âm {after_qty})."
                    ),
                    root_cause="Attempted to consume an item not present or exceeding available quantity.",
                    revision_instruction=(
                        f"Bổ sung cảnh thu thập '{change.item_name}' trước đó hoặc sửa số lượng tiêu thụ."
                    ),
                    verification_status="CONFIRMED",
                    source_layer="deterministic",
                )
            )
        else:
            bag[change.item_name] = after_qty
            cap = current_state.inventory_capacities.get(change.owner_id)
            if cap is not None and sum(bag.values()) > cap:
                findings.append(
                    ExtendedFinding(
                        finding_id=f"Q3-INV-CAP-{chap}-{idx}",
                        rule_id="Q3_INVENTORY_INCONSISTENCY",
                        category="inventory",
                        severity="medium",
                        confidence=0.95,
                        chapter_id=chap,
                        evidence=f"{change.owner_id} total={sum(bag.values())} > capacity={cap}",
                        expected_behavior=f"Tổng vật phẩm của '{change.owner_id}' không vượt quá sức chứa {cap}.",
                        actual_behavior=f"Tổng vật phẩm đạt {sum(bag.values())}, vượt sức chứa {cap}.",
                        root_cause="Inventory capacity exceeded without storage expansion.",
                        revision_instruction="Bỏ bớt vật phẩm hoặc thiết lập mở rộng kho chứa hợp lệ.",
                        verification_status="CONFIRMED",
                        source_layer="deterministic",
                    )
                )

    # 5. Invalid location jump
    sim_locations = dict(current_state.locations)
    for idx, move in enumerate(pending_delta.location_moves, start=1):
        recorded_loc = sim_locations.get(move.character_id, "")
        origin = move.from_location or recorded_loc
        if recorded_loc and move.from_location and move.from_location != recorded_loc:
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q3-LOC-SRC-{chap}-{idx}",
                    rule_id="Q3_LOCATION_JUMP",
                    category="location",
                    severity="high",
                    confidence=0.95,
                    chapter_id=chap,
                    evidence=(
                        f"{move.character_id}: recorded='{recorded_loc}', move.from='{move.from_location}'"
                    ),
                    expected_behavior=f"Nhân vật '{move.character_id}' phải xuất phát từ '{recorded_loc}'.",
                    actual_behavior=(
                        f"Delta ghi xuất phát từ '{move.from_location}' mâu thuẫn với vị trí hiện tại '{recorded_loc}'."
                    ),
                    root_cause="Character departure location contradicts last committed location.",
                    revision_instruction=f"Cập nhật hành trình nối tiếp từ '{recorded_loc}'.",
                    verification_status="CONFIRMED",
                    source_layer="deterministic",
                )
            )
        elif origin and origin != move.to_location and not move.via_teleport_or_rule:
            neighbors = current_state.location_graph.get(origin)
            unreachable = neighbors is not None and move.to_location not in neighbors
            if unreachable or not move.travel_explained:
                findings.append(
                    ExtendedFinding(
                        finding_id=f"Q3-LOC-JMP-{chap}-{idx}",
                        rule_id="Q3_LOCATION_JUMP",
                        category="location",
                        severity="high",
                        confidence=0.95,
                        chapter_id=chap,
                        evidence=f"{move.character_id}: '{origin}' -> '{move.to_location}'",
                        expected_behavior=(
                            f"Di chuyển từ '{origin}' đến '{move.to_location}' phải có lộ trình/thời gian hợp lệ hoặc luật dịch chuyển."
                        ),
                        actual_behavior=(
                            f"Nhân vật '{move.character_id}' nhảy vị trí từ '{origin}' sang '{move.to_location}' không có giải thích hợp lệ."
                        ),
                        root_cause="Invalid location jump violating spatial graph or U06 travel constraint.",
                        revision_instruction="Bổ sung cảnh/thời gian di chuyển qua địa điểm trung gian hoặc viện dẫn luật dịch chuyển.",
                        verification_status="CONFIRMED",
                        source_layer="deterministic",
                    )
                )
        sim_locations[move.character_id] = move.to_location

    # 6. Unsupported power jump (skipping tiers without milestone)
    for idx, p_upd in enumerate(pending_delta.power_updates, start=1):
        prev = current_state.power_progression.get(p_upd.character_id)
        prev_rank = prev.rank_index if prev else 0
        jump = p_upd.new_rank_index - prev_rank
        if jump > 1 and not p_upd.milestone_evidence.strip():
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q3-PWR-JMP-{chap}-{idx}",
                    rule_id="Q3_POWER_JUMP",
                    category="power_progression",
                    severity="high",
                    confidence=0.95,
                    chapter_id=chap,
                    evidence=(
                        f"{p_upd.character_id}: rank {prev_rank} -> {p_upd.new_rank_index} ({p_upd.new_tier}) without milestone"
                    ),
                    expected_behavior="Tăng vượt cấp sức mạnh phải có mốc đột phá/cơ duyên đã thiết lập.",
                    actual_behavior=(
                        f"Nhân vật '{p_upd.character_id}' nhảy {jump} bậc lên '{p_upd.new_tier}' không có bằng chứng mốc đột phá."
                    ),
                    root_cause="Unsupported multi-tier power jump without milestone evidence.",
                    revision_instruction="Bổ sung mốc tu luyện/đột phá hợp lý hoặc hạ cấp tăng trưởng xuống từng bậc.",
                    verification_status="CONFIRMED",
                    source_layer="deterministic",
                )
            )

    # 7. Unresolved mandatory plot threads & mandatory clues at final chapter
    if is_final_chapter:
        simulated_state = current_state.model_copy(deep=True)
        # Apply only thread & foreshadowing updates safely to inspect ending status.
        for t_upd in pending_delta.plot_thread_updates:
            if t_upd.thread_id in simulated_state.plot_threads:
                simulated_state.plot_threads[t_upd.thread_id].status = t_upd.status
                if t_upd.mandatory is not None:
                    simulated_state.plot_threads[t_upd.thread_id].mandatory = t_upd.mandatory
            else:
                simulated_state.plot_threads[t_upd.thread_id] = PlotThreadRecord(
                    thread_id=t_upd.thread_id,
                    title=t_upd.title or t_upd.thread_id,
                    status=t_upd.status,
                    mandatory=bool(t_upd.mandatory),
                    opened_chapter=chap,
                )
        for f_upd in pending_delta.foreshadowing_updates:
            if f_upd.clue_id in simulated_state.foreshadowing.clues:
                simulated_state.foreshadowing.update_status(
                    f_upd.clue_id,
                    resolution_status=f_upd.resolution_status,
                    chapter=chap,
                    characters_aware=f_upd.characters_aware,
                    evidence=f_upd.evidence,
                )
            else:
                simulated_state.foreshadowing.register(
                    ForeshadowingClue(
                        clue_id=f_upd.clue_id,
                        description=f_upd.description or f_upd.clue_id,
                        setup_chapter=chap,
                        resolution_status=f_upd.resolution_status,
                        mandatory=f_upd.mandatory,
                        evidence=f_upd.evidence,
                    )
                )

        for thread in simulated_state.plot_threads.values():
            if thread.mandatory and thread.status not in ("resolved", "intentional_open"):
                findings.append(
                    ExtendedFinding(
                        finding_id=f"Q3-THREAD-END-{thread.thread_id}",
                        rule_id="Q3_UNRESOLVED_MANDATORY_THREAD",
                        category="plot_threads",
                        severity="high",
                        confidence=0.95,
                        chapter_id=chap,
                        evidence=f"thread={thread.thread_id} ({thread.title}), status={thread.status}",
                        expected_behavior=(
                            f"Tuyến cốt truyện bắt buộc '{thread.title}' phải được giải quyết hoặc đánh dấu intentional_open ở chương cuối."
                        ),
                        actual_behavior=(
                            f"Tuyến bắt buộc '{thread.title}' vẫn ở trạng thái '{thread.status}' tại chương cuối {chap}."
                        ),
                        root_cause="Mandatory plot thread left unresolved at story ending (U15).",
                        revision_instruction=f"Giải quyết dứt điểm tuyến '{thread.title}' trong chương kết.",
                        verification_status="CONFIRMED",
                        source_layer="deterministic",
                    )
                )

        findings.extend(simulated_state.foreshadowing.validate_at_ending(chap))

    return findings


# ---------------------------------------------------------------------------
# Token-Budgeted Chapter Context Builder
# ---------------------------------------------------------------------------


class ChapterContextPacket(BaseModel):
    """Focused, token-budgeted chapter context (never dumps entire story)."""

    model_config = ConfigDict(extra="forbid")

    chapter_ordinal: int = Field(ge=1)
    token_budget: int = Field(gt=0)
    estimated_tokens: int = Field(ge=0)
    budget_trimmed: bool = False
    bible_integrity_hash: str
    contract_hash: str = ""
    relevant_characters: list[Character] = Field(default_factory=list)
    relevant_world_rules: list[str] = Field(default_factory=list)
    relevant_facts: list[str] = Field(default_factory=list)
    required_events: list[str] = Field(default_factory=list)
    chapter_goal: str = ""
    chapter_transition: str = ""
    open_plot_threads: list[PlotThreadRecord] = Field(default_factory=list)
    active_foreshadowing: list[ForeshadowingClue] = Field(default_factory=list)
    relevant_state_slice: dict[str, Any] = Field(default_factory=dict)
    previous_summary: str = ""
    previous_tail: str = ""
    target_units: int = Field(ge=800, le=1200)
    approved_hook_if_first: str = ""
    # Kept minimal for Codex schemas.Context compatibility
    setting: str = ""
    pov: str = ""
    timeline_constraints: str = ""
    plan: Plan

    def to_codex_context_dict(self, bible: ImmutableBibleView | None = None) -> dict[str, Any]:
        """Convert to a dict compatible with Codex ``schemas.Context.model_validate``."""
        chars = list(self.relevant_characters)
        if len(chars) < 2 and bible is not None:
            existing_ids = {c.id for c in chars}
            for ch in bible.fixed.characters:
                if ch.id not in existing_ids:
                    chars.append(ch)
                    existing_ids.add(ch.id)
                if len(chars) >= 2:
                    break
        rules = list(self.relevant_world_rules)
        if not rules and bible is not None:
            rules = list(bible.fixed.world_rules[:1])
        if not rules:
            rules = ["Giữ nhất quán luật thế giới."]

        fixed = Fixed(
            characters=chars,
            world_rules=rules,
            setting=self.setting or (bible.fixed.setting if bible else "Bối cảnh mặc định"),
            pov=self.pov or (bible.fixed.pov if bible else "Ngôi thứ ba"),
            timeline_constraints=self.timeline_constraints
            or (bible.fixed.timeline_constraints if bible else "Tuyến tính"),
        )
        char_states = {
            cid: str(val)
            for cid, val in self.relevant_state_slice.get("character_state", {}).items()
        }
        relationships = {
            k: str(v)
            for k, v in self.relevant_state_slice.get("relationship_state", {}).items()
        }
        resources = [
            f"{owner}:{item}x{qty}"
            for owner, bag in self.relevant_state_slice.get("inventory", {}).items()
            for item, qty in bag.items()
        ]
        story_state = State(
            character_states=char_states,
            relationships=relationships,
            known_facts=list(self.relevant_facts),
            resources=resources,
            open_threads=[t.title for t in self.open_plot_threads],
            timeline=list(self.relevant_state_slice.get("timeline", [])),
            revealed=[
                c.clue_id for c in self.active_foreshadowing if c.resolution_status == "paid_off"
            ],
            summary=self.previous_summary,
            world_rules=rules,
        )
        ctx = Context(
            fixed_bible=fixed,
            story_state=story_state,
            chapter_outline=self.plan,
            previous_summary=self.previous_summary,
            previous_tail=self.previous_tail,
            target_units=self.target_units,
            approved_hook_if_first=self.approved_hook_if_first if self.chapter_ordinal == 1 else "",
        )
        return ctx.model_dump(mode="json")


def _estimate_packet_tokens(packet: ChapterContextPacket) -> int:
    serialized = json.dumps(
        packet.model_dump(
            mode="json",
            exclude={"estimated_tokens", "token_budget", "budget_trimmed"},
        ),
        ensure_ascii=False,
    )
    return estimate_tokens(serialized)


def build_chapter_context(
    bible: ImmutableBibleView,
    state: DynamicStoryStateExt,
    plan: Plan,
    previous_summary: str,
    token_budget: int,
    *,
    previous_tail: str = "",
    approved_hook_if_first: str = "",
    contract_hash: str = "",
) -> ChapterContextPacket:
    """Build a focused, token-budgeted chapter context selecting ONLY relevant slices."""
    if token_budget <= 0:
        raise ValueError("token_budget must be positive.")

    # 1. Select ONLY relevant characters for this chapter
    plan_char_tokens = set(plan.characters)
    relevant_chars: list[Character] = []
    for ch in bible.fixed.characters:
        if ch.id in plan_char_tokens or ch.name in plan_char_tokens:
            relevant_chars.append(ch)
    if not relevant_chars:
        relevant_chars = list(bible.fixed.characters[:2])
    relevant_char_ids = {c.id for c in relevant_chars}

    # 2. Select ONLY relevant open plot threads
    plan_thread_hints = " ".join(plan.thread_updates).lower()
    open_threads: list[PlotThreadRecord] = []
    for thread in state.plot_threads.values():
        if thread.status not in ("open", "escalated"):
            continue
        mentioned = (
            thread.thread_id.lower() in plan_thread_hints
            or thread.title.lower() in plan_thread_hints
        )
        involves_char = bool(set(thread.involved_characters) & relevant_char_ids)
        if mentioned or involves_char or thread.mandatory:
            open_threads.append(thread)
    open_thread_ids = {t.thread_id for t in open_threads}

    # 3. Select ONLY active foreshadowing clues relevant to this chapter
    active_clues = state.foreshadowing.active_clues(
        plot_threads=open_thread_ids,
        character_ids=relevant_char_ids,
    )

    # 4. Select ONLY relevant facts (required_facts + known facts of relevant characters)
    relevant_facts = list(dict.fromkeys(plan.required_facts))
    for entry in sorted(state.knowledge_entries, key=lambda e: -e.learned_chapter):
        if (
            entry.character_id in relevant_char_ids
            and entry.disclosure_status in ("known", "disclosed")
            and entry.fact_id not in relevant_facts
        ):
            relevant_facts.append(entry.fact_id)

    # 5. Select ONLY relevant world rules
    plan_corpus = " ".join([plan.goal, *plan.events, *plan.required_facts]).lower()
    relevant_rules: list[str] = []
    for rule in bible.fixed.world_rules:
        rule_words = [w for w in rule.lower().split() if len(w) >= 4]
        if any(w in plan_corpus for w in rule_words):
            relevant_rules.append(rule)
    if not relevant_rules and bible.fixed.world_rules:
        relevant_rules = [bible.fixed.world_rules[0]]

    # 6. Build relevant state slice restricted to active memory groups & relevant characters
    active_set = set(state.active_groups)
    state_slice: dict[str, Any] = {}
    if "character_state" in active_set:
        state_slice["character_state"] = {
            cid: state.character_records[cid].model_dump(mode="json")
            for cid in relevant_char_ids
            if cid in state.character_records
        }
    if "relationship_state" in active_set:
        state_slice["relationship_state"] = {
            k: v
            for k, v in state.relationships.items()
            if any(cid in k for cid in relevant_char_ids)
        }
    if "timeline" in active_set:
        recent_events = state.timeline_events[-5:]
        state_slice["timeline"] = [f"C{e.chapter}:{e.label}" for e in recent_events]
    if "inventory" in active_set:
        state_slice["inventory"] = {
            cid: dict(state.inventory[cid])
            for cid in relevant_char_ids
            if cid in state.inventory
        }
    if "power_progression" in active_set:
        state_slice["power_progression"] = {
            cid: state.power_progression[cid].model_dump(mode="json")
            for cid in relevant_char_ids
            if cid in state.power_progression
        }
    if "location" in active_set:
        state_slice["location"] = {
            cid: state.locations[cid]
            for cid in relevant_char_ids
            if cid in state.locations
        }
    if "emotional_state" in active_set:
        state_slice["emotional_state"] = {
            cid: state.emotional_states[cid]
            for cid in relevant_char_ids
            if cid in state.emotional_states
        }

    packet = ChapterContextPacket(
        chapter_ordinal=plan.ordinal,
        token_budget=token_budget,
        estimated_tokens=0,
        budget_trimmed=False,
        bible_integrity_hash=bible.integrity_hash,
        contract_hash=contract_hash,
        relevant_characters=relevant_chars,
        relevant_world_rules=relevant_rules,
        relevant_facts=relevant_facts,
        required_events=list(plan.events),
        chapter_goal=plan.goal,
        chapter_transition=plan.transition,
        open_plot_threads=open_threads,
        active_foreshadowing=active_clues,
        relevant_state_slice=state_slice,
        previous_summary=previous_summary,
        previous_tail=previous_tail[-500:] if previous_tail else "",
        target_units=plan.target_units,
        approved_hook_if_first=approved_hook_if_first if plan.ordinal == 1 else "",
        setting=bible.fixed.setting,
        pov=bible.fixed.pov,
        timeline_constraints=bible.fixed.timeline_constraints,
        plan=plan,
    )

    # 7. Enforce token budget by trimming lower-priority items progressively
    est = _estimate_packet_tokens(packet)
    trimmed = False
    if est > token_budget:
        trimmed = True
        if packet.previous_tail:
            packet.previous_tail = packet.previous_tail[-160:]
            est = _estimate_packet_tokens(packet)
        if est > token_budget and len(packet.previous_summary) > 200:
            packet.previous_summary = packet.previous_summary[:200]
            est = _estimate_packet_tokens(packet)
        if est > token_budget and len(packet.active_foreshadowing) > 2:
            packet.active_foreshadowing = [
                c for c in packet.active_foreshadowing if c.mandatory
            ][:2] or packet.active_foreshadowing[:2]
            est = _estimate_packet_tokens(packet)
        if est > token_budget and len(packet.relevant_facts) > len(plan.required_facts):
            packet.relevant_facts = list(plan.required_facts)
            est = _estimate_packet_tokens(packet)
        if est > token_budget and len(packet.open_plot_threads) > 2:
            packet.open_plot_threads = [
                t for t in packet.open_plot_threads if t.mandatory
            ][:2] or packet.open_plot_threads[:2]
            est = _estimate_packet_tokens(packet)
        if est > token_budget and len(packet.relevant_world_rules) > 1:
            packet.relevant_world_rules = packet.relevant_world_rules[:1]
            est = _estimate_packet_tokens(packet)
        if est > token_budget and packet.previous_tail:
            packet.previous_tail = ""
            est = _estimate_packet_tokens(packet)
        if est > token_budget and len(packet.previous_summary) > 80:
            packet.previous_summary = packet.previous_summary[:80]
            est = _estimate_packet_tokens(packet)

    packet.estimated_tokens = est
    packet.budget_trimmed = trimmed
    return packet


# ---------------------------------------------------------------------------
# Cross-Model Contract Preservation & Checkpoint Resume (MOCK / Offline)
# ---------------------------------------------------------------------------


class CrossModelHandoffEnvelope(BaseModel):
    """Serializable handoff envelope preserving contract, rules, bible, and memory."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(default=CONTRACT_SCHEMA_VERSION)
    memory_schema_version: str = Field(default=MEMORY_SCHEMA_VERSION)
    story_id: str = Field(min_length=1)
    source_provider: str = Field(min_length=1)
    target_provider: str = Field(min_length=1)
    execution_mode: Literal["MOCK", "LOCAL", "ACCOUNT", "HYBRID"] = "MOCK"
    contract_snapshot_hash: str = Field(min_length=64, max_length=64)
    rule_pack_versions: dict[str, str] = Field(default_factory=dict)
    bible_integrity_hash: str = Field(min_length=64, max_length=64)
    bible: Bible
    story_state: DynamicStoryStateExt
    checkpoint_chapter: int = Field(ge=0)
    pending_delta: PendingStateDelta | None = None


def create_handoff_envelope(
    contract: StoryWritingContractExt,
    bible_view: ImmutableBibleView,
    state: DynamicStoryStateExt,
    *,
    source_provider: str,
    target_provider: str,
    pending_delta: PendingStateDelta | None = None,
) -> CrossModelHandoffEnvelope:
    """Package immutable contract, rule snapshot hash, bible, and memory for provider handoff."""
    if not bible_view.verify_integrity():
        raise ValueError("ImmutableBibleView integrity check failed prior to handoff.")
    return CrossModelHandoffEnvelope(
        story_id=contract.story_id,
        source_provider=source_provider,
        target_provider=target_provider,
        execution_mode=contract.model_provenance.execution_mode,
        contract_snapshot_hash=contract.snapshot_hash(),
        rule_pack_versions=dict(contract.rule_pack_versions),
        bible_integrity_hash=bible_view.integrity_hash,
        bible=Bible.model_validate(bible_view.bible.model_dump(mode="json")),
        story_state=state.model_copy(deep=True),
        checkpoint_chapter=state.last_committed_chapter,
        pending_delta=pending_delta.model_copy(deep=True) if pending_delta else None,
    )


def serialize_checkpoint(envelope: CrossModelHandoffEnvelope) -> str:
    """Serialize a handoff envelope deterministically to JSON for checkpoint persistence."""
    return json.dumps(envelope.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)


def resume_from_checkpoint(
    payload: str,
    *,
    expected_contract_hash: str | None = None,
    expected_bible_hash: str | None = None,
) -> tuple[CrossModelHandoffEnvelope, ImmutableBibleView, DynamicStoryStateExt]:
    """Deserialize and verify a checkpoint envelope without data loss."""
    envelope = CrossModelHandoffEnvelope.model_validate_json(payload)
    bible_view = ImmutableBibleView.from_bible(envelope.bible)
    if bible_view.integrity_hash != envelope.bible_integrity_hash:
        raise ValueError("Bible integrity hash mismatch on checkpoint resume.")
    if expected_bible_hash and bible_view.integrity_hash != expected_bible_hash:
        raise ValueError("Expected bible integrity hash mismatch on checkpoint resume.")
    if expected_contract_hash and envelope.contract_snapshot_hash != expected_contract_hash:
        raise ValueError("Contract snapshot hash drift detected on checkpoint resume.")
    return envelope, bible_view, envelope.story_state.model_copy(deep=True)


def verify_handoff_integrity(
    before: CrossModelHandoffEnvelope,
    after: CrossModelHandoffEnvelope,
) -> dict[str, Any]:
    """Verify lossless preservation of contract, rule snapshot, bible, and structured memory."""
    checks = {
        "contract_hash_preserved": before.contract_snapshot_hash == after.contract_snapshot_hash,
        "rule_pack_versions_preserved": before.rule_pack_versions == after.rule_pack_versions,
        "bible_hash_preserved": before.bible_integrity_hash == after.bible_integrity_hash,
        "state_version_preserved": before.story_state.state_version == after.story_state.state_version,
        "committed_deltas_preserved": (
            before.story_state.committed_delta_ids == after.story_state.committed_delta_ids
        ),
        "knowledge_preserved": (
            before.story_state.knowledge_entries == after.story_state.knowledge_entries
        ),
        "foreshadowing_preserved": (
            before.story_state.foreshadowing == after.story_state.foreshadowing
        ),
        "inventory_preserved": before.story_state.inventory == after.story_state.inventory,
        "power_preserved": (
            before.story_state.power_progression == after.story_state.power_progression
        ),
        "threads_preserved": before.story_state.plot_threads == after.story_state.plot_threads,
    }
    return {"passed": all(checks.values()), "checks": checks}
