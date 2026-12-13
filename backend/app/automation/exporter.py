"""Metadata (P13 audio-only) and immutable Production Export Packager (V1.1)."""

from __future__ import annotations

import json
import re
from hashlib import sha256
from pathlib import Path
from time import time
from uuid import uuid4

from backend.app.db import DATA

AUDIO_ONLY_REQUIRED_FILES = (
    "full_script.txt",
    "full_script.json",
    "manifest.json",
    "master.mp3",
    "subtitles.srt",
    "subtitles.ass",
    "audio_manifest.json",
    "metadata.json",
)

FORBIDDEN_VIDEO_EXTENSIONS = (".mp4", ".mov", ".mkv", ".avi", ".webm")

SECRET_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9_\-]{16,}"),
    re.compile(r"AIza[0-9A-Za-z_\-]{20,}"),
    re.compile(r"(?i)(api[_-]?key|secret[_-]?key|authorization)\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{16,}"),
)


class ExportValidationError(ValueError):
    """Raised when an export package fails Contract V1.1 integrity or security checks."""


def scan_for_secrets(text: str) -> list[str]:
    """Return list of matched pattern names if any secret-like token is detected."""
    hits: list[str] = []
    for idx, pat in enumerate(SECRET_PATTERNS):
        if pat.search(text):
            hits.append(f"secret_pattern_{idx}")
    return hits


def _norm_resolved(p: Path) -> Path:
    """Resolve path and strip Windows extended-length `\\\\?\\` prefix for consistent comparisons."""
    s = str(p.resolve())
    if s.startswith("\\\\?\\"):
        s = s[4:]
    return Path(s)


def validate_relative_path(path_str: str, data_root: Path) -> Path:
    """Resolve path relative to data_root and reject path traversal."""
    candidate = Path(path_str)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise ExportValidationError(f"Path traversal or absolute path rejected: {path_str}")
    root_norm = _norm_resolved(data_root)
    resolved = _norm_resolved(root_norm / candidate)
    if not resolved.is_relative_to(root_norm):
        raise ExportValidationError(f"Path escapes DATA root: {path_str}")
    return resolved


def build_p13_metadata(
    *,
    story_id: str,
    title: str,
    genre: str,
    trope: str,
    script_version: int,
    approved_script_id: str,
    audio_manifest: dict,
    chapters: list[dict],
) -> dict:
    """Build P13-aligned audio-only metadata.json (no video fields, explicit MOCK label)."""
    mode = audio_manifest["mode"]
    simulation = audio_manifest["simulation"]
    if simulation != (mode == "MOCK"):
        raise ExportValidationError("simulation flag does not match mode in audio_manifest")

    chapter_marks = []
    chunk_by_chapter: dict[int, int] = {}
    for ch in audio_manifest["chunks"]:
        c_ord = ch["chapter_ordinal"]
        if c_ord not in chunk_by_chapter:
            chunk_by_chapter[c_ord] = ch["start_ms"]

    for idx, chap in enumerate(chapters, start=1):
        chapter_marks.append(
            {
                "ordinal": chap.get("ordinal", idx),
                "title": chap.get("title") or f"Chương {idx}",
                "start_ms": chunk_by_chapter.get(idx, 0),
            }
        )

    prefix = "[MOCK] " if simulation else ""
    tags = [t for t in [genre, trope, "truyện audio", "audio-only", "vi-VN"] if t]
    return {
        "schema_version": "1.1",
        "task": "P13",
        "scope": "audio-only",
        "simulation": simulation,
        "mode": mode,
        "story_id": story_id,
        "script_version": script_version,
        "approved_script_id": approved_script_id,
        "audio_run_id": audio_manifest["audio_run_id"],
        "title": f"{prefix}{title}",
        "description": (
            f"{prefix}Truyện audio thể loại {genre} ({trope}). "
            f"Thời lượng {audio_manifest['audio']['duration_ms'] // 1000}s."
        ),
        "language": "vi-VN",
        "tags": tags,
        "voice_profile": {
            "id": audio_manifest["voice_profile"]["id"],
            "name": audio_manifest["voice_profile"]["name"],
            "provider": audio_manifest["voice_profile"]["provider"],
            "voice_id": audio_manifest["voice_profile"]["voice_id"],
        },
        "duration_ms": audio_manifest["audio"]["duration_ms"],
        "chapters": chapter_marks,
        "created_at": time(),
    }


