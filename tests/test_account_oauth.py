"""Comprehensive unit & integration tests for Agent A — OpenAI Account Mode PoC.

Covers:
- Official OpenAI OIDC endpoint verification (auth, token, revoke, resource, scope)
- V12-001: Strict URL-parser validation of loopback redirect URI
- V12-002: Strict granted-scope verification (never defaults unconfirmed scopes)
- V12-003: Thread-safe concurrent refresh token protection (double-checked locking)
- Windows Credential Manager size limit (2560 bytes / 1280 UTF-16 chars) chunked storage
- dynamic_agent_client -> oaiapp_* client_id persistence & ext_agent_host_id
- Token expiry, logout, remote revocation, and zero paid fallback
- Localhost PoC server callback, CSRF protection, approval-gated single test request
"""

from __future__ import annotations

import json
import sys
import threading
import time
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from tests.asgi_client import TestClient

from backend.app.ai.contracts import Fault, Request
from backend.app.ai.oauth_openai import (
    OPENAI_API_RESOURCE,
    OPENAI_AUTH_URL,
    OPENAI_DEFAULT_CLIENT_ID,
    OPENAI_REQUIRED_USAGE_SCOPE,
    OPENAI_REVOKE_URL,
    OPENAI_SIWC_SCOPE,
    OPENAI_TOKEN_URL,
    ChatGPTOAuthProvider,
    OpenAIOAuthManager,
    QuotaExhaustedError,
    validate_loopback_redirect_uri,
)
from backend.app.ai.oauth_poc_server import create_poc_app
from backend.app.ai.vault import WindowsVault


@pytest.fixture
def mock_oidc(monkeypatch):
    monkeypatch.setattr(OpenAIOAuthManager, "_fetch_jwks", lambda self: [])
    monkeypatch.setattr("backend.app.ai.oauth_openai.verify_oidc_id_token", lambda *a, **kw: {"sub": "MOCK"})


class _MemVault:
    def __init__(self, max_chars: int = 1280) -> None:
        self.store: dict[str, str] = {}
        self.max_chars = max_chars

    def put(self, key: str, value: str) -> None:
        if len(value) > self.max_chars:
            raise Fault("vault", f"Simulated Win32 2560-byte limit exceeded ({len(value)} chars)", 503)
        self.store[key] = value

    def get(self, key: str) -> str:
        if key not in self.store:
            raise KeyError(key)
        return self.store[key]

    def delete(self, key: str) -> None:
        self.store.pop(key, None)


# ---------------------------------------------------------------------------
# 1. Official Endpoints & Scope Constants
# ---------------------------------------------------------------------------


def test_official_siwc_endpoints_match_oidc_discovery():
    assert OPENAI_AUTH_URL == "https://auth.openai.com/api/accounts/authorize"
    assert OPENAI_TOKEN_URL == "https://auth.openai.com/api/accounts/oauth/token"
    assert OPENAI_REVOKE_URL == "https://auth.openai.com/api/accounts/oauth/revoke"
    assert OPENAI_API_RESOURCE == "https://api.openai.com/v1"
    assert "resource.invoke" in OPENAI_SIWC_SCOPE.split()
    assert OPENAI_REQUIRED_USAGE_SCOPE in OPENAI_SIWC_SCOPE.split()


# ---------------------------------------------------------------------------
# 2. V12-001: Strict URL Parser Redirect URI Validation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad_uri",
    [
        "",
        "https://127.0.0.1:8765/api/v1/auth/openai/callback",
        "http://127.0.0.1:8765@evil.com/api/v1/auth/openai/callback",
        "http://user:pass@127.0.0.1:8765/api/v1/auth/openai/callback",
        "http://127.0.0.1.evil.com:8765/api/v1/auth/openai/callback",
        "http://localhost:8765/api/v1/auth/openai/callback",
        "http://0.0.0.0:8765/api/v1/auth/openai/callback",
        "http://127.0.0.1/api/v1/auth/openai/callback",
        "http://127.0.0.1:abc/api/v1/auth/openai/callback",
        "http://127.0.0.1:70000/api/v1/auth/openai/callback",
        "http://127.0.0.1:8765/",
        "http://127.0.0.1:8765/api/../evil",
        "http://127.0.0.1:8765/api/v1/auth/openai/callback?foo=bar",
        "http://127.0.0.1:8765/api/v1/auth/openai/callback#frag",
        " http://127.0.0.1:8765/api/v1/auth/openai/callback",
        "http://127.0.0.1:8765/api/v1/auth/openai/callback\r\n",
    ],
)
def test_v12_001_rejects_malformed_or_bypass_redirect_uris(bad_uri: str):
    with pytest.raises(Fault) as exc:
        validate_loopback_redirect_uri(bad_uri)
    assert exc.value.code == "oauth_redirect"


