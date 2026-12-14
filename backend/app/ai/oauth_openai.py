"""PoC 1 — Official OpenAI Sign in with ChatGPT (OAuth 2.0 + OIDC + PKCE S256).

Security & Policy Invariants:
- Official OAuth 2.0 + PKCE S256 loopback only (`dynamic_agent_client`, no client secret).
- Scope: `openid profile email offline_access chatgpt.tokens.use.direct`.
- Tokens stored exclusively in WindowsVault (`ASF:oauth:openai`) — never logged or persisted in SQLite.
- Zero cookie/session scraping, zero undocumented internal endpoints.
- Fail-closed on 429 / quota exhaustion: NEVER falls back to paid API or purchases extra credits.
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

import httpx

from .contracts import Fault, Reply, Request
from .providers import BaseLLMProvider
from .vault import WindowsVault

OPENAI_AUTH_URL = "https://auth.openai.com/oauth/authorize"
OPENAI_TOKEN_URL = "https://auth.openai.com/oauth/token"
OPENAI_REVOKE_URL = "https://auth.openai.com/oauth/revoke"
OPENAI_API_RESOURCE = "https://api.openai.com/v1"
OPENAI_DEFAULT_CLIENT_ID = "dynamic_agent_client"
OPENAI_SIWC_SCOPE = "openid profile email offline_access chatgpt.tokens.use.direct"
VAULT_KEY_OPENAI_OAUTH = "ASF:oauth:openai"


class QuotaExhaustedError(Fault):
    """Raised when ChatGPT subscription quota (5h window / weekly cap) is exhausted."""

    def __init__(self, message: str, retry_after: int = 0):
        super().__init__("account_quota_exhausted", message, status=429, delay=retry_after)


def generate_pkce_pair() -> tuple[str, str]:
    """Generate RFC 7636 PKCE (code_verifier, S256 code_challenge)."""
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode("ascii")
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


@dataclass(frozen=True)
class PendingAuthState:
    state: str
    code_verifier: str
    redirect_uri: str
    created_at: float


class OpenAIOAuthManager:
    """Manages OAuth 2.0 PKCE loopback login, refresh, revoke, and vault storage."""

    def __init__(
        self,
        *,
        vault: Any | None = None,
        client_id: str = OPENAI_DEFAULT_CLIENT_ID,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 30.0,
    ) -> None:
        self.vault = vault or WindowsVault()
        self.client_id = client_id
        self.transport = transport
        self.timeout = timeout
        self._pending: dict[str, PendingAuthState] = {}

    def _http(self) -> httpx.Client:
        return httpx.Client(
            transport=self.transport,
            timeout=self.timeout,
            follow_redirects=False,
            trust_env=False,
        )

    def start_login(self, redirect_uri: str) -> dict[str, str]:
        """Create authorization URL with PKCE S256 & CSRF state. Loopback redirect only."""
        if not redirect_uri.startswith("http://127.0.0.1:"):
            raise Fault("oauth_redirect", "OAuth redirect URI phải dùng loopback 127.0.0.1.", 400)
        state = secrets.token_urlsafe(24)
        verifier, challenge = generate_pkce_pair()
        self._pending[state] = PendingAuthState(
            state=state,
            code_verifier=verifier,
            redirect_uri=redirect_uri,
            created_at=time.time(),
        )
        params = {
            "response_type": "code",
            "client_id": self.client_id,
            "redirect_uri": redirect_uri,
            "scope": OPENAI_SIWC_SCOPE,
            "resource": OPENAI_API_RESOURCE,
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        return {"auth_url": f"{OPENAI_AUTH_URL}?{urlencode(params)}", "state": state}

    def handle_callback(self, *, code: str, state: str) -> dict[str, Any]:
        """Verify CSRF state, exchange authorization code with PKCE verifier, and store tokens in vault."""
        pending = self._pending.pop(state, None)
        if pending is None or (time.time() - pending.created_at) > 600:
            raise Fault("oauth_state", "Phiên đăng nhập OAuth không hợp lệ hoặc đã hết hạn.", 400)

        with self._http() as client:
            res = client.post(
                OPENAI_TOKEN_URL,
                data={
                    "grant_type": "authorization_code",
                    "client_id": self.client_id,
                    "code": code,
                    "redirect_uri": pending.redirect_uri,
                    "code_verifier": pending.code_verifier,
                    "resource": OPENAI_API_RESOURCE,
                },
            )
        if res.status_code != 200:
            raise Fault("oauth_exchange", f"Trao đổi mã OAuth thất bại ({res.status_code}).", 502)

        payload = res.json()
        access_token = payload.get("access_token")
        if not access_token:
            raise Fault("oauth_exchange", "Phản hồi OAuth thiếu access_token.", 502)

        expires_in = int(payload.get("expires_in", 3600))
        record = {
            "access_token": access_token,
            "refresh_token": payload.get("refresh_token", ""),
            "expires_at": time.time() + max(60, expires_in),
            "scope": payload.get("scope", OPENAI_SIWC_SCOPE),
            "account_id": payload.get("account_id", ""),
            "email": payload.get("email", ""),
        }
        self.vault.put(VAULT_KEY_OPENAI_OAUTH, json.dumps(record))
        return self.public_status(record)

    def _load_record(self) -> dict[str, Any] | None:
        try:
            raw = self.vault.get(VAULT_KEY_OPENAI_OAUTH)
        except Exception:
            return None
        if not raw:
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return None

    def get_valid_access_token(self) -> str:
        """Return a non-expired access token, refreshing automatically via refresh_token if needed."""
        record = self._load_record()
        if not record or not record.get("access_token"):
            raise Fault("oauth_unauthenticated", "Chưa đăng nhập tài khoản ChatGPT.", 401)
        if float(record.get("expires_at", 0)) > time.time() + 60:
            return str(record["access_token"])

        refresh_token = record.get("refresh_token")
        if not refresh_token:
            raise Fault("oauth_expired", "Phiên ChatGPT đã hết hạn, vui lòng đăng nhập lại.", 401)

        with self._http() as client:
            res = client.post(
                OPENAI_TOKEN_URL,
                data={
                    "grant_type": "refresh_token",
                    "client_id": self.client_id,
                    "refresh_token": refresh_token,
                    "resource": OPENAI_API_RESOURCE,
                },
            )
        if res.status_code != 200:
            raise Fault("oauth_refresh", f"Làm mới token OAuth thất bại ({res.status_code}).", 401)

        payload = res.json()
        new_token = payload.get("access_token")
        if not new_token:
            raise Fault("oauth_refresh", "Phản hồi refresh thiếu access_token.", 502)

        record["access_token"] = new_token
        if payload.get("refresh_token"):
            record["refresh_token"] = payload["refresh_token"]
        record["expires_at"] = time.time() + max(60, int(payload.get("expires_in", 3600)))
        self.vault.put(VAULT_KEY_OPENAI_OAUTH, json.dumps(record))
        return str(new_token)

    def logout_and_revoke(self) -> dict[str, bool]:
        """Revoke token at OpenAI (best-effort) and immediately delete from WindowsVault."""
        record = self._load_record()
        revoked_remote = False
        if record and (record.get("refresh_token") or record.get("access_token")):
            token_to_revoke = record.get("refresh_token") or record.get("access_token")
            try:
                with self._http() as client:
                    r = client.post(
                        OPENAI_REVOKE_URL,
                        data={"client_id": self.client_id, "token": token_to_revoke},
                    )
                    revoked_remote = r.status_code in (200, 204)
            except httpx.HTTPError:
                revoked_remote = False
        self.vault.delete(VAULT_KEY_OPENAI_OAUTH)
        return {"logged_out": True, "revoked_remote": revoked_remote}

    @staticmethod
    def public_status(record: dict[str, Any] | None) -> dict[str, Any]:
        """Safe status payload without ever exposing tokens."""
        if not record:
            return {"connected": False, "mode": "ACCOUNT_MODE", "account_id": None, "email": None}
        return {
            "connected": True,
            "mode": "ACCOUNT_MODE",
            "account_id": record.get("account_id") or None,
            "email": record.get("email") or None,
            "scope": record.get("scope", ""),
            "expires_at": record.get("expires_at"),
        }

    def status(self) -> dict[str, Any]:
        return self.public_status(self._load_record())


class ChatGPTOAuthProvider(BaseLLMProvider):
    """Account-mode OpenAI provider backed by official Sign in with ChatGPT OAuth tokens.

    - Draws exclusively from user's ChatGPT subscription quota (0 direct API billing).
    - Never purchases extra credits or falls back to paid API keys.
    """

    def __init__(
        self,
        oauth: OpenAIOAuthManager,
        *,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 60.0,
    ) -> None:
        self.oauth = oauth
        self.transport = transport
        self.timeout = timeout

    def _send(self, path: str, body: dict | None = None) -> dict[str, Any]:
        token = self.oauth.get_valid_access_token()
        headers = {"Authorization": f"Bearer {token}"}
        with httpx.Client(
            base_url=OPENAI_API_RESOURCE,
            headers=headers,
            transport=self.transport,
            timeout=self.timeout,
            follow_redirects=False,
            trust_env=False,
        ) as client:
            res = client.get(path) if body is None else client.post(path, json=body)

        if res.status_code == 429:
            retry_after = int(res.headers.get("retry-after", "60")) if res.headers.get("retry-after", "").isdigit() else 60
            raise QuotaExhaustedError(
                "Đã chạm hạn mức gói ChatGPT (5h window hoặc weekly per-app cap). Không tự chuyển sang API trả phí.",
                retry_after=retry_after,
            )
        if res.status_code in (401, 403):
            raise Fault("oauth_auth", "Token tài khoản ChatGPT bị từ chối hoặc thiếu scope.", res.status_code)
        if res.status_code >= 500:
            raise Fault("upstream_5xx", f"Lỗi tạm thời từ OpenAI ({res.status_code}).", 502)
        if res.status_code >= 400:
            raise Fault("upstream_4xx", f"Yêu cầu không hợp lệ ({res.status_code}).", res.status_code)
        return res.json()

    def models(self) -> list[str]:
        data = self._send("/models")
        return sorted({m["id"] for m in data.get("data", []) if isinstance(m.get("id"), str)})

    def generate(self, name: str, request: Request) -> Reply:
        body: dict[str, Any] = {
            "model": name,
            "input": request.prompt,
            "max_output_tokens": request.max_tokens,
        }
        if request.output_schema is not None:
            body["text"] = {
                "format": {
                    "type": "json_schema",
                    "name": "asf_output",
                    "strict": True,
                    "schema": request.output_schema,
                }
            }
        data = self._send("/responses", body)
        chunks = [
            part["text"]
            for item in data.get("output", [])
            if item.get("type") == "message"
            for part in item.get("content", [])
            if part.get("type") == "output_text"
        ]
        usage = data.get("usage") or {}
        return Reply(
            text="".join(chunks),
            inputs=int(usage.get("input_tokens", 0)),
            outputs=int(usage.get("output_tokens", 0)),
            complete=data.get("status") == "completed",
        )
