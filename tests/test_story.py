import hashlib
import subprocess
import sys
import time
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from backend.app import queue, worker
from backend.app.api import app
from backend.app.ai.contracts import Fault
from backend.app.ai.registry import Registry
from backend.app.db import transaction, DATA
from backend.app.story import catalog, simulation, pipeline
from backend.app.story.schemas import Selection, Bible, Outline

url = "http://127.0.0.1:8765"
root = "/api/v1"


@pytest.fixture
def client(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Story work must never consult configured provider routes")

    monkeypatch.setattr(Registry, "adapter", forbidden)
    with TestClient(app, base_url=url) as c:
        token = c.get(root + "/session").json()["csrf"]
        c.headers.update(
            {"Origin": url, "X-CSRF": token, "Idempotency-Key": uuid4().hex}
        )
        yield c


def submit(client, **config):
    result = client.post(root + "/story-batches", json=config)
    assert result.status_code == 202, result.text
    return result.json()["story_ids"]


def drain():
    for _ in range(1200):
        if not worker.tick():
            return
    pytest.fail("Queue did not drain")


def detail(client, sid):
    response = client.get(root + "/stories/" + sid)
    assert response.status_code == 200, response.text
    return response.json()


def export(client, sid, file, version=1):
    response = client.get(f"{root}/stories/{sid}/export/{file}?version={version}")
    assert response.status_code == 200, response.text
    return response


def test_selection_weights_and_history():
    entries = [
        dict(kind="genre", name=name, weight=w, locked=locked)
        for name, w, locked in [
            ("A", 9, False),
            ("B", 1, False),
            ("C", 999, True),
            ("D", 0, False),
        ]
    ]
    entries.append(dict(kind="trope", name="X", weight=3, locked=False))

    def draw(seed, history):
        return catalog.select(entries, seed, "Tự động", "Tự động", history)["genre"]

    values = [draw(i, []) for i in range(1000)]
    assert set(values) == {"A", "B"} and 850 < values.count("A") < 950
    assert values == [draw(i, []) for i in range(1000)]
    assert sum(draw(i, [("A", "X")] * 20) == "A" for i in range(1000)) < 400
    with pytest.raises(Fault):
        catalog.select(entries, 1, "C", "X", [])


def test_ideas_bible_context_evidence():
    selection = Selection(
        genre="Mạt thế",
        trope="Bí mật",
        setting="Đảo",
        pov="Ngôi ba",
        ending="Đoàn tụ",
        rule="Không đổi luật",
        seed=42,
    )
    ideas = simulation.ideas(selection)
    assert len({i.twist for i in ideas.ideas}) == 3
    rank = simulation.rank(ideas, 42)
    assert rank.recommended_id == max(rank.reviews, key=lambda r: r.score).id
    idea = next(i for i in ideas.ideas if i.id == rank.recommended_id)
    book = simulation.bible(selection, idea)
    plan = simulation.outline(book, idea, 45)
    ctx = simulation.context(
        book, plan.chapters[0], book.initial_state, None, idea.hook
    )
    chapter = simulation.write(ctx)
    assert simulation.inspect_chapter(chapter, plan.chapters[0], book).passed
    assert not simulation.inspect_chapter(
        chapter.model_copy(update={"text": "Thiếu nhân vật"}), plan.chapters[0], book
    ).passed
    with pytest.raises(ValueError):
        simulation.remember(
            book.initial_state,
            chapter.model_copy(update={"text": "Không có bằng chứng"}),
            book,
            plan.chapters[0],
        )
    with pytest.raises(ValueError):
        simulation.context(book, plan.chapters[1], book.initial_state, None, "")
    state = simulation.remember(
        book.initial_state, chapter, book, plan.chapters[0]
    ).state
    assert not book.initial_state.timeline
    assert state.relationships == book.initial_state.relationships
    assert state.world_rules == book.fixed.world_rules
    next_ctx = simulation.context(book, plan.chapters[1], state, chapter, "")
    assert (
        next_ctx.previous_tail == chapter.text[-500:]
        and next_ctx.previous_summary == chapter.summary
    )


@pytest.mark.parametrize("duration", [30, 45, 60])
def test_script_and_manifest(client, duration):
    (sid,) = submit(client, duration=duration, seed=27)
    assert submit(client, duration=duration, seed=27) == [sid]
    drain()
    result = detail(client, sid)
    assert result["status"] == "COMPLETED", result["error"]
    count = simulation.count(duration)
    assert len(result["chapters"]) == count
    bible = Bible.model_validate(result["bible"])
    outline = Outline.model_validate(result["artifacts"]["P04"])
    assert sum(p.target_units for p in outline.chapters) == duration * 230
    assert [c.ordinal for c in outline.chapters] == list(range(1, count + 1))
    assert all(
        c.characters == [p.id for p in bible.fixed.characters] for c in outline.chapters
    )
    assert len(result["state"]["timeline"]) == count
    assert not result["state"]["open_threads"]
    assert result["state"]["revealed"] == bible.planned_reveals
    assert result["cost"]["calls"] == 5 + 3 * count == len(result["prompt_history"])
    assert result["cost"]["cost_microusd"] == 0 and result["cost"]["output_tokens"] > 0
    text = export(client, sid, "full_script.txt").content
    script = export(client, sid, "full_script.json").json()
    manifest = export(client, sid, "manifest.json").json()
    assert manifest["sha256"] == hashlib.sha256(text).hexdigest()
    assert manifest["units"] == len(text.decode().split())
    assert duration * 230 * 0.96 < manifest["units"] <= duration * 230
    assert (
        script["full_script"]
        == text.decode()
        == "\n\n".join(c["text"] for c in result["chapters"])
    )
    assert manifest["prompt_versions"] == dict.fromkeys(catalog.TASKS, 1)
    assert script["simulation"] and script["prompts"] == result["prompts"]
    assert client.get(f"{root}/stories/{sid}/export/other?version=1").status_code == 422
    with transaction() as q:
        assert len(q("SELECT * FROM steps WHERE status='COMPLETED'").all()) == len(
            pipeline.stages(duration)
        )
        assert not q("PRAGMA foreign_key_check").all()


def test_pin_and_lock(client):
    settings = client.get(root + "/story-settings").json()
    genre = next(x for x in settings["catalog"] if x["kind"] == "genre")
    assert client.post(
        root + "/story-catalog", json=dict(genre, locked=True)
    ).is_success
    assert (
        client.post(root + "/story-batches", json={"genre": genre["name"]}).status_code
        == 409
    )
    (sid,) = submit(client, duration=30)
    p = next(x for x in settings["prompts"] if x["task"] == "P06")
    change = dict(
        task="P06", expected_version=1, template=p["template"] + "\nThử phiên bản mới."
    )
    assert (
        client.post(
            root + "/story-prompts",
            json=dict(change, template="Mẫu thiếu các biến bắt buộc"),
        ).status_code
        == 400
    )
    assert client.post(root + "/story-prompts", json=change).status_code == 200
    assert client.post(root + "/story-prompts", json=change).status_code == 409
    client.headers["Idempotency-Key"] = uuid4().hex
    (second,) = submit(client, duration=30)
    drain()
    for i, s in enumerate([sid, second], 1):
        info = detail(client, s)
        assert info["selection"]["genre"] != genre["name"]
        assert info["prompts"]["P06"]["version"] == i
        assert {r["version"] for r in info["prompt_history"] if r["task"] == "P06"} == {
            i
        }


def test_kill_between_writing_and_memory(client):
    (sid,) = submit(client, duration=30)
    for _ in range(9):
        assert worker.tick()
    info = detail(client, sid)
    assert info["stage"] == "P07-01" and len(info["chapters"]) == 1
    proc = subprocess.Popen(
        [sys.executable, "-c", "from backend.app.worker import tick; tick(60)"]
    )
    try:
        for _ in range(120):
            with transaction() as q:
                if q(
                    "SELECT 1 FROM steps WHERE status='RUNNING' AND stage='P07-01'"
                ).first():
                    break
            time.sleep(0.1)
        else:
            pytest.fail("Worker did not claim memory step")
    finally:
        proc.kill()
        proc.wait()
    assert not worker.tick()
    with transaction(True) as q:
        q("UPDATE steps SET lease_until=0 WHERE status='RUNNING'")
    assert worker.tick()
    queue.control(info["job_id"], "pause")
    assert not worker.tick()
    queue.control(info["job_id"], "resume")
    task = queue.claim("interrupted")
    queue.fail(task, "retry this step")
    queue.control(info["job_id"], "retry")
    drain()
    final = detail(client, sid)
    assert final["status"] == "COMPLETED"
    assert info["chapters"][0] == final["chapters"][0]
    with transaction() as q:
        assert (
            q("SELECT attempts FROM steps WHERE stage='P06-01'").first()["attempts"]
            == 1
        )
        assert (
            q("SELECT attempts FROM steps WHERE stage='P07-01'").first()["attempts"]
            == 2
        )
        assert (
            len(q("SELECT DISTINCT ordinal FROM chapters").all())
            == len(final["chapters"])
            == 7
        )


def test_editor_versioning(client):
    (sid,) = submit(client, duration=30)
    drain()
    first = detail(client, sid)
    approve = f"{root}/stories/{sid}/approve"
    assert client.post(approve, json={"script_version": 1}).is_success
    assert detail(client, sid)["approved"]
    chapter = first["chapters"][0]
    path = root + "/chapters/" + chapter["id"]
    edit = dict(text="Mở đầu đã sửa.", expected_version=1)
    assert client.put(path, json=edit).json()["version"] == 2
    assert client.put(path, json=edit).status_code == 409
    assert client.post(approve, json={"script_version": 1}).status_code == 409
    updated = detail(client, sid)
    assert (
        client.get(f"{root}/jobs/{updated['job_id']}/manifest").json()["version"] == 2
    )
    assert not updated["approved"] and updated["stale_from"] == 1
    assert export(client, sid, "full_script.txt", 2).text.startswith(edit["text"])
    assert export(client, sid, "full_script.txt", 1).text.startswith(chapter["text"])
    with transaction() as q:
        file = q(
            "SELECT path FROM artifacts WHERE kind='manifest.json' AND version=2"
        ).first()["path"]
    (DATA / file).write_bytes(b"corrupt")
    assert (
        client.get(f"{root}/stories/{sid}/export/manifest.json?version=2").status_code
        == 409
    )


@pytest.mark.parametrize("quantity", [5, 20])
def test_story_batch(client, quantity):
    ids = submit(client, quantity=quantity, duration=30, seed=17)
    drain()
    rows = client.get(root + "/stories").json()
    assert len(set(ids)) == len(rows) == quantity
    assert all(r["status"] == "COMPLETED" for r in rows)
    usage = client.get(root + "/usage", params={"story_id": ids[0]}).json()
    assert len(usage) == 26 and all(r["story_id"] == ids[0] for r in usage)
    with transaction() as q:
        summaries = q(
            "SELECT story_id,COUNT(*) calls,SUM(cost_microusd) cost FROM usage GROUP BY story_id"
        ).all()
        assert {r["story_id"] for r in summaries} == set(ids)
        assert all(r["calls"] == 26 and r["cost"] == 0 for r in summaries)
        assert len(q("SELECT * FROM chapters").all()) == quantity * 7
        assert not q("PRAGMA foreign_key_check").all()
