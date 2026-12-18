from typing import Literal
from pydantic import Field
from ..ai.contracts import Input


class Selection(Input):
    genre: str
    trope: str
    setting: str
    pov: str
    ending: str
    seed: int
    rule: str


class Idea(Input):
    id: str
    title: str
    hook: str
    premise: str
    protagonist_goal: str
    antagonist_motive: str
    central_conflict: str
    stakes: str
    twist: str
    ending: str
    distinctive_element: str


class Ideas(Input):
    ideas: list[Idea] = Field(min_length=3, max_length=3)


class Review(Input):
    id: str
    score: int = Field(ge=0, le=100)
    issues: list[str]
    blocking: bool
    reason: str


class Ranking(Input):
    reviews: list[Review] = Field(min_length=3, max_length=3)
    recommended_id: str


class Character(Input):
    id: str
    name: str
    goal: str
    motive: str


class Fixed(Input):
    characters: list[Character] = Field(min_length=2)
    world_rules: list[str] = Field(min_length=1)
    setting: str
    pov: str
    timeline_constraints: str


class State(Input):
    character_states: dict[str, str]
    relationships: dict[str, str]
    known_facts: list[str]
    resources: list[str]
    open_threads: list[str]
    timeline: list[str]
    revealed: list[str]
    summary: str
    world_rules: list[str]


class Bible(Input):
    fixed: Fixed
    initial_state: State
    planned_reveals: list[str]


class Plan(Input):
    ordinal: int = Field(ge=1)
    target_units: int = Field(ge=800, le=1200)
    goal: str
    events: list[str]
    characters: list[str]
    required_facts: list[str]
    thread_updates: list[str]
    transition: str


class Outline(Input):
    chapters: list[Plan]
    ending_payoffs: list[str]


class Hook(Input):
    text: str
    question: str
    outline_reference: int


class Hooks(Input):
    hooks: list[Hook] = Field(min_length=3, max_length=3)


class Context(Input):
    fixed_bible: Fixed
    story_state: State
    chapter_outline: Plan
    previous_summary: str
    previous_tail: str
    target_units: int
    approved_hook_if_first: str


class Chapter(Input):
    ordinal: int
    text: str = Field(min_length=1)
    summary: str
    proposed_state_delta: dict[str, str]
    thread_updates: list[str]


class ChapterIssue(Input):
    severity: Literal["critical", "high", "medium", "low"]
    type: str
    evidence: str
    required_action: str


class ChapterCheck(Input):
    issues: list[ChapterIssue]
    passed: bool
    reason: str


class LocalRuleViolation(ChapterIssue):
    rule_id: str = Field(min_length=1)
    plan_reference: str = Field(min_length=1)
    paragraph_index: int = Field(default=1, ge=1)
    sentence_index: int = Field(default=1, ge=1)


class LocalStyleNote(ChapterIssue):
    severity: Literal["medium", "low"]
    paragraph_index: int = Field(default=1, ge=1)
    sentence_index: int = Field(default=1, ge=1)


class LocalChapterReview(Input):
    rule_violations: list[LocalRuleViolation]
    style_notes: list[LocalStyleNote]
    reason: str

    def as_chapter_check(self, chapter_text: str | None = None):
        from .evidence import anchored, resolve_indexed_sentence

        def _grounded_evidence(item):
            import re as _re
            ev = _re.sub(r"\s*\[P\d+\.S\d+\]\s*", " ", item.evidence).strip()
            if chapter_text and not anchored(ev, chapter_text):
                resolved = resolve_indexed_sentence(chapter_text, item.paragraph_index, item.sentence_index)
                if resolved and anchored(resolved, chapter_text):
                    return resolved
            return ev

        issues = [
            ChapterIssue(
                **item.model_dump(exclude={"rule_id", "plan_reference", "required_action", "evidence", "paragraph_index", "sentence_index"}),
                evidence=_grounded_evidence(item),
                required_action=f"{item.rule_id} {item.required_action} · Mốc: {item.plan_reference}",
            )
            for item in self.rule_violations
        ]
        issues.extend(
            ChapterIssue(
                **item.model_dump(exclude={"evidence", "paragraph_index", "sentence_index"}),
                evidence=_grounded_evidence(item),
            )
            for item in self.style_notes
        )
        passed = not any(issue.severity in ("critical", "high") for issue in issues)
        return ChapterCheck(issues=issues, passed=passed, reason=self.reason)


class FindingVerdict(Input):
    finding_id: str = Field(min_length=1)
    status: Literal["VERIFIED", "DISPROVED", "NOT_APPLICABLE", "DUPLICATE", "UNRESOLVED"]
    reason: str = Field(min_length=1)
    evidence: str = Field(default="")


class SemanticAdjudication(Input):
    verdicts: list[FindingVerdict]


class Change(Input):
    entity_id: str
    field: str
    old_value: str
    new_value: str
    evidence: str


class Memory(Input):
    changes: list[Change]
    open_threads: list[str]
    closed_threads: list[str]
    conflicts: list[str]
    summary: str
    state: State


class Script(Input):
    full_script: str
    units: int
    chapters: int


class Manifest(Input):
    simulation: bool
    mode: Literal["MOCK", "LIVE", "LOCAL", "ACCOUNT", "HYBRID"] = "MOCK"
    usage: list[dict] = Field(default_factory=list)
    story_id: str
    version: int
    chapters: int
    units: int
    prompt_versions: dict[str, int]
    sha256: str
    files: list[str]
    cost_microusd: int


class Finding(ChapterIssue):
    chapter_id: int
    description: str
    location: str
    id: str


class GlobalCheck(Input):
    scores: dict[str, int]
    issues: list[Finding]
    coverage: str
    passed: bool


class ParagraphPatch(Input):
    target_paragraph_index: int = Field(ge=1)
    patched_text: str = Field(min_length=1, max_length=5000)


class Revision(Input):
    text: str
    resolved_issue_ids: list[str]
    remaining_issues: list[str]


class Comparison(Input):
    decision: Literal["distinct", "review", "reject"]
    similarities: list[str]
    differences: list[str]
    reason: str


OUTPUT = {
    "P09": GlobalCheck,
    "P10": Revision,
    "P11": Comparison,
    "SELECTION": Selection,
    "P01": Ideas,
    "P02": Ranking,
    "P03": Bible,
    "P04": Outline,
    "P05": Hooks,
    "CONTEXT": Context,
    "P06": Chapter,
    "P07": Memory,
    "P08": ChapterCheck,
    "ASSEMBLY": Script,
    "EXPORT": Manifest,
}
