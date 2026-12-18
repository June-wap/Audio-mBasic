"""SCRIPT ONLY. One explicit, version-fenced checkpoint per advance."""
import json
import os
import unicodedata
from hashlib import sha256
from time import time
from threading import Lock
from uuid import uuid4

from .. import queue
from ..ai import hybrid as policy
from ..ai.contracts import Fault
from ..ai.local_llm import DEFAULT_LOCAL_MODEL, LOCAL_DIGESTS, LocalOpenAIProvider
from ..core.gpu_coordinator import get_gpu_coordinator
from ..db import DATA, transaction
from . import catalog, live_review, pipeline, quality, script_export, storage
from .context import count
from . import evidence, gates, route
from .similarity import digest


def provider(*, num_ctx=12288):
    endpoint = os.environ.get("ASF_SCRIPT_OLLAMA_URL", "http://127.0.0.1:11434")
    return LocalOpenAIProvider(base_url=endpoint + "/v1", ollama_root_url=endpoint,
                               gpu_coordinator=get_gpu_coordinator(), timeout=300, num_ctx=num_ctx)


def create(key, genre="Tự động", **settings):
    return submit(key, genre, **settings)[0]


def submit(key, genre="Tự động", *, duration=30, mode="LOCAL", strategy="manual",
           quantity=1, run_at=0, account_tasks=(), account_cap=0, account_model="", hybrid=None, writing_contract=None, manual_plan=None,
           local_review_model=None, studio=None):
    if duration not in (30, 45, 60) or quantity not in (1, 5, 10, 20):
        raise Fault("config", "Thời lượng hoặc số lượng không hợp lệ.")
    if mode not in ("LOCAL", "ACCOUNT", "HYBRID") or strategy not in ("manual", "semi", "auto"):
        raise Fault("mode", "Sai cấu hình sản xuất.")
    if hybrid is not None:
        if (mode != "HYBRID" or quantity != 1 or not hybrid.get("profile_id")
                or not hybrid.get("gemini_model") or hybrid.get("preset") not in policy.PRESETS
                or hybrid.get("production_mode") not in policy.MODES):
            raise Fault("route", "Cấu hình Hybrid không hợp lệ.", 409)
        if hybrid["preset"] == "GPT_GEMINI_FREE" and (
                not account_cap or not account_model or not route.account_ready()):
            raise Fault("account_blocked", "Chưa xác minh hạn mức trong gói.", 403)
    elif (mode == "HYBRID") != bool(account_tasks) or set(account_tasks) - {f"P{i:02}" for i in range(1, 12)}:
        raise Fault("route", "Chọn tác vụ ACCOUNT cụ thể cho HYBRID.")
    if hybrid is None and mode != "LOCAL" and (not account_cap or not account_model or quantity != 1 or not route.account_ready()):
        raise Fault("account_blocked", "Chưa xác minh hạn mức trong gói. Không gửi yêu cầu.", 403)
    if mode == "LOCAL" and (account_cap or account_model):
        raise Fault("route", "LOCAL không dùng thông tin tài khoản.")
    config = dict(engine="story_" + mode.lower(), genre=genre, duration=duration, model=DEFAULT_LOCAL_MODEL,
                  model_digest=LOCAL_DIGESTS[DEFAULT_LOCAL_MODEL], strategy=strategy, quantity=quantity,
                  run_at=run_at, account_tasks=sorted(set(account_tasks)), account_cap=account_cap,
                  account_model=account_model)
    if studio:
        if mode != "LOCAL" or hybrid:
            raise Fault("offline", "Chỉ hỗ trợ tác vụ local.", 403)
        config["studio"] = studio
        config["model"] = studio["llm"]["active_model"]
        config["model_digest"] = LOCAL_DIGESTS[config["model"]]
    if hybrid:
        writing_contract = hybrid.get("writing_contract")
        for k in ("preset", "production_mode", "profile_id", "gemini_model", "gemini_request_cap", "manual_plan"):
            config[k] = hybrid.get(k)
    if manual_plan is not None:
        if mode != "LOCAL" or quantity != 1 or not writing_contract:
            raise Fault("plan", "Chỉ nhập kế hoạch Local cho một truyện có hợp đồng sáng tác.", 409)
        from .production import ManualPlan
        config["manual_plan"] = ManualPlan.model_validate(manual_plan).check(duration, writing_contract)
    if local_review_model is not None:
        if mode != "LOCAL" or (manual_plan is None and not studio) or local_review_model not in LOCAL_DIGESTS:
            raise Fault("route", "Model kiểm duyệt phụ không được phép.", 409)
        config["local_review_model"] = local_review_model
        config["local_review_digest"] = LOCAL_DIGESTS[local_review_model]
    if writing_contract:
        config["writing_contract"] = writing_contract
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
        if hybrid and q("SELECT 1 FROM batches WHERE json_extract(config_json,'$.profile_id')=?",
                        config["profile_id"]).first():
            raise Fault("approval", "Lượt phê duyệt này đã dùng cho một truyện.", 409)
        bid = uuid4().hex
        q("INSERT INTO batches VALUES(?,?,?,?,?)", bid, key, json.dumps(config), 0, time())
        batch = catalog.StoryBatch(duration=duration, genre=genre)
        common = catalog.settings(q)
        result = []
        for n in range(quantity):
            sid = uuid4().hex
            q("INSERT INTO stories(id,title,genre_json) VALUES(?,?,?)", sid, mode + " · " + sid[:8], "{}")
            snapshot = json.loads(catalog.pin(q, batch, n, sid, common, writing_contract=writing_contract)
                                  if writing_contract else catalog.pin(q, batch, n, sid, common))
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
    cfg = json.loads(q("SELECT config_snapshot FROM jobs WHERE id=?", story["job_id"]).first()["config_snapshot"])
    extra = policy.details(q, sid, cfg, stage, report) if cfg.get("preset") else dict(model=cfg["model"])
    if cfg.get("local_review_model") and stage.split("-")[0] in ("P08", "P10"):
        extra["model"] = cfg["local_review_model"]
    if cfg.get("writing_contract") or cfg.get("preset"):
        extra["rewrite_history"] = qc["history"]
    if cfg.get("writing_contract"):
        extra["writing_contract"] = cfg["writing_contract"]
    issues = report.get("issues", [])
    if cfg.get("writing_contract"):
        issues = [evidence.instruction(i, cfg["writing_contract"], count(story["duration"])) for i in issues]
    return dict(story_id=sid, title=story["title"], mode=story["mode"], simulation=False,
                duration=story["duration"], target_chapters=count(story["duration"]), genre=story["genre"],
                strategy=control["strategy"], queue_state=control["state"], error=control["error"],
                run_at=control["run_at"], progress=story["progress"], issues=issues,
                stage=stage, cursor=cursor, preview=preview, version=v, cost=story["cost"], quality=qc["stage"],
                score=report.get("total"), chapters=len(story["chapters"]), **extra)


