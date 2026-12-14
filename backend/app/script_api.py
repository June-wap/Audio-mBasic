"""Production entrypoint for V1.2. Deliberately mounts only script operations."""
import secrets
from contextlib import asynccontextmanager
from threading import Event, Thread
from uuid import uuid4
from fastapi.exceptions import RequestValidationError
from .ai import free_profile
from .story import production, schemas
from time import time
from typing import Literal, Optional
from fastapi import FastAPI, Request, Response, Header
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field
from . import script_queue
from .ai.contracts import Input, Fault
from .ai.local_llm import DEFAULT_LOCAL_MODEL
from .core.gpu_coordinator import GPUBusyError, GPUUnloadError, GPUFencingError
from .db import DATA, ROOT, transaction
from .story import local, catalog, route

@asynccontextmanager
async def lifespan(app):
    stop = Event()

    def worker():
        owner = uuid4().hex
        while not stop.is_set():
            try:
                if not script_queue.run_once(owner):
                    stop.wait(1)
            except Exception:
                # Do not log request content or provider credentials.
                stop.wait(5)

    thread = Thread(target=worker, daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join(timeout=2)


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
prefix = "/api/v1"
session, csrf = secrets.token_hex(32), secrets.token_hex(32)


def session_cookie(request: Request) -> str:
    # Cookies are scoped to a host, so local instances need distinct names.
    return f"asf_script_{request.url.port or 80}"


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
            and request.cookies.get(session_cookie(request)) != session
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


def _safe_account_status():
    try:
        info = route.account_manager().get_status()
        status_val = info.get("status", "DISCONNECTED")
        account_id = info.get("account_id")
        email = info.get("email")
        quota_reset_at = info.get("quota_reset_at")
    except Exception:
        status_val, account_id, email, quota_reset_at = "DISCONNECTED", None, None, None
    return dict(
        provider="openai_account",
        auth_mode="oauth_pkce",
        status=status_val,
        account_id=account_id,
        email=email,
        quota_reset_at=quota_reset_at,
        local_only=True,
        model=DEFAULT_LOCAL_MODEL,
        live_enabled=route.account_ready(),
    )


@app.get(prefix + "/session")
def bootstrap(request: Request, response: Response):
    response.set_cookie(session_cookie(request), session, httponly=True, samesite="strict")
    return dict(
        csrf=csrf,
        genres=list(catalog.RULES),
        mode="LOCAL",
        simulation=False,
        local_only=True,
        model=DEFAULT_LOCAL_MODEL,
        account=_safe_account_status(),
        disk=script_queue.disk_usage(DATA),
    )


@app.exception_handler(RequestValidationError)
async def invalid_input(request, exc):
    return error(422, "validation", "Dữ liệu không đúng cấu trúc. Kiểm tra trường và kiểu dữ liệu.")


@app.get(prefix + "/system/gemini")
def gemini_status():
    return free_profile.status()


@app.post(prefix + "/system/gemini")
def save_gemini(data: free_profile.Settings):
    return free_profile.save(data)


@app.delete(prefix + "/system/gemini")
def revoke_gemini():
    return free_profile.revoke()


@app.get(prefix + "/system/rules")
def rule_catalog():
    from .story.genre_rules import extended_catalog
    return extended_catalog()


@app.post(prefix + "/system/contract")
def preview(data: production.Selection):
    return data.contract()


@app.get(prefix + "/system/plan-schema")
def plan_schema():
    return production.ManualPlan.model_json_schema()


@app.post(prefix + "/system/plan")
def validate_plan(data: production.ImportPlan):
    data.plan.check(data.duration)
    return dict(ok=True, chapters=len(data.plan.P04.chapters))


class Create(production.Start):
    genre: str = Field(max_length=80)
    duration: Literal[30, 45, 60] = 30
    strategy: Literal["manual", "semi", "auto"] = "manual"
    mode: Literal["LOCAL", "ACCOUNT", "HYBRID"] = "LOCAL"
    account_tasks: list[str] = Field(default_factory=list)
    account_cap: int = 0
    account_model: str = ""


class BatchCreate(Input):
    quantity: Literal[5, 10, 20] = 5
    duration: Literal[30, 45, 60] = 30
    genre: str = Field(default="Tự động", max_length=80)
    strategy: Literal["manual", "semi", "auto"] = "semi"
    mode: Literal["LOCAL", "ACCOUNT", "HYBRID"] = "LOCAL"
    stagger_seconds: float = Field(default=5.0, ge=0.0, le=3600.0)


class Next(Input):
    cursor: str = Field(min_length=64, max_length=64)


class PatchScript(Input):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)