def test_v12_001_accepts_valid_loopback_redirect_uri():
    uri = "http://127.0.0.1:8765/api/v1/auth/openai/callback"
    assert validate_loopback_redirect_uri(uri) == uri


# ---------------------------------------------------------------------------
# 3. V12-002: Strict Granted Scope Verification (No Unconfirmed Defaults)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("returned_scope", [None, "", "openid profile email"])
def test_v12_002_missing_or_partial_scope_never_defaults_and_blocks_inference(mock_oidc, returned_scope):
    vault = _MemVault()
    api_calls: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        if str(req.url) == OPENAI_TOKEN_URL:
            body: dict = {
                "id_token": "MOCK",
                "access_token": "tok-limited",
                "refresh_token": "ref-limited",
                "expires_in": 3600,
            }
            if returned_scope is not None:
                body["scope"] = returned_scope
            return httpx.Response(200, json=body)
        api_calls.append(str(req.url))
        return httpx.Response(200, json={})

    oauth = OpenAIOAuthManager(vault=vault, transport=httpx.MockTransport(handler))
    started = oauth.start_login("http://127.0.0.1:8765/api/v1/auth/openai/callback")
    status = oauth.handle_callback(code="code-1", state=started["state"])

    assert status["connected"] is True
    assert status["has_direct_usage_scope"] is False
    assert OPENAI_REQUIRED_USAGE_SCOPE not in status["granted_scopes"]

    provider = ChatGPTOAuthProvider(oauth, transport=httpx.MockTransport(handler))
    with pytest.raises(Fault) as exc:
        provider.generate("gpt-5-mini", Request(task="P01", prompt="Hello", max_tokens=16))
    assert exc.value.code == "oauth_scope_missing"
    assert exc.value.status == 403
    assert api_calls == []


# ---------------------------------------------------------------------------
# 4. V12-003: Concurrent Refresh Token Protection
# ---------------------------------------------------------------------------


def test_v12_003_concurrent_refresh_executes_exactly_once(mock_oidc):
    vault = _MemVault()
    refresh_calls = 0
    call_lock = threading.Lock()

    def handler(req: httpx.Request) -> httpx.Response:
        nonlocal refresh_calls
        if str(req.url) == OPENAI_TOKEN_URL:
            body = parse_qs(req.content.decode())
            if body["grant_type"] == ["authorization_code"]:
                return httpx.Response(
                    200,
                    json={
                        "id_token": "MOCK",
                        "access_token": "tok-old",
                        "refresh_token": "ref-1",
                        "expires_in": 3600,
                        "scope": OPENAI_SIWC_SCOPE,
                    },
                )
            if body["grant_type"] == ["refresh_token"]:
                # Simulate network latency so concurrent threads collide without locking
                time.sleep(0.05)
                with call_lock:
                    refresh_calls += 1
                    assert body["refresh_token"] == ["ref-1"]
                return httpx.Response(
                    200,
                    json={
                        "access_token": "tok-fresh",
                        "refresh_token": "ref-2",
                        "expires_in": 3600,
                        "scope": OPENAI_SIWC_SCOPE,
                    },
                )
        return httpx.Response(404)

    oauth = OpenAIOAuthManager(vault=vault, transport=httpx.MockTransport(handler))
    started = oauth.start_login("http://127.0.0.1:8765/api/v1/auth/openai/callback")
    oauth.handle_callback(code="c1", state=started["state"])

    # Expire the stored token
    rec = oauth._load_record()
    assert rec is not None
    rec["expires_at"] = time.time() - 30
    oauth._save_record(rec)

    barrier = threading.Barrier(8)
    results: list[str] = []
    errors: list[Exception] = []

    def worker() -> None:
        try:
            barrier.wait()
            results.append(oauth.get_valid_access_token(require_usage_scope=True))
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    assert results == ["tok-fresh"] * 8
    assert refresh_calls == 1


