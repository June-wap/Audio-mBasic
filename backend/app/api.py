import asyncio
import json
import secrets
import shutil
import sqlite3
import time
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, Header, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from . import queue
from .ai.api import router
from .audio.api import router as audio_router
from .audio import service as audio_service
from .audio.contracts import AudioPipelineError
from .automation.api import router as automation_router
from .automation.exporter import build_p13_metadata
from .story.api import router as story_router, export as story_export
from .story import storage as story_storage
from .ai.contracts import Fault
from .tts.contracts import TTSFault
from .db import DATA, ROOT, transaction
from .mock import Batch

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
prefix = "/api/v1"
session = secrets.token_hex(32)
csrf = secrets.token_hex(32)
app.include_router(router, prefix=prefix)
app.include_router(story_router, prefix=prefix)
app.include_router(audio_router, prefix=prefix)
app.include_router(automation_router, prefix=prefix)


@app.exception_handler(Fault)
async def ai_error(_, exc):
    return error(exc.status, exc.code, str(exc), exc.code in ("http_429", "rate_limit"))


@app.exception_handler(TTSFault)
async def tts_error(_, exc):
    return error(exc.status, exc.code, str(exc), exc.retryable)


@app.exception_handler(AudioPipelineError)
async def audio_error(_, exc):
    return error(exc.status, exc.code, str(exc), exc.retryable)


def error(status, code, message, retryable=None):
    return JSONResponse(
        dict(
            code=code,
            message=message,
            retryable=status >= 500 if retryable is None else retryable,
            correlation_id=uuid4().hex,
        ),
        status_code=status,
    )


@app.middleware("http")
async def guard(request: Request, call_next):
    host = request.headers.get("host", "")
    origin = request.headers.get("origin")
    if host.split(":")[0] != "127.0.0.1" or host != request.url.netloc:
        return error(403, "host", "Địa chỉ không hợp lệ")
    if origin and origin != "http://" + host:
        return error(403, "origin", "Nguồn truy cập không hợp lệ")
    if request.url.path.startswith("/api/"):
        if (
            request.url.path != prefix + "/session"
            and request.cookies.get("asf") != session
        ):
            return error(401, "session", "Phiên hết hạn, hãy tải lại trang")
        if request.method != "GET" and (
            not origin or request.headers.get("x-csrf") != csrf
        ):
            return error(403, "csrf", "Yêu cầu thiếu xác thực")
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; frame-ancestors 'none'; style-src 'self' 'unsafe-inline'"
    )
    return response


@app.exception_handler(RequestValidationError)
async def invalid(_, exc):
    if _.url.path.startswith(("/api/v1/providers", "/api/v1/generate")):
        return error(
            422, "validation", "Kiểm tra thông số AI và JSON Schema nội tuyến."
        )
    return error(
        422,
        "validation",
        "Dữ liệu không hợp lệ tại " + ".".join(map(str, exc.errors()[0]["loc"])),
    )


@app.exception_handler(HTTPException)
async def missing(_, exc):
    return error(exc.status_code, "http", "Không tìm thấy tài nguyên hoặc phương thức")


@app.exception_handler(queue.Conflict)
async def conflict(_, exc):
    return error(409, "conflict", str(exc))


@app.exception_handler(Exception)
async def internal(_, exc):
    return error(500, "internal", "Lỗi nội bộ " + type(exc).__name__)


@app.get(prefix + "/session")
def bootstrap(response: Response):
    response.set_cookie("asf", session, httponly=True, samesite="strict")
    return {"csrf": csrf, "simulation": True}


@app.post(prefix + "/batches", status_code=202)
def create(batch: Batch, idempotency_key: str = Header(min_length=1, max_length=128)):
    return {"batch_id": queue.submit(batch, idempotency_key)}


SELECT = """SELECT j.*,s.title FROM jobs j JOIN stories s ON s.id=j.story_id"""


@app.get(prefix + "/jobs")
def jobs():
    with transaction() as q:
        return [dict(row) for row in q(SELECT + " ORDER BY j.created_at DESC")]


@app.get(prefix + "/jobs/{job}")
def detail(job: str):
    with transaction() as q:
        row = q(SELECT + " WHERE j.id=?", job).first()
        if not row:
            raise HTTPException(404)
        steps = q("SELECT * FROM steps WHERE job_id=? ORDER BY unit_index", job)
        return dict(row, steps=[dict(s) for s in steps])


