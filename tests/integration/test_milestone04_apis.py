"""Integration tests for Milestone 04 APIs (FE-GAP-001..004, FE-GAP-007, P13 metadata)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.app.api import app


def _client():
    client = TestClient(app, base_url="http://127.0.0.1:8000")
    csrf = client.get("/api/v1/session").json()["csrf"]
    headers = {"Origin": "http://127.0.0.1:8000", "X-CSRF": csrf}
    return client, headers


def test_m04_system_diagnostics_and_backup_security():
    client, headers = _client()

    diag = client.get("/api/v1/system/diagnostics")
    assert diag.status_code == 200
    body = diag.json()
    assert body["app_version"] == "1.1.0"
    assert body["scope"] == "audio_only"
    assert body["database"]["status"] == "ok"
    assert isinstance(body["storage"]["free_bytes"], int)

    # Create online SQLite backup
    created = client.post("/api/v1/system/backup", headers=headers)
    assert created.status_code == 201
    b = created.json()
    assert b["filename"].startswith("asf-backup-")
    assert len(b["sha256"]) == 64
    assert b["size_bytes"] > 0

    listed = client.get("/api/v1/system/backups")
    assert listed.status_code == 200
    assert any(x["filename"] == b["filename"] for x in listed.json()["backups"])

    # Restore over HTTP must be blocked (409) to prevent corruption while worker is active
    restore = client.post("/api/v1/system/restore", headers=headers)
    assert restore.status_code == 409
    assert restore.json()["code"] == "restore_requires_offline_cli"


def test_m04_production_modes_manual_semi_auto_and_p13_package():
    client, headers = _client()

    for idx, mode in enumerate(("manual", "semi", "auto")):
        res = client.post(
            "/api/v1/story-batches",
            headers={**headers, "Idempotency-Key": f"m04-mode-{mode}-{idx}"},
            json={
                "quantity": 1,
                "duration": 30,
                "mode": mode,
                "outputs": ["audio"],
                "genre": "Tự động",
                "trope": "Tự động",
            },
        )
        assert res.status_code == 202
        sid = res.json()["story_ids"][0]
        if idx == 0:
            meta = client.get(f"/api/v1/stories/{sid}/export/metadata.json")
            assert meta.status_code == 200
            mbody = meta.json()
            assert mbody["task"] == "P13"
            assert mbody["scope"] == "audio_only"
            assert mbody["simulation"] is True

            pkg = client.get(f"/api/v1/stories/{sid}/package")
            assert pkg.status_code == 200
            pbody = pkg.json()
            assert pbody["scope"] == "audio_only"
            assert not any(f["name"].endswith(".mp4") for f in pbody["files"])
            assert any(f["name"] == "metadata.json" for f in pbody["files"])
