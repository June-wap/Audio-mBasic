from uuid import uuid4
import pytest
import test_story
from test_story import submit, drain, detail, root, export
from backend.app.db import transaction, DATA
from backend.app import worker
from backend.app.story import (
    quality,
    validators,
    storage,
    similarity,
    pipeline,
    catalog,
)


client = test_story.client


def make(client, **kwargs):
    client.headers["Idempotency-Key"] = uuid4().hex
    (sid,) = submit(client, duration=30, **kwargs)
    drain()
    return sid


def edit(client, sid, i, fn):
    c = detail(client, sid)["chapters"][i - 1]
    result = client.put(
        root + "/chapters/" + c["id"],
        json=dict(text=fn(c["text"]), expected_version=c["version"]),
    )
    assert result.is_success
    return result.json()["version"]


def approve(client, sid, v):
    return client.post(
        f"{root}/stories/{sid}/approve", json=dict(script_version=v)
    ).status_code


def test_score_threshold_and_blockers():
    for severity in ["critical", "high", "medium", "low"]:
        issue = validators.finding(1, "world", severity, "m", "e", "a")
        assert validators.passed(validators.LIMITS, [issue]) == (
            severity in {"medium", "low"}
        )
    assert validators.passed(dict(validators.LIMITS, hook=0), [])
    assert not validators.passed(dict(validators.LIMITS, hook=0, ending=4), [])


def test_fingerprint():
    a, b = map(similarity.fingerprint, ["Thử! Một Hai ba BỐN", "thử một hai ba bốn."])
    assert a[0] != b[0] and a[1:] == b[1:]


def test_manifest_usage():
    m = pipeline.manifest(
        "s",
        2,
        pipeline.assemble(["x"]),
        {},
        [dict(provider="offline-test", model="test", cost_microusd=8)],
    )
    assert m.cost_microusd == 8 and not m.simulation


@pytest.mark.parametrize(
    "extra,kind",
    [
        ("Minh Anh về nhà.", "character"),
        ("Ngày 1, hai người trở về.", "timeline"),
        ("Cửa kho mở khi nước lên.", "world"),
    ],
)
def test_deterministic_block(client, extra, kind):
    sid = make(client)
    edit(client, sid, 2, lambda text: text + "\n\n" + extra)
    assert approve(client, sid, 2) == 409
    result = quality.run(sid, 2)
    r = result["report"]
    assert r["total"] >= 85
    assert result["stage"] == "NEEDS_REVIEW" and r["rechecked_from"] == 2
    assert any(
        x["type"] == kind and x["location"] and x["evidence"] and x["required_action"]
        for x in r["issues"]
    )
    assert approve(client, sid, 2) == 409


def test_unresolved(client):
    sid = make(client)
    secret = detail(client, sid)["bible"]["planned_reveals"][0]
    edit(client, sid, 7, lambda t: t.replace(secret, "chưa giải đáp"))
    report = quality.run(sid, 2)["report"]
    assert any(x["type"] == "thread" for x in report["issues"])
    assert report["total"] < 85 and not report["state_valid"]
    assert approve(client, sid, 2) == 409


def test_state_version_and_checksum(client):
    sid = make(client)
    assert approve(client, sid, 1) == 200
    edit(client, sid, 3, lambda t: t + " Thêm một câu.")
    assert approve(client, sid, 1) == approve(client, sid, 2) == 409
    r = quality.run(sid, 2)["report"]
    assert r["state_valid"] and r["rechecked_from"] == 3 and len(r["states"]) == 7
    assert approve(client, sid, 2) == 200
    with transaction(True) as q:
        q("UPDATE stories SET stale_from=3 WHERE id=?", sid)
    assert approve(client, sid, 2) == 409
    with transaction(True) as q:
        q("UPDATE stories SET stale_from=NULL WHERE id=?", sid)
        q(
            "UPDATE quality_reports SET report=json_set(report,'$.version',1) WHERE version=2"
        )
    assert approve(client, sid, 2) == 409
    quality.run(sid, 2)
    with transaction() as q:
        path = q(
            "SELECT path FROM artifacts WHERE kind='full_script.json' AND version=2"
        ).first()["path"]
    (DATA / path).write_bytes(b"invalid")
    assert approve(client, sid, 2) == 409


def test_resume_two_rounds(client):
    sid = make(client)
    for i in (1, 2, 3):
        edit(client, sid, i, lambda t: t.replace("Minh An", "Minh Anh"))
    quality.schedule(sid, 4, True)
    assert quality.advance(sid)
    assert quality.advance(sid)
    assert detail(client, sid)["quality"]["stage"] == "CHECK"
    # No live Python objects are needed to restore the pending check.
    while worker.tick():
        pass
    result = detail(client, sid)
    assert result["version"] == 6 and len(result["versions"]) == 6
    assert not result["approved"]
    assert result["quality"]["stage"] == "NEEDS_REVIEW"
    assert len(result["quality"]["history"]) == 2
    assert (
        "Minh Anh"
        in export(client, sid, "full_script.json", 4).json()["chapters"][0]["text"]
    )
    assert "Minh Anh" not in result["chapters"][0]["text"]
    assert len(quality.run(sid, 6, True)["history"]) == 2
    assert approve(client, sid, 6) == 409


def test_safe_rewrite(client):
    sid = make(client)
    edit(client, sid, 3, lambda t: t.replace("Ngày 3,", "Ngày 2,"))
    r = quality.run(sid, 2, True)
    assert r["stage"] == "READY" and r["report"]["version"] == 3
    assert {c["task"] for c in r["report"]["calls"]} == {"P08", "P09", "P11"}
    assert r["history"][0]["details"]["calls"][0]["task"] == "P10"
    assert not detail(client, sid)["approved"] and approve(client, sid, 3) == 200


def test_rollback(client):
    sid = make(client)
    before = set((DATA / "workspace" / sid).rglob("*"))
    with pytest.raises(RuntimeError):
        with transaction(True) as q:
            chapter = storage.get_story(q, sid)["chapters"][0]
            storage.edit(q, chapter["id"], "Bản nháp", 1)
            raise RuntimeError()
    assert set((DATA / "workspace" / sid).rglob("*")) == before
    assert detail(client, sid)["version"] == 1


def test_evaluation_ten_scripts(client):
    ids = []
    for i, genre in enumerate(list(catalog.RULES)[:5]):
        ids.append(make(client, genre=genre, seed=401 + i))
        ids.append(make(client, genre=genre, seed=501 + i))
    twin = make(client, genre=list(catalog.RULES)[0], seed=401)
    ids.append(twin)
    for sid in ids:
        r = quality.run(sid, 1)
        assert len(r["report"]["matches"]) == 10
        if sid not in (ids[0], twin):
            continue
        assert r["report"]["matches"][0]["sha256"]
        assert r["report"]["comparison"]["decision"] == "reject"
        assert r["stage"] == "NEEDS_REVIEW" and approve(client, sid, 1) == 409


def test_library_changed(client):
    sid = make(client, seed=321)
    assert quality.run(sid, 1)["stage"] == "READY"
    make(client, seed=321)
    assert approve(client, sid, 1) == 409
    assert quality.run(sid, 1)["stage"] == "NEEDS_REVIEW"


def test_repetition(client):
    sid = make(client)
    edit(client, sid, 1, lambda text: text + "\n\n" + text.split("\n\n")[2])
    assert any(x["type"] == "repeat" for x in quality.run(sid, 2)["report"]["issues"])
