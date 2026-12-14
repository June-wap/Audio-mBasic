# Q2 Creative Story & Character Architect — Implementation Report

- **Branch:** `antigravity/v1.2-q2-creative-design`
- **Worktree:** `D:/ASF-Antigravity-Worktrees/q2-creative-design`
- **Codex Baseline SHA:** `c6e64fb1488b0b9d62c26688cfe02f5d651b9907`
- **Wave 0 Base SHA:** `258924725bfb7567515729013eca5cd0d49e0ccb`
- **Mode:** OFFLINE / MOCK ONLY (Zero billing, zero Codex core file edits)

---

## 1. Files Created

| File | Purpose |
|---|---|
| `backend/app/story/quality_ext/creative_design.py` | Q2 extension module: hybrid idea selection, Character DNA & Decision Model, Plot Causality Graph analyzer, pre-writing gate before P06, compact P01–P04 prompt fragments, and Codex adapters. |
| `tests/antigravity/test_q2_creative_design.py` | 15 offline unit tests covering all Q2 components, edge cases, and strict validation against Codex `schemas.Idea` and `schemas.Character`. |
| `docs/antigravity/Q2_CREATIVE_DESIGN_REPORT.md` | This implementation & Change Request (`CR-Q2-001`) report. |

---

## 2. Implemented Capabilities

### 2.1 Creative Idea Selection (Hybrid, Offline)
- `CandidateIdea`, `IdeaCandidateBatch` (`min_length=5, max_length=10`, unique `idea_id`), `IdeaRubricScores`.
- Exact 100-point rubric (`IDEA_RUBRIC_WEIGHTS`):
  - `originality=25`, `audience_curiosity=20`, `conflict_potential=20`, `plot_twist_potential=15`, `emotion=10`, `genre_duration_fit=10`.
- `select_best_idea(...)`:
  - Reuses `backend.app.story.similarity.canonical` + token Jaccard + 3-gram/5-gram Jaccard (`compute_premise_similarity`) against `existing_premises`.
  - Rejects duplicate premises (`>= 0.72` default) with `Q2_IDEA_DUPLICATE_PREMISE` even if AI self-score is 100/100; penalizes moderate similarity (`>= 0.40`).
  - Caps AI self-score inflation against deterministic field completeness so thin/placeholder ideas cannot win on self-score alone.
- Adapter `to_codex_idea(candidate)` produces a dict strictly validated by `backend.app.story.schemas.Idea`.

### 2.2 Character DNA & Decision Model
- `CharacterDNA` & `CharacterArcStage` capturing full psychological profile (`external_goal`, `internal_need`, `motivation`, `fear`, `emotional_wound`, `strength`, `weakness`, `moral_boundaries`, `secret`, `character_arc`, `relationships`, `speech_characteristics`).
- Adapters `from_codex_character()` and `to_codex_character()` round-trip cleanly with `backend.app.story.schemas.Character`.
- `validate_character_decision(character, decision)`:
  - Checks required decision fields (`goal`, `available_knowledge`, `motivation`, `options`, `action`, `risk`, `consequence`) and knowledge-leak consistency (`required_knowledge <= available_knowledge`).
  - Explicitly permits justified character development when `arc_transition_event` or a prior `CharacterArcStage` (`catalyst_event` + `behavioral_shift`) explains behavioral divergence; flags unjustified OOC with `Q2_DECISION_UNJUSTIFIED_OOC`.

### 2.3 Plot Causality Graph Analyzer
- `CausalEvent`, `PlotCausalityGraph`, `analyze_plot_causality(...)` (pure deterministic DAG analyzer).
- Detects:
  - Plot holes: missing/unknown dependency (`Q2_PLOT_HOLE_MISSING_DEPENDENCY`), cycles (`Q2_PLOT_HOLE_CYCLE`), temporal breaks (`Q2_PLOT_HOLE_TEMPORAL_BREAK`), disconnected post-opening events (`Q2_PLOT_HOLE_DISCONNECTED_EVENT`).
  - Unsupported events (`Q2_UNSUPPORTED_EVENT`: empty `cause` on non-inciting incident).
  - Deus ex machina (`Q2_DEUS_EX_MACHINA`: climax lacking prior setup or relying on coincidence).
  - Excessive coincidences (`Q2_EXCESSIVE_COINCIDENCES`).
  - Weak conflict (`Q2_WEAK_CONFLICT`: missing `obstacle` or `consequence`).
  - Unsupported ending (`Q2_UNSUPPORTED_ENDING`: ending not causally linked to climax/prior setup).

### 2.4 Pre-writing Validator (Callable Before P06)
- `validate_prewriting_package(...)` returns `PrewritingValidationResult(passed, findings, checks_run)` using Q0's `ExtendedFinding`.
- Covers 9 gates: `idea_quality`, `genre_fit`, `character_motivation`, `outline_structure`, `timeline_ordering`, `chapter_objectives`, `conflict_progression`, `climax_placement`, `ending_payoff`.
- Accepts either Q2 native models or Codex `schemas.Idea`/`Character`/`Outline`/`Bible`.

### 2.5 Compact Planning Prompt Fragments
- `PLANNING_PROMPT_FRAGMENTS` (`P01`, `P02`, `P03`, `P04`) + `get_planning_prompt_fragment(step)` — concise Vietnamese snippets (< 350 chars each) to avoid prompt bloat.

---

## 3. Verification Results

Command:
```powershell
& "D:\Tool Tạo Audio\.venv\Scripts\python.exe" -m pytest tests/antigravity/test_q2_creative_design.py -v
```
Result: **15 passed, 0 failed**.

---

## 4. Proposed Change Request — `CR-Q2-001` (For Codex Lead)

- **CR ID:** `CR-Q2-001`
- **Requesting Agent:** Q2 (Creative Story & Character Architect)
- **Target Codex Modules:** `backend/app/story/gates.py` and `backend/app/story/schemas.py`
- **Priority:** Medium (Non-blocking; Q2 works standalone today via adapters)
- **Status:** PROPOSED

### Proposed Changes
1. **`backend/app/story/gates.py` (`preflight`)**:
   - Optionally invoke `validate_prewriting_package(...)` from `backend.app.story.quality_ext.creative_design` when Q2 artifacts (`character_dna`, `plot_causality_graph`, `decisions`, or `existing_premises`) are present in the story payload, surfacing blocking `ExtendedFinding` items via `to_codex_finding_dict()` or raising `Fault("preflight", ..., 409)`.
2. **`backend/app/story/schemas.py` (`Ideas`, `Ranking`, `Fixed`)**:
   - Optional backward-compatible expansion or parallel v2 support for 5–10 ideas in P01/P02 (`IdeaCandidateBatch`) and optional `dna: dict | None = None` on `Character` (default `None` so all existing P01–P13 tests remain 100% intact).
3. **Prompt Templates (P01–P04)**:
   - Optionally append `get_planning_prompt_fragment("P01".."P04")` to planning templates to enforce Character DNA and causal plotting upstream without increasing token overhead significantly.

### Backward Compatibility Guarantee
- Zero breaking changes to existing `schemas.Idea`, `schemas.Character`, `schemas.Outline`, or `gates.preflight` when Q2 fields are omitted.
- All Q2 findings convert directly to Codex `schemas.Finding` dicts via `ExtendedFinding.to_codex_finding_dict()`.
