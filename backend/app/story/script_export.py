"""B14 Script-Only Export Package Builder & Verifier (closes V12-E01).

Produces and verifies the complete V1.2 Script-Only export package:
- full_script.txt (NFC-normalized Vietnamese text)
- full_script.json
- story_bible.json
- outline.json
- chapters/chapter_01.txt .. chapters/chapter_NN.txt
- quality_report.json
- metadata.json
- manifest.json
- checksums.json (SHA-256 of every content file)
- ZIP archive containing all of the above (zero audio/video files).
"""

from __future__ import annotations

import io
import json
import re
import unicodedata
import zipfile
from dataclasses import dataclass
from hashlib import sha256
from pathlib import PurePosixPath
from typing import Any

from ..ai.contracts import Fault
from . import validators
from .context import count
from .similarity import digest

PACKAGE_VERSION = "V1.2-B14"
FORBIDDEN_MEDIA_EXTENSIONS = (".mp3", ".wav", ".srt", ".ass", ".mp4")
REQUIRED_ROOT_FILES = (
    "full_script.txt",
    "full_script.json",
    "story_bible.json",
    "outline.json",
    "quality_report.json",
    "metadata.json",
    "manifest.json",
    "checksums.json",
)
_SENTENCE_END_RE = re.compile(r'[.!?…][”’"\']?\s*$')


@dataclass(frozen=True)
class B14Package:
    """In-memory representation of a verified B14 script export package."""

    files: dict[str, bytes]
    checksums: dict[str, str]
    zip_bytes: bytes
    metadata: dict[str, Any]
    manifest: dict[str, Any]


def normalize_nfc(text: str) -> str:
    """Normalize Vietnamese text to NFC with clean trailing whitespace and final newline."""
    cleaned = "\n".join(line.rstrip() for line in text.splitlines()).strip()
    return unicodedata.normalize("NFC", cleaned) + "\n"


def _dump_json(payload: Any) -> bytes:
    return json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")


def _chapter_filename(ordinal: int) -> str:
    return f"chapters/chapter_{ordinal:02d}.txt"


def validate_export_inputs(
    *,
    story: dict[str, Any],
    outline: dict[str, Any] | None,
    quality_report: dict[str, Any] | None,
    require_approved: bool = True,
    min_score: int = validators.THRESHOLD,
) -> list[dict[str, Any]]:
    """Enforce V1.2 Script-Only export gates before building the B14 package."""
    if require_approved and not story.get("approved"):
        raise Fault("approval_gate", "Chưa duyệt đúng phiên bản kịch bản.", 409)

    if story.get("stale_from"):
        raise Fault("quality", "Kịch bản có chương bị thay đổi, cần kiểm tra lại.", 409)

    duration = int(story["duration"])
    expected_chapters = count(duration)
    chapters = sorted(story.get("chapters") or [], key=lambda c: c["ordinal"])
    if [c["ordinal"] for c in chapters] != list(range(1, expected_chapters + 1)):
        raise Fault("incomplete", "Thiếu chương hoặc sai thứ tự chương.", 409)

    for ch in chapters:
        text = ch.get("text") or ""
        if not text.strip() or not _SENTENCE_END_RE.search(text):
            raise Fault(
                "incomplete",
                f"Chương {ch['ordinal']} bị trống hoặc bị cắt dở câu.",
                409,
            )

    if not isinstance(story.get("bible"), dict) or not story["bible"]:
        raise Fault("missing", "Thiếu Story Bible để xuất gói B14.", 409)

    if not isinstance(outline, dict) or len(outline.get("chapters") or []) != expected_chapters:
        raise Fault("missing", "Thiếu Outline hoặc số chương Outline không khớp.", 409)

    if not isinstance(quality_report, dict):
        raise Fault("quality", "Thiếu báo cáo chất lượng.", 409)

    total = quality_report.get("total")
    if total is None or total < min_score:
        raise Fault("quality", f"Điểm chất lượng {total} nhỏ hơn ngưỡng {min_score}.", 409)

    if not quality_report.get("passed") or not quality_report.get("state_valid", True):
        raise Fault("quality", "Báo cáo chất lượng chưa đạt điều kiện xuất.", 409)

    issues = quality_report.get("issues") or []
    blocking = [i for i in issues if i.get("severity") in validators.BLOCK]
    if blocking:
        raise Fault("quality", "Còn lỗi mức high/critical chưa được xử lý.", 409)

    return chapters


