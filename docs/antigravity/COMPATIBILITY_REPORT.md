# Cross-Platform Compatibility Report (Antigravity ↔ Codex)

- **Antigravity Integration Branch:** `antigravity/v1.2-story-quality`
- **Antigravity Base Codex SHA:** `c6e64fb1488b0b9d62c26688cfe02f5d651b9907`
- **Latest Checked Codex Integration HEAD:** `625c97a5d68739ce56b707937968b1664858657a` (`codex/integration-v12-script-only`)
- **Audit Date:** 2026-12-14

## 1. Drift & Merge-Conflict Analysis (`c6e64fb` → `625c97a`)
While Antigravity executed Waves 0–3, Codex landed 2 commits on `codex/integration-v12-script-only`:
- `0e64aaa` — *Fence hybrid execution, validate evidence and plans, bind vault consent and report usage*
- `625c97a` — *Normalize script module file endings before parallel handoff*

Changed files in Codex (`14 files`): `free_profile.py`, `evidence.py`, `gates.py`, `live_review.py`, `local.py`, `pipeline.py`, `production.py`, `route.py`, `script_export.py`, `Hybrid.tsx`, `script.tsx`, `scriptTypes.ts`, `manage.py`, `test_production_profile.py`.

- **Overlap with Antigravity files:** **0 files** (100% disjoint namespaces).
- **Dry-run 3-way merge check:** `git merge-tree --write-tree 625c97a HEAD` → **Exit code `0`** (`tree 4f19994bb53698925dcc4700b89a5e9541b133b9`, **0 conflicts**).
- **Note on new Codex `backend/app/story/evidence.py`:** Codex added deterministic evidence validation in `0e64aaa`, which complements Q5's `quality_calibration.py` (`UNGROUNDED_OR_UNVERIFIED_EVIDENCE`) cleanly with zero naming or behavioral conflict.

## 2. Interface Compatibility Matrix

| Codex Subsystem / Contract | Verification Method | Status | Notes |
|---|---|---|---|
| `schemas.py` (`OUTPUT` P01–P13, `Idea`, `Character`, `Bible`, `Outline`, `State`, `Context`, `Finding`) | `test_q6_compatibility.py` + Q0/Q2/Q3/Q5 tests | **PASS** | All `to_codex_*` / `from_codex_*` adapters validated directly by Codex Pydantic models. |
| `genre_rules.py` & `genre_rules.json` (173 rules v1.0.0) | `test_q1_genre_rules_ext.py` + `tests/test_genre_rules.py` | **PASS** | 244 combined unique rules, 0 duplicate IDs, 5/5 hard conflicts synced verbatim. |
| `validators.py` (`LIMITS`, `THRESHOLD=85`, `BLOCK`, `validate`, `scoring`, `passed`) | `test_q0_contracts.py` + `test_q5_*` + `test_q6_*` + `tests/test_quality.py` | **PASS** | Official weights & gate preserved verbatim; `Q6-OBS-01` closed in `quality_calibration.py`. |
| `writing_contract.py` (`STYLE`, `EVIDENCE`, `DIRECTIONS`) | `test_q4_writing_style.py` + `tests/test_hybrid_writing.py` | **PASS** | `build_writing_style_fragment()` reuses `STYLE` verbatim; byte-identical across GPT/Gemini/Local. |
| `similarity.py` (`canonical`, `digest`, `compare_library`) | `test_q2_creative_design.py` + `tests/test_story_similarity.py` | **PASS** | Reused directly by Q2 `compute_premise_similarity()`. |
| `context.py` & Checkpoint / Cross-Model Smart Fallback (Gemini ↔ Local) | `test_q3_structured_memory.py` + `test_q6_compatibility.py` + `tests/test_hybrid_independent_qa.py` | **PASS** | `CrossModelHandoffEnvelope` & `RuleSnapshot` hashes preserved across model switch & checkpoint resume. |
| `script_export.py` (B14 package) & Approval Gate | `test_q6_compatibility.py` + `tests/test_script_export_b14.py` | **PASS** | `auto_approved=False` enforced; export blocked when AI gate fails or human approval missing. |
| Zero-Billing & Protected Core Policy | `test_q6_safety.py` + `tests/test_zero_surprise_billing.py` | **PASS** | 0 Paid API imports, 0 Ollama Cloud, 0 TTS/Audio/Video, 0 Codex files modified (`git diff --name-only c6e64fb..HEAD`). |

## 3. Single-Pass Verification Summary
- **Command:** `D:\Tool Tạo Audio\.venv\Scripts\python.exe -m pytest tests/antigravity/ tests/test_genre_rules.py tests/test_hybrid_writing.py tests/test_hybrid_independent_qa.py tests/test_quality.py tests/test_script_local.py tests/test_script_export_b14.py tests/test_story_similarity.py tests/test_zero_surprise_billing.py -q`
- **Result:** **164 passed, 0 failed, 0 skipped** (`23.32s`, 1 `StarletteDeprecationWarning` from existing `fastapi.testclient`).