# ---------------------------------------------------------------------------
# 5. Windows Credential Manager Size Limit (Chunked Vault Storage)
# ---------------------------------------------------------------------------


def test_chunked_vault_storage_handles_large_jwt_tokens_within_win32_limit(mock_oidc):
    # _MemVault enforces the exact real Win32 1280-char (2560 UTF-16 byte) ceiling
    vault = _MemVault(max_chars=1280)
    big_access = "eyJhbGciOiJSUzI1NiJ9." + ("A" * 2400) + ".sig"
    big_refresh = "rt_" + ("B" * 600)

    def handler(req: httpx.Request) -> httpx.Response:
        if str(req.url) == OPENAI_TOKEN_URL:
            return httpx.Response(
                200,
                json={
                    "id_token": "MOCK",
                    "access_token": big_access,
                    "refresh_token": big_refresh,
                    "expires_in": 3600,
                    "scope": OPENAI_SIWC_SCOPE,
                    "account_id": "acct_big",
                    "email": "owner@example.com",
                },
            )
        if str(req.url) == OPENAI_REVOKE_URL:
            return httpx.Response(200)
        return httpx.Response(404)

    oauth = OpenAIOAuthManager(vault=vault, transport=httpx.MockTransport(handler))
    started = oauth.start_login("http://127.0.0.1:8765/api/v1/auth/openai/callback")
    st = oauth.handle_callback(code="c-big", state=started["state"])

    assert st["connected"] is True
    assert st["vault_chunked"] is True
    assert oauth.get_valid_access_token(require_usage_scope=True) == big_access

    # Every stored vault entry respects the 1280-char Win32 limit
    for k, v in vault.store.items():
        assert len(v) <= 1280, f"Vault key {k} exceeded 1280 chars"

    # Logout cleans up manifest AND all chunk parts
    out = oauth.logout_and_revoke()
    assert out == {"logged_out": True, "revoked_remote": True}
    assert all(":part:" not in k for k in vault.store)
    assert oauth.vault_key not in vault.store


@pytest.mark.skipif(sys.platform != "win32", reason="Windows Credential Manager test only runs on Windows")
def test_real_windows_credential_manager_chunked_roundtrip():
    """Empirically verify > 3000-char OAuth bundle roundtrip on real WindowsVault."""
    test_key = "ASF:oauth:openai_unit_test_chunked"
    vault = WindowsVault()
    oauth = OpenAIOAuthManager(vault=vault, vault_key=test_key)
    big_record = {
        "access_token": "eyJ." + ("X" * 2600) + ".sig",
        "refresh_token": "rt_" + ("Y" * 700),
        "expires_at": time.time() + 3600,
        "scope": OPENAI_SIWC_SCOPE,
        "account_id": "acct_win",
        "email": "win@example.com",
        "client_id": "oaiapp_test123",
    }
    try:
        chunked = oauth._save_record(big_record)
        assert chunked is True
        loaded, is_chunked = oauth._load_record_with_meta()
        assert is_chunked is True
        assert loaded == big_record
    finally:
        oauth._delete_record()


# ---------------------------------------------------------------------------
# 6. Dynamic Client Registration (dynamic_agent_client -> oaiapp_*)
# ---------------------------------------------------------------------------


