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
from . import catalog, live_review, pipeline, quality, script_export, storage
from .context import count
from . import route
from .similarity import digest


def provider():
    return LocalOpenAIProvider(gpu_coordinator=get_gpu_coordinator(), timeout=300, num_ctx=12288)


def create(key, genre="Tự động", **settings):
    return submit(key, genre, **settings)[0]


def submit(key, genre="Tự động", *, duration=30, mode="LOCAL", strategy="manual",
           quantity=1, run_at=0, account_tasks=(), account_cap=0, account_model=""):
    if duration not in (30, 45, 60) or quantity not in (1, 5, 10, 20):
        raise Fault("config", "Thời lượng hoặc số lượng không hợp lệ.")
    if mode not in ("LOCAL", "ACCOUNT", "HYBRID") or strategy not in ("manual", "semi", "auto"):
        raise Fault("mode", "Sai cấu hình sản xuất.")
    if (mode == "HYBRID") != bool(account_tasks) or set(account_tasks) - {f"P{i:02}" for i in range(1, 12)}:
        raise Fault("route", "Chọn tác vụ ACCOUNT cụ thể cho HYBRID.")
    if mode != "LOCAL" and (not account_cap or not account_model or quantity != 1 or not route.account_ready()):
        raise Fault("account_blocked", "Chưa xác minh hạn mức trong gói. Không gửi yêu cầu.", 403)
    if mode == "LOCAL" and (account_cap or account_model):
        raise Fault("route", "LOCAL không dùng thông tin tài khoản.")
    config = dict(engine="story_" + mode.lower(), genre=genre, duration=duration, model=DEFAULT_LOCAL_MODEL,
                  model_digest=LOCAL_DIGESTS[DEFAULT_LOCAL_MODEL], strategy=strategy, quantity=quantity,
                  run_at=run_at, account_tasks=sorted(set(account_tasks)), account_cap=account_cap,
                  account_model=account_model)
    with transaction(True) as q:
        old = q("SELECT id,config_json FROM batches WHERE request_key=?", key).first()
        if old:
            original = json.loads(old["config_json"])
            if original != config and not (
                set(original) == {"engine","genre","duration","model","model_digest"}
                and all(config[k] == val for k,val in original.items())
                and quantity == 1 and strategy == "manual" and not run_at
            ):
                raise Fault("conflict", "Mã tạo truyện đã dùng.", 409)
            return [status(q, row["story_id"]) for row in q(
                "SELECT story_id FROM jobs WHERE batch_id=? ORDER BY rowid", old["id"])]
        bid = uuid4().hex
        q("INSERT INTO batches VALUES(?,?,?,?,?)", bid, key, json.dumps(config), 0, time())
        batch = catalog.StoryBatch(duration=duration, genre=genre)
        common = catalog.settings(q)
        result = []
        for n in range(quantity):
            sid = uuid4().hex
            q("INSERT INTO stories(id,title,genre_json) VALUES(?,?,?)", sid, mode + " · " + sid[:8], "{}")
            snapshot = json.loads(catalog.pin(q, batch, n, sid, common))
            snapshot.update({k:v for k,v in config.items() if k != "genre"}, outputs=["script"])
            q("""INSERT INTO jobs(id,batch_id,story_id,status,stage,config_snapshot,created_at,updated_at)
                 VALUES(?,?,?,'WAITING_APPROVAL','SELECTION',?,?,?)""",
              uuid4().hex, bid, sid, json.dumps(snapshot), time(), time())
            state = "QUEUED" if run_at or strategy != "manual" else "IDLE"
            q("INSERT INTO script_queue(story_id,strategy,state,run_at,updated) VALUES(?,?,?,?,?)",
              sid, strategy, state, run_at, time())
            result.append(status(q, sid))
        return result


