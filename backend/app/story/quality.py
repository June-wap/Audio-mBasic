"""A durable CHECK → REWRITE → CHECK workflow, serialized by BEGIN IMMEDIATE."""

import json
from hashlib import sha256
from time import time
from ..db import transaction, DATA
from ..ai.contracts import Fault
from .. import queue
from . import storage, catalog, pipeline, validators
from .review import Reviewer
from .similarity import digest, thresholds, Thresholds
from .schemas import Finding

PENDING = ("CHECK", "REWRITE")


def current(q, sid, version, *, allow_live=False):
    story = storage.get_story(q, sid)
    if (
        (not allow_live and not story["simulation"])
        or story["version"] != version
        or not version
    ):
        raise Fault("version", "Phiên bản hoặc chế độ không phù hợp.", 409)
    return story


def verified(q, story):
    text = pipeline.assemble([c["text"] for c in story["chapters"]]).full_script
    rows = q(
        """SELECT path,sha256,kind FROM artifacts WHERE story_id=? AND version=?
        AND kind IN ('full_script.json','full_script.txt','manifest.json')""",
        story["id"],
        story["version"],
    ).all()
    if len(rows) != 3:
        raise Fault("missing", "Thiếu bản xuất.", 409)
    for r in rows:
        path = (DATA / r["path"]).resolve()
        if not path.is_relative_to(DATA) or not path.is_file():
            raise Fault("missing", "Thiếu tệp kịch bản.", 409)
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != r["sha256"]:
            raise Fault("checksum", "Bản xuất đã thay đổi.", 409)
        if r["kind"] == "full_script.txt" and raw != text.encode():
            raise Fault("checksum", "Chương không khớp bản xuất.", 409)
    return text


def view(q, sid, version):
    row = q(
        "SELECT report FROM quality_reports WHERE story_id=? AND version=?",
        sid,
        version,
    ).first()
    run = q("SELECT * FROM quality_runs WHERE story_id=?", sid).first()
    return dict(
        stage=run["stage"] if run and run["version"] == version else "UNCHECKED",
        report=json.loads(row["report"]) if row else None,
        history=[
            dict(r, details=json.loads(r["details"]))
            for r in q("SELECT * FROM rewrites WHERE story_id=? ORDER BY round", sid)
        ],
    )


def schedule(sid, version, auto):
    with transaction(True) as q:
        current(q, sid, version)
        if view(q, sid, version)["stage"] in PENDING:
            raise Fault("busy", "Đang kiểm tra kịch bản.", 409)
        catalog.init(q)
        q(
            """INSERT OR IGNORE INTO story_prompts SELECT ?,task,id FROM prompts
            WHERE task IN ('P09','P10','P11') ORDER BY version DESC""",
            sid,
        )
        q(
            """INSERT INTO quality_runs(story_id,version,stage,auto) VALUES(?,?,'CHECK',?)
            ON CONFLICT(story_id) DO UPDATE SET version=excluded.version,stage='CHECK',auto=excluded.auto""",
            sid,
            version,
            int(auto),
        )
        q("UPDATE stories SET approved_script_id=NULL WHERE id=?", sid)


