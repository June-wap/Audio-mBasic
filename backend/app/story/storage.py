import json
from hashlib import sha256
from time import time
from uuid import uuid4
from ..db import DATA
from ..ai.contracts import Fault
from .catalog import history
from .pipeline import assemble, manifest, accounting


def cost(q, story):
    return dict(
        q(
            """SELECT COALESCE(SUM(input_tokens),0) input_tokens,COALESCE(SUM(output_tokens),0) output_tokens,
        COALESCE(SUM(cost_microusd),0) cost_microusd,COUNT(*) calls FROM usage WHERE story_id=?""",
            story,
        ).first()
    )


def record_usage(q, sid, step, stage, usage):
    if usage and "request_id" not in usage:
        q(
            """INSERT INTO usage(story_id,step_id,attempt_id,provider,model,task,input_tokens,output_tokens,
            cost_microusd,status,created_at) VALUES(?,?,?,?,?,?,?,?,?,'ok',?)""",
            sid,
            step,
            uuid4().hex,
            usage["provider"],
            usage["model"],
            stage,
            usage["input_tokens"],
            usage["output_tokens"],
            usage["cost_microusd"],
            time(),
        )


def save(q, task, output, aid):
    sid = task["story_id"]
    stage = task["stage"]
    data = output["data"]
    usage = output["usage"]
    record_usage(q, sid, task["id"], stage, usage)
    if stage == "P02":
        idea = output["selected"]
        q("UPDATE stories SET title=? WHERE id=?", idea["title"], sid)
    elif stage == "P03":
        q(
            "UPDATE stories SET bible_json=?,state_json=? WHERE id=?",
            json.dumps(data),
            json.dumps(data["initial_state"]),
            sid,
        )
    elif stage.startswith("P06-"):
        q(
            """INSERT INTO chapters(id,story_id,ordinal,artifact_id,text) VALUES(?,?,?,?,?)""",
            uuid4().hex,
            sid,
            data["ordinal"],
            aid,
            data["text"],
        )
    elif stage.startswith("P07-"):
        q(
            "UPDATE chapters SET state_artifact_id=? WHERE story_id=? AND ordinal=?",
            aid,
            sid,
            int(stage[4:]),
        )
        q("UPDATE stories SET state_json=? WHERE id=?", json.dumps(data["state"]), sid)
    elif stage == "EXPORT":
        publish(q, sid, aid, data)


def get_story(q, sid):
    row = q(
        """SELECT s.*,j.status,j.stage,j.progress,j.id job_id,j.config_snapshot,j.error FROM stories s
             JOIN jobs j ON j.story_id=s.id WHERE s.id=? AND json_extract(j.config_snapshot,'$.engine') IN ('story_mock','story_live','story_local')""",
        sid,
    ).first()
    if not row:
        raise Fault("missing", "Không tìm thấy truyện.", 404)
    return dict(
        id=sid,
        title=row["title"],
        genre=json.loads(row["genre_json"])["genre"],
        trope=json.loads(row["genre_json"])["trope"],
        job_id=row["job_id"],
        stage=row["stage"],
        progress=row["progress"],
        status=row["status"],
        error=row["error"],
        version=row["script_version"],
        approved=bool(row["approved_script_id"]),
        stale_from=row["stale_from"],
        selection=json.loads(row["genre_json"]),
        duration=json.loads(row["config_snapshot"])["duration"],
        bible=json.loads(row["bible_json"] or "null"),
        state=json.loads(row["state_json"] or "null"),
        chapters=[
            dict(r)
            for r in q(
                "SELECT id,ordinal,version,text FROM chapters WHERE story_id=? ORDER BY ordinal",
                sid,
            )
        ],
        cost=cost(q, sid),
        simulation=json.loads(row["config_snapshot"])["engine"] == "story_mock",
        mode="MOCK"
        if json.loads(row["config_snapshot"])["engine"] == "story_mock"
        else "LOCAL" if json.loads(row["config_snapshot"])["engine"] == "story_local" else "LIVE",
    )