def record(q, sid, stage, executor, success, *, rejection=None):
    attempts = getattr(executor, "attributed", None)
    if attempts is None:
        attempts = [(executor.source, executor.model, a) for a in executor.attempts]
    for source, model, (_, retry, inp, out, seconds, reason) in attempts:
        state = ("ok" if success else rejection or "invalid") if reason == "stop" else reason
        if state == "ok" and source == "local_llm" and hasattr(executor, "switch_reason"):
            state = ("LOCAL_DRAFT" if stage.startswith("P06-") else "ok") + ":" + executor.switch_reason
        if state.startswith("ok") and getattr(executor, "needs_rewrite", False):
            label = "WAITING_GEMINI_REWRITE" if getattr(executor, "mode", "") == "HYBRID" else "NEEDS_REVIEW"
            state = label + state[2:]
        q("""INSERT INTO usage(story_id,attempt_id,provider,model,task,input_tokens,output_tokens,
             cost_microusd,status,created_at,elapsed_ms,retry_index)
             VALUES(?,?,?,?,?,?,?,0,?,?,?,?)""", sid, uuid4().hex, source, model,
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
        if current["queue_state"] in ("PAUSED", "CANCELLED", "RUNNING"):
            raise Fault("queue", "Tác vụ chưa sẵn sàng duyệt.", 409)
        if current["stage"] != "WAITING_APPROVAL" or current["cursor"] != cursor:
            raise Fault("approval_gate", "Bản đọc thử đã thay đổi.", 409)
        v = current["version"]
        q("""UPDATE stories SET approved_script_id=(SELECT id FROM artifacts
             WHERE story_id=? AND version=? AND kind='full_script.json')
             WHERE id=? AND script_version=?""", sid, v, sid, v)
        require_approval(q, sid, v)
        if current.get("preset") or current["mode"] == "LOCAL":
            q("""UPDATE script_queue SET state='QUEUED', run_at=0, updated=?
                 WHERE story_id=? AND strategy!='manual' AND state='WAITING_APPROVAL'""", time(), sid)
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
            model=status(q, sid)["model"],
            normalized_bytes=normalized,
        )
        content, kind, next_stage = pkg.zip_bytes, "script.zip", "COMPLETED"
    aid = uuid4().hex
    path = folder / (aid + "-" + kind)
    q.write_new(path, content)
    q("INSERT INTO artifacts VALUES(?,?,?,?,?,?,?,?)", aid, sid, kind, v, str(path.relative_to(DATA)),
      sha256(content).hexdigest(), "[]", time())
    if stage == "P13":
        q("UPDATE script_queue SET state='COMPLETED',updated=? WHERE story_id=? AND state='IDLE' AND strategy='manual'", time(), sid)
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


