# Change Requests to Codex Lead (AI Story Factory V1.2 — SCRIPT ONLY)

All integration hooks touching Codex-owned production modules are submitted as formal Change Requests. Antigravity has NOT modified any Codex-owned or Protected Core file.

## Summary Table

| CR ID | Requesting Agent | Target Module(s) | Priority | Blocking? | Status |
|---|---|---|---|---|---|
| `CR-Q1-001` | Q1 | `backend/app/story/genre_rules.py` | Medium | Non-blocking | **IMPLEMENTED_VERIFIED_OFFLINE** (`antigravity/v1.2-integrated-story-quality`) |
| `CR-Q2-001` | Q2 | `backend/app/story/gates.py` | Medium | Non-blocking | **IMPLEMENTED_VERIFIED_OFFLINE** (`antigravity/v1.2-integrated-story-quality`) |
| `CR-Q3-001` | Q3 | `backend/app/story/context.py` | High | Non-blocking | **IMPLEMENTED_VERIFIED_OFFLINE** (`antigravity/v1.2-integrated-story-quality`) |
| `CR-Q4-001` | Q4 | `backend/app/story/writing_contract.py`, `gates.py` | Medium | Non-blocking | **IMPLEMENTED_VERIFIED_OFFLINE** (`antigravity/v1.2-integrated-story-quality`) |
| `CR-Q5-001` | Q5 | `backend/app/story/live_review.py` | High | Non-blocking | **IMPLEMENTED_VERIFIED_OFFLINE** (`antigravity/v1.2-integrated-story-quality`) |
| `CR-Q6-001` | Q6 | `backend/app/story/validators.py` | Low | Non-blocking | **IMPLEMENTED_VERIFIED_OFFLINE** (`antigravity/v1.2-integrated-story-quality`) |

---

### CR-Q1-001 — Opt-in Extended Rule Snapshot & Chapter-Phase Rule Selection
- **Requesting Agent:** Q1 (`antigravity/v1.2-q1-genre-rules`)
- **Target Module:** `backend/app/story/pipeline.py`, `backend/app/story/genre_rules.py`
- **Current Contract:** `genre_rules.build_contract()` pins 173 base rules; `render_contract()` renders stage rules without chapter-phase budgeting or extended trope/genre depth packs.
- **Proposed Contract:** Allow opt-in snapshot creation via `ExtendedRuleRegistry.resolve_rules()` (244 unique rules, immutable `snapshot_hash`) and prompt rendering via `render_relevant_rules(snapshot, stage, chapter_ordinal, max_rules)` to reduce prompt token bloat.
- **Reason:** Deepens Linh dị/quy tắc, Trọng sinh, Mạt thế (+6 rules each) and all 8 tropes (+4–5 rules each) while keeping prompts compact.
- **Affected Files:** `backend/app/story/pipeline.py` (opt-in hook).
- **Backward Compatibility:** 100% preserved; existing stories without `extension_versions` continue using Codex v1.0.0 snapshot.
- **Security / Zero-Billing / Migration Impact:** None (pure deterministic JSON + Pydantic; no DB schema change required if stored inside `config_snapshot` JSON).
- **Proposed Tests:** `tests/antigravity/test_q1_genre_rules_ext.py`, `tests/test_genre_rules.py`.
- **Dependencies:** `backend/app/story/quality_ext/genre_rules_ext.py`.

---

### CR-Q2-001 — Opt-in Pre-Writing Gate, 5–10 Candidate Idea Selection & Character DNA
- **Requesting Agent:** Q2 (`antigravity/v1.2-q2-creative-design`)
- **Target Module:** `backend/app/story/gates.py`, `backend/app/story/schemas.py`
- **Current Contract:** `schemas.Ideas` enforces exactly 3 ideas; `schemas.Character` has 4 fields; `gates.preflight()` checks structural non-emptiness.
- **Proposed Contract:** Optional hook in `gates.preflight()` calling `validate_prewriting_package()` when `character_dna` / `plot_causality_graph` / `existing_premises` are present; optional `dna: dict | None = None` field on `Character`; optional `PLANNING_PROMPT_FRAGMENTS` injection in P01–P04.
- **Reason:** Prevents weak motivation, plot holes, deus ex machina, and repetitive premises BEFORE spending chapter-generation quota (P06).
- **Affected Files:** `backend/app/story/gates.py`, optionally `backend/app/story/schemas.py`.
- **Backward Compatibility:** 100% preserved (all new fields optional with valid defaults; `to_codex_idea()` / `to_codex_character()` produce valid existing schemas).
- **Security / Zero-Billing / Migration Impact:** None (reuses `similarity.canonical`, reduces wasted P06/P10 tokens; no DB migration needed).
- **Proposed Tests:** `tests/antigravity/test_q2_creative_design.py`, `tests/test_hybrid_writing.py`.
- **Dependencies:** `backend/app/story/quality_ext/creative_design.py`.

---

