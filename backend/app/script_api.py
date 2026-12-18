"""Explicit script controls mounted behind the main application session guard."""

from fastapi import APIRouter, Response
from .ai.contracts import Fault
from .db import transaction
from .story import local

import json
import shutil
import time
from typing import Literal
from fastapi import Header
from pydantic import Field
from . import script_queue
from .ai.contracts import Input
from .audio import service
from .audio.listening import whisper_ready, inspect_pcm, recognize, differences
from .db import DATA, ROOT
from .local_api import LLM, Routing, TTS, describe_llm, tts_status
from .local_capacity import measure
from .story import genre_rules, production, storage, quality
from .tts.local_piper import project_piper


router = APIRouter()


@router.get("/scripts/{sid}/export")
def export(sid: str):
    with transaction() as q:
        state = local.status(q, sid)
        if state["stage"] != "COMPLETED":
            raise Fault("quality", "Chưa hoàn tất kiểm duyệt và xuất.", 409)
        local.require_approval(q, sid, state["version"])
        return Response(
            local.checked_file(q, sid, state["version"], "script.zip"),
            media_type="application/zip",
            headers={"Content-Disposition": 'attachment; filename="script.zip"'},
        )


class Order(Input):
    topic: str = Field(min_length=2, max_length=500)
    genre: str
    trope: str = ""
    duration: Literal[30, 45, 60] = 30
    quantity: Literal[1, 5, 10, 20] = 1
    strategy: Literal["manual", "semi"] = "semi"
    run_at: float = Field(default=0, ge=0, allow_inf_nan=False)
    preset: Literal["local", "saved", "manual_plan"] = "local"
    review_model: str | None = None
    plan: production.ManualPlan | None = None
    voice: str = Field(pattern=r"^[\w-]{1,100}$")


class Cursor(Input):
    cursor: str = Field(min_length=1, max_length=128)


@router.get("/studio/health")
def health():
    rules = genre_rules.catalog()
    llm = describe_llm(LLM.load())
    piper = tts_status()["piper"]
    with transaction() as q:
        db = q("SELECT version_num FROM alembic_version").first()["version_num"]
        pending = q(
            "SELECT count(*) AS n FROM script_queue WHERE state NOT IN ('COMPLETED','CANCELLED')"
        ).first()["n"]
    return dict(
        model=llm["active_model"],
        reviewers=[
            row["id"]
            for row in llm.get("models", [])
            if row["id"] != llm["active_model"]
        ],
        llm_error=llm["error"],
        genres=rules["genres"],
        tropes=rules["tropes"],
        voices=[v["id"] for v in piper["available_voices"]]
        if piper["installed"]
        else [],
        voice=piper["default_voice"],
        piper_error=piper["error"],
        db=db,
        pending=pending,
        disk_mb=shutil.disk_usage(DATA).free // 1048576,
        ffmpeg=bool(shutil.which("ffmpeg") and shutil.which("ffprobe")),
        whisper=whisper_ready(),
        capacity=measure(DATA, time.time()),
    )


@router.post("/studio/orders", status_code=201)
def order(body: Order, idempotency_key: str = Header(min_length=1, max_length=128)):
    if not body.topic.strip() or (body.strategy == "manual" and body.run_at):
        raise Fault("order", "Kiểm tra chủ đề và lịch chạy tự động.", 422)
    rules = genre_rules.catalog()
    if body.genre not in rules["genres"] or (
        body.trope and body.trope not in rules["tropes"]
    ):
        raise Fault("genre", "Thể loại hoặc mô típ không hợp lệ.", 422)
    routes = Routing.load() if body.preset == "saved" else Routing()
    stages = {
        r.stage: (r.execution_mode if body.preset == "saved" else "LOCAL_MODE")
        for r in routes.stages
    }
    if set(stages.values()) != {"LOCAL_MODE"}:
        raise Fault(
            "route",
            "Hồ sơ có bước MOCK hoặc tài khoản bị khóa. Chỉ chạy khi đủ 14 bước LOCAL.",
            409,
        )
    if (body.preset == "manual_plan") != bool(body.plan):
        raise Fault("plan", "Cần kế hoạch P01–P05 cho chế độ nhập tay.", 422)
    if body.preset == "saved" and body.voice != routes.stages[-1].model_hint:
        raise Fault("voice", "Chọn đúng giọng mặc định trong cấu hình đã lưu.", 409)
    llm = LLM.load()
    if shutil.disk_usage(DATA).free < 512 * 1024**2:
        raise Fault("disk", "Ổ đĩa còn dưới 512 MB.", 507)
    settings = production.Selection(
        genres=[body.genre],
        tropes=[body.trope] if body.trope else [],
        duration=body.duration,
    )
    contract = settings.contract()
    state = describe_llm(llm)
    if state["error"]:
        raise Fault("local_unavailable", state["error"], 503)
    if body.review_model and (
        body.review_model == llm.active_model
        or body.review_model not in {r["id"] for r in state.get("models", [])}
    ):
        raise Fault(
            "review_model",
            "Model duyệt phụ chưa được xác minh hoặc trùng model viết.",
            409,
        )
    studio = dict(
        stages=stages,
        voice=body.voice,
        rate=TTS.load().piper.speaking_rate,
        topic=body.topic.strip(),
        llm=llm.model_dump(),
        preset=body.preset,
    )
    return local.submit(
        "studio:" + idempotency_key,
        duration=body.duration,
        quantity=body.quantity,
        strategy=body.strategy,
        run_at=body.run_at,
        studio=studio,
        local_review_model=body.review_model,
        writing_contract=contract,
        manual_plan=body.plan.model_dump() if body.plan else None,
    )


