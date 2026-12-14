"""Production entrypoint for V1.2. Deliberately mounts only script operations."""
import secrets
from fastapi import FastAPI, Request, Response, Header
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field
from .ai.contracts import Input, Fault
from .core.gpu_coordinator import GPUBusyError, GPUUnloadError, GPUFencingError
from .db import ROOT, transaction
from .story import local, catalog

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
prefix = "/api/v1"
session, csrf = secrets.token_hex(32), secrets.token_hex(32)


def error(status, code, message):
    return JSONResponse(dict(code=code, message=message), status_code=status)


@app.exception_handler(Fault)
async def fault(request, exc):
    return error(exc.status, exc.code, str(exc))


@app.exception_handler(GPUBusyError)
@app.exception_handler(GPUUnloadError)
@app.exception_handler(GPUFencingError)
async def unavailable(request, exc):
    return error(503, "gpu", "GPU đang bận hoặc chưa xác minh được lease.")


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


@app.get(prefix + "/session")
def bootstrap(response: Response):
    response.set_cookie("asf", session, httponly=True, samesite="strict")
    return dict(csrf=csrf, genres=list(catalog.RULES), mode="LOCAL", simulation=False)


class Create(Input):
    genre: str = Field(max_length=80)


class Next(Input):
    cursor: str = Field(min_length=64, max_length=64)


@app.post(prefix + "/scripts")
def create(data: Create, idempotency_key: str = Header(min_length=1, max_length=128)):
    return local.create(idempotency_key, data.genre)


@app.get(prefix + "/scripts")
def library():
    with transaction() as q:
        return [dict(r) for r in q("""SELECT s.id,s.title,j.status FROM stories s JOIN jobs j ON s.id=j.story_id
                WHERE json_extract(j.config_snapshot,'$.engine')='story_local' ORDER BY j.created_at DESC""")]


@app.get(prefix + "/scripts/{sid}")
def inspect(sid: str):
    with transaction() as q:
        return local.status(q, sid)


@app.post(prefix + "/scripts/{sid}/advance")
def advance(sid: str, data: Next):
    return local.advance(sid, data.cursor)


@app.post(prefix + "/scripts/{sid}/approve")
def approve(sid: str, data: Next):
    return local.approve(sid, data.cursor)


@app.get(prefix + "/scripts/{sid}/export")
def export(sid: str):
    with transaction() as q:
        state = local.status(q, sid)
        if state["stage"] != "COMPLETED":
            raise Fault("quality", "Chưa hoàn tất kiểm duyệt và xuất.", 409)
        local.require_approval(q, sid, state["version"])
        return Response(local.checked_file(q, sid, state["version"], "script.zip"), media_type="application/zip",
                        headers={"Content-Disposition": 'attachment; filename="script.zip"'})


app.mount("/", StaticFiles(directory=ROOT / "frontend/dist", html=True, check_dir=False))
