"""Synthetic manifest fixtures only. They never contribute to production metrics."""

import hashlib
import json
import sqlite3

from backend.app.local_capacity import measure


def test_capacity_excludes_mock_duplicate_stale_and_modified_exports(tmp_path):
    root = tmp_path / "database"
    root.mkdir()
    db = sqlite3.connect(root / "asf.sqlite")
    db.executescript("""
        CREATE TABLE audio_runs(id, story_id, approved_script_id, script_sha256,
            manifest_artifact_id, mode, status, cost_microusd, created_at, updated_at);
        CREATE TABLE artifacts(id, path, sha256, kind, story_id);
        CREATE TABLE stories(id, approved_script_id);
    """)
    for i in range(23):
        folder = tmp_path / str(i)
        folder.mkdir()

        def put(name, content):
            (folder / name).write_bytes(content)
            return hashlib.sha256(content).hexdigest()

        doc = {
            "mode": "LIVE",
            "simulation": i == 20,
            "audio_run_id": i,
            "story_id": i,
            "script_binding": {"approved_script_id": i, "script_sha256": i % 22},
            "voice_profile": {"provider": "local"},
            "cost_microusd": 0,
            "audio": {
                "ffprobe_verified": True,
                "codec": "mp3",
                "duration_ms": 1800000,
                "sha256": put("master.mp3", b"MOCK"),
            },
            "subtitles": {
                "within_duration": True,
                "cue_count": 1,
                "max_end_ms": 1800000,
                "srt_sha256": put("subtitles.srt", b"MOCK"),
                "ass_sha256": put("subtitles.ass", b"MOCK"),
            },
        }
        digest = put("audio_manifest.json", json.dumps(doc).encode())
        db.execute(
            "INSERT INTO artifacts VALUES(?,?,?,?,?)",
            (i, f"{i}/audio_manifest.json", digest, "audio_manifest.json", i),
        )
        db.execute("INSERT INTO stories VALUES(?,?)", (i, None if i == 21 else i))
        db.execute(
            "INSERT INTO audio_runs VALUES(?,?,?,?,?,?,?,?,?,?)",
            (i, i, i, i % 22, i, "LIVE", "COMPLETED", 0, 100, 200),
        )
    db.commit()
    db.close()
    report = measure(tmp_path, 201)
    assert report["verified_local_exports"] == 20 and report["observed_20"]
    (tmp_path / "5/master.mp3").write_bytes(b"MOCK changed")
    report = measure(tmp_path, 201)
    assert report["verified_local_exports"] == 19 and not report["observed_20"]
    assert not measure(tmp_path, 90000)["observed_5"]
