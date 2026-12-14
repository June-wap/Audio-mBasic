# Final Handoff to Codex Lead — AI Story Factory V1.2 (Story Quality Extensions)

**Readiness Classification:** **`READY_FOR_CODEX_INTEGRATION`** (Offline-verified extension package; **NOT** `RELEASE_READY` or `PRODUCTION_READY` until Codex integrates hooks, runs Windows CI, and Owner executes authorized LIVE benchmarks + human acceptance).

---

## 1. Repository
- **Repository URL:** `https://github.com/June-wap/Audio-mBasic`
- **Audited Codex Baseline SHA:** `c6e64fb1488b0b9d62c26688cfe02f5d651b9907` (`codex/integration-v12-script-only`)
- **Latest Checked Codex HEAD (0 conflicts via `git merge-tree`):** `625c97a5d68739ce56b707937968b1664858657a`
- **Antigravity Integration Branch:** `antigravity/v1.2-story-quality` *(local commit only — NOT pushed, NOT merged into `codex/integration-v12-script-only` or `main`)*
- **Subagent Branches & Commits:**
  - `antigravity/v1.2-q1-genre-rules`: `9e83d006552cf797cfede9f8810a8075e99a78b8`
  - `antigravity/v1.2-q2-creative-design`: `e6d29b79d850c04a3ec662335d38d40d5d6bbba1`
  - `antigravity/v1.2-q3-story-memory`: `dfbcfcf3ed9f7f6c635e120927c9e5c1c9105aa1`
  - `antigravity/v1.2-q4-writing-style`: `72d119a6485ea48582287ff357947e5fb1a1839c`
  - `antigravity/v1.2-q5-quality-review`: `3abd1e313525453758702c69222d708a7e6f32cd`
  - `antigravity/v1.2-q6-independent-qa`: `45ee2bdbb88f31c8f483b3a39152dd5f54dbfbe1`
- **Isolated Worktrees (`D:/ASF-Antigravity-Worktrees/`):** `lead-story-quality`, `q1-genre-rules`, `q2-creative-design`, `q3-story-memory`, `q4-writing-style`, `q5-quality-review`, `q6-independent-qa`. *(Codex worktrees under `C:/Users/GIGABUYTE/.codex/worktrees/` were never modified.)*

---

