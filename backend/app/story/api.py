import os
from hashlib import sha256
from typing import Literal

from fastapi import APIRouter, Header, Response
from pydantic import Field
from ..db import DATA, transaction
from ..ai.contracts import Fault, Input
from .. import queue
from . import catalog, storage, quality

router = APIRouter()


@router.get("/story-settings")
def settings():
    with transaction(True) as q:
        return catalog.settings(q)


@router.post("/story-catalog")
def update(entry: catalog.Entry):
    with transaction(True) as q:
        catalog.init(q)
        q(
            """INSERT INTO catalog VALUES(?,?,?,?) ON CONFLICT(kind,name)
            DO UPDATE SET weight=excluded.weight,locked=excluded.locked""",
            entry.kind,
            entry.name,
            entry.weight,
            entry.locked,
        )
    return {"saved": True}


@router.post("/story-prompts")
def revise(data: catalog.Template):
    with transaction(True) as q:
        catalog.revise(q, data)
    return {"version": data.expected_version + 1}


@router.post("/story-batches", status_code=202)
def create(
    data: catalog.StoryBatch,
    idempotency_key: str = Header(min_length=1, max_length=128),
):
    bid = queue.submit(data, idempotency_key)
    with transaction() as q:
        ids = [
            r["story_id"]
            for r in q(
                "SELECT story_id FROM jobs WHERE batch_id=? ORDER BY created_at", bid
            )
        ]
    return {"batch_id": bid, "story_ids": ids, "simulation": True}


@router.get("/stories")
def library(limit: int | None = None, offset: int = 0):
    sql = """SELECT s.id,s.title,s.script_version AS version,j.id job_id,j.status,
              j.progress,j.stage,json_extract(s.genre_json,'$.genre') genre,
              json_extract(s.genre_json,'$.trope') trope,json_extract(j.config_snapshot,'$.duration') duration
              FROM stories s JOIN jobs j ON j.story_id=s.id
              WHERE json_extract(j.config_snapshot,'$.engine')='story_mock' ORDER BY j.created_at DESC"""
    with transaction() as q:
        if limit is not None:
            return [dict(r) for r in q(sql + " LIMIT ? OFFSET ?", max(1, min(200, limit)), max(0, offset))]
        return [dict(r) for r in q(sql)]


@router.get("/stories/{sid}")
def story(sid: str):
    with transaction() as q:
        result = storage.get_story(q, sid)
        result["quality"] = quality.view(q, sid, result["version"])
        result["prompts"] = catalog.history(q, sid)
        result["versions"] = [
            dict(r)
            for r in q(
                "SELECT version,created_at FROM script_versions WHERE story_id=? ORDER BY version DESC",
                sid,
            )
        ]
    try:
        checkpoints, _ = queue.checkpoint(result["job_id"], all_steps=True)
    except (ValueError, OSError):
        raise Fault(
            "checkpoint", "Không thể xác minh checkpoint của truyện.", 409
        ) from None
    result["artifacts"] = {
        k: v["data"]
        for k, v in checkpoints.items()
        if k in ("P01", "P02", "P04", "P05")
    }
    result["prompt_history"] = [
        dict(v["prompt"], stage=k) for k, v in checkpoints.items() if v.get("prompt")
    ]
    return result


class Edit(Input):
    text: str = Field(min_length=1, max_length=50000)
    expected_version: int = Field(ge=1)


@router.put("/chapters/{cid}")
def change(cid: str, data: Edit):
    with transaction(True) as q:
        return {"version": storage.edit(q, cid, data.text, data.expected_version)}


class Approval(Input):
    script_version: int = Field(ge=1)


class ReviewRequest(Approval):
    rewrite: bool = False


@router.post("/stories/{sid}/quality")
def review(sid: str, data: ReviewRequest):
    return quality.run(sid, data.script_version, data.rewrite)


@router.post("/stories/{sid}/approve")
def approve(sid: str, data: Approval):
    with transaction() as q:
        story = quality.current(q, sid, data.script_version, allow_live=True)
        if story["mode"] == "LOCAL":
            raise Fault("approval_gate", "Duyệt bản đọc tại Xưởng Local.", 409)
        initial = (
            story["simulation"]
            and data.script_version == 1
            and not story["stale_from"]
            and quality.view(q, sid, 1)["stage"] == "UNCHECKED"
        )
    if initial:
        quality.run(sid, 1)
    with transaction(True) as q:
        quality.gate(q, sid, data.script_version)
        result = q(
            """UPDATE stories SET approved_script_id=(SELECT id FROM artifacts
            WHERE story_id=? AND version=? AND kind='full_script.json')
            WHERE id=? AND script_version=? RETURNING approved_script_id""",
            sid,
            data.script_version,
            sid,
            data.script_version,
        ).first()
        if not result or not result["approved_script_id"]:
            raise Fault("version", "Phiên bản kịch bản không còn hiện hành.", 409)
    return {"approved": True}


@router.get("/stories/{sid}/export/{file}")
def export(
    sid: str,
    file: Literal["full_script.txt", "full_script.json", "manifest.json"],
    version: int,
):
    with transaction() as q:
        row = q(
            "SELECT path,sha256 FROM artifacts WHERE story_id=? AND kind=? AND version=?",
            sid,
            file,
            version,
        ).first()
    if not row:
        raise Fault("missing", "Không có bản xuất này.", 404)
    path = (DATA / row["path"]).resolve()
    if not path.is_relative_to(DATA) or not path.is_file():
        raise Fault("missing", "Tệp không còn khả dụng.", 409)
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != row["sha256"]:
        raise Fault("checksum", "Tệp đã thay đổi.", 409)
    return Response(
        content=raw,
        media_type="text/plain" if file.endswith(".txt") else "application/json",
        headers={"Content-Disposition": f'attachment; filename="{file}"'},
    )


# Private opt-in surface. Shared StoryBatch and ReviewRequest stay MOCK-only.
if os.environ.get("ASF_STORY_LIVE") == "1":
    from .live import router as live_router

    router.include_router(live_router)