def test_dynamic_agent_client_persists_issued_oaiapp_client_id(mock_oidc):
    vault = _MemVault()
    seen_client_ids: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        if str(req.url) == OPENAI_TOKEN_URL:
            body = parse_qs(req.content.decode())
            seen_client_ids.append(body["client_id"][0])
            return httpx.Response(
                200,
                json={
                    "id_token": "MOCK",
                    "access_token": "tok-dyn",
                    "refresh_token": "ref-dyn",
                    "expires_in": 3600,
                    "scope": OPENAI_SIWC_SCOPE,
                    "client_id": "oaiapp_issued_999",
                },
            )
        if str(req.url) == OPENAI_REVOKE_URL:
            body = parse_qs(req.content.decode())
            seen_client_ids.append(body["client_id"][0])
            return httpx.Response(200)
        return httpx.Response(404)

    oauth = OpenAIOAuthManager(vault=vault, transport=httpx.MockTransport(handler))
    started = oauth.start_login("http://127.0.0.1:8765/api/v1/auth/openai/callback")
    qs = parse_qs(urlparse(started["auth_url"]).query)
    assert qs["client_id"] == [OPENAI_DEFAULT_CLIENT_ID]
    assert qs["ext_agent_host_id"][0].startswith("urn:uuid:")
    assert qs["agent_name_hint"] == ["AI Story Factory"]
    assert "nonce" in qs

    st = oauth.handle_callback(
        code="code-dyn",
        state=started["state"],
        client_id="oaiapp_issued_999",
    )
    assert st["id_token_verified"] is True
    assert oauth.client_id == "oaiapp_issued_999"

    # Subsequent login reuses oaiapp_issued_999 without agent_name_hint
    started2 = oauth.start_login("http://127.0.0.1:8765/api/v1/auth/openai/callback")
    qs2 = parse_qs(urlparse(started2["auth_url"]).query)
    assert qs2["client_id"] == ["oaiapp_issued_999"]
    assert "agent_name_hint" not in qs2

    oauth.logout_and_revoke()
    assert seen_client_ids == ["oaiapp_issued_999"] * 3  # exchange + revoke both tokens


# ---------------------------------------------------------------------------
# 7. Token Expiry Without Refresh Token & PoC Server End-to-End
# ---------------------------------------------------------------------------


def test_expired_token_without_refresh_token_raises_oauth_expired():
    vault = _MemVault()
    oauth = OpenAIOAuthManager(vault=vault)
    oauth._save_record(
        {
            "access_token": "tok-exp",
            "refresh_token": "",
            "expires_at": time.time() - 5,
            "scope": OPENAI_SIWC_SCOPE,
        }
    )
    with pytest.raises(Fault) as exc:
        oauth.get_valid_access_token(require_usage_scope=True)
    assert exc.value.code == "oauth_expired"
    assert exc.value.status == 401