## 2. Implementation
### Features Completed (New Extension Package `backend/app/story/quality_ext/`)
- **Q0 (`contracts.py`, `__init__.py`):** `StoryWritingContractExt`, `ExtendedFinding`, `ModelProvenance`, `build_story_writing_contract()` wrapping Codex's `build_contract()` with SHA-256 snapshot hashing and strict gate invariants (`>=85`, `sum(rubric)==100`, `MAX_REWRITE_ROUNDS=2`).
- **Q1 (`genre_rules_ext.py`, `data/{trope_rule_packs,genre_depth_packs,compatibility_matrix}.json`):** Extends Codex's 173 base rules to **244 unique rules** (36 Trope rules across all 8 tropes + 35 Genre depth rules prioritizing Linh dị/quy tắc, Trọng sinh, Mạt thế), 5 synced hard conflicts, 9 conditional rules, 8 synergies, deterministic/semantic/advisory separation, immutable `RuleSnapshot`, and chapter-phase `select_relevant_rules()` / `render_relevant_rules()`.
- **Q2 (`creative_design.py`):** 5–10 candidate idea selection (100-pt weighted rubric + `similarity.py` anti-repetition), `CharacterDNA` + `validate_character_decision()` (supports valid character growth), `PlotCausalityGraph` DAG analyzer (plot holes, unsupported events, deus ex machina, excessive coincidences, weak conflict, unsupported ending), `validate_prewriting_package()`, and compact P01–P04 prompt fragments.
- **Q3 (`structured_memory.py`):** 4-layer memory separation (`ImmutableBibleView`, `DynamicStoryStateExt`, `ChapterSummaryRecord`, `PendingStateDelta`), 10 genre-activated memory groups, `KnowledgeEntry` + `detect_knowledge_leakage()`, `ForeshadowingLedger` (with `intentional_open` support), atomic/idempotent `commit_delta()` (blocks unapproved chapters), `find_affected_chapters()` for rewrite invalidation, token-budgeted `build_chapter_context()`, and `CrossModelHandoffEnvelope` (Gemini ↔ Local).
- **Q4 (`writing_style.py`):** 9 genre style profiles + 8 trope modifiers (non-overlapping with Q1), `ChapterEmotionPlan` (no forced cliffhanger), `EngagementPlan` (labeled `structural_engagement_assessment`, never claiming real listener retention), frequency/context-based Vietnamese prose & dialogue validators (protects slow emotional scenes, separates hard boilerplate/markdown contamination from advisory style hints), and byte-identical cross-model `build_writing_style_fragment()`.
- **Q5 (`quality_calibration.py`, `golden_dataset.py`):** Genre rubric subcriteria preserving official 100-pt weights, `aggregate_findings()` deduplicating same `(chapter_id, root_cause)` to prevent double-penalties while blocking `UNVERIFIED` High/Critical findings, `diagnose_score_divergence()` (explaining P09=100 vs Final QC=67), single-call 6-perspective `build_batched_review_prompt()`, `RewriteStateTracker` (max 2 rounds, never resets on model switch), `HumanFeedbackRecord` + `merge_ai_and_human_assessment()` (`auto_approved=False`), `GoldenDatasetStore` (strict `prompt_example` vs `holdout_eval` isolation + rights check), and `REAL_STORY_ROOT_CAUSE_REPORT.md` (47/47 *Gốm Vong Sinh* findings audited read-only).
- **Q6 (`tests/antigravity/{fixtures_vn,test_q6_independent_qa,test_q6_compatibility,test_q6_safety}.py`):** 14-scenario independent Vietnamese QA suite (TP=9, TN=5, FP=0, FN=0, Precision=100%, Recall=100%), full Codex backward-compatibility suite, and static/runtime safety audit.

### Features Reused (Read-Only Imports from Codex)
`genre_rules.py`, `schemas.py`, `validators.py`, `similarity.py`, `context.py`, `writing_contract.py`, `script_export.py`.

### New Dependencies & Shared Contract Changes
- **New Python/Node dependencies:** **0** (uses existing Pydantic v2 + Python 3.12 stdlib).
- **Shared Codex contract changes made directly:** **0** (all proposed hooks documented in `docs/antigravity/CHANGE_REQUESTS.md`).

---

## 3. Integration Guide for Codex Lead
### Entry Points & Callable Interfaces
All public symbols are exported from `backend.app.story.quality_ext`:
```python
from backend.app.story.quality_ext import (
    get_extended_registry,          # Q1: resolve_rules(), select_relevant_rules(), render_relevant_rules()
    select_best_idea,               # Q2: hybrid 5-10 candidate idea selection
    validate_prewriting_package,    # Q2: pre-P06 structural & causality gate
    build_chapter_context,          # Q3: token-budgeted chapter context + to_codex_context_dict()
    commit_delta,                   # Q3: atomic/idempotent memory commit gated by chapter_approved
    validate_state_transition,      # Q3: knowledge leakage, timeline, inventory, power, thread checks
    build_writing_style_fragment,   # Q4: shared GPT/Gemini/Local style prompt fragment
    validate_vietnamese_prose,      # Q4: prose/boilerplate/pronoun/repetition validator
    aggregate_findings,             # Q5: root-cause deduplication + calibrated scoring
    build_batched_review_prompt,    # Q5: single-call 6-perspective structured review prompt
    build_targeted_rewrite_plan,    # Q5: targeted P10 instructions + max-2 rewrite tracker
    merge_ai_and_human_assessment,  # Q5: separate AI/Human scores, auto_approved=False
)
```
### Required Pipeline Hooks (Opt-In via CRs)
1. **Before P01/P06:** Pin `RuleSnapshot` (`CR-Q1-001`) and run `validate_prewriting_package()` (`CR-Q2-001`).
2. **At P06/P07/P08:** Use `build_writing_style_fragment()` + `validate_vietnamese_prose()` (`CR-Q4-001`), gate P07 with `validate_state_transition()` + `commit_delta()` (`CR-Q3-001`).
3. **At P09/P10/Approval:** Use `aggregate_findings()` + `diagnose_score_divergence()` + `RewriteStateTracker` (`CR-Q5-001`).
4. **Persistence / Frontend:** Optional versioned JSON fields in existing `config_snapshot` / `quality_reports` / checkpoints (no breaking DB migrations); optional UI display for genre depth packs, divergence diagnostics, and Human Feedback form.