# The local server runs a single process. Keep submissions for the same story
# out of the provider while a worker or another UI tab is advancing it.
_active = set()
_active_lock = Lock()


def advance(sid, cursor, *, owner=None):
    with _active_lock:
        if sid in _active:
            raise Fault("busy", "Đang xử lý truyện này.", 409)
        _active.add(sid)
    try:
        return _advance(sid, cursor, owner=owner)
    finally:
        with _active_lock:
            _active.remove(sid)


def _advance(sid, cursor, *, owner=None):
    def guard(q):
        from ..script_queue import check_owner
        check_owner(q, sid, owner)
        current = status(q, sid)
        if (current["queue_state"] in ("PAUSED", "CANCELLED") or
                (current["queue_state"] in policy.WAIT and current["run_at"] > time())):
            raise Fault("cooldown", "Chưa đến thời điểm tiếp tục.", 409)
        if current["cursor"] != cursor or current["stage"] in ("COMPLETED", "BLOCKED", "WAITING_APPROVAL"):
            raise Fault("version", "Checkpoint hết hiệu lực.", 409)
        return current["stage"]

    with transaction() as q:
        stage = guard(q)
        story = storage.get_story(q, sid)
        cfg = q("SELECT config_snapshot FROM jobs WHERE id=?", story["job_id"]).first()["config_snapshot"]
        pinned = json.loads(cfg)
        if pinned.get("model") not in LOCAL_DIGESTS or pinned.get("model_digest") != LOCAL_DIGESTS[pinned["model"]]:
            raise Fault("checkpoint", "Model của checkpoint đã thay đổi.", 409)
        v = story["version"]
        report = quality.view(q, sid, v)["report"]
        prompts = catalog.history(q, sid)
    factory = provider
    if pinned.get("studio"):
        settings = pinned["studio"]["llm"]
        def factory(*, num_ctx=12288):
            return LocalOpenAIProvider(base_url=settings["base_url"], ollama_root_url=settings["ollama_root_url"],
                                       timeout=settings["timeout"], num_ctx=num_ctx,
                                       gpu_coordinator=get_gpu_coordinator())
    executor = route.ScriptExecution(sid, pinned, factory)
    patch_recheck = (report or {}).get("patch_recheck") if not v and stage.startswith("P08-") else None
    if patch_recheck:
        executor.patch_recheck = patch_recheck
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
        gated = bool(pinned.get("preset") or pinned.get("writing_contract"))
        if gated and not v and stage.startswith("P10-"):
            result = gates.revise(pipeline.unpack(records), stage[4:], report, prompts["P10"], executor)
        elif v:
            result = live_review.evaluate(story, report, stage, pipeline.unpack(records), prompts, executor)
        else:
            task = dict(stage=stage, story_id=sid, job_id=story["job_id"], config_snapshot=cfg, unit_index=len(records))
            result = pipeline.execute(task, records, executor)
        adjudicated = None
        if gated and not v and stage.startswith("P08-"):
            unpacked = pipeline.unpack(records)
            issues, needs_rewrite = gates.chapter(unpacked, stage[4:], result["data"], pinned.get("writing_contract"))
            if needs_rewrite and executor.mode in ("LOCAL", "HYBRID"):
                issues, needs_rewrite = gates.adjudicate_findings(
                    unpacked, stage[4:], issues, pinned.get("writing_contract"), executor, result["data"]
                )
            adjudicated = (issues, needs_rewrite)
        with transaction(True) as q:
            guard(q)
            if adjudicated is not None:
                issues, executor.needs_rewrite = adjudicated
                if patch_recheck:
                    if remaining := reported_patch_target(patch_recheck, issues):
                        executor.needs_rewrite = True
                        previous = patch_recheck["finding"]["severity"]
                        severity = max((remaining["severity"], previous), key=evidence.PRIORITY.__getitem__)
                        remaining.update(severity=severity, unverified=True,
                                         verification_status="UNVERIFIED",
                                         verification_reason="patch_target_still_reported")
                    finish_patch_revalidation(q, sid, patch_recheck, issues, not executor.needs_rewrite)
            echo = False
            if gated and not v and stage.startswith("P10-"):
                original = records["P06-" + stage[4:]]["data"]["text"]
                echo = gates.rewrite_echo(original, result[0]["text"], report["issues"])
            record(q, sid, stage, executor, not echo, rejection="p10_echo" if echo else None)
            if pinned.get("preset") and owner is None:
                q("""UPDATE script_queue SET state=CASE WHEN strategy='manual' THEN 'IDLE' ELSE 'QUEUED' END,
                     error=NULL, run_at=0, updated=? WHERE story_id=?""", time(), sid)
            if v:
                live_review.commit(q, story, stage, result)
            elif gated and stage.startswith("P10-"):
                replace_draft(q, story, stage[4:], records, parents, result, report, echo=echo)
            elif getattr(executor, "needs_rewrite", False):
                reject_draft(q, story, stage[4:], issues)
            else:
                if gated and stage.startswith("P08-") and report:
                    if not patch_recheck:
                        q("""UPDATE rewrites SET details=json_set(details,'$.after_issues',json(?))
                             WHERE story_id=? AND round=(SELECT MAX(round) FROM rewrites WHERE story_id=?)""",
                          json.dumps(issues), sid, sid)
                    q("UPDATE quality_reports SET report=? WHERE story_id=? AND version=0",
                      json.dumps({"issues": []}), sid)
                storage.save_step(q, task, result, parents)
            return status(q, sid)
    except Exception as exc:
        local_patch_attempted = (stage.startswith("P10-") and not v and
                                 executor.mode == "LOCAL" and bool(executor.attempts))
        if local_patch_attempted and not (isinstance(exc, Fault) and exc.code == "rewrite_anchor"):
            outcome = exc.code if isinstance(exc, Fault) else "rewrite_patch_error"
            with transaction(True) as q:
                guard(q)
                record(q, sid, stage, executor, False, rejection=outcome)
                reject_revision(q, story, stage[4:], report, outcome)
                if isinstance(exc, Fault):
                    return status(q, sid)
            raise
        if isinstance(exc, Fault) and exc.code == "rewrite_anchor":
            with transaction(True) as q:
                guard(q)
                report.update(nonce=uuid4().hex, rewrite_outcome=exc.code)
                q("UPDATE quality_reports SET report=? WHERE story_id=? AND version=0", json.dumps(report), sid)
                q("UPDATE jobs SET stage='BLOCKED',updated_at=? WHERE id=?", time(), story["job_id"])
                return status(q, sid)
        if (pinned.get("preset") and isinstance(exc, Fault)
                and exc.code in policy.QUOTA | {"waiting_review", "account_request_cap", "request_cap"}):
            with transaction(True) as q:
                guard(q)
                record(q, sid, stage, executor, False)
                state = "WAITING_GEMINI_REWRITE" if stage.startswith("P10-") else "WAITING_QUOTA"
                old = q("SELECT error FROM script_queue WHERE story_id=?", sid).first()["error"] or ""
                retries = int(old[-1]) + 1 if old.startswith("quota_retry_") else 1
                if exc.code not in policy.QUOTA or retries > 3:
                    state = "WAITING_REVIEW"
                due = time() + max(60, exc.delay or 900) if state in policy.WAIT else 0
                code = "quota_retry_" + str(retries) if state in policy.WAIT else exc.code
                q("""UPDATE script_queue SET state=?,owner=NULL,lease_until=NULL,error=?,run_at=?,updated=?
                     WHERE story_id=?""", state, code, due, time(), sid)
                return status(q, sid)
        if executor.attempts:
            with transaction(True) as q:
                record(q, sid, stage, executor, False)
        if isinstance(exc, (ValueError, OSError, IndexError, KeyError, StopIteration)):
            raise Fault("checkpoint", "Kiểm tra checkpoint, schema và dàn ý.", 409) from None
        raise


