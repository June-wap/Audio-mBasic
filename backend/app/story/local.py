"""SCRIPT ONLY. One explicit, version-fenced checkpoint per advance."""
import io
import json
import unicodedata
import zipfile
from hashlib import sha256
from time import time
from uuid import uuid4

from .. import queue
from ..ai.contracts import Fault
from ..ai.local_llm import DEFAULT_LOCAL_MODEL, LOCAL_DIGESTS, LocalOpenAIProvider
from ..core.gpu_coordinator import get_gpu_coordinator
from ..db import DATA, transaction
from . import catalog, live_review, pipeline, quality, storage
from .context import count
from .local_execution import LocalExecution
from .similarity import digest


def provider():
    return LocalOpenAIProvider(gpu_coordinator=get_gpu_coordinator(), timeout=300)


def create(key, genre="Tự động"):
    with transaction(True) as q:
        old = q("SELECT j.story_id,b.config_json FROM batches b JOIN jobs j ON b.id=j.batch_id WHERE b.request_key=?", key).first()
        config = json.dumps(dict(engine="story_local", genre=genre, duration=30, model=DEFAULT_LOCAL_MODEL,
                                 model_digest=LOCAL_DIGESTS[DEFAULT_LOCAL_MODEL]))
        if old:
            if old["config_json"] != config:
                raise Fault("conflict", "Mã tạo truyện đã dùng.", 409)
            return status(q, old["story_id"])
        sid, bid = uuid4().hex, uuid4().hex
        q("INSERT INTO batches VALUES(?,?,?,?,?)", bid, key, config, 0, time())
        q("INSERT INTO stories(id,title,genre_json) VALUES(?,?,?)", sid, "LOCAL · " + sid[:8], "{}")
        batch = catalog.StoryBatch(duration=30, genre=genre)
        snapshot = json.loads(catalog.pin(q, batch, 0, sid, catalog.settings(q)))
        snapshot.update(json.loads(config), outputs=["script"])
        q("""INSERT INTO jobs(id,batch_id,story_id,status,stage,config_snapshot,created_at,updated_at)
             VALUES(?,?,?,'WAITING_APPROVAL','SELECTION',?,?,?)""",
          uuid4().hex, bid, sid, json.dumps(snapshot), time(), time())
        return status(q, sid)


def status(q, sid):
    story = storage.get_story(q, sid)
    if story["mode"] != "LOCAL":
        raise Fault("mode", "Cần kịch bản LOCAL.", 409)
    v = story["version"]
    qc = quality.view(q, sid, v)
    report = qc["report"] or {}
    stage = story["stage"]
    if v:
        quality.verified(q, story)
        if story["status"] == "COMPLETED":
            stage = "COMPLETED"
        elif qc["stage"] == "READY":
            stage = stage if stage == "P13" else "P12"
        else:
            stage = report.get("next", "CHECK")
    cursor = digest(json.dumps([sid, stage, v, report.get("nonce"), story["cost"]["calls"]]))
    return dict(story_id=sid, title=story["title"], mode="LOCAL", simulation=False,
                stage=stage, cursor=cursor, version=v, cost=story["cost"], quality=qc["stage"],
                score=report.get("total"), chapters=len(story["chapters"]), model=DEFAULT_LOCAL_MODEL)


def record(q, sid, stage, executor, success):
    for _, retry, inp, out, seconds, reason in executor.attempts:
        state = ("ok" if success else "invalid") if reason == "stop" else reason
        q("""INSERT INTO usage(story_id,attempt_id,provider,model,task,input_tokens,output_tokens,
             cost_microusd,status,created_at,elapsed_ms,retry_index)
             VALUES(?,?,'local_llm',?,?,?,?,0,?,?,?,?)""", sid, uuid4().hex, executor.model,
          stage, inp, out, state, time(), round(seconds * 1000), retry)