def status(q, sid):
    story = storage.get_story(q, sid)
    if story["mode"] not in ("LOCAL", "HYBRID", "ACCOUNT"):
        raise Fault("mode", "Cần kịch bản LOCAL.", 409)
    control = q("SELECT * FROM script_queue WHERE story_id=?", sid).first()
    if not control:
        raise Fault("queue", "Thiếu trạng thái hàng đợi.", 409)
    v = story["version"]
    qc = quality.view(q, sid, v)
    report = qc["report"] or {}
    stage = story["stage"]
    preview = None
    if v:
        quality.verified(q, story)
        if story["status"] == "COMPLETED":
            stage = "COMPLETED"
        elif qc["stage"] == "READY":
            if stage == "P13" and not story["approved"]:
                stage = "WAITING_APPROVAL"
                preview = checked_file(q, sid, v, "normalized.txt").decode()
            elif stage != "P13":
                stage = "P12"
        else:
            stage = report.get("next", "CHECK")
    cursor = digest(json.dumps([sid, stage, v, report.get("nonce"), story["cost"]["calls"], digest(preview or "")]))
    return dict(story_id=sid, title=story["title"], mode=story["mode"], simulation=False,
                duration=story["duration"], target_chapters=count(story["duration"]), genre=story["genre"],
                strategy=control["strategy"], queue_state=control["state"], error=control["error"],
                run_at=control["run_at"], progress=story["progress"], issues=report.get("issues", []),
                stage=stage, cursor=cursor, preview=preview, version=v, cost=story["cost"], quality=qc["stage"],
                score=report.get("total"), chapters=len(story["chapters"]), model=DEFAULT_LOCAL_MODEL)


def record(q, sid, stage, executor, success):
    for _, retry, inp, out, seconds, reason in executor.attempts:
        state = ("ok" if success else "invalid") if reason == "stop" else reason
        q("""INSERT INTO usage(story_id,attempt_id,provider,model,task,input_tokens,output_tokens,
             cost_microusd,status,created_at,elapsed_ms,retry_index)
             VALUES(?,?,?,?,?,?,?,0,?,?,?,?)""", sid, uuid4().hex, executor.source, executor.model,
          stage, inp, out, state, time(), round(seconds * 1000), retry)


def require_approval(q, sid, version):
    quality.gate(q, sid, version)
    row = q("""SELECT a.id FROM stories s JOIN artifacts a ON s.approved_script_id=a.id
               WHERE s.id=? AND s.script_version=? AND a.story_id=s.id AND a.version=?
               AND a.kind='full_script.json'""", sid, version, version).first()
    if not row:
        raise Fault("approval_gate", "Chưa duyệt đúng phiên bản kịch bản.", 409)


def approve(sid, cursor):
    with transaction(True) as q:
        current = status(q, sid)
        if current["stage"] != "WAITING_APPROVAL" or current["cursor"] != cursor:
            raise Fault("approval_gate", "Bản đọc thử đã thay đổi.", 409)
        v = current["version"]
        q("""UPDATE stories SET approved_script_id=(SELECT id FROM artifacts
             WHERE story_id=? AND version=? AND kind='full_script.json')
             WHERE id=? AND script_version=?""", sid, v, sid, v)
        require_approval(q, sid, v)
        return status(q, sid)


def final_step(q, story, stage):
    sid, v = story["id"], story["version"]
    if stage == "P13":
        require_approval(q, sid, v)
    else:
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
        records, _ = queue.checkpoint(story["job_id"], all_steps=True)
        outline_obj = pipeline.unpack(records).get("P04")
        outline = outline_obj.model_dump() if hasattr(outline_obj, "model_dump") else (outline_obj or {})
        report = quality.view(q, sid, v)["report"]
        prompts = catalog.history(q, sid)
        pkg = script_export.build_b14_from_story(
            q,
            story,
            outline=outline,
            quality_report=report,
            prompts=prompts,
            model=DEFAULT_LOCAL_MODEL,
            normalized_bytes=normalized,
        )
        content, kind, next_stage = pkg.zip_bytes, "script.zip", "COMPLETED"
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


def advance(sid, cursor, *, owner=None):
    def guard(q):
        from ..script_queue import check_owner
        check_owner(q, sid, owner)
        current = status(q, sid)
        if current["cursor"] != cursor or current["stage"] in ("COMPLETED", "BLOCKED", "WAITING_APPROVAL"):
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
    executor = route.ScriptExecution(sid, pinned, provider)
    try:
        records, parents = queue.checkpoint(story["job_id"], all_steps=True)
        if any(item.get("mode") != story["mode"] or item.get("simulation") is not False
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
