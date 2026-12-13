import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from backend.app import queue, worker
from backend.app.api import app
from backend.app.db import DATA, transaction
from backend.app.mock import Batch

URL = "http://127.0.0.1:8765"
JOBS = "/api/v1/jobs"
BATCHES = "/api/v1/batches"


@pytest.fixture
def client():
    with TestClient(app, base_url=URL) as c:
        token = c.get("/api/v1/session").json()["csrf"]
        c.headers.update({"Origin": URL, "X-CSRF": token, "Idempotency-Key": "test"})
        yield c


def create(c):
    assert c.post(BATCHES, json={}).status_code == 202
    return c.get(JOBS).json()[0]["id"]


def test_auth(client):
    assert (
        client.post(
            BATCHES, headers={"origin": "https://example.org"}, json={}
        ).status_code
        == 403
    )
    assert (
        client.post(BATCHES, headers={"x-csrf": "invalid"}, json={}).status_code == 403
    )
    assert client.get(JOBS, headers={"host": "example.org"}).status_code == 403
    client.cookies.clear()
    assert client.get(JOBS).status_code == 401


@pytest.mark.parametrize(
    "invalid",
    [
        {"quantity": 21},
        {"duration": 29},
        {"outputs": []},
        {"mode": "auto"},
        {"budget_usd": -1},
    ],
)
def test_validation(client, invalid):
    r = client.post(BATCHES, json=invalid)
    assert r.status_code == 422 and r.json()["correlation_id"]


def test_idempotent(client):
    with ThreadPoolExecutor(5) as pool:
        ids = list(
            pool.map(lambda i: queue.submit(Batch(quantity=20), "test"), range(5))
        )
    assert len(set(ids)) == 1
    assert len(client.get(JOBS).json()) == 20
    assert client.post(BATCHES, json={}).status_code == 409
    with transaction() as q:
        assert q("PRAGMA journal_mode").first()["journal_mode"] == "wal"
        assert q("PRAGMA foreign_keys").first()["foreign_keys"] == 1


def test_control(client):
    job = create(client)
    path = JOBS + "/" + job
    old = queue.claim("old")
    assert queue.heartbeat(old)
    assert client.post(path + "/pause").json()["status"] == "PAUSED"
    assert not queue.heartbeat(old)
    assert not queue.finish(old, {}, [])
    assert not worker.tick()
    assert client.post(path + "/resume").json()["status"] == "QUEUED"
    assert worker.tick()
    assert client.post(path + "/cancel").json()["status"] == "CANCELLED"
    assert not worker.tick()
    assert client.post(path + "/resume").status_code == 409


def test_retry(client):
    path = JOBS + "/" + create(client)
    for _ in range(4):
        task = queue.claim("worker")
        queue.fail(task, "disk error", True)
        assert not worker.tick()
        with transaction(True) as q:
            q("UPDATE steps SET next_retry_at=0")
    assert client.get(path).json()["status"] == "FAILED"
    assert client.post(path + "/retry").status_code == 200
    assert worker.tick()
    assert client.get(path).json()["retry_count"] == 4


def test_fencing(client):
    create(client)
    old = queue.claim("first")
    with transaction(True) as q:
        q("UPDATE steps SET lease_until=0")
    new = queue.claim("second")
    assert new["fencing_token"] > old["fencing_token"]
    assert not queue.finish(old, {}, [])
    assert queue.heartbeat(new)


def test_kill_recovery_sse_backup(client):
    path = JOBS + "/" + create(client)
    assert worker.tick()
    proc = subprocess.Popen(
        [sys.executable, "-c", "from backend.app.worker import tick; tick(45)"]
    )
    try:
        for _ in range(100):
            if client.get(path).json()["status"] == "RUNNING":
                break
            time.sleep(0.1)
        else:
            pytest.fail("Worker failed to claim")
    finally:
        proc.kill()
        proc.wait()
    assert not worker.tick()
    for _ in range(90):
        if worker.tick():
            break
        time.sleep(0.2)
    assert worker.tick()
    assert not worker.tick()
    job = client.get(path).json()
    assert job["status"] == "COMPLETED"
    assert [s["attempts"] for s in job["steps"]] == [1, 2, 1]
    manifest = client.get(path + "/manifest").json()
    assert manifest["simulation"] and manifest["plan"]["target_units"] == 10350
    events = client.get(path + "/history").json()
    r = client.get(path + "/events", headers={"Last-Event-ID": str(events[-2]["id"])})
    assert r.text.count("data:") == 1 and "COMPLETED" in r.text
    subprocess.run(["cmd.exe", "/c", "BACKUP.bat"], check=True)
    assert list((DATA / "backups").glob("*/asf.sqlite"))


def test_corrupt(client):
    path = JOBS + "/" + create(client)
    assert worker.tick()
    with transaction() as q:
        artifact = DATA / q("SELECT path FROM artifacts").first()["path"]
    artifact.write_bytes(b"broken")
    assert worker.tick()
    job = client.get(path).json()
    assert job["status"] == "FAILED" and "Checksum" in job["error"]


def test_parallel_workers():
    queue.submit(Batch(quantity=20), "parallel")

    def drain(_):
        while worker.tick():
            pass

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(drain, range(3)))
    with transaction() as q:
        assert len(q("SELECT id FROM jobs WHERE status='COMPLETED'").all()) == 20
        assert len(q("SELECT id FROM artifacts").all()) == 60
        assert not q("PRAGMA foreign_key_check").all()