def final_step(q, story, stage):
    sid, v = story["id"], story["version"]
    quality.gate(q, sid, v)
    chapters = story["chapters"]
    if [c["ordinal"] for c in chapters] != list(range(1, count(story["duration"]) + 1)):
        raise Fault("incomplete", "Thiếu chương.", 409)
    raw = quality.verified(q, story)
    text = unicodedata.normalize("NFC", "\n".join(line.rstrip() for line in raw.splitlines()).strip()) + "\n"
    folder = DATA / "workspace" / sid
    if stage == "P12":
        content = text.encode()
        kind, next_stage = "normalized.txt", "P13"
    else:
        normalized = checked_file(q, sid, v, "normalized.txt")
        if normalized != text.encode():
            raise Fault("checksum", "Sai phiên bản chuẩn hóa.", 409)
        report = quality.view(q, sid, v)["report"]
        attempts = [dict(row) for row in q("""SELECT task,retry_index,input_tokens,output_tokens,elapsed_ms,status
                       FROM usage WHERE story_id=? ORDER BY id""", sid)]
        meta = dict(story_id=sid, title=story["title"], genre=story["genre"], version=v,
                    mode="LOCAL", simulation=False, model=DEFAULT_LOCAL_MODEL, chapters=len(chapters),
                    units=len(text.split()), sha256=digest(text), source_sha256=digest(raw),
                    score=report["total"], reviewer_score=sum(report["reviewer_scores"].values()),
                    cost=story["cost"], attempts=attempts)
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("full_script.txt", normalized)
            archive.writestr("full_script.json", json.dumps(dict(chapters=chapters, full_script=text), ensure_ascii=False))
            archive.writestr("metadata.json", json.dumps(meta, ensure_ascii=False, indent=2))
        content, kind, next_stage = output.getvalue(), "script.zip", "COMPLETED"
    aid = uuid4().hex
    path = folder / (aid + "-" + kind)
    q.write_new(path, content)
    q("INSERT INTO artifacts VALUES(?,?,?,?,?,?,?,?)", aid, sid, kind, v, str(path.relative_to(DATA)),
      sha256(content).hexdigest(), "[]", time())
    q("UPDATE jobs SET stage=?,status=?,progress=?,updated_at=? WHERE id=?", next_stage,
      "COMPLETED" if stage == "P13" else "WAITING_APPROVAL", 100 if stage == "P13" else 98, time(), story["job_id"])


def checked_file(q, sid, version, kind):
    row = q("SELECT path,sha256 FROM artifacts WHERE story_id=? AND version=? AND kind=?", sid, version, kind).first()
    if row:
        path = (DATA / row["path"]).resolve()
        if path.is_relative_to(DATA) and path.is_file():
            content = path.read_bytes()
            if sha256(content).hexdigest() == row["sha256"]:
                return content
    raise Fault("checksum", "Thiếu tệp hoặc checksum sai.", 409)


def advance(sid, cursor):
    def guard(q):
        current = status(q, sid)
        if current["cursor"] != cursor or current["stage"] in ("COMPLETED", "BLOCKED"):
            raise Fault("version", "Checkpoint hết hiệu lực.", 409)
        return current["stage"]

    with transaction() as q:
        stage = guard(q)
        story = storage.get_story(q, sid)
        cfg = q("SELECT config_snapshot FROM jobs WHERE id=?", story["job_id"]).first()["config_snapshot"]
        pinned = json.loads(cfg)
        if pinned.get("model") != DEFAULT_LOCAL_MODEL or pinned.get("model_digest") != LOCAL_DIGESTS[DEFAULT_LOCAL_MODEL]:
            raise Fault("checkpoint", "Model của checkpoint đã thay đổi.", 409)
        v = story["version"]
        report = quality.view(q, sid, v)["report"]
        prompts = catalog.history(q, sid)
    executor = LocalExecution(provider(), story["duration"])
    try:
        records, parents = queue.checkpoint(story["job_id"], all_steps=True)
        if any(item.get("mode") != "LOCAL" or item.get("simulation") is not False
               or item.get("stage") != name for name, item in records.items()):
            raise Fault("checkpoint", "Sai nguồn hoặc thứ tự checkpoint.", 409)
        if v and list(records) != pipeline.stages(story["duration"]):
            raise Fault("checkpoint", "Thiếu checkpoint.", 409)
        if stage in ("P12", "P13"):
            with transaction(True) as q:
                guard(q)
                final_step(q, story, stage)
                return status(q, sid)
        if v:
            result = live_review.evaluate(story, report, stage, pipeline.unpack(records), prompts, executor)
        else:
            task = dict(stage=stage, story_id=sid, job_id=story["job_id"], config_snapshot=cfg, unit_index=len(records))
            result = pipeline.execute(task, records, executor)
        with transaction(True) as q:
            guard(q)
            record(q, sid, stage, executor, True)
            if v:
                live_review.commit(q, story, stage, result)
            else:
                storage.save_step(q, task, result, parents)
            return status(q, sid)
    except Exception as exc:
        if executor.attempts:
            with transaction(True) as q:
                record(q, sid, stage, executor, False)
        if isinstance(exc, (ValueError, OSError, IndexError, KeyError, StopIteration)):
            raise Fault("checkpoint", "Kiểm tra checkpoint, schema và dàn ý.", 409) from None
        raise
