"""Opt-in local Story API. Each advance executes at most one provider request."""

import json
from time import time
from uuid import uuid4
from fastapi import APIRouter, Header
from pydantic import Field
from .. import queue
from ..db import DATA, transaction
from ..ai.api import gateway
from ..ai.registry import micro
from ..ai.contracts import Input, Fault, Money
from . import catalog, pipeline, quality, storage, live_review
from .live_execution import Consent, Scope, LiveExecution
from .similarity import digest

router = APIRouter(prefix="/story-live")


class Create(Input):
    genre: str = Field(default="Tự động", min_length=1, max_length=80)
    trope: str = Field(default="Tự động", min_length=1, max_length=80)
    duration: int = Field(default=30, ge=30, le=60)
    budget_usd: Money = Field(gt=0)


class Advance(Input):
    cursor: str
    stage: str
    consent: Consent | None = None


@router.post("", status_code=202)
def create(data: Create, idempotency_key: str = Header(min_length=1, max_length=128)):
    cfg = data.model_dump_json()
    with transaction(True) as q:
        row = q(
            "SELECT b.config_json,j.story_id FROM batches b JOIN jobs j ON j.batch_id=b.id WHERE request_key=?",
            idempotency_key,
        ).first()
        if row:
            if row["config_json"] != cfg:
                raise Fault("conflict", "Mã yêu cầu đã dùng.", 409)
            return status(q, row["story_id"])
        sid, bid, jid = (uuid4().hex for _ in range(3))
        q(
            "INSERT INTO batches VALUES(?,?,?,?,?)",
            bid,
            idempotency_key,
            cfg,
            micro(data.budget_usd),
            time(),
        )
        q(
            "INSERT INTO stories(id,title,genre_json) VALUES(?,?,?)",
            sid,
            "LIVE · " + sid[:8],
            "{}",
        )
        snapshot = json.loads(
            catalog.pin(
                q, catalog.StoryBatch(**data.model_dump()), 0, sid, catalog.settings(q)
            )
        )
        snapshot.update(engine="story_live", outputs=[])
        q(
            """INSERT INTO jobs(id,batch_id,story_id,status,stage,config_snapshot,created_at,updated_at)
            VALUES(?,?,?,'WAITING_APPROVAL','SELECTION',?,?,?)""",
            jid,
            bid,
            sid,
            json.dumps(snapshot),
            time(),
            time(),
        )
        return status(q, sid)


def status(q, sid, *, committing=False):
    story = storage.get_story(q, sid)
    if story["simulation"] or story["status"] not in ("WAITING_APPROVAL", "COMPLETED"):
        raise Fault("mode", "Không có tác vụ LIVE đang chờ.", 409)
    version = story["version"]
    view = quality.view(q, sid, version)
    report = view["report"] or {}
    stage = story["stage"] if not version else report.get("next", "CHECK")
    if (
        not committing
        and stage.startswith("P10")
        and (
            len(view["history"]) >= 2
            or q(
                "SELECT COUNT(*) n FROM usage WHERE story_id=? AND task='P10'", sid
            ).first()["n"]
            >= 2
        )
    ):
        stage = "CHECK"
    if story["approved"]:
        stage = "APPROVED"
    sha = digest(quality.verified(q, story)) if version else None
    stamp = [sid, stage, version, sha, report.get("nonce"), story["cost"]["calls"]]
    return dict(
        story_id=sid,
        mode="LIVE",
        simulation=False,
        script_version=version,
        script_sha256=sha,
        stage=stage,
        cursor=digest(json.dumps(stamp)),
        cost=story["cost"],
        quality=view["stage"],
    )


@router.get("/{sid}")
def inspect(sid: str):
    with transaction() as q:
        return status(q, sid)


def save_step(q, task, output, parents):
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
    storage.save(q, task, output, aid)
    stages = pipeline.stages(json.loads(task["config_snapshot"])["duration"])
    done = index + 1 == len(stages)
    q(
        "UPDATE jobs SET status=?,stage=?,progress=?,updated_at=? WHERE id=?",
        "COMPLETED" if done else "WAITING_APPROVAL",
        "EXPORT" if done else stages[index + 1],
        100 * (index + 1) // len(stages),
        time(),
        job,
    )


@router.post("/{sid}/advance")
def advance(sid: str, request: Advance):
    def guard(q):
        current = status(q, sid)
        if request.cursor != current["cursor"] or request.stage != current["stage"]:
            raise Fault("version", "Lượt xác nhận đã hết hiệu lực.", 409)

    with transaction() as q:
        guard(q)
        story = storage.get_story(q, sid)
        cfg = q("SELECT config_snapshot FROM jobs WHERE id=?", story["job_id"]).first()[
            "config_snapshot"
        ]
        version = story["version"]
        report = quality.view(q, sid, version)["report"]
        prompts = catalog.history(q, sid)
        stage = request.stage
        if stage == "APPROVED":
            raise Fault("approved", "Kịch bản đã duyệt.", 409)
    paid = stage.startswith("P")
    if paid != bool(request.consent):
        raise Fault("consent", "Xác nhận chi phí riêng cho mỗi tác vụ P01–P11.", 403)
    executor = LiveExecution(gateway, Scope(sid, request.consent, guard))
    try:
        records, parents = queue.checkpoint(story["job_id"], all_steps=True)
        if version:
            result = live_review.evaluate(
                story, report, stage, pipeline.unpack(records), prompts, executor
            )
        else:
            task = dict(
                stage=stage,
                story_id=sid,
                job_id=story["job_id"],
                config_snapshot=cfg,
                unit_index=len(records),
            )
            result = pipeline.execute(task, records, executor)
    except (ValueError, OSError, IndexError, KeyError, StopIteration):
        raise Fault(
            "checkpoint", "Kiểm tra checkpoint, trạng thái và dàn ý LIVE.", 409
        ) from None
    with transaction(True) as q:
        current = status(q, sid, committing=True)
        # The reservation itself advances the usage counter. Fence by the original
        # version, checkpoint nonce, and the exact settled attempt.
        if paid:
            last = q(
                "SELECT attempt_id FROM usage WHERE story_id=? ORDER BY id DESC LIMIT 1",
                sid,
            ).first()
            attempt = result["calls"][-1] if version else result["usage"]
            if (
                not last
                or last["attempt_id"] != attempt["request_id"]
                or current["cost"]["calls"] != story["cost"]["calls"] + 1
                or current["stage"] != stage
                or current["script_version"] != version
                or (
                    version
                    and quality.view(q, sid, version)["report"]["nonce"]
                    != report["nonce"]
                )
            ):
                raise Fault("version", "Bỏ kết quả LIVE đã lỗi thời.", 409)
        else:
            guard(q)
        if version:
            live_review.commit(q, story, stage, result)
        else:
            save_step(q, task, result, parents)
        return status(q, sid)