def test_poc_server_login_callback_approved_request_refresh_and_logout(mock_oidc):
    vault = _MemVault()

    def handler(req: httpx.Request) -> httpx.Response:
        if str(req.url) == OPENAI_TOKEN_URL:
            body = parse_qs(req.content.decode())
            if body["grant_type"] == ["authorization_code"]:
                return httpx.Response(
                    200,
                    json={
                        "id_token": "MOCK",
                        "access_token": "tok-poc-1",
                        "refresh_token": "ref-poc-1",
                        "expires_in": 3600,
                        "scope": OPENAI_SIWC_SCOPE,
                        "account_id": "acct_poc",
                        "email": "owner@example.com",
                    },
                )
            if body["grant_type"] == ["refresh_token"]:
                return httpx.Response(
                    200,
                    json={
                        "access_token": "tok-poc-2",
                        "refresh_token": "ref-poc-2",
                        "expires_in": 3600,
                        "scope": OPENAI_SIWC_SCOPE,
                    },
                )
        if str(req.url) == f"{OPENAI_API_RESOURCE}/responses":
            return httpx.Response(
                200,
                headers={"x-ratelimit-remaining-requests": "99", "x-request-id": "req_test_1"},
                json={
                    "status": "completed",
                    "output": [
                        {
                            "type": "message",
                            "content": [
                                {
                                    "type": "output_text",
                                    "text": '{"status":"ok","mode":"ACCOUNT_MODE","summary_vi":"OK"}',
                                }
                            ],
                        }
                    ],
                    "usage": {"input_tokens": 18, "output_tokens": 14},
                },
            )
        if str(req.url) == OPENAI_REVOKE_URL:
            return httpx.Response(200)
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    oauth = OpenAIOAuthManager(vault=vault, transport=transport)
    provider = ChatGPTOAuthProvider(oauth, transport=transport)
    app = create_poc_app(oauth=oauth, provider=provider, port=8765)
    client = TestClient(app)
    csrf = app.state.csrf_token

    # Home page renders cleanly without exposing secrets
    home = client.get("/")
    assert home.status_code == 200
    assert "Sign in with ChatGPT" in home.text

    # CSRF enforced
    bad_start = client.post("/api/v1/auth/openai/start")
    assert bad_start.status_code == 403

    # Start OAuth login
    started = client.post("/api/v1/auth/openai/start", headers={"X-ASF-CSRF": csrf}).json()
    assert started["auth_url"].startswith(OPENAI_AUTH_URL)

    # Callback exchanges code & redirects to /?event=connected
    cb = client.get(
        "/api/v1/auth/openai/callback",
        params={"code": "auth-code-1", "state": started["state"]},
        follow_redirects=False,
    )
    assert cb.status_code == 302
    assert cb.headers["location"] == "/?event=connected"

    # Unapproved test request blocked
    unapproved = client.post(
        "/api/v1/auth/openai/test-request",
        headers={"X-ASF-CSRF": csrf},
        json={"approved": False, "model": "gpt-5-mini"},
    )
    assert unapproved.status_code == 400
    assert unapproved.json()["error"] == "approval_required"

    # Approved single request succeeds with structured JSON, 0 cost, no paid fallback
    approved = client.post(
        "/api/v1/auth/openai/test-request",
        headers={"X-ASF-CSRF": csrf},
        json={"approved": True, "model": "gpt-5-mini"},
    )
    assert approved.status_code == 200
    payload = approved.json()
    assert payload["ok"] is True
    assert payload["mode"] == "ACCOUNT_MODE"
    assert payload["cost_microusd"] == 0
    assert payload["paid_fallback"] is False
    assert payload["structured_json_valid"] is True
    assert payload["usage"] == {"input_tokens": 18, "output_tokens": 14}
    assert payload["quota_headers"]["x-ratelimit-remaining-requests"] == "99"

    # Refresh token succeeds
    ref = client.post("/api/v1/auth/openai/refresh", headers={"X-ASF-CSRF": csrf})
    assert ref.status_code == 200
    assert ref.json()["ok"] is True

    # Logout & revoke cleans vault
    out = client.post("/api/v1/auth/openai/logout", headers={"X-ASF-CSRF": csrf})
    assert out.status_code == 200
    assert out.json()["logged_out"] is True
    assert out.json()["revoked_remote"] is True
    assert out.json()["status"]["connected"] is False


def test_siwc_models_catalog_slug_schema_and_sse_responses():
    vault = _MemVault()

    def handler(req: httpx.Request) -> httpx.Response:
        if str(req.url) == f"{OPENAI_API_RESOURCE}/models":
            return httpx.Response(
                200,
                json={
                    "models": [
                        {"slug": "gpt-5.3", "display_name": "GPT-5.3", "visibility": "list"},
                        {"slug": "gpt-5.3-mini", "display_name": "GPT-5.3 Mini", "visibility": "list"},
                        {"slug": "internal-hidden", "display_name": "Hidden", "visibility": "hide"},
                    ]
                },
            )
        if str(req.url) == f"{OPENAI_API_RESOURCE}/responses":
            body = json.loads(req.content)
            assert body["store"] is False
            if not body.get("stream"):
                return httpx.Response(400, json={"error": {"message": "stream must be set to true"}})
            sse = (
                'event: response.output_text.delta\n'
                'data: {"type":"response.output_text.delta","delta":"{\\"ok\\":true}"}\n\n'
                'event: response.completed\n'
                'data: {"type":"response.completed","response":{"status":"completed","output":[{"type":"message","content":[{"type":"output_text","text":"{\\"ok\\":true}"}]}],"usage":{"input_tokens":10,"output_tokens":4}}}\n\n'
            )
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, text=sse)
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    oauth = OpenAIOAuthManager(vault=vault, transport=transport)
    oauth._save_record(
        {
            "access_token": "tok-live", "id_token_verified": True,
            "refresh_token": "ref-live",
            "expires_at": time.time() + 3600,
            "scope": OPENAI_SIWC_SCOPE,
        }
    )
    provider = ChatGPTOAuthProvider(oauth, transport=transport)
    assert provider.models() == ["gpt-5.3", "gpt-5.3-mini"]

    reply = provider.generate("gpt-5.3", Request(task="P01", prompt="Hi", max_tokens=32))
    assert reply.text == '{"ok":true}'
    assert reply.inputs == 10
    assert reply.outputs == 4
    assert reply.complete is True