### CR-Q3-001 — Gated Structured Memory Commit, Foreshadowing Ledger & Token-Budgeted Context
- **Requesting Agent:** Q3 (`antigravity/v1.2-q3-story-memory`)
- **Target Module:** `backend/app/story/pipeline.py`, `backend/app/story/context.py`, `backend/app/story/schemas.py`
- **Current Contract:** `schemas.State` tracks flat strings/lists; `context.context()` passes full `fixed_bible` + `story_state`; P07 commits without formal knowledge-leakage or foreshadowing-ledger validation.
- **Proposed Contract:** Stage P07 updates in `PendingStateDelta`, validate with `validate_state_transition()` (knowledge leakage, timeline, dead-character, inventory, power jump, mandatory threads), commit atomically/idempotently via `commit_delta(..., chapter_approved=True)`, compute affected downstream chapters via `find_affected_chapters()` on P10 rewrites, and optionally slice P06 context with `build_chapter_context()` + `CrossModelHandoffEnvelope`.
- **Reason:** Eliminates knowledge leakage, memory corruption from unapproved chapters, and token bloat on 45/60-minute stories; guarantees Gemini ↔ Local contract preservation.
- **Affected Files:** `backend/app/story/pipeline.py`, `backend/app/story/context.py` (opt-in), optional versioned JSON field in checkpoint storage.
- **Backward Compatibility:** 100% preserved (`DynamicStoryStateExt.from_codex_state()` / `to_codex_state()`, `to_codex_context_dict()`).
- **Security / Zero-Billing / Migration Impact:** Zero billing impact; optional versioned JSON column or nested `state_ext` key inside existing checkpoint JSON (no breaking migration).
- **Proposed Tests:** `tests/antigravity/test_q3_structured_memory.py`, `tests/antigravity/test_q6_compatibility.py`.
- **Dependencies:** `backend/app/story/quality_ext/structured_memory.py`.

---

### CR-Q4-001 — Vietnamese Writing Style Fragment & Audio-Script Prose Validator Hook
- **Requesting Agent:** Q4 (`antigravity/v1.2-q4-writing-style`)
- **Target Module:** `backend/app/story/writing_contract.py`, `backend/app/story/gates.py`
- **Current Contract:** `writing_contract.STYLE` is generic across genres; `gates.chapter()` checks diacritics + exact chapter duplication.
- **Proposed Contract:** Append `build_writing_style_fragment(genre, tropes)` in P06/P10 prompts; invoke `validate_vietnamese_prose()` and `validate_dialogue()` in `gates.chapter()`, mapping only `Q4-PROSE-CONTAMINATION` (markdown/AI boilerplate/technical notes, `severity="high"`) as blocking `A02` while keeping stylistic findings `low`/`medium` advisory.
- **Reason:** Improves natural Vietnamese audio-readability and catches AI boilerplate/pronoun drift without creating false Critical blocks on style preferences.
- **Affected Files:** `backend/app/story/gates.py`, `backend/app/story/writing_contract.py`.
- **Backward Compatibility:** 100% preserved (reuses `writing_contract.STYLE` verbatim).
- **Security / Zero-Billing / Migration Impact:** None (pure deterministic regex/frequency heuristics).
- **Proposed Tests:** `tests/antigravity/test_q4_writing_style.py`, `tests/test_hybrid_writing.py`.
- **Dependencies:** `backend/app/story/quality_ext/writing_style.py`.

---

### CR-Q5-001 — Root-Cause Finding Deduplication, Score Divergence Diagnostics & Rewrite Counter Persistence
- **Requesting Agent:** Q5 (`antigravity/v1.2-q5-quality-review`)
- **Target Module:** `backend/app/story/live_review.py`, `backend/app/story/validators.py`, `backend/app/story/quality.py`
- **Current Contract:** `live_review.py:issue()` collapses unknown finding types to `"logic"`; `validators.scoring()` deducts per raw finding (causing double-penalties on duplicate root causes); rewrite counter is not formally tracked across model switches.
- **Proposed Contract:**
  1. Replace default `"logic"` fallback in `live_review.py` with explicit category mapping (`narrative_voice`/`style` → `audio_prose`, `repetition` → `pacing`, `character_*` → `character`, `plot_threads`/`ending_payoff` → `ending`).
  2. Call `aggregate_findings()` to deduplicate same `(chapter_id, root_cause)` findings before scoring while preserving official weights (100), threshold (`>=85`), and blocking of `UNVERIFIED` High/Critical findings.
  3. Attach `diagnose_score_divergence()` to `quality_report.json` and track `RewriteStateTracker` (`MAX_REWRITE_ROUNDS=2`, never resets on model switch).
  4. Integrate `HumanFeedbackRecord` + `merge_ai_and_human_assessment()` (`auto_approved=False` invariant).
- **Reason:** Directly resolves the root causes identified in the 47-finding *Gốm Vong Sinh* audit (P09=100 vs Final QC=67) without inflating scores or weakening the Quality Gate.
- **Affected Files:** `backend/app/story/live_review.py`, `backend/app/story/quality.py`.
- **Backward Compatibility:** 100% preserved (`ExtendedFinding.to_codex_finding_dict()` matches `schemas.Finding`).
- **Security / Zero-Billing / Migration Impact:** Zero billing; single batched 6-perspective review prompt avoids request explosion; optional metadata in `quality_reports`.
- **Proposed Tests:** `tests/antigravity/test_q5_quality_calibration.py`, `tests/test_quality.py`, `tests/test_script_local.py`.
- **Dependencies:** `backend/app/story/quality_ext/quality_calibration.py`, `golden_dataset.py`.

---

### CR-Q6-001 — Unify Unicode/Casefold `mentions()` in Non-Script Mode (Optional)
- **Requesting Agent:** Q6 (`antigravity/v1.2-q6-independent-qa`)
- **Target Module:** `backend/app/story/validators.py` (line 91)
- **Current Contract:** `validate(..., script=True)` uses `mentions()` (NFC + casefold), while `script=False` uses raw `person.name in text`.
- **Proposed Contract:** Use `mentions(text, person.name)` consistently across both modes to prevent false-positive character-absence findings on Vietnamese case/Unicode variations.
- **Backward Compatibility:** Preserved (strictly reduces false positives without relaxing presence check).
- **Security / Zero-Billing / Migration Impact:** None.
- **Proposed Tests:** `tests/antigravity/test_q6_compatibility.py`, `tests/test_quality.py`.
