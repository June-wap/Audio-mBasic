# Q3 — Structured Memory & Narrative Consistency Report (Wave 1)

- **Worktree:** `D:/ASF-Antigravity-Worktrees/q3-story-memory`
- **Branch:** `antigravity/v1.2-q3-story-memory`
- **Codex Baseline SHA:** `c6e64fb1488b0b9d62c26688cfe02f5d651b9907`
- **Wave 0 Base SHA:** `258924725bfb7567515729013eca5cd0d49e0ccb`
- **Execution Mode:** 100% OFFLINE / MOCK (zero billing, zero paid API calls, zero TTS/Audio/Video code)

## 1. Files Created
- `backend/app/story/quality_ext/structured_memory.py`
- `tests/antigravity/test_q3_structured_memory.py`
- `docs/antigravity/Q3_STORY_MEMORY_REPORT.md`

No Codex-owned or protected files were modified.

## 2. Implemented Capabilities

### 2.1 Four-Layer Memory Separation
1. **Layer 1 — `ImmutableBibleView`:** Frozen Pydantic wrapper over Codex `schemas.Bible` with deterministic SHA-256 `integrity_hash`, `verify_integrity()`, and `verify_against(bible)` drift detection.
2. **Layer 2 — `DynamicStoryStateExt`:** Versioned (`MEMORY_SCHEMA_VERSION = "1.2.0-q3.1"`), backward-compatible extension over Codex `schemas.State` (`from_codex_state()` / `to_codex_state()`), tracking `state_version`, `last_committed_chapter`, `committed_delta_ids`, and genre-activated structured slices.
3. **Layer 3 — `ChapterSummaryRecord`:** Per-chapter summary plus dependency metadata (`characters_present`, `facts_introduced`, `facts_used`, `threads_opened`, `threads_closed`, `clues_touched`) powering selective invalidation.
4. **Layer 4 — `PendingStateDelta` + `commit_delta` + `find_affected_chapters`:**
   - Staged per chapter; `commit_delta(state, delta, chapter_approved=False)` strictly blocks commit without mutating state.
   - Atomic commit on a deep copy (errors such as inventory underflow leave prior state untouched).
   - Idempotent deduplication via `delta_id` (`skipped_duplicate=True` on retry).
   - `find_affected_chapters(history, rewritten_chapter)` computes transitive causal dependencies across facts, threads, clues, and characters to invalidate only impacted downstream chapters (falling back conservatively if origin metadata is absent).

### 2.2 Genre-Activated Structured Memory Groups (`ACTIVE_GROUPS_BY_GENRE`)
- Supports all 10 groups: `character_state`, `relationship_state`, `timeline`, `knowledge_state`, `inventory`, `power_progression`, `location`, `plot_threads`, `foreshadowing`, `emotional_state`.
- Activates only required groups per genre/trope via `ACTIVE_GROUPS_BY_GENRE`, `ACTIVE_GROUPS_BY_TROPE`, and `resolve_active_memory_groups(genres, tropes)`:
  - `Tu tiên` / `Hệ thống` → activates `power_progression`.
  - `Mạt thế` / `Tích trữ` → activates `inventory`.
  - `Linh dị/quy tắc` → activates `knowledge_state`, `foreshadowing`, `location`, `plot_threads`, `timeline`, `character_state`.
  - `Ngôn tình` / `Đô thị` → excludes `power_progression` and `inventory`.

### 2.3 Knowledge State & Leakage Detection
- `KnowledgeEntry(character_id, fact_id, learned_chapter, source, disclosure_status)` with `disclosure_status` in `hidden | known | disclosed | misled`.
- `detect_knowledge_leakage(knowledge_entries, usages, public_facts=None)` flags missing knowledge records (`critical`), premature usage before `learned_chapter` (`critical`), `hidden`/`misled` usage (`high`), and unsourced knowledge (`high`) as deterministic `CONFIRMED` `ExtendedFinding` items.

### 2.4 Foreshadowing Ledger
- `ForeshadowingClue` + `ForeshadowingLedger` with `resolution_status` in `setup | developed | paid_off | intentional_open | abandoned`.
- `validate_at_ending(final_chapter)` flags ONLY unresolved `mandatory=True` clues while explicitly permitting `intentional_open` endings and non-mandatory minor clues.

