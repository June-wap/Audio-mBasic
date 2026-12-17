"""PoC 1 — Official OpenAI Sign in with ChatGPT (OAuth 2.0 + OIDC + PKCE S256).

Security & Policy Invariants:
- Official OAuth 2.0 + OIDC + PKCE S256 loopback only (verified against
  https://auth.openai.com/.well-known/openid-configuration).
- Supports dynamic_agent_client bootstrap (with persistent ext_agent_host_id &
  agent_name_hint) and persisted oaiapp_* client_id, or explicit registered client_id.
- Requested scope: `openid profile email offline_access resource.invoke chatgpt.tokens.use.direct`.
- Strict URL-parser validation of loopback redirect URI (V12-001).
- Strict verification of actually granted scopes; never defaults unconfirmed scopes (V12-002).
- Thread-safe double-checked locking around token refresh to protect rotating refresh tokens (V12-003).
- Chunked Windows Credential Manager storage (<= 1000 UTF-16 chars / 2000 bytes per entry)
  to stay safely below Win32 CRED_MAX_CREDENTIAL_BLOB_SIZE (2560 bytes / 1280 UTF-16 chars).
- Zero cookie/session scraping, zero passwords, zero undocumented internal endpoints.
- Fail-closed on 429 / quota exhaustion or missing scope: NEVER falls back to paid API
  or purchases extra credits.
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import threading
import time
import uuid
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode, urlsplit

import httpx

from .contracts import Fault, Reply, Request
from .providers import BaseLLMProvider
from .vault import WindowsVault

# Official endpoints verified from https://auth.openai.com/.well-known/openid-configuration
OPENAI_OIDC_DISCOVERY_URL = "https://auth.openai.com/.well-known/openid-configuration"
OPENAI_ISSUER = "https://auth.openai.com"
OPENAI_AUTH_URL = "https://auth.openai.com/api/accounts/authorize"
OPENAI_TOKEN_URL = "https://auth.openai.com/api/accounts/oauth/token"
OPENAI_REVOKE_URL = "https://auth.openai.com/api/accounts/oauth/revoke"
OPENAI_USERINFO_URL = "https://auth.openai.com/api/accounts/oauth/userinfo"
OPENAI_API_RESOURCE = "https://api.openai.com/v1"

OPENAI_DEFAULT_CLIENT_ID = "dynamic_agent_client"
OPENAI_AGENT_NAME_HINT = "AI Story Factory"
OPENAI_REQUIRED_USAGE_SCOPE = "chatgpt.tokens.use.direct"
OPENAI_SIWC_SCOPE = "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"

VAULT_KEY_OPENAI_OAUTH = "ASF:oauth:openai"
VAULT_KEY_OPENAI_HOST_ID = "ASF:oauth:openai:host_id"
VAULT_KEY_OPENAI_CLIENT_ID = "ASF:oauth:openai:client_id"

# Win32 CredWrite CRED_MAX_CREDENTIAL_BLOB_SIZE is 2560 bytes.
# WindowsVault encodes Python str as UTF-16-LE (2 bytes/char -> hard max 1280 chars).
# Keep each vault entry <= 1000 chars (2000 bytes) for a safe margin.
MAX_VAULT_CHUNK_CHARS = 1000


class QuotaExhaustedError(Fault):
    """Raised when ChatGPT subscription quota (5h window / weekly cap) is exhausted."""

    def __init__(self, message: str, retry_after: int = 0):
        super().__init__("account_quota_exhausted", message, status=429, delay=retry_after)


def validate_loopback_redirect_uri(redirect_uri: str) -> str:
    """Strictly validate an OAuth 2.0 loopback redirect URI using urllib.parse.urlsplit (V12-001).

    Allows only `http://127.0.0.1:<port>/<path>` with:
    - No whitespace or control characters
    - No userinfo (`username`/`password`), preventing `http://127.0.0.1:8765@evil.com`
    - Exact IPv4 loopback hostname `127.0.0.1`
    - Valid TCP port (1..65535)
    - Non-empty path without `..` traversal segments
    - No query string or fragment
    """
    if not isinstance(redirect_uri, str) or not redirect_uri:
        raise Fault("oauth_redirect", "OAuth redirect URI không được để trống.", 400)
    if any(ch.isspace() or ord(ch) < 32 for ch in redirect_uri):
        raise Fault("oauth_redirect", "OAuth redirect URI chứa ký tự khoảng trắng hoặc điều khiển không hợp lệ.", 400)

    parsed = urlsplit(redirect_uri)
    if parsed.scheme != "http":
        raise Fault("oauth_redirect", "OAuth loopback redirect URI chỉ chấp nhận scheme http.", 400)
    if parsed.username is not None or parsed.password is not None:
        raise Fault("oauth_redirect", "OAuth redirect URI không được chứa userinfo.", 400)
    if parsed.hostname != "127.0.0.1":
        raise Fault("oauth_redirect", "OAuth redirect URI phải dùng chính xác loopback 127.0.0.1.", 400)
    try:
        port = parsed.port
    except ValueError:
        raise Fault("oauth_redirect", "OAuth redirect URI có cổng (port) không hợp lệ.", 400) from None
    if port is None or not (1 <= port <= 65535):
        raise Fault("oauth_redirect", "OAuth redirect URI phải chỉ định cổng loopback hợp lệ (1-65535).", 400)
    if parsed.netloc != f"127.0.0.1:{port}":
        raise Fault("oauth_redirect", "OAuth redirect URI có phần authority không hợp lệ.", 400)
    if parsed.query or parsed.fragment:
        raise Fault("oauth_redirect", "OAuth redirect URI không được chứa query hoặc fragment.", 400)
    if not parsed.path or not parsed.path.startswith("/") or parsed.path == "/":
        raise Fault("oauth_redirect", "OAuth redirect URI phải có đường dẫn callback cụ thể.", 400)
    if ".." in parsed.path.split("/"):
        raise Fault("oauth_redirect", "OAuth redirect URI không được chứa path traversal.", 400)
    return redirect_uri


def generate_pkce_pair() -> tuple[str, str]:
    """Generate RFC 7636 PKCE (code_verifier, S256 code_challenge)."""
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode("ascii")
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def _decode_jwt_claims_unverified(token: str) -> dict[str, Any]:
    """Decode non-secret OIDC ID token payload claims (sub, email, name) for display only."""
    if not isinstance(token, str) or token.count(".") != 2:
        return {}
    try:
        payload_b64 = token.split(".")[1]
        padding = "=" * (-len(payload_b64) % 4)
        raw = base64.urlsafe_b64decode(payload_b64 + padding)
        data = json.loads(raw.decode("utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def parse_scopes(scope_str: str | None) -> list[str]:
    """Parse a space-delimited OAuth scope string into a deduplicated ordered list."""
    if not isinstance(scope_str, str) or not scope_str.strip():
        return []
    seen: set[str] = set()
    out: list[str] = []
    for item in scope_str.split():
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


@dataclass(frozen=True)
class PendingAuthState:
    state: str
    code_verifier: str
    redirect_uri: str
    client_id: str
    created_at: float


class OpenAIOAuthManager:
    """Manages OAuth 2.0 PKCE loopback login, refresh, revoke, and chunked vault storage."""

    def __init__(
        self,
        *,
        vault: Any | None = None,
        client_id: str | None = None,
        agent_name_hint: str = OPENAI_AGENT_NAME_HINT,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 30.0,
        vault_key: str = VAULT_KEY_OPENAI_OAUTH,
        max_vault_chunk_chars: int = MAX_VAULT_CHUNK_CHARS,
    ) -> None:
        self.vault = vault or WindowsVault()
        self._explicit_client_id = client_id.strip() if isinstance(client_id, str) and client_id.strip() else None
        self.agent_name_hint = agent_name_hint
        self.transport = transport
        self.timeout = timeout
        self.vault_key = vault_key
        self.max_vault_chunk_chars = max(64, int(max_vault_chunk_chars))
        self._pending: dict[str, PendingAuthState] = {}
        self._lock = threading.RLock()

    @property
    def client_id(self) -> str:
        """Return effective client_id: explicit override > persisted oaiapp_* > dynamic_agent_client."""
        if self._explicit_client_id:
            return self._explicit_client_id
        persisted = self._get_persisted_client_id()
        if persisted:
            return persisted
        return OPENAI_DEFAULT_CLIENT_ID

    def _http(self) -> httpx.Client:
        return httpx.Client(
            transport=self.transport,
            timeout=self.timeout,
            follow_redirects=False,
            trust_env=False,
        )

    def _part_key(self, index: int) -> str:
        return f"{self.vault_key}:part:{index}"

    def _host_id_key(self) -> str:
        return f"{self.vault_key}:host_id"

    def _client_id_key(self) -> str:
        return f"{self.vault_key}:client_id"

    def _get_or_create_host_id(self) -> str:
        """Return a stable, persistent `urn:uuid:<uuid4>` ext_agent_host_id for this local host."""
        key = self._host_id_key()
        try:
            existing = self.vault.get(key)
            if isinstance(existing, str) and existing.strip():
                val = existing.strip()
                if val.startswith(("urn:uuid:", "urn:ietf:params:oauth:jwk-thumbprint:")):
                    return val
                # Normalize bare UUID from earlier run to urn:uuid: URI
                normalized = f"urn:uuid:{val}"
                try:
                    self.vault.put(key, normalized)
                except Exception:
                    pass
                return normalized
        except Exception:
            pass
        new_id = f"urn:uuid:{uuid.uuid4()}"
        try:
            self.vault.put(key, new_id)
        except Exception:
            pass
        return new_id

    def _get_persisted_client_id(self) -> str | None:
        try:
            existing = self.vault.get(self._client_id_key())
            if isinstance(existing, str) and existing.strip():
                return existing.strip()
        except Exception:
            pass
        return None

    def _persist_client_id(self, cid: str) -> None:
        if cid and cid != OPENAI_DEFAULT_CLIENT_ID:
            try:
                self.vault.put(self._client_id_key(), cid)
            except Exception:
                pass

    def _read_manifest_parts(self) -> int:
        try:
            raw = self.vault.get(self.vault_key)
        except Exception:
            return 0
        if not raw:
            return 0
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return 0
        if isinstance(data, dict) and data.get("__chunked__") is True:
            return int(data.get("parts", 0))
        return 0

    def _save_record(self, record: dict[str, Any]) -> bool:
        """Persist OAuth record to WindowsVault, automatically chunking if > max_vault_chunk_chars.

        Returns True if chunked storage was used, False if stored in a single credential entry.
        """
        serialized = json.dumps(record, separators=(",", ":"), ensure_ascii=True)
        old_parts = self._read_manifest_parts()

        if len(serialized) <= self.max_vault_chunk_chars:
            self.vault.put(self.vault_key, serialized)
            for idx in range(old_parts):
                self._safe_delete_key(self._part_key(idx))
            return False

        chunks = [
            serialized[i : i + self.max_vault_chunk_chars]
            for i in range(0, len(serialized), self.max_vault_chunk_chars)
        ]
        for idx, chunk in enumerate(chunks):
            self.vault.put(self._part_key(idx), chunk)

        manifest = {
            "__chunked__": True,
            "v": 1,
            "parts": len(chunks),
            "sha256": hashlib.sha256(serialized.encode("utf-8")).hexdigest(),
        }
        self.vault.put(self.vault_key, json.dumps(manifest, separators=(",", ":")))

        for idx in range(len(chunks), old_parts):
            self._safe_delete_key(self._part_key(idx))
        return True

    def _safe_delete_key(self, key: str) -> None:
        try:
            self.vault.delete(key)
        except Exception:
            pass

    def _load_record_with_meta(self) -> tuple[dict[str, Any] | None, bool]:
        """Load OAuth record from vault (reassembling chunks if chunked). Returns (record, is_chunked)."""
        try:
            raw = self.vault.get(self.vault_key)
        except Exception:
            return None, False
        if not raw:
            return None, False
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return None, False
        if not isinstance(data, dict):
            return None, False

        if data.get("__chunked__") is True:
            parts = int(data.get("parts", 0))
            expected_sha = data.get("sha256", "")
            if parts <= 0:
                return None, True
            buf: list[str] = []
            for idx in range(parts):
                try:
                    part = self.vault.get(self._part_key(idx))
                except Exception:
                    return None, True
                if not isinstance(part, str):
                    return None, True
                buf.append(part)
            joined = "".join(buf)
            if expected_sha and hashlib.sha256(joined.encode("utf-8")).hexdigest() != expected_sha:
                return None, True
            try:
                parsed = json.loads(joined)
                return (parsed if isinstance(parsed, dict) else None), True
            except json.JSONDecodeError:
                return None, True

        return data, False

    def _load_record(self) -> dict[str, Any] | None:
        rec, _ = self._load_record_with_meta()
        return rec

    def _delete_record(self) -> None:
        old_parts = self._read_manifest_parts()
        for idx in range(old_parts):
            self._safe_delete_key(self._part_key(idx))
        self.vault.delete(self.vault_key)

    def fetch_oidc_discovery(self) -> dict[str, Any]:
        """Fetch official OpenID Connect discovery document from auth.openai.com."""
        with self._http() as client:
            res = client.get(OPENAI_OIDC_DISCOVERY_URL)
        if res.status_code != 200:
            raise Fault("oauth_discovery", f"Không tải được OIDC discovery ({res.status_code}).", 502)
        return res.json()

    def start_login(
        self,
        redirect_uri: str,
        *,
        client_id_override: str | None = None,
        scope: str = OPENAI_SIWC_SCOPE,
    ) -> dict[str, str]:
        """Create authorization URL with PKCE S256 & CSRF state. Loopback redirect only."""
        validated_uri = validate_loopback_redirect_uri(redirect_uri)
        effective_client_id = (
            client_id_override.strip()
            if isinstance(client_id_override, str) and client_id_override.strip()
            else self.client_id
        )

        state = secrets.token_urlsafe(24)
        verifier, challenge = generate_pkce_pair()
        with self._lock:
            # Prune expired pending states (> 10 minutes)
            now = time.time()
            self._pending = {k: v for k, v in self._pending.items() if (now - v.created_at) <= 600}
            self._pending[state] = PendingAuthState(
                state=state,
                code_verifier=verifier,
                redirect_uri=validated_uri,
                client_id=effective_client_id,
                created_at=now,
            )

        params: dict[str, str] = {
            "response_type": "code",
            "client_id": effective_client_id,
            "redirect_uri": validated_uri,
            "scope": scope,
            "resource": OPENAI_API_RESOURCE,
            "state": state,
            "nonce": secrets.token_urlsafe(16),
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        if effective_client_id == OPENAI_DEFAULT_CLIENT_ID:
            params["ext_agent_host_id"] = self._get_or_create_host_id()
            params["agent_name_hint"] = self.agent_name_hint

        return {
            "auth_url": f"{OPENAI_AUTH_URL}?{urlencode(params)}",
            "state": state,
            "client_id": effective_client_id,
        }

    def handle_callback(
        self,
        *,
        code: str = "",
        state: str = "",
        client_id: str | None = None,
        error: str | None = None,
        error_description: str | None = None,
    ) -> dict[str, Any]:
        """Verify CSRF state, exchange authorization code with PKCE verifier, and store tokens in vault."""
        with self._lock:
            pending = self._pending.pop(state, None)

        if pending is None or (time.time() - pending.created_at) > 600:
            raise Fault("oauth_state", "Phiên đăng nhập OAuth không hợp lệ hoặc đã hết hạn.", 400)

        if error:
            detail = f"{error}: {error_description}" if error_description else error
            raise Fault("oauth_denied", f"OpenAI từ chối cấp quyền OAuth ({detail}).", 400)

        if not code:
            raise Fault("oauth_callback", "Callback OAuth thiếu authorization code.", 400)

        # If OpenAI dynamically minted an oaiapp_* client_id in the callback query, use it.
        exchange_client_id = (
            client_id.strip() if isinstance(client_id, str) and client_id.strip() else pending.client_id
        )

        with self._http() as client:
            res = client.post(
                OPENAI_TOKEN_URL,
                data={
                    "grant_type": "authorization_code",
                    "client_id": exchange_client_id,
                    "code": code,
                    "redirect_uri": pending.redirect_uri,
                    "code_verifier": pending.code_verifier,
                    "resource": OPENAI_API_RESOURCE,
                },
            )
        if res.status_code != 200:
            err_detail = _extract_oauth_error(res)
            raise Fault(
                "oauth_exchange",
                f"Trao đổi mã OAuth thất bại ({res.status_code}){err_detail}.",
                502,
            )

        payload = res.json()
        access_token = payload.get("access_token")
        if not access_token:
            raise Fault("oauth_exchange", "Phản hồi OAuth thiếu access_token.", 502)

        # Capture issued client_id if returned in token response as well
        issued_client_id = (
            str(payload["client_id"]).strip()
            if isinstance(payload.get("client_id"), str) and payload["client_id"].strip()
            else exchange_client_id
        )

        # V12-002: NEVER default granted scope to OPENAI_SIWC_SCOPE if omitted by server.
        raw_scope = payload.get("scope")
        granted_scopes = parse_scopes(raw_scope if isinstance(raw_scope, str) else "")
        granted_scope_str = " ".join(granted_scopes)

        id_claims = _decode_jwt_claims_unverified(payload.get("id_token", ""))
        account_id = payload.get("account_id") or id_claims.get("sub") or ""
        email = payload.get("email") or id_claims.get("email") or ""

        expires_in = int(payload.get("expires_in", 3600))
        record = {
            "access_token": access_token,
            "refresh_token": payload.get("refresh_token", ""),
            "expires_at": time.time() + max(60, expires_in),
            "scope": granted_scope_str,
            "account_id": str(account_id),
            "email": str(email),
            "client_id": issued_client_id,
        }
        with self._lock:
            chunked = self._save_record(record)
            self._persist_client_id(issued_client_id)
        return self.public_status(record, vault_chunked=chunked)

    def get_valid_access_token(
        self,
        *,
        require_usage_scope: bool = False,
        force_refresh: bool = False,
    ) -> str:
        """Return a non-expired access token, refreshing safely under a lock if needed (V12-003)."""
        if not force_refresh:
            record = self._load_record()
            if not record or not record.get("access_token"):
                raise Fault("oauth_unauthenticated", "Chưa đăng nhập tài khoản ChatGPT.", 401)
            if float(record.get("expires_at", 0)) > time.time() + 60:
                if require_usage_scope:
                    self._assert_usage_scope(record)
                return str(record["access_token"])

        with self._lock:
            # Double-checked locking: re-read inside lock in case another thread already refreshed
            record = self._load_record()
            if not record or not record.get("access_token"):
                raise Fault("oauth_unauthenticated", "Chưa đăng nhập tài khoản ChatGPT.", 401)
            if not force_refresh and float(record.get("expires_at", 0)) > time.time() + 60:
                if require_usage_scope:
                    self._assert_usage_scope(record)
                return str(record["access_token"])

            refresh_token = record.get("refresh_token")
            if not refresh_token:
                raise Fault("oauth_expired", "Phiên ChatGPT đã hết hạn, vui lòng đăng nhập lại.", 401)

            refresh_client_id = str(record.get("client_id") or self.client_id)
            with self._http() as client:
                res = client.post(
                    OPENAI_TOKEN_URL,
                    data={
                        "grant_type": "refresh_token",
                        "client_id": refresh_client_id,
                        "refresh_token": refresh_token,
                        "resource": OPENAI_API_RESOURCE,
                    },
                )
            if res.status_code != 200:
                err_detail = _extract_oauth_error(res)
                raise Fault(
                    "oauth_refresh",
                    f"Làm mới token OAuth thất bại ({res.status_code}){err_detail}.",
                    401,
                )

            payload = res.json()
            new_token = payload.get("access_token")
            if not new_token:
                raise Fault("oauth_refresh", "Phản hồi refresh thiếu access_token.", 502)

            record["access_token"] = new_token
            if payload.get("refresh_token"):
                record["refresh_token"] = payload["refresh_token"]
            if isinstance(payload.get("scope"), str):
                # Update with exact scope returned on refresh (never invent unconfirmed scopes)
                record["scope"] = " ".join(parse_scopes(payload["scope"]))
            record["expires_at"] = time.time() + max(60, int(payload.get("expires_in", 3600)))
            self._save_record(record)

            if require_usage_scope:
                self._assert_usage_scope(record)
            return str(new_token)

    @staticmethod
    def _assert_usage_scope(record: dict[str, Any]) -> None:
        """Fail-closed if the required direct-usage scope was not actually granted (V12-002)."""
        granted = set(parse_scopes(record.get("scope")))
        if OPENAI_REQUIRED_USAGE_SCOPE not in granted:
            actual = " ".join(sorted(granted)) if granted else "<none>"
            raise Fault(
                "oauth_scope_missing",
                f"Token tài khoản ChatGPT chưa được cấp quyền '{OPENAI_REQUIRED_USAGE_SCOPE}' "
                f"(scope thực tế: {actual}). Không tự mặc định quyền và không fallback sang Paid API.",
                403,
            )

    def logout_and_revoke(self) -> dict[str, bool]:
        """Revoke token at OpenAI (best-effort) and immediately delete all entries from WindowsVault."""
        with self._lock:
            record = self._load_record()
            revoked_remote = False
            if record and (record.get("refresh_token") or record.get("access_token")):
                token_to_revoke = record.get("refresh_token") or record.get("access_token")
                revoke_client_id = str(record.get("client_id") or self.client_id)
                try:
                    with self._http() as client:
                        r = client.post(
                            OPENAI_REVOKE_URL,
                            data={"client_id": revoke_client_id, "token": token_to_revoke},
                        )
                        revoked_remote = r.status_code in (200, 204)
                except httpx.HTTPError:
                    revoked_remote = False
            self._delete_record()
            return {"logged_out": True, "revoked_remote": revoked_remote}

    @staticmethod
    def public_status(record: dict[str, Any] | None, *, vault_chunked: bool = False) -> dict[str, Any]:
        """Safe status payload without ever exposing tokens."""
        if not record:
            return {
                "connected": False,
                "mode": "ACCOUNT_MODE",
                "account_id": None,
                "email": None,
                "client_id": None,
                "scope": "",
                "granted_scopes": [],
                "has_direct_usage_scope": False,
                "has_refresh_token": False,
                "expires_at": None,
                "expired": False,
                "vault_chunked": False,
            }
        granted = parse_scopes(record.get("scope"))
        expires_at = record.get("expires_at")
        expired = bool(expires_at is not None and float(expires_at) <= time.time())
        return {
            "connected": True,
            "mode": "ACCOUNT_MODE",
            "account_id": record.get("account_id") or None,
            "email": record.get("email") or None,
            "client_id": record.get("client_id") or None,
            "scope": " ".join(granted),
            "granted_scopes": granted,
            "has_direct_usage_scope": OPENAI_REQUIRED_USAGE_SCOPE in granted,
            "has_refresh_token": bool(record.get("refresh_token")),
            "expires_at": expires_at,
            "expired": expired,
            "vault_chunked": vault_chunked,
        }

    def status(self) -> dict[str, Any]:
        rec, chunked = self._load_record_with_meta()
        return self.public_status(rec, vault_chunked=chunked)


def _extract_oauth_error(res: httpx.Response) -> str:
    """Safely extract non-secret OAuth/API error details from failed response."""
    try:
        body = res.json()
        if isinstance(body, dict):
            err = body.get("error")
            desc = (
                body.get("error_description")
                or body.get("detail")
                or body.get("message")
                or (err.get("message") if isinstance(err, dict) else None)
            )
            if isinstance(err, dict):
                err = err.get("code") or err.get("type") or err.get("param")
            parts = [str(p).strip() for p in (err, desc) if p and str(p).strip()]
            if parts:
                return f" [{': '.join(parts)[:300]}]"
            return f" [{json.dumps(body, ensure_ascii=False)[:300]}]"
    except Exception:
        pass
    text = (res.text or "").strip()
    if text:
        return f" [{text[:300]}]"
    return ""


class ChatGPTOAuthProvider(BaseLLMProvider):
    """Account-mode OpenAI provider backed by official Sign in with ChatGPT OAuth tokens.

    - Draws exclusively from user's ChatGPT subscription quota (0 direct API billing).
    - Requires verified `chatgpt.tokens.use.direct` scope before sending requests.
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
        self.last_response_headers: dict[str, str] = {}

    def _send(self, path: str, body: dict | None = None) -> dict[str, Any]:
        token = self.oauth.get_valid_access_token(require_usage_scope=True)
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

        # Capture non-secret rate-limit/quota headers for observability
        self.last_response_headers = {
            k.lower(): v
            for k, v in res.headers.items()
            if k.lower().startswith(("x-ratelimit", "retry-after", "openai-", "x-request-id"))
        }

        if res.status_code == 429:
            retry_after = (
                int(res.headers.get("retry-after", "60"))
                if res.headers.get("retry-after", "").isdigit()
                else 60
            )
            raise QuotaExhaustedError(
                "Đã chạm hạn mức gói ChatGPT (5h window hoặc weekly per-app cap). Không tự chuyển sang API trả phí.",
                retry_after=retry_after,
            )
        if res.status_code in (401, 403):
            detail = _extract_oauth_error(res)
            raise Fault(
                "oauth_auth",
                f"Token tài khoản ChatGPT bị từ chối hoặc thiếu scope{detail}.",
                res.status_code,
            )
        if res.status_code >= 500:
            raise Fault("upstream_5xx", f"Lỗi tạm thời từ OpenAI ({res.status_code}).", 502)
        if res.status_code >= 400:
            detail = _extract_oauth_error(res)
            raise Fault("upstream_4xx", f"Yêu cầu không hợp lệ ({res.status_code}){detail}.", res.status_code)
        if 300 <= res.status_code < 400:
            loc = res.headers.get("location", "")
            raise Fault("upstream_redirect", f"OpenAI trả về redirect ({res.status_code}) -> {loc}.", 502)
        ctype = (res.headers.get("content-type") or "").lower()
        text = res.text or ""
        if "text/event-stream" in ctype or text.lstrip().startswith(("event:", "data:")):
            return _parse_responses_sse(text)
        try:
            return res.json()
        except json.JSONDecodeError:
            raise Fault(
                "upstream_non_json",
                f"OpenAI trả về HTTP {res.status_code} ({ctype or 'no-content-type'}) không phải JSON: {text[:240]!r}",
                502,
            ) from None

    def models(self) -> list[str]:
        data = self._send("/models")
        # Official Sign in with ChatGPT /v1/models schema: {"models": [{"slug": ..., "visibility": "list"}]}
        if isinstance(data.get("models"), list):
            listed = [
                m["slug"]
                for m in data["models"]
                if isinstance(m, dict)
                and isinstance(m.get("slug"), str)
                and m.get("visibility", "list") == "list"
            ]
            if listed:
                return sorted(set(listed))
            return sorted(
                {m["slug"] for m in data["models"] if isinstance(m, dict) and isinstance(m.get("slug"), str)}
            )
        # Standard OpenAI /v1/models schema: {"data": [{"id": ...}]}
        return sorted({m["id"] for m in data.get("data", []) if isinstance(m, dict) and isinstance(m.get("id"), str)})

    def generate(self, name: str, request: Request) -> Reply:
        body: dict[str, Any] = {
            "model": name,
            "instructions": "Return concise, accurate output strictly matching the requested format.",
            "input": [
                {
                    "role": "user",
                    "content": [{"type": "input_text", "text": request.prompt}],
                }
            ],
            "max_output_tokens": request.max_tokens,
            "store": False,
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
        try:
            data = self._send("/responses", body)
        except Fault as exc:
            # Official SIWC plan-usage Responses API may require stream=true
            if exc.status == 400 and "stream" in str(exc).lower():
                body["stream"] = True
                data = self._send("/responses", body)
            else:
                raise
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


def _parse_responses_sse(raw_sse: str) -> dict[str, Any]:
    """Parse OpenAI Responses API Server-Sent Events into a standard response payload."""
    completed: dict[str, Any] | None = None
    deltas: list[str] = []
    for line in raw_sse.splitlines():
        if not line.startswith("data:"):
            continue
        payload_str = line[5:].strip()
        if not payload_str or payload_str == "[DONE]":
            continue
        try:
            evt = json.loads(payload_str)
        except json.JSONDecodeError:
            continue
        if not isinstance(evt, dict):
            continue
        etype = evt.get("type")
        if etype == "response.output_text.delta" and isinstance(evt.get("delta"), str):
            deltas.append(evt["delta"])
        elif etype in ("response.completed", "response.done") and isinstance(evt.get("response"), dict):
            completed = evt["response"]
    if completed is not None:
        return completed
    return {
        "status": "completed",
        "output": [{"type": "message", "content": [{"type": "output_text", "text": "".join(deltas)}]}],
        "usage": {},
    }