### Suggested Merge Order
1. `antigravity/v1.2-story-quality` (already merges Q0–Q6 cleanly with 0 conflicts against Codex `625c97a`), OR cherry-pick in order: Q0 → Q1 → Q2 → Q3 → Q4 → Q5 → Q6.
2. Apply approved CRs (`CR-Q1-001` .. `CR-Q6-001`) on Codex integration branch, then run Codex full regression + Windows CI.

---

## 4. Verification
- **Antigravity Targeted + Independent QA (`tests/antigravity/`):** **101/101 PASS** (Q0: 4, Q1: 18, Q2: 15, Q3: 12, Q4: 15, Q5: 12, Q6: 25).
- **Integrated Offline Compatibility Pass (`tests/antigravity/` + 8 Codex story/quality/hybrid/billing test suites):** **164/164 PASS**, 0 failed, 0 skipped (`23.32s`, Windows Python 3.12.10, pytest 9.2.0).
- **Q6 Independent 14-Scenario Confusion Matrix:** TP=9, TN=5, FP=0, FN=0 (Precision 100%, Recall 100%).
- **Open Findings:**
  - Critical / High: **0**
  - `Q6-OBS-01` (Medium — Q2/Q3 category rubric mapping in `quality_calibration.py`): **CLOSED** in Wave 3 integration commit.
  - `Q6-OBS-02` (Low — unify `mentions()` in `validators.py` non-script mode): Logged as optional `CR-Q6-001`.
- **Known Limitations:** All verification is OFFLINE/MOCK. Actual literary quality improvement (`85–95+`) and token/quota efficiency MUST be validated via Owner-authorized LIVE benchmarks (A/B/C/D/E plan in Master Prompt Section 25) after Codex integrates the hooks.

---

## 5. Safety & Compliance
- **Zero-Billing Status:** `VERIFIED_OFFLINE` (`$0` API fees, 0 LIVE calls, 0 Paid API / network client imports in `quality_ext/`).
- **Protected File Status:** `CLEAN` — `git diff --name-only c6e64fb..HEAD` verified **0 protected Codex files modified** (`test_git_diff_audit_zero_protected_codex_files_modified` PASS).
- **Secret Scan:** `CLEAN` — 0 API keys, 0 OAuth tokens, 0 `.env` reads, 0 raw private story prose committed (`test_q6_safety.py` PASS).
- **SCRIPT ONLY & V1.1 Preservation:** `VERIFIED` — 0 TTS/Audio/Video imports; V1.1 code and data untouched.

---

## 6. Change Requests
- **Approved:** 0 (awaiting Codex Lead review)
- **Pending (Non-blocking):** `CR-Q1-001`, `CR-Q2-001`, `CR-Q3-001`, `CR-Q4-001`, `CR-Q5-001`, `CR-Q6-001` (see `docs/antigravity/CHANGE_REQUESTS.md`)
- **Blocking:** 0
- **Rejected:** 0

---

## 7. Rollback Plan
- **Commit Boundaries:** Every subagent wave is cleanly merged with `--no-ff` on `antigravity/v1.2-story-quality`.
- **Optional Feature Activation:** Because `backend/app/story/quality_ext/` is completely decoupled and opt-in, Codex can revert or disable any hook individually via feature flag or `git revert -m 1 <merge_sha>` without affecting existing P01–P13 stories, DB migrations, or V1.1 data.