### 2.5 Deterministic State Transition Validator (`validate_state_transition`)
Returns `list[ExtendedFinding]` (`source_layer="deterministic"`, `verification_status="CONFIRMED"`) covering:
1. Timeline contradictions (`Q3_TIMELINE_ORDER`): out-of-order chapter ordinal, event chapter mismatch, non-flashback timestamp regression.
2. Invalid character state (`Q3_CHARACTER_STATE`): dead character acting or reviving without resurrection rule.
3. Knowledge leakage (`Q3_KNOWLEDGE_LEAK`).
4. Inventory inconsistency (`Q3_INVENTORY_INCONSISTENCY`): consuming missing item, negative quantity, capacity overflow.
5. Invalid location jump (`Q3_LOCATION_JUMP`): origin mismatch or unreachable jump without travel explanation / teleport rule.
6. Unsupported power jump (`Q3_POWER_JUMP`): skipping tiers (`jump > 1`) without `milestone_evidence`.
7. Unresolved mandatory plot threads (`Q3_UNRESOLVED_MANDATORY_THREAD`) and mandatory clues (`Q3_UNRESOLVED_MANDATORY_CLUE`) at final chapter.

### 2.6 Token-Budgeted Chapter Context Builder (`build_chapter_context`)
- Selects ONLY relevant characters, relevant facts, relevant world rules, required events, open plot threads, active foreshadowing clues, and active-group state slices.
- Progressively trims lower-priority fields (`previous_tail`, `previous_summary`, non-mandatory clues/facts/threads) to respect `token_budget`.
- `ChapterContextPacket.to_codex_context_dict(bible)` outputs a payload validated directly against Codex `schemas.Context.model_validate(...)` (safely padding `Fixed.characters` to `min_length=2` when a chapter focuses on a single character).

### 2.7 Cross-Model Contract Preservation (MOCK)
- `CrossModelHandoffEnvelope`, `create_handoff_envelope`, `serialize_checkpoint`, `resume_from_checkpoint`, and `verify_handoff_integrity` verify lossless Gemini ↔ Local handoff, checkpoint round-trip resume, SHA-256 `contract_snapshot_hash` + `bible_integrity_hash` verification, and tamper detection.

## 3. Verification Results
Command executed inside `D:/ASF-Antigravity-Worktrees/q3-story-memory`:
```powershell
& "D:\Tool Tạo Audio\.venv\Scripts\python.exe" -m pytest tests/antigravity/test_q3_structured_memory.py -v
```
- **Result:** `12 passed, 0 failed` (1.93s)

## 4. Proposed Change Request for Codex: `CR-Q3-001`

### Title
Integrate Optional Q3 Structured Memory, Pending Delta Gate, and Token-Budgeted Context Builder into Codex Story Pipeline

### Target Codex Files (for Codex Team Review & Integration — NOT modified by Antigravity)
1. `backend/app/story/pipeline.py`
2. `backend/app/story/context.py`
3. `backend/app/story/schemas.py` (optional versioned fields only, default-preserving)

### Scope & Rationale
- **Approval-Gated State Commit:** Stage P07 memory outputs as `PendingStateDelta` and call `validate_state_transition(...)` + `commit_delta(..., chapter_approved=check.passed)` only after P08 chapter gate passes, preventing unapproved/blocked chapters from polluting committed story state.
- **Selective Rewrite Invalidation:** On P10 chapter rewrite of chapter `N`, invoke `find_affected_chapters(history, N)` so only causally dependent downstream chapters are queued for re-validation/re-sync.
- **Token-Budgeted P06 Context:** Allow `context.py` to optionally delegate to `build_chapter_context(...)` and project via `to_codex_context_dict()` for long (45/60-minute) stories so prompts stay within local/account context limits without dumping full story history.
- **Cross-Model Checkpoint Persistence:** Store `CrossModelHandoffEnvelope` JSON alongside job checkpoints so Smart Fallback (`Gemini Account ↔ Local Ollama`) preserves `contract_snapshot_hash`, `rule_pack_versions`, `bible_integrity_hash`, and structured memory without drift.

### Backward Compatibility & Risk
- **Risk:** Low. All Q3 structures are additive, versioned (`1.2.0-q3.1`), and convert cleanly to/from existing Codex `schemas.State`, `schemas.Context`, and `schemas.Finding`.
- **Zero Billing / Offline Safe:** Pure deterministic Python + Pydantic logic; requires no external API or model calls.
