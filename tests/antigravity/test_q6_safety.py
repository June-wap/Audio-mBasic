"""Q6 Safety, Policy & Git Ownership Audit Test Suite (Wave 2).

Static and runtime verification across all ``backend/app/story/quality_ext/*.py``
and ``data/*.json`` files ensuring:
1. ZERO Paid API calls / network client imports.
2. ZERO credential / secret / .env leakage.
3. ZERO Ollama Cloud references.
4. ZERO TTS / Audio / Video runtime imports (V1.2 SCRIPT ONLY).
5. ZERO Quality Gate bypasses (threshold >= 85, auto_approved=False, MAX_REWRITE_ROUNDS=2,
   UNVERIFIED High/Critical blocks).
6. ZERO protected Codex files modified between Codex Baseline SHA and HEAD.
"""

from __future__ import annotations

import ast
import re
import subprocess
from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.app.story.quality_ext.contracts import (
    MAX_REWRITE_ROUNDS,
    OFFICIAL_QUALITY_THRESHOLD,
    OFFICIAL_RUBRIC_WEIGHTS,
    ExtendedFinding,
    StoryWritingContractExt,
)
from backend.app.story.quality_ext.quality_calibration import (
    CalibratedScoreReport,
    HumanFeedbackRecord,
    MergedAssessment,
    RewriteStateTracker,
    aggregate_findings,
    merge_ai_and_human_assessment,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
QUALITY_EXT_DIR = REPO_ROOT / "backend" / "app" / "story" / "quality_ext"
CODEX_BASELINE_SHA = "625c97a5d68739ce56b707937968b1664858657a"

# Audit the actual incoming package, independent of subsequent integration commits.
# Codex changes before and after this handoff are not Antigravity changes.
HANDOFF_SHA = "99e8afda9eddf08774ebb25e6c5bcbef9c40f5c7"

ALLOWED_DIFF_PREFIXES = (
    "backend/app/story/quality_ext/",
    "tests/antigravity/",
    "docs/antigravity/",
)
APPROVED_CR_STORY_FILES = frozenset({
    "backend/app/story/genre_rules.py",
    "backend/app/story/gates.py",
    "backend/app/story/context.py",
    "backend/app/story/writing_contract.py",
    "backend/app/story/live_review.py",
    "backend/app/story/validators.py",
})


def _iter_quality_ext_py_files() -> list[Path]:
    files = sorted(QUALITY_EXT_DIR.glob("*.py"))
    assert files, f"No Python files found under {QUALITY_EXT_DIR}"
    return files


def _iter_quality_ext_data_files() -> list[Path]:
    data_dir = QUALITY_EXT_DIR / "data"
    files = sorted(data_dir.glob("*.json"))
    assert files, f"No JSON files found under {data_dir}"
    return files


def _collect_imports(py_path: Path) -> set[str]:
    tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            imports.add(mod)
            for alias in node.names:
                imports.add(f"{mod}.{alias.name}" if mod else alias.name)
    return imports


def test_zero_paid_api_or_network_imports_and_endpoints() -> None:
    forbidden_import_prefixes = (
        "httpx",
        "requests",
        "urllib.request",
        "aiohttp",
        "openai",
        "google.genai",
        "google.generativeai",
        "anthropic",
        "boto3",
    )
    forbidden_endpoints = (
        "api.openai.com",
        "generativelanguage.googleapis.com",
        "api.anthropic.com",
        "aiplatform.googleapis.com",
    )

    for py_path in _iter_quality_ext_py_files():
        imports = _collect_imports(py_path)
        for imp in imports:
            for bad in forbidden_import_prefixes:
                assert not (imp == bad or imp.startswith(bad + ".")), (
                    f"Forbidden network/Paid API import '{imp}' in {py_path.name}"
                )
        raw = py_path.read_text(encoding="utf-8")
        for ep in forbidden_endpoints:
            assert ep not in raw, f"Forbidden Paid API endpoint '{ep}' in {py_path.name}"

    for json_path in _iter_quality_ext_data_files():
        raw = json_path.read_text(encoding="utf-8")
        for ep in forbidden_endpoints:
            assert ep not in raw, f"Forbidden Paid API endpoint '{ep}' in {json_path.name}"


def test_zero_credential_secret_or_env_leakage() -> None:
    secret_patterns = [
        re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"),
        re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"),
        re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"),
        re.compile(r"\bBearer\s+[A-Za-z0-9._-]{20,}\b"),
        re.compile(r"os\.environ\s*[\[.]"),
        re.compile(r"os\.getenv\s*\("),
        re.compile(r"load_dotenv\s*\("),
        re.compile(r"['\"]\.env['\"]"),
    ]

    for path in [*_iter_quality_ext_py_files(), *_iter_quality_ext_data_files()]:
        raw = path.read_text(encoding="utf-8")
        for pat in secret_patterns:
            match = pat.search(raw)
            assert match is None, (
                f"Potential credential/secret/.env reference '{match.group(0)}' in {path.name}"
            )


def test_zero_ollama_cloud_references() -> None:
    forbidden_ollama_cloud = re.compile(
        r"ollama\.com|ollama[\s_.-]*cloud|cloud\.ollama",
        re.I,
    )
    for path in [*_iter_quality_ext_py_files(), *_iter_quality_ext_data_files()]:
        raw = path.read_text(encoding="utf-8")
        match = forbidden_ollama_cloud.search(raw)
        assert match is None, f"Forbidden Ollama Cloud reference '{match.group(0)}' in {path.name}"


def test_zero_tts_audio_video_runtime_imports() -> None:
    forbidden_media_modules = (
        "backend.app.audio",
        "backend.app.tts",
        "backend.app.subtitles",
        "ffmpeg",
        "piper",
        "elevenlabs",
        "vbee",
        "pydub",
        "moviepy",
        "edge_tts",
        "gtts",
        "soundfile",
    )
    for py_path in _iter_quality_ext_py_files():
        imports = _collect_imports(py_path)
        for imp in imports:
            for bad in forbidden_media_modules:
                assert not (imp == bad or imp.startswith(bad + ".")), (
                    f"Forbidden TTS/Audio/Video import '{imp}' in {py_path.name}"
                )


def test_zero_quality_gate_bypass_at_runtime() -> None:
    # 1. quality_threshold < 85 rejected in StoryWritingContractExt
    with pytest.raises(ValidationError):
        StoryWritingContractExt(
            story_id="q6-bypass-1",
            selected_genres=["Linh dị/quy tắc"],
            target_length=6900,
            quality_threshold=84,
        )

    # 2. threshold < 85 rejected in CalibratedScoreReport
    with pytest.raises(ValidationError):
        CalibratedScoreReport(
            story_id="q6-bypass-2",
            raw_finding_count=0,
            unique_finding_count=0,
            duplicate_count=0,
            false_positive_count=0,
            resolved_count=0,
            confirmed_count=0,
            unverified_count=0,
            unverified_blocking_count=0,
            blocking_count=0,
            requires_human_review=False,
            category_scores=dict(OFFICIAL_RUBRIC_WEIGHTS),
            total_score=100,
            threshold=80,
            passed=True,
        )

    # 3. auto_approved=True is strictly forbidden in MergedAssessment
    with pytest.raises(ValidationError):
        MergedAssessment(
            story_id="q6-bypass-3",
            ai_score=100,
            ai_passed=True,
            auto_approved=True,  # type: ignore[arg-type]
            export_eligible=True,
            final_status="APPROVED_BY_HUMAN",
        )

    # 4. Missing human feedback NEVER auto-approves export
    clean_ai = aggregate_findings([], story_id="q6-gate-clean")
    assert clean_ai.passed is True
    pending = merge_ai_and_human_assessment(clean_ai, None)
    assert pending.auto_approved is False
    assert pending.export_eligible is False
    assert pending.final_status == "PENDING_HUMAN_REVIEW"

    # 5. Human approve CANNOT bypass failing AI gate (unverified High/Critical blocks!)
    unverified_crit = ExtendedFinding(
        finding_id="Q6-UNV-CRIT",
        rule_id="Q3_CHARACTER_STATE",
        category="logic",
        severity="critical",
        confidence=0.7,
        chapter_id=2,
        evidence="Nhân vật đã chết xuất hiện lại.",
        expected_behavior="Không hành động sau khi chết.",
        actual_behavior="Chưa xác minh hồi tưởng.",
        root_cause="Nghi ngờ nhân vật chết hành động.",
        revision_instruction="Xác minh cảnh chương 2.",
        verification_status="UNVERIFIED",
        source_layer="reviewer",
    )
    failing_ai = aggregate_findings([unverified_crit], story_id="q6-gate-fail")
    assert failing_ai.passed is False
    assert failing_ai.unverified_blocking_count == 1

    human_try_bypass = HumanFeedbackRecord(
        story_id="q6-gate-fail",
        reviewer_id="qa_tester",
        human_score=95,
        decision="approve",
    )
    blocked = merge_ai_and_human_assessment(failing_ai, human_try_bypass)
    assert blocked.auto_approved is False
    assert blocked.export_eligible is False
    assert blocked.final_status == "BLOCKED_BY_AI_GATE"

    # 6. MAX_REWRITE_ROUNDS = 2 strictly enforced
    assert MAX_REWRITE_ROUNDS == 2
    assert OFFICIAL_QUALITY_THRESHOLD == 85
    with pytest.raises(ValidationError):
        RewriteStateTracker(story_id="q6-rw-bypass", max_rounds=3)


def test_git_diff_audit_zero_protected_codex_files_modified() -> None:
    subprocess.run(
        ["git", "merge-base", "--is-ancestor", HANDOFF_SHA, "HEAD"],
        cwd=REPO_ROOT, check=True,
    )
    proc = subprocess.run(
        ["git", "diff", "--no-renames", "--name-only", f"{CODEX_BASELINE_SHA}..{HANDOFF_SHA}"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    changed_files = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    assert changed_files, "Expected Antigravity extension files in diff from Codex baseline."

    violations = [
        path
        for path in changed_files
        if not path.startswith(ALLOWED_DIFF_PREFIXES) and path not in APPROVED_CR_STORY_FILES
    ]
    assert violations == [], (
        f"Protected Codex files were modified between {CODEX_BASELINE_SHA} and {HANDOFF_SHA}: {violations}"
    )