def build_b14_package(
    *,
    story: dict[str, Any],
    outline: dict[str, Any],
    quality_report: dict[str, Any],
    attempts: list[dict[str, Any]] | None = None,
    prompts: dict[str, Any] | None = None,
    model: str | None = None,
    require_approved: bool = True,
    min_score: int = validators.THRESHOLD,
    expected_normalized_bytes: bytes | None = None,
) -> B14Package:
    """Build and verify a complete B14 Script-Only export package."""
    chapters = validate_export_inputs(
        story=story,
        outline=outline,
        quality_report=quality_report,
        require_approved=require_approved,
        min_score=min_score,
    )

    raw_chapters = [c["text"] for c in chapters]
    raw_full = "\n\n".join(raw_chapters)
    normalized_full = normalize_nfc(raw_full)
    normalized_full_bytes = normalized_full.encode("utf-8")

    if expected_normalized_bytes is not None and expected_normalized_bytes != normalized_full_bytes:
        raise Fault("checksum", "Sai phiên bản chuẩn hóa NFC.", 409)

    normalized_chapter_entries: list[dict[str, Any]] = []
    chapter_files: dict[str, bytes] = {}
    for ch in chapters:
        ch_norm = normalize_nfc(ch["text"])
        ch_bytes = ch_norm.encode("utf-8")
        rel_path = _chapter_filename(ch["ordinal"])
        chapter_files[rel_path] = ch_bytes
        normalized_chapter_entries.append(
            {
                "id": ch.get("id"),
                "ordinal": ch["ordinal"],
                "version": ch.get("version", 1),
                "units": len(ch_norm.split()),
                "sha256": sha256(ch_bytes).hexdigest(),
                "file": rel_path,
                "text": ch_norm,
            }
        )

    sid = story["id"]
    version = story["version"]
    mode = story.get("mode", "LOCAL")
    simulation = bool(story.get("simulation", False))
    cost = story.get("cost") or {}
    reviewer_scores = quality_report.get("reviewer_scores") or {}
    attempts_list = list(attempts or [])
    prompt_versions = {
        k: v["version"] for k, v in (prompts or {}).items() if isinstance(v, dict) and "version" in v
    }

    metadata: dict[str, Any] = {
        "package_version": PACKAGE_VERSION,
        "story_id": sid,
        "title": story.get("title", ""),
        "genre": story.get("genre", ""),
        "trope": story.get("trope", ""),
        "version": version,
        "mode": mode,
        "simulation": simulation,
        "model": model or "",
        "chapters": len(chapters),
        "units": len(normalized_full.split()),
        "sha256": digest(normalized_full),
        "source_sha256": digest(raw_full),
        "score": quality_report["total"],
        "reviewer_score": sum(reviewer_scores.values()) if reviewer_scores else quality_report["total"],
        "cost": cost,
        "attempts": attempts_list,
    }

    full_script_json = {
        "story_id": sid,
        "title": story.get("title", ""),
        "genre": story.get("genre", ""),
        "trope": story.get("trope", ""),
        "version": version,
        "mode": mode,
        "simulation": simulation,
        "chapters": normalized_chapter_entries,
        "full_script": normalized_full,
        "units": metadata["units"],
        "sha256": metadata["sha256"],
    }

    content_files: dict[str, bytes] = {
        "full_script.txt": normalized_full_bytes,
        "full_script.json": _dump_json(full_script_json),
        "story_bible.json": _dump_json(story["bible"]),
        "outline.json": _dump_json(outline),
        "quality_report.json": _dump_json(quality_report),
        "metadata.json": _dump_json(metadata),
        **chapter_files,
    }

    manifest: dict[str, Any] = {
        "package_version": PACKAGE_VERSION,
        "story_id": sid,
        "version": version,
        "mode": mode,
        "simulation": simulation,
        "chapters": len(chapters),
        "units": metadata["units"],
        "sha256": metadata["sha256"],
        "prompt_versions": prompt_versions,
        "cost_microusd": cost.get("cost_microusd", 0),
        "files": sorted([*content_files.keys(), "manifest.json"]),
    }
    content_files["manifest.json"] = _dump_json(manifest)

    checksums = {
        name: sha256(raw).hexdigest()
        for name, raw in sorted(content_files.items())
    }
    all_files = dict(content_files)
    all_files["checksums.json"] = json.dumps(
        checksums, ensure_ascii=False, indent=2, sort_keys=True
    ).encode("utf-8")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, raw in sorted(all_files.items()):
            archive.writestr(name, raw)

    zip_bytes = buf.getvalue()
    verify_b14_package(
        zip_bytes,
        expected_chapters=len(chapters),
        min_score=min_score,
    )
    return B14Package(
        files=all_files,
        checksums=checksums,
        zip_bytes=zip_bytes,
        metadata=metadata,
        manifest=manifest,
    )