def assemble_production_package(
    *,
    story_id: str,
    script_version: int,
    approved_script_id: str,
    script_files: dict[str, Path],
    audio_files: dict[str, Path],
    audio_manifest: dict,
    story_title: str,
    genre: str,
    trope: str,
    chapters: list[dict],
    data_root: Path | None = None,
    export_id: str | None = None,
) -> dict:
    """Assemble an immutable Audio-Only V1.1 export package inside DATA/exports/<story_id>/<export_id>/.

    Verifies:
    - All required audio-only files are present and inside DATA.
    - Zero forbidden video (.mp4 etc.) files.
    - Audio manifest script_binding matches approved_script_id & script_version.
    - Zero secret leakage in text/JSON outputs.
    - Never overwrites an existing export folder (uses `xb` atomic create).
    """
    root = _norm_resolved(data_root or DATA)
    binding = audio_manifest.get("script_binding", {})
    if (
        binding.get("story_id") != story_id
        or binding.get("script_version") != script_version
        or binding.get("approved_script_id") != approved_script_id
    ):
        raise ExportValidationError("Audio manifest script_binding does not match approved script")

    all_inputs: dict[str, Path] = {}
    all_inputs.update(script_files)
    all_inputs.update(audio_files)

    for fname in all_inputs:
        if "/" in fname or "\\" in fname or ".." in fname:
            raise ExportValidationError(f"Export filename must be single-segment: {fname}")
        if fname.lower().endswith(FORBIDDEN_VIDEO_EXTENSIONS):
            raise ExportValidationError(
                f"Video artifact '{fname}' is REMOVED_FROM_SCOPE in V1.1 audio-only"
            )

    eid = export_id or f"v{script_version}-{uuid4().hex[:12]}"
    dest_dir = _norm_resolved(root / "exports" / story_id / eid)
    if not dest_dir.is_relative_to(root):
        raise ExportValidationError("Export directory escapes DATA root")
    if dest_dir.exists():
        raise ExportValidationError(f"Immutable export directory already exists: {eid}")
    dest_dir.parent.mkdir(parents=True, exist_ok=True)
    try:
        dest_dir.mkdir(parents=False, exist_ok=False)
    except FileExistsError:
        raise ExportValidationError(f"Immutable export directory already exists: {eid}") from None

    metadata = build_p13_metadata(
        story_id=story_id,
        title=story_title,
        genre=genre,
        trope=trope,
        script_version=script_version,
        approved_script_id=approved_script_id,
        audio_manifest=audio_manifest,
        chapters=chapters,
    )

    checksums: dict[str, str] = {}
    sizes: dict[str, int] = {}

    # Copy verified source files immutably
    for fname, src_path in all_inputs.items():
        resolved_src = _norm_resolved(src_path)
        if not resolved_src.is_relative_to(root) or not resolved_src.is_file():
            raise ExportValidationError(f"Source file missing or outside DATA: {fname}")
        raw = resolved_src.read_bytes()
        if fname.endswith((".json", ".txt", ".srt", ".ass")):
            hits = scan_for_secrets(raw.decode("utf-8", errors="ignore"))
            if hits:
                raise ExportValidationError(f"Secret leakage detected in {fname}: {hits}")
        out_path = dest_dir / fname
        with out_path.open("xb") as f:
            f.write(raw)
        checksums[fname] = sha256(raw).hexdigest()
        sizes[fname] = len(raw)

    # Write metadata.json
    meta_raw = json.dumps(metadata, ensure_ascii=False, indent=2).encode("utf-8")
    if scan_for_secrets(meta_raw.decode("utf-8")):
        raise ExportValidationError("Secret leakage detected in metadata.json")
    with (dest_dir / "metadata.json").open("xb") as f:
        f.write(meta_raw)
    checksums["metadata.json"] = sha256(meta_raw).hexdigest()
    sizes["metadata.json"] = len(meta_raw)

    missing = [req for req in AUDIO_ONLY_REQUIRED_FILES if req not in checksums]
    if missing:
        raise ExportValidationError(f"Missing required audio-only export files: {missing}")

    package_doc = {
        "schema_version": "1.1",
        "scope": "audio-only",
        "simulation": audio_manifest["simulation"],
        "mode": audio_manifest["mode"],
        "export_id": eid,
        "story_id": story_id,
        "script_version": script_version,
        "approved_script_id": approved_script_id,
        "audio_run_id": audio_manifest["audio_run_id"],
        "export_rel_dir": str(dest_dir.relative_to(root)).replace("\\", "/"),
        "files": sorted(checksums.keys()),
        "checksums": checksums,
        "total_size_bytes": sum(sizes.values()),
        "created_at": time(),
    }
    pkg_raw = json.dumps(package_doc, ensure_ascii=False, indent=2).encode("utf-8")
    with (dest_dir / "production_package.json").open("xb") as f:
        f.write(pkg_raw)

    return package_doc
