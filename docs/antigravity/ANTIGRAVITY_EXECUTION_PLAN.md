# Antigravity Execution Plan — AI Story Factory V1.2 (SCRIPT ONLY)

- **Lead Authority (Antigravity Story Quality):** Q0 (Antigravity Lead)
- **Primary Integration Authority:** Codex Lead (`codex/integration-v12-script-only`)
- **Audited Codex Baseline SHA:** `c6e64fb1488b0b9d62c26688cfe02f5d651b9907` (2026-12-14 14:39:08 +0700; superseded prompt reference `d75bc420`)
- **Antigravity Lead Branch:** `antigravity/v1.2-story-quality`
- **Antigravity Worktree Root:** `D:/ASF-Antigravity-Worktrees/`
- **Execution Mode:** OFFLINE / MOCK ONLY (`$0`, zero billing, no LIVE inference, no TTS/Audio/Video)

## Pre-Flight Audit Classification (`c6e64fb`)

| Module / Capability | Status on Codex `c6e64fb` | Antigravity Action |
|---|---|---|
| Core Pipeline P01–P13, Gateway, Registry, Quota, Smart Fallback, GPU Coordinator, Script Queue, Script Export, Approval Gate | `DONE_VERIFIED` (Codex-owned) | **READ-ONLY / PROTECTED.** Never modify; integrate via Change Requests. |
| Genre Rule Registry (`backend/app/story/genre_rules.py`, `genre_rules.json` v1.0.0, 173 rules) | `PARTIAL` (Base DONE_VERIFIED by Codex) | **Q1 Extension:** Wrap `genre_rules.py` via `quality_ext/genre_rules_ext.py` — add rich Trope Rule Packs, deeper Genre Rule Packs (Linh dị/quy tắc, Trọng sinh, Mạt thế + 6 genres), conditional Compatibility Matrix, deterministic/semantic/advisory classification, chapter-level relevant rule selector. |
| Creative Idea Selection (5–10 candidates), Character DNA, Character Decision Model, Plot Causality Graph, Pre-writing Validators | `NOT_STARTED` (Codex has 3-idea `Idea`, minimal `Character`, basic `gates.preflight`) | **Q2 Extension:** Build `quality_ext/creative_design.py` + planning prompt fragments + pre-writing validators reusing `similarity.py`. |
| Structured Story Memory, Knowledge State, Foreshadowing Ledger, Atomic Pending State Delta, Token-Budgeted Chapter Context Builder | `PARTIAL` (Codex has `schemas.State`, `context.py`, `P07`) | **Q3 Extension:** Build `quality_ext/structured_memory.py` with genre-activated memory groups, Knowledge Leakage detector, Foreshadowing Ledger, dependency invalidation, and cross-model MOCK tests. |
| Vietnamese Writing Style Profiles, Emotion Plan, Engagement Plan, Vietnamese Prose & Dialogue Validators, Scene Quality | `PARTIAL` (Codex has 26-line `writing_contract.py` + diacritic regex) | **Q4 Extension:** Build `quality_ext/writing_style.py` non-overlapping with Q1 rules. |
| Quality Calibration, 47-Finding Root Cause Analysis, Finding Aggregation/Deduplication, Multi-Perspective Review Contract, Targeted Rewrite Instructions, Human Feedback Spec, Golden Dataset Infra | `PARTIAL` (Codex has 1st-pass 47-finding audit in `docs/QUALITY_CALIBRATION_REPORT.md` + `validators.py` fixes) | **Q5 Extension:** Build `quality_ext/quality_calibration.py`, `quality_ext/golden_dataset.py`, `REAL_STORY_ROOT_CAUSE_REPORT.md` (read-only audit of `.runtime/local-story-30`), and Human Feedback spec. |
| Independent QA Fixtures (14 Vietnamese scenarios), Quality Precision/Recall, Backward Compatibility & Safety Tests | `NOT_STARTED` for Antigravity extensions | **Q6 Independent QA:** Build `tests/antigravity/fixtures_vn.py`, `test_q6_*.py`, and `Q6_INDEPENDENT_QA_REPORT.md`. |

## Waves & Concurrency (Max 3 Active Subagents)

1. **Wave 0 (Q0):** Audit, isolate worktrees (`D:/ASF-Antigravity-Worktrees/*`), create `quality_ext/contracts.py` + coordination docs.
2. **Wave 1 (Q1, Q2, Q3 in parallel):** Foundation — Genre/Trope Rules Ext, Creative Design/Character DNA/Causality, Structured Memory/Foreshadowing.
3. **Wave 2 (Q4, Q5, Q6 — Q4 & Q5 parallel, then Q6 after Q1–Q5 merged or staged):** Writing Style/Emotion, Quality Calibration/Golden Dataset, Independent QA.
4. **Wave 3 (Q0):** Review diffs/ownership/protected paths, merge Q1–Q6 into `antigravity/v1.2-story-quality`, run full Antigravity integration tests.
5. **Wave 4 (Q0):** Cross-platform compatibility check against latest Codex `codex/integration-v12-script-only` snapshot.
6. **Wave 5 (Q0):** Deliver `FINAL_HANDOFF_TO_CODEX.md`, Change Requests, and Owner report. Do NOT merge into `codex/integration-v12-script-only` or `main`.