def register(action):
    @app.post(prefix + "/jobs/{job}/" + action)
    def change(job: str):
        try:
            queue.control(job, action)
        except KeyError:
            raise HTTPException(404)
        return detail(job)


for action in queue.ACTIONS:
    register(action)


def history(job, after, limit=100):
    with transaction() as q:
        return [
            dict(r)
            for r in q(
                """SELECT * FROM events WHERE job_id=? AND id>?
                                       ORDER BY id LIMIT ?""",
                job,
                after,
                limit,
            )
        ]


@app.get(prefix + "/jobs/{job}/history")
def log(job: str):
    detail(job)
    return history(job, 0, -1)


@app.get(prefix + "/jobs/{job}/manifest")
def manifest(job: str):
    info = detail(job)
    if info["status"] != "COMPLETED":
        raise queue.Conflict("Chưa hoàn tất mô phỏng")
    if info["stage"] == "EXPORT":
        with transaction() as q:
            version = q(
                "SELECT script_version FROM stories WHERE id=?", info["story_id"]
            ).first()["script_version"]
        return story_export(info["story_id"], "manifest.json", version)
    try:
        return queue.checkpoint(job)[0]
    except (ValueError, OSError):
        raise queue.Conflict("Không thể xác minh tệp kết quả")


@app.get(prefix + "/jobs/{job}/events")
def stream(job: str, last_event_id: int = Header(0)):
    detail(job)

    async def events():
        cursor = last_event_id
        while True:
            rows = await asyncio.to_thread(history, job, cursor)
            for row in rows:
                cursor = row["id"]
                yield f"id: {cursor}\ndata: {json.dumps(row)}\n\n"
                if row["status"] in ("COMPLETED", "CANCELLED"):
                    return
            if not rows:
                yield ": keep-alive\n\n"
            await asyncio.sleep(0.6)

    return StreamingResponse(events(), media_type="text/event-stream")


@app.get(prefix + "/system/diagnostics")
def system_diagnostics():
    db_ok = False
    journal_mode = "unknown"
    schema_revision = "unknown"
    try:
        with transaction() as q:
            chk = q("PRAGMA integrity_check").first()
            db_ok = bool(chk and chk[0] == "ok")
            jm = q("PRAGMA journal_mode").first()
            journal_mode = str(jm[0]) if jm else "unknown"
            rev = q("SELECT version_num FROM alembic_version LIMIT 1").first()
            schema_revision = str(rev[0]) if rev else "unknown"
    except Exception:
        db_ok = False
    try:
        free_bytes = shutil.disk_usage(DATA).free
    except OSError:
        free_bytes = 0
    return {
        "app_version": "1.1.0",
        "scope": "audio_only",
        "database": {
            "status": "ok" if db_ok else "error",
            "journal_mode": journal_mode,
            "schema_revision": schema_revision,
        },
        "ffmpeg": {
            "available": bool(shutil.which("ffmpeg")),
            "ffprobe_available": bool(shutil.which("ffprobe")),
        },
        "storage": {
            "free_bytes": free_bytes,
            "data_dir_ready": DATA.exists(),
        },
        "worker": {
            "mode": "local_background",
            "concurrency": 1,
        },
    }


def _backups_dir() -> Path:
    d = DATA / "backups"
    d.mkdir(parents=True, exist_ok=True)
    return d


@app.get(prefix + "/system/backups")
def list_system_backups():
    bdir = _backups_dir()
    items = []
    for p in sorted(bdir.glob("asf-backup-*.sqlite"), key=lambda x: x.stat().st_mtime, reverse=True):
        stat = p.stat()
        items.append(
            {
                "filename": p.name,
                "size_bytes": stat.st_size,
                "created_at": stat.st_mtime,
                "sha256": sha256(p.read_bytes()).hexdigest(),
            }
        )
    return {"backups": items}


