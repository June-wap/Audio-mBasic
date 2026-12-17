"""Minimal Localhost Callback & PoC Login UI for OpenAI Sign in with ChatGPT (Account Mode).

Usage:
    .venv\\Scripts\\python.exe -m backend.app.ai.oauth_poc_server --port 8765

Security & Policy Invariants:
- Binds strictly to 127.0.0.1 (loopback only).
- Official OAuth 2.0 + PKCE S256 redirect only (no cookies, no passwords, no internal APIs).
- Never exposes access_token, refresh_token, or id_token in HTML, JSON responses, URLs, or logs.
- Mutating endpoints require per-session CSRF token.
- Test request endpoint requires explicit Project Owner approval flag and sends exactly one
  short structured JSON request via ChatGPTOAuthProvider (zero Paid API fallback).
"""

from __future__ import annotations

import argparse
import html
import json
import secrets
from typing import Any

from urllib.parse import parse_qs

from fastapi import FastAPI, Header, HTTPException, Query, Request as FastAPIRequest
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel

from .contracts import Fault, Request as LLMRequest
from .oauth_openai import (
    OPENAI_API_RESOURCE,
    OPENAI_AUTH_URL,
    OPENAI_DEFAULT_CLIENT_ID,
    OPENAI_REQUIRED_USAGE_SCOPE,
    OPENAI_REVOKE_URL,
    OPENAI_SIWC_SCOPE,
    OPENAI_TOKEN_URL,
    ChatGPTOAuthProvider,
    OpenAIOAuthManager,
)

POC_TEST_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "status": {"type": "string"},
        "mode": {"type": "string"},
        "summary_vi": {"type": "string"},
    },
    "required": ["status", "mode", "summary_vi"],
    "additionalProperties": False,
}


class TestRequestBody(BaseModel):
    approved: bool = False
    model: str = "gpt-5-mini"