def build_b14_from_story(
    q: Any,
    story: dict[str, Any],
    *,
    outline: dict[str, Any],
    quality_report: dict[str, Any],
    prompts: dict[str, Any],
    model: str,
    normalized_bytes: bytes | None = None,
) -> B14Package:
    """Convenience adapter for local.py P13 to build a B14 package from DB state."""
    attempts = [
        dict(row)
        for row in q(
            """SELECT provider,model,task,retry_index,input_tokens,output_tokens,elapsed_ms,status,created_at,cost_microusd
               FROM usage WHERE story_id=? ORDER BY id""",
            story["id"],
        )
    ]
    if story["mode"] in ("HYBRID", "ACCOUNT"):
        model = ", ".join(sorted({r["model"] for r in attempts if r["model"]}))
    return build_b14_package(
        story=story,
        outline=outline,
        quality_report=quality_report,
        attempts=attempts,
        prompts=prompts,
        model=model,
        require_approved=True,
        expected_normalized_bytes=normalized_bytes,
    )


def _is_safe_zip_member(name: str) -> bool:
    if not name or name.startswith("/") or "\\" in name or ":" in name:
        return False
    parts = PurePosixPath(name).parts
    return bool(parts) and ".." not in parts


def verify_b14_package(
    zip_bytes: bytes,
    *,
    expected_chapters: int | None = None,
    min_score: int = validators.THRESHOLD,
) -> dict[str, Any]:
    """Verify integrity, completeness, checksums, and quality gate of a B14 ZIP."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes), "r")
    except zipfile.BadZipFile as exc:
        raise Fault("checksum", "Tệp ZIP không hợp lệ.", 409) from exc

    with zf:
        if zf.testzip() is not None:
            raise Fault("checksum", "Tệp ZIP bị hỏng CRC.", 409)

        names = zf.namelist()
        for name in names:
            if not _is_safe_zip_member(name):
                raise Fault("path_traversal", f"Đường dẫn trong ZIP không hợp lệ: {name}", 409)
            if name.lower().endswith(FORBIDDEN_MEDIA_EXTENSIONS):
                raise Fault("scope", f"Gói Script-Only không được chứa tệp media: {name}", 409)

        name_set = set(names)
        missing_root = [f for f in REQUIRED_ROOT_FILES if f not in name_set]
        if missing_root:
            raise Fault("missing", f"Thiếu tệp bắt buộc trong gói B14: {', '.join(missing_root)}", 409)

        metadata = json.loads(zf.read("metadata.json").decode("utf-8"))
        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        quality_report = json.loads(zf.read("quality_report.json").decode("utf-8"))
        full_script_json = json.loads(zf.read("full_script.json").decode("utf-8"))
        full_script_txt = zf.read("full_script.txt").decode("utf-8")
        checksums = json.loads(zf.read("checksums.json").decode("utf-8"))

        chapter_count = int(expected_chapters or metadata.get("chapters") or 0)
        if chapter_count <= 0:
            raise Fault("incomplete", "Số chương trong metadata không hợp lệ.", 409)

        expected_chapter_files = [_chapter_filename(i) for i in range(1, chapter_count + 1)]
        missing_chapters = [f for f in expected_chapter_files if f not in name_set]
        if missing_chapters:
            raise Fault("incomplete", f"Thiếu chương trong gói B14: {', '.join(missing_chapters)}", 409)

        content_names = sorted(n for n in names if n != "checksums.json")
        if sorted(checksums.keys()) != content_names:
            raise Fault("checksum", "Danh sách checksums.json không khớp nội dung gói.", 409)

        for fname in content_names:
            actual_sha = sha256(zf.read(fname)).hexdigest()
            if checksums.get(fname) != actual_sha:
                raise Fault("checksum", f"Sai SHA-256 cho tệp {fname}.", 409)

        if full_script_json.get("full_script") != full_script_txt:
            raise Fault("checksum", "full_script.json không khớp full_script.txt.", 409)
        if digest(full_script_txt) != metadata.get("sha256"):
            raise Fault("checksum", "SHA-256 kịch bản trong metadata.json không khớp.", 409)
        if manifest.get("sha256") != metadata.get("sha256"):
            raise Fault("checksum", "SHA-256 kịch bản trong manifest.json không khớp.", 409)

        total = quality_report.get("total")
        issues = quality_report.get("issues") or []
        if (
            total is None
            or total < min_score
            or not quality_report.get("passed")
            or any(i.get("severity") in validators.BLOCK for i in issues)
        ):
            raise Fault("quality", "Gói B14 không đạt Quality Gate.", 409)

        return {
            "ok": True,
            "package_version": manifest.get("package_version", PACKAGE_VERSION),
            "files": names,
            "chapters": chapter_count,
            "units": metadata.get("units"),
            "score": total,
            "checksums": checksums,
        }