@app.post(prefix + "/system/backup", status_code=201)
def create_system_backup():
    db_file = DATA / "asf.sqlite"
    if not db_file.is_file():
        raise Fault("missing", "Không tìm thấy tệp cơ sở dữ liệu SQLite.", 404)
    bdir = _backups_dir()
    stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
    target = bdir / f"asf-backup-{stamp}-{uuid4().hex[:6]}.sqlite"
    src = sqlite3.connect(str(db_file), timeout=10.0)
    dst = sqlite3.connect(str(target))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    raw = target.read_bytes()
    return {
        "filename": target.name,
        "size_bytes": len(raw),
        "created_at": target.stat().st_mtime,
        "sha256": sha256(raw).hexdigest(),
    }


@app.post(prefix + "/system/restore")
def restore_system_backup():
    raise Fault(
        "restore_requires_offline_cli",
        "Restore qua HTTP bị khóa vì an toàn dữ liệu. Hãy chạy STOP.bat và dùng quy trình restore CLI offline.",
        409,
    )


@app.get(prefix + "/stories/{sid}/export/metadata.json")
def export_story_metadata(sid: str):
    with transaction() as q:
        story = story_storage.get_story(q, sid)
    audio_state = audio_service.list_story_audio(sid)
    valid_run = next((r for r in audio_state["runs"] if r["status"] == "COMPLETED" and not r["stale"]), None)
    if valid_run:
        run_detail = audio_service.get_audio_run(valid_run["audio_run_id"])
        manifest = run_detail.get("manifest")
        if manifest:
            meta = build_p13_metadata(
                story_id=sid,
                title=story["title"],
                genre=story.get("genre") or "",
                trope=story.get("trope") or "",
                script_version=story["version"],
                approved_script_id=audio_state["approved_script_id"] or "",
                audio_manifest=manifest,
                chapters=story.get("chapters") or [],
            )
            return Response(
                content=json.dumps(meta, ensure_ascii=False, indent=2).encode("utf-8"),
                media_type="application/json; charset=utf-8",
                headers={"Content-Disposition": 'attachment; filename="metadata.json"'},
            )
    fallback_meta = {
        "schema_version": "1.1",
        "task": "P13",
        "scope": "audio_only",
        "simulation": bool(story.get("simulation", True)),
        "mode": "MOCK" if story.get("simulation", True) else "LIVE",
        "story_id": sid,
        "title": story["title"],
        "genre": story.get("genre") or "",
        "script_version": story["version"],
        "audio_ready": False,
    }
    return Response(
        content=json.dumps(fallback_meta, ensure_ascii=False, indent=2).encode("utf-8"),
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="metadata.json"'},
    )


@app.get(prefix + "/stories/{sid}/package")
def get_story_package(sid: str):
    with transaction() as q:
        story = story_storage.get_story(q, sid)
        script_artifacts = [
            dict(r)
            for r in q(
                "SELECT kind, sha256, version FROM artifacts WHERE story_id=? AND version=?",
                sid,
                story["version"],
            )
        ]
    audio_state = audio_service.list_story_audio(sid)
    valid_run = next((r for r in audio_state["runs"] if r["status"] == "COMPLETED" and not r["stale"]), None)
    files = [
        {
            "name": a["kind"],
            "sha256": a["sha256"],
            "download_url": f"/api/v1/stories/{sid}/export/{a['kind']}?version={a['version']}",
        }
        for a in script_artifacts
        if a["kind"] in ("full_script.txt", "full_script.json", "manifest.json")
    ]
    files.append(
        {
            "name": "metadata.json",
            "sha256": None,
            "download_url": f"/api/v1/stories/{sid}/export/metadata.json",
        }
    )
    if valid_run:
        for fname in valid_run.get("exports", []):
            if fname.endswith(".mp4"):
                continue
            files.append(
                {
                    "name": fname,
                    "sha256": None,
                    "download_url": f"/api/v1/audio/{valid_run['audio_run_id']}/export/{fname}",
                }
            )
    return {
        "schema_version": "1.1",
        "scope": "audio_only",
        "story_id": sid,
        "title": story["title"],
        "script_version": story["version"],
        "production_status": audio_state["production_status"],
        "audio_stale": audio_state["audio_stale"],
        "simulation": bool(valid_run["simulation"]) if valid_run else bool(story.get("simulation", True)),
        "files": files,
    }


app.mount(
    "/", StaticFiles(directory=ROOT / "frontend/dist", html=True, check_dir=False)
)