def create_poc_app(
    *,
    oauth: OpenAIOAuthManager | None = None,
    provider: ChatGPTOAuthProvider | None = None,
    port: int = 8765,
) -> FastAPI:
    """Create the minimal loopback FastAPI app for Agent A Account Mode PoC."""
    oauth_mgr = oauth or OpenAIOAuthManager()
    llm_provider = provider or ChatGPTOAuthProvider(oauth_mgr)
    csrf_token = secrets.token_urlsafe(24)
    redirect_uri = f"http://127.0.0.1:{port}/api/v1/auth/openai/callback"

    # Non-secret diagnostic state for PoC UI display
    state_log: dict[str, Any] = {
        "last_event": None,
        "last_error": None,
        "last_test_result": None,
        "last_logout_result": None,
    }

    app = FastAPI(title="ASF V1.2 — Account Mode PoC", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.csrf_token = csrf_token
    app.state.oauth = oauth_mgr
    app.state.provider = llm_provider
    app.state.redirect_uri = redirect_uri
    app.state.state_log = state_log

    def _check_csrf(header_token: str | None, form_token: str | None = None) -> None:
        supplied = header_token or form_token or ""
        if not supplied or not secrets.compare_digest(supplied, csrf_token):
            raise HTTPException(status_code=403, detail="CSRF token không hợp lệ.")

    @app.get("/", response_class=HTMLResponse)
    def index(event: str | None = Query(default=None)) -> str:
        st = oauth_mgr.status()
        connected_badge = (
            '<span class="badge ok">ĐÃ KẾT NỐI</span>'
            if st["connected"]
            else '<span class="badge off">CHƯA ĐĂNG NHẬP</span>'
        )
        scope_badge = (
            '<span class="badge ok">CÓ QUYỀN chatgpt.tokens.use.direct</span>'
            if st["has_direct_usage_scope"]
            else '<span class="badge warn">CHƯA XÁC NHẬN chatgpt.tokens.use.direct</span>'
        )
        last_err_html = ""
        if state_log["last_error"]:
            last_err_html = f'<div class="box err"><strong>Lỗi gần nhất:</strong> {html.escape(str(state_log["last_error"]))}</div>'
        last_evt_html = ""
        if event or state_log["last_event"]:
            msg = state_log["last_event"] or event
            last_evt_html = f'<div class="box info"><strong>Sự kiện:</strong> {html.escape(str(msg))}</div>'
        last_test_html = ""
        if state_log["last_test_result"]:
            last_test_html = (
                '<div class="box ok"><strong>Kết quả 1 request Account Mode:</strong>'
                f'<pre>{html.escape(json.dumps(state_log["last_test_result"], ensure_ascii=False, indent=2))}</pre></div>'
            )

        status_json = html.escape(json.dumps(st, ensure_ascii=False, indent=2))
        default_cid = html.escape(oauth_mgr.client_id or OPENAI_DEFAULT_CLIENT_ID)
        esc_csrf = html.escape(csrf_token)

        return f"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>AI Story Factory V1.2 — Account Mode PoC (Sign in with ChatGPT)</title>
<style>
  body {{ font-family: system-ui, -apple-system, Segoe UI, sans-serif; background: #0f172a; color: #e2e8f0; margin: 0; padding: 24px; }}
  .wrap {{ max-width: 820px; margin: 0 auto; }}
  .card {{ background: #1e293b; border: 1px solid #334155; border-radius: 10px; padding: 18px 20px; margin-bottom: 16px; }}
  h1 {{ font-size: 20px; margin: 0 0 8px 0; }}
  h2 {{ font-size: 15px; margin: 0 0 10px 0; color: #93c5fd; }}
  .badge {{ display: inline-block; padding: 3px 8px; border-radius: 999px; font-size: 12px; font-weight: 600; margin-right: 6px; }}
  .badge.ok {{ background: #14532d; color: #86efac; }}
  .badge.off {{ background: #334155; color: #cbd5e1; }}
  .badge.warn {{ background: #78350f; color: #fde68a; }}
  .box {{ padding: 10px 12px; border-radius: 8px; margin-bottom: 12px; font-size: 13px; }}
  .box.err {{ background: #450a0a; border: 1px solid #dc2626; color: #fecaca; }}
  .box.info {{ background: #172554; border: 1px solid #2563eb; color: #bfdbfe; }}
  .box.ok {{ background: #052e16; border: 1px solid #16a34a; color: #bbf7d0; }}
  pre {{ background: #0f172a; padding: 10px; border-radius: 6px; overflow-x: auto; font-size: 12px; color: #cbd5e1; }}
  input[type=text], select {{ background: #0f172a; color: #f8fafc; border: 1px solid #475569; border-radius: 6px; padding: 7px 10px; width: 100%; box-sizing: border-box; margin: 4px 0 10px 0; }}
  button {{ background: #2563eb; color: #fff; border: 0; border-radius: 6px; padding: 9px 14px; font-weight: 600; cursor: pointer; margin-right: 8px; }}
  button.secondary {{ background: #475569; }}
  button.danger {{ background: #dc2626; }}
  label.inline {{ display: flex; align-items: center; gap: 8px; font-size: 13px; margin: 8px 0 12px 0; }}
  .meta {{ font-size: 12px; color: #94a3b8; line-height: 1.6; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="card">
    <h1>AI Story Factory V1.2 — Account Mode PoC (Sign in with ChatGPT)</h1>
    <div>{connected_badge} {scope_badge}</div>
    <p class="meta">
      Chính sách bắt buộc: Chỉ OAuth 2.0 + PKCE S256 chính thức · Không cookie · Không mật khẩu · Không API nội bộ · Không tự mua credit · Không fallback sang Paid API.<br/>
      Authorization: <code>{html.escape(OPENAI_AUTH_URL)}</code><br/>
      Token: <code>{html.escape(OPENAI_TOKEN_URL)}</code><br/>
      Revoke: <code>{html.escape(OPENAI_REVOKE_URL)}</code><br/>
      Resource: <code>{html.escape(OPENAI_API_RESOURCE)}</code> · Redirect: <code>{html.escape(redirect_uri)}</code>
    </p>
  </div>

  {last_evt_html}
  {last_err_html}
  {last_test_html}

  <div class="card">
    <h2>1. Đăng nhập tài khoản ChatGPT (OAuth 2.0 + PKCE)</h2>
    <form method="post" action="/api/v1/auth/openai/start">
      <input type="hidden" name="csrf_token" value="{esc_csrf}" />
      <label for="client_id">Client ID (mặc định <code>dynamic_agent_client</code> hoặc <code>oaiapp_...</code>):</label>
      <input type="text" id="client_id" name="client_id" value="{default_cid}" />
      <button type="submit">Đăng nhập với ChatGPT</button>
    </form>
  </div>

  <div class="card">
    <h2>2. Trạng thái phiên hiện tại (không hiển thị token)</h2>
    <pre>{status_json}</pre>
  </div>

  <div class="card">
    <h2>3. Gửi đúng 1 request ngắn kiểm chứng Structured JSON (cần phê duyệt)</h2>
    <label for="model">Model (có thể nhập trực tiếp hoặc bấm tải danh sách model khả dụng):</label>
    <div style="display:flex; gap:8px; align-items:center;">
      <input type="text" id="model" value="gpt-5-mini" style="margin:0; flex:1;" />
      <button type="button" class="secondary" onclick="loadModels()" style="margin:0; white-space:nowrap;">Tải danh sách Model</button>
    </div>
    <select id="model_list" style="display:none; margin-top:8px;" onchange="document.getElementById('model').value=this.value;"></select>
    <label class="inline">
      <input type="checkbox" id="approve_chk" />
      <span>Project Owner xác nhận gửi đúng 1 request ngắn bằng hạn mức tài khoản ChatGPT Plus (không fallback sang Paid API).</span>
    </label>
    <button type="button" onclick="runTestRequest()">Gửi 1 Request Kiểm Chứng</button>
    <button type="button" class="secondary" onclick="runRefresh()">Kiểm tra Refresh Token</button>
    <button type="button" class="danger" onclick="runLogout()">Logout &amp; Revoke Token</button>
    <pre id="action_out" style="margin-top:12px; display:none;"></pre>
  </div>
</div>
<script>
const CSRF = "{esc_csrf}";
async function callApi(url, body) {{
  const out = document.getElementById("action_out");
  out.style.display = "block";
  out.textContent = "Đang xử lý...";
  const res = await fetch(url, {{
    method: "POST",
    headers: {{ "Content-Type": "application/json", "X-ASF-CSRF": CSRF }},
    body: JSON.stringify(body || {{}}),
  }});
  const data = await res.json();
  out.textContent = JSON.stringify({{ http_status: res.status, ...data }}, null, 2);
  if (res.ok) setTimeout(() => location.reload(), 800);
}}
function runTestRequest() {{
  const approved = document.getElementById("approve_chk").checked;
  const model = document.getElementById("model").value.trim() || "gpt-5-mini";
  callApi("/api/v1/auth/openai/test-request", {{ approved, model }});
}}
async function loadModels() {{
  const out = document.getElementById("action_out");
  out.style.display = "block";
  out.textContent = "Đang tải danh sách model từ /v1/models...";
  const res = await fetch("/api/v1/auth/openai/models");
  const data = await res.json();
  out.textContent = JSON.stringify({{ http_status: res.status, ...data }}, null, 2);
  if (res.ok && Array.isArray(data.models) && data.models.length > 0) {{
    const sel = document.getElementById("model_list");
    sel.innerHTML = data.models.map(m => `<option value="${{m}}">${{m}}</option>`).join("");
    sel.style.display = "block";
    document.getElementById("model").value = data.models[0];
  }}
}}
function runRefresh() {{
  callApi("/api/v1/auth/openai/refresh", {{}});
}}
function runLogout() {{
  callApi("/api/v1/auth/openai/logout", {{}});
}}
</script>
</body>
</html>"""

    @app.get("/api/v1/auth/openai/status")
    def api_status() -> dict[str, Any]:
        return {
            "status": oauth_mgr.status(),
            "last_event": state_log["last_event"],
            "last_error": state_log["last_error"],
            "last_test_result": state_log["last_test_result"],
            "last_logout_result": state_log["last_logout_result"],
        }

    @app.post("/api/v1/auth/openai/start")
    async def api_start(
        req: FastAPIRequest,
        x_asf_csrf: str | None = Header(default=None, alias="X-ASF-CSRF"),
    ):
        raw_body = (await req.body()).decode("utf-8", errors="ignore")
        content_type = (req.headers.get("content-type") or "").lower()
        csrf_token_form: str | None = None
        client_id: str | None = None
        if "application/json" in content_type and raw_body.strip():
            data = json.loads(raw_body)
            if isinstance(data, dict):
                csrf_token_form = data.get("csrf_token")
                client_id = data.get("client_id")
        elif raw_body.strip():
            parsed = parse_qs(raw_body)
            csrf_token_form = (parsed.get("csrf_token") or [None])[0]
            client_id = (parsed.get("client_id") or [None])[0]

        _check_csrf(x_asf_csrf, csrf_token_form)
        started = oauth_mgr.start_login(redirect_uri, client_id_override=client_id)
        state_log["last_error"] = None
        state_log["last_event"] = f"Đã tạo phiên OAuth PKCE (client_id={started['client_id']})."
        if x_asf_csrf and not csrf_token_form:
            return started
        return RedirectResponse(url=started["auth_url"], status_code=302)

    @app.get("/api/v1/auth/openai/callback")
    def api_callback(
        code: str = Query(default=""),
        state: str = Query(default=""),
        client_id: str | None = Query(default=None),
        error: str | None = Query(default=None),
        error_description: str | None = Query(default=None),
    ):
        try:
            st = oauth_mgr.handle_callback(
                code=code,
                state=state,
                client_id=client_id,
                error=error,
                error_description=error_description,
            )
            state_log["last_error"] = None
            state_log["last_event"] = (
                f"Đăng nhập thành công (client_id={st['client_id']}, "
                f"scope={st['scope'] or '<none>'}, vault_chunked={st['vault_chunked']})."
            )
            return RedirectResponse(url="/?event=connected", status_code=302)
        except Fault as exc:
            state_log["last_error"] = f"[{exc.code}] {exc}"
            state_log["last_event"] = "Đăng nhập thất bại."
            return RedirectResponse(url="/?event=error", status_code=302)

    @app.get("/api/v1/auth/openai/models")
    def api_models():
        try:
            models = llm_provider.models()
            return {"ok": True, "count": len(models), "models": models}
        except Fault as exc:
            return JSONResponse(status_code=exc.status, content={"ok": False, "error": exc.code, "message": str(exc)})

    @app.post("/api/v1/auth/openai/test-request")
    def api_test_request(
        body: TestRequestBody,
        x_asf_csrf: str | None = Header(default=None, alias="X-ASF-CSRF"),
    ):
        _check_csrf(x_asf_csrf)
        if not body.approved:
            return JSONResponse(
                status_code=400,
                content={
                    "ok": False,
                    "error": "approval_required",
                    "message": "Cần Project Owner xác nhận trước khi gửi 1 request Account Mode.",
                },
            )
        reply = None
        try:
            reply = llm_provider.generate(
                body.model,
                LLMRequest(
                    task="POC_ACCOUNT_CHECK",
                    prompt='Trả về JSON hợp lệ theo schema với status="ok", mode="ACCOUNT_MODE", summary_vi="Xác minh Account Mode thành công".',
                    max_tokens=512,
                    output_schema=POC_TEST_SCHEMA,
                ),
            )
            parsed_json = json.loads(reply.text)
            result = {
                "ok": True,
                "model": body.model,
                "mode": "ACCOUNT_MODE",
                "cost_microusd": 0,
                "paid_fallback": False,
                "complete": reply.complete,
                "structured_json_valid": isinstance(parsed_json, dict),
                "parsed_json": parsed_json,
                "usage": {
                    "input_tokens": reply.inputs,
                    "output_tokens": reply.outputs,
                },
                "quota_headers": dict(llm_provider.last_response_headers),
            }
            state_log["last_test_result"] = result
            state_log["last_error"] = None
            state_log["last_event"] = "Đã gửi thành công 1 request Structured JSON bằng Account Mode."
            return result
        except Fault as exc:
            err = {
                "ok": False,
                "error": exc.code,
                "message": str(exc),
                "retry_after": exc.delay,
                "quota_headers": dict(llm_provider.last_response_headers),
            }
            state_log["last_error"] = f"[{exc.code}] {exc}"
            return JSONResponse(status_code=exc.status, content=err)
        except json.JSONDecodeError as exc:
            err = {
                "ok": False,
                "error": "invalid_json",
                "message": f"Phản hồi không phải JSON hợp lệ: {exc}",
                "raw_text": (reply.text[:300] if reply is not None else ""),
                "complete": (reply.complete if reply is not None else False),
                "usage": ({"input_tokens": reply.inputs, "output_tokens": reply.outputs} if reply is not None else {}),
                "quota_headers": dict(llm_provider.last_response_headers),
            }
            state_log["last_error"] = err["message"]
            return JSONResponse(status_code=502, content=err)

    @app.post("/api/v1/auth/openai/refresh")
    def api_refresh(x_asf_csrf: str | None = Header(default=None, alias="X-ASF-CSRF")):
        _check_csrf(x_asf_csrf)
        try:
            oauth_mgr.get_valid_access_token(force_refresh=True)
            st = oauth_mgr.status()
            state_log["last_error"] = None
            state_log["last_event"] = "Làm mới token (refresh_token) thành công."
            return {"ok": True, "status": st}
        except Fault as exc:
            state_log["last_error"] = f"[{exc.code}] {exc}"
            return JSONResponse(status_code=exc.status, content={"ok": False, "error": exc.code, "message": str(exc)})

    @app.post("/api/v1/auth/openai/logout")
    def api_logout(x_asf_csrf: str | None = Header(default=None, alias="X-ASF-CSRF")):
        _check_csrf(x_asf_csrf)
        res = oauth_mgr.logout_and_revoke()
        state_log["last_logout_result"] = res
        state_log["last_error"] = None
        state_log["last_event"] = f"Đã đăng xuất và xóa token khỏi Windows Vault (revoked_remote={res['revoked_remote']})."
        return {"ok": True, **res, "status": oauth_mgr.status()}

    return app


def main() -> None:
    parser = argparse.ArgumentParser(description="ASF V1.2 Account Mode OAuth PoC Loopback Server")
    parser.add_argument("--port", type=int, default=8765, help="Loopback port on 127.0.0.1 (default: 8765)")
    args = parser.parse_args()

    import uvicorn

    app = create_poc_app(port=args.port)
    print(f"[ASF Account Mode PoC] Listening on http://127.0.0.1:{args.port}/")
    print(f"[ASF Account Mode PoC] Callback URI: http://127.0.0.1:{args.port}/api/v1/auth/openai/callback")
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="info")


if __name__ == "__main__":
    main()