def advance(sid):
    with transaction(True) as q:
        run = q("SELECT * FROM quality_runs WHERE story_id=?", sid).first()
        if not run or run["stage"] not in PENDING:
            return False
        v = run["version"]
        story = storage.get_story(q, sid)
        if story["version"] != v or not story["simulation"]:
            q("UPDATE quality_runs SET stage='SUPERSEDED' WHERE story_id=?", sid)
            return False
        text = verified(q, story)
        records, _ = queue.checkpoint(story["job_id"], all_steps=True)
        data = pipeline.unpack(records)
        reviewer = Reviewer(catalog.history(q, sid))
        stage = "NEEDS_REVIEW"
        if run["stage"] == "CHECK":
            report = reviewer.review(q, story, data, text)
            if report["state_valid"]:
                q(
                    "UPDATE stories SET stale_from=NULL,state_json=? WHERE id=?",
                    json.dumps(report["states"][-1]),
                    sid,
                )
            q(
                "INSERT OR REPLACE INTO quality_reports VALUES(?,?,?,?)",
                sid,
                v,
                json.dumps(report),
                time(),
            )
            if report["passed"] and report["state_valid"]:
                stage = "READY"
            elif run["auto"] and run["rounds"] < 2:
                stage = "REWRITE"
        elif run["rounds"] < 2:
            report = view(q, sid, v)["report"]
            changes = reviewer.rewrite(story, report, data)
            if changes:
                i, new = next(iter(changes.items()))
                chapter = story["chapters"][i - 1]
                after = storage.edit(q, chapter["id"], new, chapter["version"])
                q(
                    "INSERT INTO rewrites VALUES(?,?,?,?,?)",
                    sid,
                    run["rounds"] + 1,
                    v,
                    after,
                    json.dumps(dict(chapter=i, calls=reviewer.calls)),
                )
                q("UPDATE quality_runs SET rounds=rounds+1 WHERE story_id=?", sid)
                v, stage = after, "CHECK"
        for call in reviewer.calls:
            storage.record_usage(q, sid, None, call["task"], call)
        q("UPDATE quality_runs SET version=?,stage=? WHERE story_id=?", v, stage, sid)
        return stage in PENDING


def resume():
    with transaction() as q:
        row = q(
            "SELECT story_id,version,stage FROM quality_runs WHERE stage IN ('CHECK','REWRITE') LIMIT 1"
        ).first()
    if not row:
        return False
    try:
        advance(row["story_id"])
    except Exception:
        with transaction(True) as q:
            q(
                "UPDATE quality_runs SET stage='NEEDS_REVIEW' WHERE story_id=? AND version=? AND stage=?",
                row["story_id"],
                row["version"],
                row["stage"],
            )
    return True


def run(sid, version, auto=False):
    schedule(sid, version, auto)
    try:
        for _ in range(5):
            if not advance(sid):
                break
    except (ValueError, OSError, Fault):
        with transaction(True) as q:
            q(
                "UPDATE quality_runs SET stage='NEEDS_REVIEW' WHERE story_id=? AND stage IN ('CHECK','REWRITE')",
                sid,
            )
        raise Fault("quality", "Kiểm tra lại tệp và checkpoint.", 409) from None
    with transaction() as q:
        v = storage.get_story(q, sid)["version"]
        return view(q, sid, v)


def gate(q, sid, version):
    story = current(q, sid, version, allow_live=True)
    status = view(q, sid, version)
    report = status["report"]
    if story["stale_from"] or status["stage"] != "READY" or not report:
        raise Fault("quality", "Cần kiểm tra lại trạng thái và chất lượng.", 409)
    library = {
        (r["id"], r["script_version"])
        for r in q(
            "SELECT id,script_version FROM stories WHERE id<>? AND script_version>0 AND bible_json IS NOT NULL",
            sid,
        )
    }
    if library != {(m["story_id"], m["version"]) for m in report["matches"]}:
        raise Fault("library", "Kho truyện đã thay đổi. Hãy kiểm tra lại.", 409)
    issues = [Finding.model_validate(x) for x in report["issues"]]
    if (
        report["fingerprint"].get("thresholds", Thresholds().model_dump())
        != thresholds().model_dump()
        or report["version"] != version
        or report["mode"] != story["mode"]
        or any(m["decision"] != "distinct" for m in report["matches"])
        or report["comparison"]["decision"] != "distinct"
        or (
            story["mode"] in ("LIVE", "LOCAL", "ACCOUNT", "HYBRID")
            and not validators.passed(report["reviewer_scores"], issues)
        )
        or not report["passed"]
        or not report["state_valid"]
        or report["states"][-1] != story["state"]
        or report["fingerprint"]["sha256"] != digest(verified(q, story))
        or report["total"] != sum(report["scores"].values())
        or not validators.passed(report["scores"], issues)
        or report["scores"] != validators.scoring(issues)
    ):
        raise Fault("quality", "Báo cáo không đạt hoặc không khớp bản hiện hành.", 409)