class ModeConfig(Input):
    mode: Literal["LOCAL", "ACCOUNT", "HYBRID"] = "LOCAL"
    local_only: bool = True
    model: str = Field(default=DEFAULT_LOCAL_MODEL, max_length=120)
    strategy: Literal["manual", "semi", "auto"] = "manual"
    hybrid_routes: list[str] = Field(default_factory=list)
    allow_paid_fallback: bool = False


@app.post(prefix + "/scripts")
def create(data: Create, idempotency_key: str = Header(min_length=1, max_length=128)):
    return local.create(
        idempotency_key,
        data.genre,
        duration=data.duration,
        mode=data.mode,
        strategy=data.strategy,
        account_tasks=tuple(data.account_tasks),
        account_cap=data.account_cap,
        account_model=data.account_model,
        **data.settings(),
    )


@app.post(prefix + "/scripts/batch")
def create_batch(data: BatchCreate, idempotency_key: str = Header(min_length=1, max_length=128)):
    items = local.submit(
        idempotency_key,
        data.genre,
        duration=data.duration,
        mode=data.mode,
        strategy=data.strategy,
        quantity=data.quantity,
        run_at=time(),
    )
    if data.stagger_seconds > 0 and len(items) > 1:
        base = time()
        with transaction(True) as q:
            script_queue.ensure_table(q)
            for idx, item in enumerate(items):
                q("UPDATE script_queue SET run_at=? WHERE story_id=?", base + idx * data.stagger_seconds, item["story_id"])
    return dict(items=items, quantity=len(items))


@app.get(prefix + "/scripts/queue")
def list_script_queue():
    return dict(items=script_queue.list_queue(), disk=script_queue.disk_usage(DATA))


@app.post(prefix + "/scripts/{sid}/queue/{action}")
def control_script_queue(sid: str, action: Literal["pause", "resume", "cancel", "retry"]):
    return script_queue.control(sid, action)


@app.get(prefix + "/scripts")
def library():
    with transaction() as q:
        rows = q("""SELECT s.id,s.title,j.status,s.approved_script_id IS NOT NULL approved,
                COALESCE(qr.stage='READY',0) qc_passed, sq.state queue_state,
                json_extract(j.config_snapshot,'$.preset') preset
                FROM stories s JOIN jobs j ON s.id=j.story_id
                LEFT JOIN quality_runs qr ON qr.story_id=s.id AND qr.version=s.script_version
                LEFT JOIN script_queue sq ON sq.story_id=s.id
                WHERE json_extract(j.config_snapshot,'$.engine') IN ('story_local','story_account','story_hybrid')
                ORDER BY j.created_at DESC""").all()
        return [dict(r, approved=bool(r["approved"]), qc_passed=bool(r["qc_passed"]),
                     pending_rewrites=len(local.status(q, r["id"])["pending_rewrites"]) if r["preset"] else 0)
                for r in rows]


@app.get(prefix + "/scripts/{sid}")
def inspect(sid: str):
    with transaction() as q:
        return local.status(q, sid)


@app.get(prefix + "/scripts/{sid}/report")
def script_report(sid: str):
    return production.report(sid)


class ManualReview(Next):
    review: schemas.GlobalCheck


@app.post(prefix + "/scripts/{sid}/review")
def submit_review(sid: str, data: ManualReview):
    with transaction() as q:
        current = local.status(q, sid)
        if current.get("preset") != "GPT_MANUAL_GEMINI_FREE" or current["stage"] != "P09":
            raise Fault("review", "Không có lượt kiểm duyệt thủ công đang chờ.", 409)
    token = route.manual_review.set(data.review.model_dump())
    try:
        return local.advance(sid, data.cursor)
    finally:
        route.manual_review.reset(token)


@app.patch(prefix + "/scripts/{sid}")
def patch_script(sid: str, data: PatchScript):
    with transaction(True) as q:
        if data.title is not None:
            q("UPDATE stories SET title=? WHERE id=?", data.title.strip(), sid)
        return local.status(q, sid)


@app.get(prefix + "/system/account-status")
def account_status():
    return _safe_account_status()


@app.post(prefix + "/system/mode")
def update_mode(data: ModeConfig):
    if data.allow_paid_fallback:
        raise Fault("zero_billing", "Không cho phép fallback sang API trả phí.", 403)
    return dict(
        ok=True,
        mode=data.mode,
        local_only=data.local_only,
        model=data.model,
        strategy=data.strategy,
        hybrid_routes=data.hybrid_routes,
        allow_paid_fallback=False,
    )


@app.post(prefix + "/auth/openai/start")
def auth_openai_start():
    if not route.account_ready():
        raise Fault("account_blocked", "Chưa bật phiên đăng nhập OAuth thật trong cấu hình hiện tại.", 403)
    return route.account_manager().start_login()


@app.post(prefix + "/auth/openai/logout")
def auth_openai_logout():
    route.account_manager().logout()
    return _safe_account_status()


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