@router.get("/studio/orders")
def orders():
    with transaction() as q:
        return [
            dict(row)
            for row in q("""
            SELECT s.id,s.title,j.progress,j.stage,c.state,c.run_at,c.error,c.strategy,
                   json_extract(j.config_snapshot,'$.studio.topic') AS topic
            FROM script_queue c JOIN stories s ON s.id=c.story_id JOIN jobs j ON j.story_id=s.id
            WHERE json_extract(j.config_snapshot,'$.studio') IS NOT NULL
            ORDER BY j.created_at DESC LIMIT 200""")
        ]


def pinned(q, sid):
    row = q("SELECT config_snapshot FROM jobs WHERE story_id=?", sid).first()
    studio = json.loads(row["config_snapshot"]).get("studio") if row else None
    if not studio:
        raise Fault("order", "Không tìm thấy tác vụ của Xưởng Local.", 404)
    return studio


@router.get("/studio/orders/{sid}")
def detail(sid: str):
    with transaction() as q:
        studio = pinned(q, sid)
        state = local.status(q, sid)
        story = storage.get_story(q, sid)
        qc = quality.view(q, sid, story["version"])["report"] or {}
        audio = q(
            "SELECT id,status,progress,error FROM audio_runs WHERE story_id=? ORDER BY created_at DESC LIMIT 1",
            sid,
        ).first()
        return {
            **state,
            "voice": studio["voice"],
            "scores": qc.get("scores", {}),
            "memory": story["state"],
            "bible": story["bible"],
            "drafts": story["chapters"],
            "audio": dict(audio) if audio else None,
        }


@router.post("/studio/orders/{sid}/control/{action}")
def control(sid: str, action: Literal["pause", "resume", "retry", "cancel"]):
    with transaction() as q:
        pinned(q, sid)
    return script_queue.control(sid, action)


@router.post("/studio/orders/{sid}/advance")
def advance(sid: str, body: Cursor):
    with transaction() as q:
        pinned(q, sid)
        if local.status(q, sid)["strategy"] != "manual":
            raise Fault("strategy", "Tác vụ đang do worker điều phối.", 409)
    return local.advance(sid, body.cursor)


@router.post("/studio/orders/{sid}/approve")
def approve(sid: str, body: Cursor):
    with transaction() as q:
        pinned(q, sid)
        state = local.status(q, sid)
        if state["queue_state"] in ("PAUSED", "CANCELLED", "RUNNING"):
            raise Fault("queue", "Tác vụ chưa sẵn sàng duyệt.", 409)
    return local.approve(sid, body.cursor)


@router.post("/studio/orders/{sid}/audio", status_code=202)
def render(sid: str, body: Cursor):
    with transaction() as q:
        studio = pinned(q, sid)
        state = local.status(q, sid)
        if state["stage"] != "COMPLETED" or state["cursor"] != body.cursor:
            raise Fault(
                "approval", "Cần duyệt và hoàn tất đúng phiên bản kịch bản.", 409
            )
        local.require_approval(q, sid, state["version"])
    voice = studio["voice"]
    project_piper(ROOT, voice)
    name = f"Piper · {voice} · {studio['rate']}"
    existing = next((v for v in service.list_voices() if v["name"] == name), None)
    if existing and (
        existing["provider"] != "local"
        or existing["voice_id"] != voice
        or existing["speaking_rate"] != studio["rate"]
    ):
        raise Fault("voice", "Hồ sơ đã thay đổi. Kiểm tra thư viện giọng.", 409)
    profile = existing or service.create_voice(
        service.VoiceProfileInput(
            name=name,
            provider="local",
            voice_id=voice,
            model=voice + ".onnx",
            speaking_rate=studio["rate"],
            sample_rate=22050,
        )
    )
    req = service.AudioRunRequest(
        script_version=state["version"],
        voice_profile_id=profile["id"],
        mode="LIVE",
        live_approved=True,
        budget_microusd=0,
    )
    return service.enqueue_audio_run(sid, req, f"studio:{sid}:{state['version']}")


@router.post("/studio/audio/{run_id}/review/{ordinal}")
def review_segment(run_id: str, ordinal: int, transcribe: bool = False):
    manifest, _ = service.get_export_file(run_id, "audio_manifest.json")
    data = json.loads(manifest.read_bytes())
    if (
        data.get("simulation") is not False
        or data["voice_profile"]["provider"] != "local"
    ):
        raise Fault("audio", "Chỉ kiểm tra bản Piper local.", 409)
    item = next((c for c in data["chunks"] if c["ordinal"] == ordinal), None)
    if item is None:
        raise Fault("segment", "Không tìm thấy đoạn audio.", 404)
    file = (DATA / item["path"]).resolve()
    if (
        not file.is_relative_to(DATA)
        or not file.is_file()
        or service.sha256_file(file) != item["sha256"]
    ):
        raise Fault("checksum", "Đoạn audio thiếu hoặc đã thay đổi.", 409)
    with transaction() as q:
        row = q(
            "SELECT text FROM audio_chunks WHERE audio_run_id=? AND ordinal=?",
            run_id,
            ordinal,
        ).first()
    if not row or service._sha256_str(row["text"]) != item["text_sha256"]:
        raise Fault("checksum", "Nội dung đoạn đã thay đổi.", 409)
    result = inspect_pcm(file)
    result.update(text=row["text"], start_ms=item["start_ms"], end_ms=item["end_ms"])
    if transcribe:
        heard = recognize(file)
        result.update(heard=heard, **differences(row["text"], heard))
    return result
