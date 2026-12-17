"""Official OpenAI Sign in with ChatGPT (OAuth 2.0 + OIDC + PKCE S256) — V1.2 Hardened.

Security & Policy Invariants (P1 & P2):
- Official OAuth 2.0 + OIDC + PKCE S256 loopback only (verified against
  https://auth.openai.com/.well-known/openid-configuration).
- Cryptographic OIDC ID Token verification (RS256 via JWKS, iss, aud/azp, exp/iat/nbf, nonce)
  using zero-dependency RFC 8017 PKCS#1 v1.5 SHA-256 verification.
- Strict URL-parser validation of loopback redirect URI (V12-001).
- Strict verification of actually granted scopes; never defaults unconfirmed scopes (V12-002).
- Intra-process RLock + cross-process file lock around token refresh rotation (V12-003).
- Crash-safe generation-versioned chunked Windows Credential Manager storage
  (<= 1000 UTF-16 chars / 2000 bytes per entry, safely below Win32 2560-byte limit).
- ZERO-SURPRISE-BILLING:
  - Never uses API keys in ACCOUNT_MODE.
  - Never purchases credits or falls back to API_MODE.
  - Enforces quota cooldown (WAITING_QUOTA) to prevent retry loops; optional LOCAL_MODE
    handoff only when explicitly approved by Project Owner.
- Zero cookie/session scraping, zero passwords, zero undocumented internal endpoints,
  zero token logging.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import math
import os
import secrets
import tempfile
import threading
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import unquote, urlencode, urlsplit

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
OPENAI_JWKS_URL = "https://auth.openai.com/.well-known/jwks.json"
OPENAI_USAGE_SETTINGS_URL = "https://chatgpt.com/settings/usage"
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
MAX_VAULT_CHUNK_CHARS = 1000

# ASN.1 DER DigestInfo prefix for SHA-256 (RFC 8017 §9.2)
_SHA256_DIGEST_INFO_PREFIX = bytes.fromhex("3031300d060960864801650304020105000420")


# Direct usage scope alone does not demonstrate exclusion of additional credits.
LIVE_INFERENCE_ENABLED = False


class QuotaExhaustedError(Fault):
    """Raised when ChatGPT subscription quota (5h window / weekly cap) or rate limit is hit."""

    def __init__(self, message: str, retry_after: int = 60, state: str = "WAITING_QUOTA"):
        super().__init__("account_quota_exhausted", message, status=429, delay=max(1, int(retry_after)))
        self.account_state = state


def resolve_quota_action(*, retry_after: int, owner_allow_local_fallback: bool = False) -> dict[str, Any]:
    """Deterministic ZERO-SURPRISE-BILLING policy when ChatGPT subscription quota is exhausted.

    NEVER transitions to API_MODE. Either pauses in WAITING_QUOTA or switches to LOCAL_MODE
    only if Project Owner explicitly opted in.
    """
    if owner_allow_local_fallback:
        return {
            "action": "SWITCH_LOCAL_MODE",
            "target_mode": "LOCAL_MODE",
            "paid_fallback": False,
            "retry_after": max(1, int(retry_after)),
        }
    return {
        "action": "WAITING_QUOTA",
        "target_mode": "ACCOUNT_MODE",
        "paid_fallback": False,
        "retry_after": max(1, int(retry_after)),
    }


def validate_loopback_redirect_uri(redirect_uri: str) -> str:
    """Strictly validate an OAuth 2.0 loopback redirect URI using urllib.parse.urlsplit (V12-001)."""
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
    decoded_path = unquote(parsed.path)
    if "\\" in parsed.path or "\\" in decoded_path or ".." in parsed.path.split("/") or ".." in decoded_path.split("/"):
        raise Fault("oauth_redirect", "OAuth redirect URI không được chứa path traversal.", 400)
    return redirect_uri


def generate_pkce_pair() -> tuple[str, str]:
    """Generate RFC 7636 PKCE (code_verifier, S256 code_challenge)."""
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode("ascii")
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def _b64url_decode(segment: str) -> bytes:
    if not segment or not segment.isascii():
        raise ValueError("Invalid base64url")
    decoded = base64.b64decode(segment + "=" * (-len(segment) % 4), altchars=b"-_", validate=True)
    if base64.urlsafe_b64encode(decoded).rstrip(b"=").decode() != segment:
        raise ValueError("Invalid base64url")
    return decoded


def verify_rs256_signature(signing_input: bytes, signature: bytes, jwk: dict[str, Any]) -> bool:
    """Verify RSASSA-PKCS1-v1_5 SHA-256 signature (RFC 8017 §8.2.2) against an RSA JWK."""
    if not isinstance(jwk, dict) or jwk.get("kty") != "RSA":
        return False
    n_b64 = jwk.get("n")
    e_b64 = jwk.get("e")
    if not isinstance(n_b64, str) or not isinstance(e_b64, str):
        return False
    try:
        n = int.from_bytes(_b64url_decode(n_b64), "big")
        e = int.from_bytes(_b64url_decode(e_b64), "big")
    except Exception:
        return False
    if n.bit_length() < 2048 or e < 3 or e % 2 == 0:
        return False
    k = (n.bit_length() + 7) // 8
    if len(signature) != k:
        return False
    s = int.from_bytes(signature, "big")
    if s >= n:
        return False
    em = pow(s, e, n).to_bytes(k, "big")
    digest = hashlib.sha256(signing_input).digest()
    t = _SHA256_DIGEST_INFO_PREFIX + digest
    ps_len = k - len(t) - 3
    if ps_len < 8:
        return False
    expected = b"\x00\x01" + (b"\xff" * ps_len) + b"\x00" + t
    return hmac.compare_digest(em, expected)


def verify_oidc_id_token(
    id_token: str,
    *,
    jwks_keys: list[dict[str, Any]],
    expected_issuer: str,
    expected_audiences: set[str],
    expected_nonce: str,
    now: float | None = None,
    clock_skew_s: int = 60,
) -> dict[str, Any]:
    """Cryptographically verify an OIDC ID Token (RS256 signature, iss, aud/azp, exp/iat/nbf, nonce)."""
    if not isinstance(id_token, str) or id_token.count(".") != 2:
        raise Fault("oauth_id_token_invalid", "ID Token không đúng định dạng JWT 3 phần.", 401)
    header_b64, payload_b64, sig_b64 = id_token.split(".")
    try:
        header = json.loads(_b64url_decode(header_b64).decode("utf-8"))
        claims = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        signature = _b64url_decode(sig_b64)
    except Exception:
        raise Fault("oauth_id_token_invalid", "Không giải mã được cấu trúc ID Token.", 401) from None

    if not isinstance(header, dict) or not isinstance(claims, dict):
        raise Fault("oauth_id_token_invalid", "Header hoặc payload ID Token không hợp lệ.", 401)

    if header.get("alg") != "RS256":
        raise Fault("oauth_id_token_invalid", "Thuật toán ID Token không được phép.", 401)

    kid = header.get("kid")
    candidates = [
        k
        for k in jwks_keys
        if isinstance(k, dict)
        and k.get("use", "sig") == "sig"
        and k.get("alg", "RS256") == "RS256"
        and (not kid or k.get("kid") == kid)
    ]
    if not candidates:
        raise Fault("oauth_id_token_invalid", "Không tìm thấy khóa JWKS phù hợp với kid của ID Token.", 401)

    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    if not any(verify_rs256_signature(signing_input, signature, k) for k in candidates):
        raise Fault("oauth_id_token_invalid", "Chữ ký RS256 của ID Token không hợp lệ.", 401)

    if claims.get("iss") != expected_issuer:
        raise Fault("oauth_id_token_invalid", "Issuer của ID Token không khớp auth.openai.com.", 401)

    aud = claims.get("aud")
    if isinstance(aud, str):
        aud_list = [aud]
    elif isinstance(aud, list) and all(isinstance(a, str) for a in aud):
        aud_list = aud
    else:
        raise Fault("oauth_id_token_invalid", "Audience (aud) của ID Token không hợp lệ.", 401)

    if not any(a in expected_audiences for a in aud_list):
        raise Fault("oauth_id_token_invalid", "Audience (aud) của ID Token không khớp client_id.", 401)

    if len(aud_list) > 1 or "azp" in claims:
        azp = claims.get("azp")
        if not isinstance(azp, str) or azp not in expected_audiences:
            raise Fault("oauth_id_token_invalid", "Authorized party (azp) của ID Token không khớp client_id.", 401)

    if not isinstance(claims.get("sub"), str) or not claims["sub"]:
        raise Fault("oauth_id_token_invalid", "Thiếu định danh OIDC.", 401)
    for key in ("exp", "iat", "nbf"):
        if key in claims and (type(claims[key]) not in (int, float) or not math.isfinite(claims[key])):
            raise Fault("oauth_id_token_invalid", "Thời gian OIDC không hợp lệ.", 401)
    ts = time.time() if now is None else float(now)
    exp = claims.get("exp")
    if not isinstance(exp, (int, float)) or ts >= float(exp) + clock_skew_s:
        raise Fault("oauth_id_token_invalid", "ID Token đã hết hạn (exp).", 401)

    iat = claims.get("iat")
    if not isinstance(iat, (int, float)) or float(iat) > ts + clock_skew_s:
        raise Fault("oauth_id_token_invalid", "Thời điểm phát hành ID Token (iat) không hợp lệ.", 401)

    nbf = claims.get("nbf")
    if nbf is not None and (not isinstance(nbf, (int, float)) or float(nbf) > ts + clock_skew_s):
        raise Fault("oauth_id_token_invalid", "ID Token chưa đến hiệu lực (nbf).", 401)

    token_nonce = claims.get("nonce")
    if not isinstance(token_nonce, str) or not token_nonce.isascii() or not expected_nonce or not hmac.compare_digest(token_nonce, expected_nonce):
        raise Fault("oauth_id_token_invalid", "Nonce của ID Token không khớp phiên đăng nhập.", 401)

    return claims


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


class _CrossProcessLock:
    """Combines an intra-process RLock with a cross-process OS file lock for multi-worker refresh safety."""

    def __init__(self, lock_path: Path) -> None:
        self._thread_lock = threading.RLock()
        self._lock_path = lock_path
        self._depth = 0
        self._fh: Any = None

    @contextmanager
    def acquire(self) -> Iterator[None]:
        with self._thread_lock:
            self._depth += 1
            try:
                if self._depth == 1:
                    self._lock_path.parent.mkdir(parents=True, exist_ok=True)
                    fh = open(self._lock_path, "a+b")
                    try:
                        if os.name == "nt":
                            import msvcrt

                            fh.seek(0)
                            if os.path.getsize(self._lock_path) == 0:
                                fh.write(b"\x00")
                                fh.flush()
                            fh.seek(0)
                            msvcrt.locking(fh.fileno(), msvcrt.LK_LOCK, 1)
                        else:
                            import fcntl

                            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
                        self._fh = fh
                    except Exception:
                        fh.close()
                        raise
                yield
            finally:
                self._depth -= 1
                if self._depth == 0 and self._fh is not None:
                    fh = self._fh
                    self._fh = None
                    try:
                        if os.name == "nt":
                            import msvcrt

                            fh.seek(0)
                            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
                        else:
                            import fcntl

                            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
                    except Exception:
                        pass
                    finally:
                        fh.close()


@dataclass(frozen=True)
class PendingAuthState:
    state: str
    nonce: str
    code_verifier: str
    redirect_uri: str
    client_id: str
    created_at: float


class OpenAIOAuthManager:
    """Manages OAuth 2.0 PKCE loopback login, ID token verification, cross-process refresh, revoke, and atomic chunked vault storage."""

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
        lock_path: Path | None = None,
    ) -> None:
        self.vault = vault or WindowsVault()
        self._explicit_client_id = client_id.strip() if isinstance(client_id, str) and client_id.strip() else None
        self.agent_name_hint = agent_name_hint
        self.transport = transport
        self.timeout = timeout
        self.vault_key = vault_key
        self.max_vault_chunk_chars = max(64, int(max_vault_chunk_chars))
        self._pending: dict[str, PendingAuthState] = {}
        key_hash = hashlib.sha256(vault_key.encode("utf-8")).hexdigest()[:16]
        resolved_lock = lock_path or (Path(tempfile.gettempdir()) / f"asf_oauth_{key_hash}.lock")
        self._lock = _CrossProcessLock(resolved_lock)
        self._jwks_cache: tuple[float, list[dict[str, Any]]] | None = None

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

    def _part_key(self, index: int, gen: str | None = None) -> str:
        if gen:
            return f"{self.vault_key}:g:{gen}:part:{index}"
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

    def _read_manifest(self) -> dict[str, Any] | None:
        try:
            raw = self.vault.get(self.vault_key)
        except Exception:
            return None
        if not raw:
            return None
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return None
        if isinstance(data, dict) and data.get("__chunked__") is True:
            return data
        return None

    def _delete_manifest_parts(self, manifest: dict[str, Any] | None) -> None:
        if not manifest:
            return
        parts = int(manifest.get("parts", 0))
        gen = manifest.get("gen") if isinstance(manifest.get("gen"), str) else None
        for idx in range(parts):
            self._safe_delete_key(self._part_key(idx, gen=gen))

    def _save_record(self, record: dict[str, Any]) -> bool:
        """Crash-safe atomic persistence to WindowsVault with generation-versioned chunking.

        Writes all new chunks under a fresh generation tag BEFORE atomically swapping the
        manifest key, then cleans up the previous generation. Power loss mid-write leaves
        the previous generation intact.
        """
        serialized = json.dumps(record, separators=(",", ":"), ensure_ascii=True)
        old_manifest = self._read_manifest()

        if len(serialized) <= self.max_vault_chunk_chars:
            self.vault.put(self.vault_key, serialized)
            self._delete_manifest_parts(old_manifest)
            return False

        gen = secrets.token_hex(16)
        chunks = [
            serialized[i : i + self.max_vault_chunk_chars]
            for i in range(0, len(serialized), self.max_vault_chunk_chars)
        ]
        try:
            for idx, chunk in enumerate(chunks):
                self.vault.put(self._part_key(idx, gen=gen), chunk)

            manifest = {
                "__chunked__": True,
                "v": 2,
                "gen": gen,
                "parts": len(chunks),
                "sha256": hashlib.sha256(serialized.encode("utf-8")).hexdigest(),
            }
            self.vault.put(self.vault_key, json.dumps(manifest, separators=(",", ":")))
        except Exception:
            for idx in range(len(chunks)):
                self._safe_delete_key(self._part_key(idx, gen=gen))
            raise
        self._delete_manifest_parts(old_manifest)
        return True

    def _safe_delete_key(self, key: str) -> None:
        try:
            self.vault.delete(key)
        except Exception:
            pass

    def _load_record_with_meta(self) -> tuple[dict[str, Any] | None, bool]:
        """Load OAuth record from vault (verifying SHA-256 across chunks). Returns (record, is_chunked)."""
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
            parts = data.get("parts", 0)
            gen = data.get("gen") if isinstance(data.get("gen"), str) else None
            expected_sha = data.get("sha256", "")
            if type(parts) is not int or not 1 <= parts <= 512:
                return None, True
            buf: list[str] = []
            for idx in range(parts):
                try:
                    part = self.vault.get(self._part_key(idx, gen=gen))
                except Exception:
                    return None, True
                if not isinstance(part, str):
                    return None, True
                buf.append(part)
            joined = "".join(buf)
            if not expected_sha or hashlib.sha256(joined.encode("utf-8")).hexdigest() != expected_sha:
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

    def _delete_record(self, *, clear_client_registration: bool = False) -> None:
        old_manifest = self._read_manifest()
        self._delete_manifest_parts(old_manifest)
        self.vault.delete(self.vault_key)
        if clear_client_registration:
            self._safe_delete_key(self._client_id_key())

    def _fetch_jwks(self, *, force_refresh: bool = False) -> list[dict[str, Any]]:
        now = time.time()
        if not force_refresh and self._jwks_cache is not None:
            cached_at, keys = self._jwks_cache
            if (now - cached_at) < 3600:
                return keys
        with self._http() as client:
            res = client.get(OPENAI_JWKS_URL)
        if res.status_code != 200:
            raise Fault("oauth_jwks", f"Không tải được JWKS từ OpenAI ({res.status_code}).", 502)
        body = res.json()
        keys = body.get("keys") if isinstance(body, dict) else None
        if not isinstance(keys, list) or not keys:
            raise Fault("oauth_jwks", "Phản hồi JWKS từ OpenAI rỗng hoặc không hợp lệ.", 502)
        self._jwks_cache = (now, keys)
        return keys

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
        """Create authorization URL with PKCE S256, CSRF state, and OIDC nonce. Loopback redirect only."""
        validated_uri = validate_loopback_redirect_uri(redirect_uri)
        effective_client_id = (
            client_id_override.strip()
            if isinstance(client_id_override, str) and client_id_override.strip()
            else self.client_id
        )

        state = secrets.token_urlsafe(24)
        nonce = secrets.token_urlsafe(16)
        verifier, challenge = generate_pkce_pair()
        with self._lock.acquire():
            now = time.time()
            self._pending = {k: v for k, v in self._pending.items() if (now - v.created_at) <= 600}
            self._pending[state] = PendingAuthState(
                state=state,
                nonce=nonce,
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
            "nonce": nonce,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        if effective_client_id == OPENAI_DEFAULT_CLIENT_ID:
            params["ext_agent_host_id"] = self._get_or_create_host_id()
            params["agent_name_hint"] = self.agent_name_hint

        return {
            "auth_url": f"{OPENAI_AUTH_URL}?{urlencode(params)}",
            "state": state,
            "nonce": nonce,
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
        """Verify CSRF state, exchange code with PKCE verifier, verify OIDC ID Token, and store atomically."""
        with self._lock.acquire():
            pending = self._pending.pop(state, None)

        if pending is None or (time.time() - pending.created_at) > 600:
            raise Fault("oauth_state", "Phiên đăng nhập OAuth không hợp lệ hoặc đã hết hạn.", 400)

        if error:
            raise Fault("oauth_denied", "OpenAI từ chối cấp quyền OAuth.", 400)

        if not isinstance(code, str) or not code.strip():
            raise Fault("oauth_callback", "Callback OAuth thiếu authorization code.", 400)

        exchange_client_id = (
            client_id.strip() if isinstance(client_id, str) and client_id.strip() else pending.client_id
        )

        if exchange_client_id != pending.client_id and not (
            pending.client_id == OPENAI_DEFAULT_CLIENT_ID and exchange_client_id.startswith("oaiapp_")
        ):
            raise Fault("oauth_client", "Client OAuth không khớp phiên.", 400)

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

        issued_client_id = (
            str(payload["client_id"]).strip()
            if isinstance(payload.get("client_id"), str) and payload["client_id"].strip()
            else exchange_client_id
        )

        if issued_client_id != exchange_client_id and not (
            exchange_client_id == OPENAI_DEFAULT_CLIENT_ID and issued_client_id.startswith("oaiapp_")
        ):
            raise Fault("oauth_client", "Client OAuth không khớp phiên.", 400)

        id_token = payload.get("id_token")
        if not isinstance(id_token, str) or not id_token.strip():
            raise Fault("oauth_id_token_invalid", "Thiếu ID Token OIDC.", 401)
        expected_auds = {issued_client_id}
        keys = self._fetch_jwks()
        try:
            id_claims = verify_oidc_id_token(
                id_token,
                jwks_keys=keys,
                expected_issuer=OPENAI_ISSUER,
                expected_audiences=expected_auds,
                expected_nonce=pending.nonce,
            )
        except Fault as exc:
            # Retry once with fresh JWKS in case OpenAI rotated signing keys
            if "kid" in str(exc).lower() or "chữ ký" in str(exc).lower():
                keys = self._fetch_jwks(force_refresh=True)
                id_claims = verify_oidc_id_token(
                    id_token,
                    jwks_keys=keys,
                    expected_issuer=OPENAI_ISSUER,
                    expected_audiences=expected_auds,
                    expected_nonce=pending.nonce,
                )
            else:
                raise
        # V12-002: NEVER default granted scope to OPENAI_SIWC_SCOPE if omitted by server.
        raw_scope = payload.get("scope")
        granted_scopes = parse_scopes(raw_scope if isinstance(raw_scope, str) else "")
        granted_scope_str = " ".join(granted_scopes)


        expires_in = int(payload.get("expires_in", 3600))
        record = {
            "access_token": access_token,
            "refresh_token": payload.get("refresh_token", ""),
            "expires_at": time.time() + max(0, expires_in),
            "scope": granted_scope_str,
            "client_id": issued_client_id,
            "id_token_verified": bool(id_claims),
        }
        with self._lock.acquire():
            chunked = self._save_record(record)
            self._persist_client_id(issued_client_id)
        return self.public_status(record, vault_chunked=chunked)

    def get_valid_access_token(
        self,
        *,
        require_usage_scope: bool = False,
        force_refresh: bool = False,
    ) -> str:
        """Return a non-expired access token, refreshing safely under cross-process lock (V12-003)."""
        with self._lock.acquire():
            # Read the manifest and its chunks under the same lock as rotation.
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
                if "invalid_grant" in err_detail.lower() or res.status_code in (400, 401, 403):
                    raise Fault(
                        "oauth_consent_revoked" if "invalid_grant" in err_detail.lower() else "oauth_refresh",
                        f"Làm mới token OAuth thất bại ({res.status_code}){err_detail}. Vui lòng đăng nhập lại.",
                        401,
                    )
                raise Fault("oauth_refresh", f"Làm mới token OAuth thất bại ({res.status_code}){err_detail}.", 502)

            payload = res.json()
            new_token = payload.get("access_token")
            if not new_token:
                raise Fault("oauth_refresh", "Phản hồi refresh thiếu access_token.", 502)

            record["access_token"] = new_token
            if payload.get("refresh_token"):
                record["refresh_token"] = payload["refresh_token"]
            if isinstance(payload.get("scope"), str):
                record["scope"] = " ".join(parse_scopes(payload["scope"]))
            record["expires_at"] = time.time() + max(0, int(payload.get("expires_in", 3600)))
            self._save_record(record)

            if require_usage_scope:
                self._assert_usage_scope(record)
            return str(new_token)

    @staticmethod
    def _assert_usage_scope(record: dict[str, Any]) -> None:
        """Fail-closed if the required direct-usage scope was not actually granted (V12-002)."""
        if record.get("id_token_verified") is not True:
            raise Fault("oauth_expired", "Cần đăng nhập lại để xác minh danh tính.", 401)
        granted = set(parse_scopes(record.get("scope")))
        if OPENAI_REQUIRED_USAGE_SCOPE not in granted:
            raise Fault(
                "oauth_scope_missing",
                f"Token tài khoản ChatGPT chưa được cấp quyền '{OPENAI_REQUIRED_USAGE_SCOPE}' "
                "Không tự mặc định quyền và không fallback sang Paid API.",
                403,
            )

    def logout_and_revoke(self, *, clear_client_registration: bool = False) -> dict[str, bool]:
        """Revoke refresh & access tokens at OpenAI (best-effort) and wipe all vault entries."""
        with self._lock.acquire():
            self._pending.clear()
            record = self._load_record()
            revoked_remote = False
            if record:
                revoke_client_id = str(record.get("client_id") or self.client_id)
                tokens = [t for t in (record.get("refresh_token"), record.get("access_token")) if t]
                seen: set[str] = set()
                revoked_remote = bool(tokens)
                for tok in tokens:
                    if tok in seen:
                        continue
                    seen.add(tok)
                    try:
                        with self._http() as client:
                            r = client.post(
                                OPENAI_REVOKE_URL,
                                data={"client_id": revoke_client_id, "token": tok},
                            )
                            if r.status_code not in (200, 204):
                                revoked_remote = False
                    except httpx.HTTPError:
                        revoked_remote = False
            self._delete_record(clear_client_registration=clear_client_registration)
            return {"logged_out": True, "revoked_remote": revoked_remote}

    @staticmethod
    def public_status(record: dict[str, Any] | None, *, vault_chunked: bool = False) -> dict[str, Any]:
        """Safe status payload without ever exposing tokens."""
        if not record or not record.get("access_token"):
            return {
                "connected": False,
                "state": "DISCONNECTED",
                "mode": "ACCOUNT_MODE",
                "scope": "",
                "granted_scopes": [],
                "has_direct_usage_scope": False,
                "has_refresh_token": False,
                "id_token_verified": False,
                "expires_at": None,
                "expired": False,
                "vault_chunked": False,
                "usage_settings_url": OPENAI_USAGE_SETTINGS_URL,
            }
        granted = [scope for scope in parse_scopes(record.get("scope")) if scope in OPENAI_SIWC_SCOPE.split()]
        expires_at = record.get("expires_at")
        expired = bool(expires_at is not None and float(expires_at) <= time.time())
        return {
            "connected": True,
            "state": ("SESSION_EXPIRED" if expired else
                      "SCOPE_MISSING" if OPENAI_REQUIRED_USAGE_SCOPE not in granted else
                      "CONNECTED" if record.get("id_token_verified") else "SESSION_EXPIRED"),
            "mode": "ACCOUNT_MODE",
            "scope": " ".join(granted),
            "granted_scopes": granted,
            "has_direct_usage_scope": OPENAI_REQUIRED_USAGE_SCOPE in granted,
            "has_refresh_token": bool(record.get("refresh_token")),
            "id_token_verified": bool(record.get("id_token_verified", False)),
            "expires_at": expires_at,
            "expired": expired,
            "vault_chunked": vault_chunked,
            "usage_settings_url": OPENAI_USAGE_SETTINGS_URL,
        }

    def status(self) -> dict[str, Any]:
        with self._lock.acquire():
            rec, chunked = self._load_record_with_meta()
        return self.public_status(rec, vault_chunked=chunked)


def _extract_oauth_error(res: httpx.Response) -> str:
    """Allowlisted classifications only. Do not surface arbitrary server text."""
    try:
        error = res.json().get("error")
        if isinstance(error, dict):
            error = error.get("code") or error.get("type")
        if error in ("invalid_grant", "token_revoked", "consent_revoked", "rate_limit_exceeded"):
            return f" [{error}]"
    except (ValueError, AttributeError):
        pass
    return ""


class ChatGPTOAuthProvider(BaseLLMProvider):
    """Account-mode OpenAI provider backed exclusively by official Sign in with ChatGPT OAuth tokens.

    ZERO-SURPRISE-BILLING guarantees:
    - Never reads or uses OPENAI_API_KEY or any paid API credential.
    - Blocks live usage pending a verifiable included-only entitlement.
    - Enforces local cooldown on 429/quota exhaustion to prevent retry spam.
    - Never purchases extra credits or falls back to API_MODE.
    """

    mode = "ACCOUNT_MODE"
    usage_type = "included_plan_usage"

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
        self._quota_cooldown_until: float = 0.0
        self._quota_cooldown_state: str = "WAITING_QUOTA"

    @property
    def quota_cooldown_remaining(self) -> int:
        rem = self._quota_cooldown_until - time.time()
        return max(0, math.ceil(rem)) if rem > 0 else 0

    def clear_cooldown(self) -> None:
        self._quota_cooldown_until = 0.0
        self._quota_cooldown_state = "WAITING_QUOTA"

    def _send(self, path: str, body: dict | None = None) -> dict[str, Any]:
        # Anti-retry-loop guard: do not hammer OpenAI while in WAITING_QUOTA cooldown
        rem = self.quota_cooldown_remaining
        if rem > 0:
            raise QuotaExhaustedError(
                f"Đang trong thời gian chờ hạn mức ({self._quota_cooldown_state}, còn {rem}s). Không retry liên tục và không fallback Paid API.",
                retry_after=rem,
                state=self._quota_cooldown_state,
            )

        if not LIVE_INFERENCE_ENABLED and not isinstance(self.transport, httpx.MockTransport):
            raise Fault("account_included_only", "Chưa xác minh giới hạn chỉ dùng hạn mức trong gói.", 403)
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
            state = "RATE_LIMITED" if "rate_limit_exceeded" in _extract_oauth_error(res) else "WAITING_QUOTA"
            self._quota_cooldown_until = time.time() + max(1, retry_after)
            self._quota_cooldown_state = state
            raise QuotaExhaustedError(
                f"Đã chạm hạn mức gói ChatGPT ({state}). Không tự chuyển sang API_MODE trả phí.",
                retry_after=retry_after,
                state=state,
            )
        if res.status_code in (401, 403):
            detail = _extract_oauth_error(res)
            code = "oauth_consent_revoked" if "revok" in detail.lower() else "oauth_auth"
            raise Fault(
                code,
                f"Token tài khoản ChatGPT bị từ chối, đã thu hồi hoặc thiếu scope{detail}.",
                res.status_code,
            )
        if res.status_code >= 500:
            raise Fault("upstream_5xx", f"Lỗi tạm thời từ OpenAI ({res.status_code}).", 502)
        if res.status_code >= 400:
            detail = _extract_oauth_error(res)
            raise Fault("upstream_4xx", f"Yêu cầu không hợp lệ ({res.status_code}){detail}.", res.status_code)
        if 300 <= res.status_code < 400:
            raise Fault("upstream_redirect", f"OpenAI trả về redirect ({res.status_code}).", 502)
        ctype = (res.headers.get("content-type") or "").lower()
        text = res.text or ""
        if "text/event-stream" in ctype or text.lstrip().startswith(("event:", "data:")):
            return _parse_responses_sse(text)
        try:
            return res.json()
        except json.JSONDecodeError:
            raise Fault(
                "upstream_non_json",
                f"OpenAI trả về HTTP {res.status_code} ({ctype or 'no-content-type'}) không phải JSON",
                502,
            ) from None

    def models(self) -> list[str]:
        data = self._send("/models")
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
        body["stream"] = True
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
            complete=(data.get("status") == "completed" and not data.get("incomplete_details")
                      and bool("".join(chunks).strip())
                      and all(item.get("status", "completed") == "completed" for item in data.get("output", []))),
        )


def _parse_responses_sse(raw_sse: str) -> dict[str, Any]:
    """Parse OpenAI Responses API Server-Sent Events into a standard response payload.

    Explicitly preserves `status` from terminal `response.completed` / `response.incomplete` /
    `response.failed` events so truncated/incomplete streams are NEVER accepted as complete.
    """
    terminal: dict[str, Any] | None = None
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
        elif etype in ("response.completed", "response.done", "response.incomplete", "response.failed") and isinstance(
            evt.get("response"), dict
        ):
            if terminal is not None or etype != "response.completed":
                return {"status": "incomplete", "output": [], "usage": {}}
            terminal = evt["response"]
        elif etype == "error":
            return {"status": "failed", "output": [], "usage": {}}
    if terminal is not None:
        if not terminal.get("output") and deltas:
            terminal = dict(terminal)
            terminal["output"] = [{"type": "message", "status": "completed", "content": [{"type": "output_text", "text": "".join(deltas)}]}]
        return terminal
    # Stream ended WITHOUT a terminal response.completed event -> mark incomplete (fail-closed!)
    return {
        "status": "incomplete",
        "output": [{"type": "message", "content": [{"type": "output_text", "text": "".join(deltas)}]}],
        "usage": {},
    }
