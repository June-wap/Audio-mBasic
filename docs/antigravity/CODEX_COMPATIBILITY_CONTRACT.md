# Codex Compatibility Contract (Baseline `c6e64fb1488b0b9d62c26688cfe02f5d651b9907`)

## 1. Non-Negotiable Invariants
- **Pipeline:** P01–P13 remains the sole production pipeline. Antigravity provides pure-function validators, rule packs, data schemas, prompt fragments, and adapters.
- **Official Rubric (`validators.LIMITS`):** `hook=15`, `logic=20`, `character=10`, `pacing=15`, `originality=15`, `emotion=10`, `audio_prose=10`, `ending=5` (Total = 100).
- **Quality Gate (`validators.THRESHOLD`, `BLOCK`):** Final QC `>= 85`, 0 unresolved `high`/`critical`, max `2` rewrite rounds, Similarity Gate PASS, explicit Human Approval required before export.
- **Zero Billing & Scope:** OFFLINE/MOCK only during development; no Paid API, no Ollama Cloud, no TTS/Audio/Video runtime, V1.1 untouched.

## 2. Reused Codex Interfaces (Read-Only Imports)
- `backend.app.story.genre_rules`: `Rule`, `Registry`, `catalog()`, `build_contract()`, `render_contract()`.
- `backend.app.story.schemas`: `Idea`, `Ideas`, `Ranking`, `Character`, `Fixed`, `State`, `Bible`, `Plan`, `Outline`, `Hook`, `Hooks`, `Context`, `Chapter`, `ChapterIssue`, `ChapterCheck`, `Change`, `Memory`, `Finding`, `GlobalCheck`, `Revision`, `Comparison`.
- `backend.app.story.validators`: `LIMITS`, `THRESHOLD`, `BLOCK`, `validate()`, `scoring()`, `passed()`, `mentions()`.
- `backend.app.story.similarity`: `canonical()`, `digest()`, `compare_library()`.
- `backend.app.story.context`: `count()`, `context()`.
- `backend.app.story.writing_contract`: `STYLE`, `EVIDENCE`, `DIRECTIONS`.

## 3. Extension Integration Pattern
1. **Optional Versioned Fields:** All new data structures live in `backend/app/story/quality_ext/` with explicit `schema_version` and valid defaults.
2. **Adapters:** Every extension exposes `from_codex_*` / `to_codex_*` or pure-function hooks callable by Codex without breaking existing stories or checkpoints.
3. **Change Requests:** Any hook into `pipeline.py`, `local_execution.py`, `gates.py`, `live_review.py`, DB migrations, or UI is submitted formally in `docs/antigravity/CHANGE_REQUESTS.md`.
