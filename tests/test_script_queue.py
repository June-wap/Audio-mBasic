"""Tests for backend.app.script_queue: ownership, leases, recovery, controls, disk usage."""
from time import time
from types import SimpleNamespace
import pytest

from backend.app import script_queue
from backend.app.ai.contracts import Fault
from backend.app.db import transaction


@pytest.fixture(autouse=True)
def _clean_queue():
    with transaction(True) as q:
        script_queue.ensure_table(q)
        q("DELETE FROM script_queue")


def _seed_stories(*sids: str):
    with transaction(True) as q:
        for sid in sids:
            q("INSERT OR IGNORE INTO stories(id, title, genre_json) VALUES(?, ?, '{}')", sid, sid)


def test_enqueue_and_deduplication():
    _seed_stories("story-1")
    first = script_queue.enqueue("story-1", strategy="semi", run_at=100.0, now=100.0)
    assert first["story_id"] == "story-1"
    assert first["state"] == "QUEUED"
    assert first["strategy"] == "semi"
    assert first["deduplicated"] is False

    dup = script_queue.enqueue("story-1", strategy="auto", run_at=200.0, now=105.0)
    assert dup["deduplicated"] is True
    assert dup["strategy"] == "semi"
    assert dup["run_at"] == 100.0


def test_enqueue_batch_staggered():
    _seed_stories("b-1", "b-2", "b-3", "b-4", "b-5")
    items = script_queue.enqueue_batch(
        ["b-1", "b-2", "b-3", "b-4", "b-5"],
        strategy="auto",
        stagger_seconds=10.0,
        start_at=1000.0,
    )
    assert len(items) == 5
    assert [it["run_at"] for it in items] == [1000.0, 1010.0, 1020.0, 1030.0, 1040.0]


def test_claim_heartbeat_check_owner_and_release():
    _seed_stories("story-own")
    now = time()
    script_queue.enqueue("story-own", strategy="auto", run_at=now - 5.0, now=now - 5.0)
    # Before claim: manual owner=None is allowed, worker owner is rejected
    with transaction() as q:
        assert script_queue.check_owner(q, "story-own", owner=None) is True
        with pytest.raises(Fault) as exc:
            script_queue.check_owner(q, "story-own", owner="worker-a")
        assert exc.value.code == "ownership"

    claimed = script_queue.claim("worker-a", now=now, lease_ttl=60.0)
    assert claimed is not None
    assert claimed["story_id"] == "story-own"
    assert claimed["owner"] == "worker-a"
    assert claimed["recovered"] is False

    with transaction() as q:
        assert script_queue.check_owner(q, "story-own", owner="worker-a") is True
        with pytest.raises(Fault):
            script_queue.check_owner(q, "story-own", owner="worker-b")
        with pytest.raises(Fault):
            script_queue.check_owner(q, "story-own", owner=None)

    assert script_queue.heartbeat("story-own", "worker-a", now=now + 1.0, lease_ttl=60.0) is True
    assert script_queue.heartbeat("story-own", "worker-b", now=now + 1.0, lease_ttl=60.0) is False

    with pytest.raises(Fault):
        script_queue.release("story-own", "worker-b", next_state="COMPLETED", now=now + 2.0)

    released = script_queue.release("story-own", "worker-a", next_state="COMPLETED", now=now + 2.0)
    assert released["state"] == "COMPLETED"
    assert released["owner"] is None


def test_crash_recovery_via_claim_and_recover_stale():
    _seed_stories("story-crash-1", "story-crash-2")
    script_queue.enqueue("story-crash-1", strategy="semi", run_at=1.0, now=1.0)
    c1 = script_queue.claim("worker-dead", now=10.0, lease_ttl=5.0)
    assert c1["owner"] == "worker-dead"

    # Lease expired at t=15.0; at t=20.0 another worker claims it
    c2 = script_queue.claim("worker-alive", now=20.0, lease_ttl=30.0)
    assert c2 is not None
    assert c2["story_id"] == "story-crash-1"
    assert c2["owner"] == "worker-alive"
    assert c2["recovered"] is True

    # Also test recover_stale()
    script_queue.enqueue("story-crash-2", strategy="auto", run_at=1.0, now=1.0)
    script_queue.claim("worker-dead-2", now=10.0, lease_ttl=5.0)
    count = script_queue.recover_stale(now=25.0)
    assert count == 1
    item = script_queue.get_item("story-crash-2")
    assert item["state"] == "WAITING_RETRY"
    assert item["owner"] is None
    assert "khôi phục" in item["error"]


def test_pause_resume_cancel_retry_controls():
    _seed_stories("story-ctrl")
    script_queue.enqueue("story-ctrl", strategy="manual", run_at=1.0, now=1.0)

    paused = script_queue.control("story-ctrl", "pause", now=2.0)
    assert paused["state"] == "PAUSED"

    with pytest.raises(Fault) as conflict:
        script_queue.control("story-ctrl", "pause", now=3.0)
    assert conflict.value.code == "conflict"

    resumed = script_queue.control("story-ctrl", "resume", now=4.0)
    assert resumed["state"] == "QUEUED"

    cancelled = script_queue.control("story-ctrl", "cancel", now=5.0)
    assert cancelled["state"] == "CANCELLED"

    retried = script_queue.control("story-ctrl", "retry", now=6.0)
    assert retried["state"] == "QUEUED"
    assert retried["error"] is None

    with pytest.raises(Fault) as missing:
        script_queue.control("non-existent", "pause", now=7.0)
    assert missing.value.status == 404


def test_disk_usage_warnings(monkeypatch, tmp_path):
    (tmp_path / "sample.bin").write_bytes(b"x" * 2048)

    monkeypatch.setattr(
        script_queue.shutil,
        "disk_usage",
        lambda _p: SimpleNamespace(total=100 * 1024**3, used=90 * 1024**3, free=10 * 1024**3),
    )
    ok = script_queue.disk_usage(tmp_path)
    assert ok["level"] == "ok"
    assert ok["warning"] is None
    assert ok["data_bytes"] == 2048

    monkeypatch.setattr(
        script_queue.shutil,
        "disk_usage",
        lambda _p: SimpleNamespace(total=100 * 1024**3, used=99 * 1024**3, free=1 * 1024**3),
    )
    warn = script_queue.disk_usage(tmp_path)
    assert warn["level"] == "warning"
    assert "Cảnh báo dung lượng" in warn["warning"]

    monkeypatch.setattr(
        script_queue.shutil,
        "disk_usage",
        lambda _p: SimpleNamespace(total=100 * 1024**3, used=100 * 1024**3, free=int(0.2 * 1024**3)),
    )
    crit = script_queue.disk_usage(tmp_path)
    assert crit["level"] == "critical"
    assert "nghiêm trọng" in crit["warning"]
