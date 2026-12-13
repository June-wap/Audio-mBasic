import asyncio
import json
import secrets
from uuid import uuid4

from fastapi import FastAPI, Header, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from . import queue
from .ai.api import router
from .audio.api import router as audio_router
from .audio.contracts import AudioPipelineError
from .automation.api import router as automation_router
from .story.api import router as story_router, export as story_export
from .ai.contracts import Fault
from .tts.contracts import TTSFault
from .db import ROOT, transaction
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


app.mount(
    "/", StaticFiles(directory=ROOT / "frontend/dist", html=True, check_dir=False)
)