def publish(q, sid, parent, expected=None):
    story = get_story(q, sid)
    version = story["version"] + 1
    script = assemble([c["text"] for c in story["chapters"]])
    prompts = history(q, sid)
    meta = manifest(sid, version, script, prompts, accounting(q, sid)).model_dump()
    if expected and expected != meta:
        raise ValueError("Nội dung khác checkpoint ghép kịch bản.")
    meta.update(
        cost=story["cost"], selection=story["selection"], stale_from=story["stale_from"]
    )
    folder = DATA / "workspace" / sid / f"v{version}-{uuid4().hex}"
    folder.mkdir(parents=True)
    files = {
        "full_script.txt": script.full_script,
        "full_script.json": json.dumps(
            dict(
                simulation=meta["simulation"],
                mode=meta["mode"],
                story_id=sid,
                version=version,
                title=story["title"],
                chapters=story["chapters"],
                full_script=script.full_script,
                bible=story["bible"],
                state=story["state"] if not story["stale_from"] else None,
                prompts=prompts,
                manifest=meta,
            ),
            ensure_ascii=False,
            indent=2,
        ),
        "manifest.json": json.dumps(meta, ensure_ascii=False, indent=2),
    }
    for name, text in files.items():
        path = folder / name
        raw = text.encode()
        q.write_new(path, raw)
        artifact = uuid4().hex
        q(
            "INSERT INTO artifacts VALUES(?,?,?,?,?,?,?,?)",
            artifact,
            sid,
            name,
            version,
            str(path.relative_to(DATA)),
            sha256(raw).hexdigest(),
            json.dumps([parent]),
            time(),
        )
        if name == "manifest.json":
            q(
                "INSERT INTO script_versions VALUES(?,?,?,?)",
                sid,
                version,
                artifact,
                time(),
            )
    q(
        "UPDATE stories SET script_version=?,approved_script_id=NULL WHERE id=?",
        version,
        sid,
    )
    return version


def edit(q, cid, text, expected):
    row = q(
        """SELECT c.*,s.script_version,s.stale_from FROM chapters c JOIN stories s ON c.story_id=s.id WHERE c.id=?""",
        cid,
    ).first()
    if not row:
        raise Fault("missing", "Không tìm thấy chương.", 404)
    if row["version"] != expected or not row["script_version"]:
        raise Fault("version", "Chương đã thay đổi hoặc truyện chưa hoàn tất.", 409)
    if not text.strip():
        raise Fault("empty", "Chương không thể để trống.")
    sid = row["story_id"]
    if text == row["text"]:
        return row["script_version"]
    q("UPDATE chapters SET text=?,version=version+1 WHERE id=?", text, cid)
    q(
        "UPDATE stories SET stale_from=? WHERE id=?",
        min(row["stale_from"] or row["ordinal"], row["ordinal"]),
        sid,
    )
    parent = q(
        "SELECT manifest_id FROM script_versions WHERE story_id=? AND version=?",
        sid,
        row["script_version"],
    ).first()
    return publish(q, sid, parent["manifest_id"])


def save_step(q, task, output, parents):
    from . import pipeline
    from .similarity import digest

    aid = uuid4().hex
    path = DATA / "workspace" / task["story_id"] / (aid + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(output, ensure_ascii=False)
    q.write_new(path, raw.encode())
    q(
        "INSERT INTO artifacts VALUES(?,?,?,?,?,?,?,?)",
        aid,
        task["story_id"],
        task["stage"],
        1,
        str(path.relative_to(DATA)),
        digest(raw),
        json.dumps(parents),
        time(),
    )
    job = task["job_id"]
    index = task["unit_index"]
    task["id"] = q(
        """INSERT INTO steps(job_id,stage,unit_index,input_hash,status,attempts,output_artifact_id)
               VALUES(?,?,?,?,'COMPLETED',1,?) RETURNING id""",
        job,
        task["stage"],
        index,
        digest(task["config_snapshot"] + str(parents)),
        aid,
    ).first()["id"]
    save(q, task, output, aid)
    stages = pipeline.stages(json.loads(task["config_snapshot"])["duration"])
    done = index + 1 == len(stages)
    draft = done and output["mode"] == "LOCAL"
    q(
        "UPDATE jobs SET status=?,stage=?,progress=?,updated_at=? WHERE id=?",
        "COMPLETED" if done and not draft else "WAITING_APPROVAL",
        "CHECK" if draft else "EXPORT" if done else stages[index + 1],
        90 if draft else 90 * (index + 1) // len(stages) if output["mode"] == "LOCAL" else 100 * (index + 1) // len(stages),
        time(),
        job,
    )
