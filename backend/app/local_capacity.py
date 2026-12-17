"""Read-only audit of distinct, approved local audio exports over the last 24 hours.

This measures output, not subjective narration quality or maximum throughput.
Never print script text, filenames, account information, story IDs or credentials.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path


def _verified_file(data, path, digest):
    file = (data / path).resolve()
    if not file.is_relative_to(data) or not file.is_file():
        return False
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == digest


def verified_output(data, run):
    try:
        if not _verified_file(data, run["path"], run["sha256"]):
            return False
        manifest = data / run["path"]
        doc = json.loads(manifest.read_bytes())
        audio = doc["audio"]
        subs = doc["subtitles"]
        binding = doc["script_binding"]
        if not (
            doc["mode"] == "LIVE"
            and doc["simulation"] is False
            and doc["audio_run_id"] == run["id"]
            and doc["story_id"] == run["story_id"]
            and binding["approved_script_id"] == run["approved_script_id"]
            and binding["script_sha256"] == run["script_sha256"]
            and doc["voice_profile"]["provider"] == "local"
            and doc["cost_microusd"] == 0
            and audio["ffprobe_verified"] is True
            and audio["codec"] == "mp3"
            and audio["duration_ms"] >= 1_800_000
            and subs["within_duration"] is True
            and subs["cue_count"] > 0
            and 0 < subs["max_end_ms"] <= audio["duration_ms"]
        ):
            return False
        return all(
            _verified_file(data, manifest.parent / name, digest)
            for name, digest in (
                ("master.mp3", audio["sha256"]),
                ("subtitles.srt", subs["srt_sha256"]),
                ("subtitles.ass", subs["ass_sha256"]),
            )
        )
    except (KeyError, ValueError, TypeError, OSError):
        return False


def measure(data: Path, now: float):
    data = data.resolve()
    database = (data / "database/asf.sqlite").resolve()
    if not database.is_relative_to(data) or not database.is_file():
        raise ValueError("Missing project database")
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT r.id,r.story_id,r.approved_script_id,r.script_sha256,a.path,a.sha256
            FROM audio_runs r JOIN artifacts a ON a.id=r.manifest_artifact_id
            JOIN stories s ON s.id=r.story_id AND s.approved_script_id=r.approved_script_id
            WHERE r.mode='LIVE' AND r.status='COMPLETED' AND r.cost_microusd=0
              AND r.created_at>=? AND r.updated_at BETWEEN r.created_at AND ?
              AND a.kind='audio_manifest.json' AND a.story_id=r.story_id
            ORDER BY r.updated_at DESC
        """,
            (now - 86400, now),
        ).fetchall()
    stories, scripts = set(), set()
    for row in rows:
        if row["story_id"] in stories or row["script_sha256"] in scripts:
            continue
        if verified_output(data, row):
            stories.add(row["story_id"])
            scripts.add(row["script_sha256"])
    return {
        "window_hours": 24,
        "min_audio_minutes": 30,
        "verified_local_exports": len(stories),
        "observed_5": len(stories) >= 5,
        "observed_20": len(stories) >= 20,
        "listening_review": "REQUIRED",
    }


if __name__ == "__main__":
    try:
        print(
            json.dumps(
                measure(Path(__file__).resolve().parents[2] / "data", time.time())
            )
        )
    except (ValueError, sqlite3.Error):
        raise SystemExit("Chưa đọc được dữ liệu xuất audio V1.1 trong dự án.") from None