def test_interrupted_vault_write_preserves_committed_generation(monkeypatch):
    vault = _MemVault()
    oauth = OpenAIOAuthManager(vault=vault)
    previous = {"access_token": "A" * 3000}
    oauth._save_record(previous)
    committed = dict(vault.store)
    put = vault.put

    def fail_manifest(key, value):
        if key == oauth.vault_key:
            raise OSError("MOCK interruption")
        put(key, value)

    monkeypatch.setattr(vault, "put", fail_manifest)
    with pytest.raises(OSError):
        oauth._save_record({"access_token": "B" * 4000})
    assert vault.store == committed
    assert oauth._load_record() == previous
    vault.delete(next(key for key in committed if ":part:" in key))
    assert oauth.status()["connected"] is False


def test_mock_multiprocess_rotation(tmp_path):
    import subprocess
    import sys
    from pathlib import Path

    vault, lock, counter = [tmp_path / name for name in ("vault", "lock", "counter")]
    vault.write_text(json.dumps({"ASF:oauth:openai": json.dumps({
        "access_token": "MOCK", "refresh_token": "MOCK", "expires_at": 0, "id_token_verified": True,
    })}), encoding="utf8")
    args = [sys.executable, Path(__file__).with_name("_account_xproc_worker.py"),
            vault, lock, counter, str(time.time() + 1)]
    workers = [subprocess.Popen(args) for _ in range(3)]
    assert [worker.wait(timeout=30) for worker in workers] == [0] * 3
    assert len(counter.read_text(encoding="utf8").splitlines()) == 1


@pytest.mark.parametrize("change", [{}, {"iss": "MOCK_OTHER"}, {"aud": "MOCK_OTHER"},
                                     {"azp": "MOCK_OTHER"}, {"nonce": "MOCK_OTHER"},
                                     {"exp": 2}, {"iat": 2000}, {"nbf": 2000}])
def test_mock_oidc_claims(monkeypatch, change):
    import base64
    from backend.app.ai import oauth_openai as oauth

    def encode(value):
        return base64.urlsafe_b64encode(json.dumps(value).encode()).decode().rstrip("=")

    claims = dict(iss="MOCK", aud="MOCK", sub="MOCK", nonce="MOCK", exp=1200, iat=800)
    token = ".".join(map(encode, ({"alg": "RS256"}, claims | change, "MOCK")))
    options = dict(jwks_keys=[{}], expected_issuer="MOCK", expected_audiences={"MOCK"},
                   expected_nonce="MOCK", now=1000)
    with pytest.raises(Fault):
        oauth.verify_oidc_id_token(token, **options)
    monkeypatch.setattr(oauth, "verify_rs256_signature", lambda *args: True)
    if change:
        with pytest.raises(Fault):
            oauth.verify_oidc_id_token(token, **options)
    else:
        assert oauth.verify_oidc_id_token(token, **options) == claims


def test_login_requires_oidc_and_consumes_state_once():
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json={"access_token": "MOCK"}))
    oauth = OpenAIOAuthManager(vault=_MemVault(), transport=transport)
    state = oauth.start_login("http://127.0.0.1:8765/callback")["state"]
    for code in ("oauth_id_token_invalid", "oauth_state"):
        with pytest.raises(Fault) as fault:
            oauth.handle_callback(state=state, code="MOCK")
        assert fault.value.code == code
        assert oauth.status()["state"] == "DISCONNECTED"


def test_inference_blocked_before_session_access():
    oauth = OpenAIOAuthManager(vault=_MemVault())
    with pytest.raises(Fault) as fault:
        ChatGPTOAuthProvider(oauth).generate("MOCK", Request(task="P01", prompt="MOCK"))
    assert fault.value.code == "account_included_only"