def reject_draft(q, story, number, issues):
    sid = story["id"]
    rounds = len(quality.view(q, sid, 0)["history"])
    unresolved = any(i["severity"] in ("critical", "high") and i.get("unverified") for i in issues)
    stage = "P10-" + number if rounds < 2 and not unresolved else "BLOCKED"
    report = dict(chapter=int(number), issues=issues, nonce=uuid4().hex)
    q("INSERT OR REPLACE INTO quality_reports VALUES(?,?,?,?)", sid, 0, json.dumps(report), time())
    q("INSERT OR REPLACE INTO quality_runs VALUES(?,?,?,0,?)", sid, 0, "NEEDS_REVIEW", rounds)
    q("UPDATE jobs SET stage=?,updated_at=? WHERE id=?", stage, time(), story["job_id"])


def reported_patch_target(recheck, issues):
    from .similarity import canonical

    target = recheck["finding"]
    quote = canonical(target["evidence"])
    if not quote:
        return None
    return next((
        item for item in issues
        if item.get("rule_id") == target.get("rule_id") and item["type"] == target["type"]
        and item.get("verification_status") not in ("FALSE_POSITIVE", "NOT_APPLICABLE", "DUPLICATE")
        and canonical(item["evidence"]) == quote
    ), None)


def finish_patch_revalidation(q, sid, recheck, issues, passed):
    row = q("SELECT details FROM rewrites WHERE story_id=? AND round=?", sid, recheck["round"]).first()
    if not row:
        raise Fault("checkpoint", "Thiếu lịch sử bản vá cần kiểm tra lại.", 409)
    details = json.loads(row["details"])
    if details.get("outcome") != "pending_revalidation":
        raise Fault("checkpoint", "Bản vá không còn chờ kiểm tra lại.", 409)
    details.update(outcome="verified" if passed else "rejected_revalidation", after_issues=issues)
    q("UPDATE rewrites SET details=? WHERE story_id=? AND round=?", json.dumps(details), sid, recheck["round"])


def reject_revision(q, story, number, report, outcome, usage=None):
    sid = story["id"]
    rounds = len(quality.view(q, sid, 0)["history"])
    if rounds >= 2:
        raise Fault("limit", "Đã hết số vòng sửa.", 409)
    call = dict(usage) if usage else {}
    patch = call.pop("patch", None)
    details = dict(chapter=int(number), calls=[call] if call else [],
                   issues=report["issues"], outcome=outcome)
    if patch is not None:
        details["patch"] = patch
    q("INSERT INTO rewrites VALUES(?,?,?,?,?)", sid, rounds + 1, 0, 0, json.dumps(details))
    report.update(nonce=uuid4().hex, rewrite_outcome=outcome)
    q("UPDATE quality_reports SET report=? WHERE story_id=? AND version=0", json.dumps(report), sid)
    q("UPDATE quality_runs SET rounds=rounds+1 WHERE story_id=?", sid)
    next_stage = "P10-" + number if rounds == 0 else "BLOCKED"
    q("UPDATE jobs SET stage=?,updated_at=? WHERE id=?", next_stage, time(), story["job_id"])


def replace_draft(q, story, number, records, parents, result, report, *, echo=False):
    """Append immutable revision, then advance only the active checkpoint pointer."""
    sid, job = story["id"], story["job_id"]
    rounds = len(quality.view(q, sid, 0)["history"])
    stage = "P06-" + number
    if rounds >= 2 or list(records)[-1] != stage:
        raise Fault("limit", "Không được sửa chương này.", 409)
    chapter, usage = result
    if echo:
        reject_revision(q, story, number, report, "p10_echo", usage)
        return
    usage = dict(usage)
    patch = usage.pop("patch", None)
    details = dict(chapter=int(number), calls=[usage], issues=report["issues"])
    if patch is not None:
        active = q("SELECT text,artifact_id FROM chapters WHERE story_id=? AND ordinal=?", sid, int(number)).first()
        step = q("SELECT output_artifact_id FROM steps WHERE job_id=? AND stage=?", job, stage).first()
        if (not active or not step or active["artifact_id"] != parents[-1] or
                step["output_artifact_id"] != parents[-1] or digest(active["text"]) != patch["original_chapter_hash"]):
            raise Fault("rewrite_patch", "Bản nháp đã thay đổi trước khi lưu bản vá.", 409)
        target = next((item for item in report["issues"] if item.get("id") == patch["finding_id"]), None)
        if target is None or target.get("verification_status") != "VERIFIED" or target.get("unverified"):
            raise Fault("rewrite_patch", "Finding đích không còn được xác minh.", 409)
        details.update(outcome="pending_revalidation", patch=patch)
        report.update(nonce=uuid4().hex, patch_recheck=dict(
            round=rounds + 1, finding_id=patch["finding_id"], finding=target,
            expected_correction=patch["expected_correction"],
            preservation_constraints=patch["preservation_constraints"],
        ))
        q("UPDATE quality_reports SET report=? WHERE story_id=? AND version=0", json.dumps(report), sid)
    aid = uuid4().hex
    output = dict(records[stage], data=chapter, usage=usage, revision=rounds + 1)
    path = DATA / "workspace" / sid / (aid + ".json")
    raw = json.dumps(output, ensure_ascii=False)
    q.write_new(path, raw.encode())
    q("INSERT INTO artifacts VALUES(?,?,?,?,?,?,?,?)", aid, sid, stage, rounds + 2,
      str(path.relative_to(DATA)), digest(raw), json.dumps(parents), time())
    q("UPDATE steps SET output_artifact_id=? WHERE job_id=? AND stage=?", aid, job, stage)
    q("UPDATE chapters SET text=?,artifact_id=? WHERE story_id=? AND ordinal=?",
      chapter["text"], aid, sid, int(number))
    q("INSERT INTO rewrites VALUES(?,?,?,?,?)", sid, rounds + 1, 0, 0,
      json.dumps(dict(details, artifact=aid)))
    q("UPDATE quality_runs SET rounds=rounds+1 WHERE story_id=?", sid)
    q("UPDATE jobs SET stage=?,updated_at=? WHERE id=?", "P08-" + number, time(), job)
