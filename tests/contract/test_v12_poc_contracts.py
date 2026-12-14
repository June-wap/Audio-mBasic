"""V1.2 PoC Contract Tests (Account Mode OAuth PKCE, Local LLM, Local Piper TTS, GPU Coordinator).

100% offline/deterministic (uses httpx.MockTransport and fake local binary runner; 0 paid calls).
"""

from __future__ import annotations

import io
import json
import subprocess
import time
import wave
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from backend.app.ai.contracts import Fault, Request
from backend.app.ai.local_llm import LOCAL_DIGESTS, LocalOpenAIProvider, validate_loopback_url
from backend.app.ai.oauth_openai import (
    ChatGPTOAuthProvider,
    OPENAI_SIWC_SCOPE,
    OpenAIOAuthManager,
    QuotaExhaustedError,
    VAULT_KEY_OPENAI_OAUTH,
)
from backend.app.core.gpu_coordinator import GPUBusyError, GPUCoordinator
from backend.app.tts.contracts import TTSFault, TTSRequest
from backend.app.tts.local_piper import PiperTTSProvider


class _MemVault:
    def __init__(self) -> None:
        self.store: dict[str, str] = {}

    def put(self, key: str, value: str) -> None:
        self.store[key] = value

    def get(self, key: str) -> str:
        if key not in self.store:
            raise KeyError(key)
        return self.store[key]

    def delete(self, key: str) -> None:
        self.store.pop(key, None)


def _make_wav_bytes(sample_rate: int = 22050, duration_s: float = 0.2) -> bytes:
    buf = io.BytesIO()
    nframes = int(sample_rate * duration_s)
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * nframes)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# PoC 1: OpenAI Sign in with ChatGPT (OAuth 2.0 + PKCE + Quota Guard)
# ---------------------------------------------------------------------------


def test_v12_poc1_openai_siwc_pkce_login_refresh_revoke_and_quota_guard():
    vault = _MemVault()
    seen_requests: list[tuple[str, str]] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen_requests.append((req.method, str(req.url)))
        if str(req.url) == "https://auth.openai.com/oauth/token":
            body = parse_qs(req.content.decode())
            grant = body["grant_type"][0]
            if grant == "authorization_code":
                assert body["client_id"] == ["dynamic_agent_client"]
                assert len(body["code_verifier"][0]) >= 40
                return httpx.Response(
                    200,
                    json={
                        "access_token": "tok-access-1",
                        "refresh_token": "tok-refresh-1",
                        "expires_in": 3600,
                        "scope": OPENAI_SIWC_SCOPE,
                        "account_id": "acct_123",
                        "email": "owner@example.com",
                    },
                )
            if grant == "refresh_token":
                assert body["refresh_token"] == ["tok-refresh-1"]
                return httpx.Response(
                    200,
                    json={
                        "access_token": "tok-access-2",
                        "refresh_token": "tok-refresh-2",
                        "expires_in": 3600,
                    },
                )
        if str(req.url) == "https://auth.openai.com/oauth/revoke":
            return httpx.Response(200)
        if str(req.url) == "https://api.openai.com/v1/responses":
            auth = req.headers.get("authorization")
            if auth == "Bearer tok-access-1":
                return httpx.Response(
                    200,
                    json={
                        "status": "completed",
                        "output": [{"type": "message", "content": [{"type": "output_text", "text": '{"ok": true}'}]}],
                        "usage": {"input_tokens": 12, "output_tokens": 5},
                    },
                )
            # Simulate 429 subscription quota exhausted on refreshed token
            return httpx.Response(429, headers={"retry-after": "120"}, json={"error": "quota_exceeded"})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    oauth = OpenAIOAuthManager(vault=vault, transport=transport)

    # Non-loopback redirect rejected
    with pytest.raises(Fault) as exc:
        oauth.start_login("https://evil.example/cb")
    assert exc.value.code == "oauth_redirect"

    # Start PKCE S256 login
    started = oauth.start_login("http://127.0.0.1:8765/api/v1/auth/openai/callback")
    qs = parse_qs(urlparse(started["auth_url"]).query)
    assert qs["code_challenge_method"] == ["S256"]
    assert "chatgpt.tokens.use.direct" in qs["scope"][0]

    # Invalid CSRF state rejected
    with pytest.raises(Fault) as bad_state:
        oauth.handle_callback(code="code123", state="wrong-state")
    assert bad_state.value.code == "oauth_state"

    # Valid callback stores token in vault and returns sanitized public status (NO token leaked)
    st = oauth.handle_callback(code="code123", state=started["state"])
    assert st["connected"] is True
    assert "access_token" not in st
    assert "refresh_token" not in st
    assert VAULT_KEY_OPENAI_OAUTH in vault.store

    # Execute structured JSON request using subscription token
    provider = ChatGPTOAuthProvider(oauth, transport=transport)
    reply = provider.generate(
        "gpt-5-mini",
        Request(task="P01", prompt="Test", max_tokens=64, output_schema={"type": "object"}),
    )
    assert reply.text == '{"ok": true}'
    assert reply.complete is True

    # Force expiry -> automatic refresh -> 429 quota exhaustion raises QuotaExhaustedError (no paid fallback)
    rec = json.loads(vault.get(VAULT_KEY_OPENAI_OAUTH))
    rec["expires_at"] = time.time() - 10
    vault.put(VAULT_KEY_OPENAI_OAUTH, json.dumps(rec))

    with pytest.raises(QuotaExhaustedError) as qexc:
        provider.generate("gpt-5-mini", Request(task="P01", prompt="Test 2", max_tokens=64))
    assert qexc.value.status == 429
    assert qexc.value.delay == 120

    # Logout revokes remotely and deletes from vault
    out = oauth.logout_and_revoke()
    assert out == {"logged_out": True, "revoked_remote": True}
    assert oauth.status()["connected"] is False
    assert VAULT_KEY_OPENAI_OAUTH not in vault.store


# ---------------------------------------------------------------------------
# PoC 2A: Local LLM (Ollama / llama.cpp loopback-only + JSON schema + unload)
# ---------------------------------------------------------------------------


def test_v12_poc2a_local_llm_loopback_json_schema_and_unload():
    with pytest.raises(Fault):
        validate_loopback_url("https://api.openai.com/v1")
    with pytest.raises(Fault):
        validate_loopback_url("http://192.168.1.50:11434/v1")

    unloaded = []

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/api/status":
            return httpx.Response(200, json={"cloud": {"disabled": True}})
        if req.url.path == "/api/tags":
            name = "qwen2.5:7b-instruct-q4_K_M"
            return httpx.Response(200, json={"models": [{"name": name, "digest": LOCAL_DIGESTS[name]}]})
        if req.url.path == "/v1/chat/completions":
            payload = json.loads(req.content)
            assert payload["response_format"]["type"] == "json_schema"
            return httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": '{"title":"Truyện mẫu"}'}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 20, "completion_tokens": 10},
                },
            )
        if req.url.path == "/api/generate":
            payload = json.loads(req.content)
            assert payload["keep_alive"] == 0
            unloaded.append(payload["model"])
            return httpx.Response(200, json={"done": True})
        return httpx.Response(404)

    prov = LocalOpenAIProvider(transport=httpx.MockTransport(handler))
    assert prov.models() == ["qwen2.5:7b-instruct-q4_K_M"]
    reply = prov.generate(
        "qwen2.5:7b-instruct-q4_K_M",
        Request(task="P01", prompt="Viết tiêu đề", max_tokens=128, output_schema={"type": "object"}),
    )
    assert reply.complete is True
    assert "Truyện mẫu" in reply.text
    assert prov.unload_model("qwen2.5:7b-instruct-q4_K_M") is True
    assert unloaded == ["qwen2.5:7b-instruct-q4_K_M"]


# ---------------------------------------------------------------------------
# PoC 2B: Local Piper Vietnamese TTS ($0, shell=False, path confinement)
# ---------------------------------------------------------------------------


def test_v12_poc2b_local_piper_tts_offline_and_path_safety(tmp_path: Path):
    model_file = tmp_path / "vi_VN-vais1000-medium.onnx"
    model_file.write_bytes(b"fake-onnx")
    wav_bytes = _make_wav_bytes(22050, 0.25)

    def fake_runner(cmd, *, input, capture_output, timeout, shell, check):
        assert shell is False
        assert isinstance(cmd, list)
        out_idx = cmd.index("--output_file") + 1
        Path(cmd[out_idx]).write_bytes(wav_bytes)
        return subprocess.CompletedProcess(cmd, 0, b"", b"")

    piper = PiperTTSProvider(models_dir=tmp_path, piper_bin="piper.exe", runner=fake_runner)

    # Path traversal rejected
    with pytest.raises(TTSFault) as bad:
        piper.resolve_model_path("../escape.onnx")
    assert bad.value.code == "INVALID_VOICE_ID"

    req = TTSRequest(
        text="Xin chào, đây là kiểm thử giọng nói tiếng Việt ngoại tuyến.",
        provider="local",
        model="vi_VN-vais1000-medium.onnx",
        voice_id="vi_VN-vais1000-medium",
        language="vi-VN",
        speaking_rate=1.0,
        sample_rate_hz=22050,
        output_format="wav",
        execution_mode="LIVE",
        connection_mode="LOCAL",
    )
    res = piper.synthesize(req)
    assert res.audio_format == "wav"
    assert res.duration_ms == 250
    assert res.execution_mode == "LIVE"
    assert res.connection_mode == "LOCAL"
    assert res.is_mock is False
    assert res.usage.cost_microusd == 0
    assert res.metadata["uses_gpu"] is False
    assert res.metadata["connection_mode"] == "LOCAL"
    assert res.metadata["data_mode"] == "LIVE"


# ---------------------------------------------------------------------------
# PoC 2C: GPU / VRAM Coordinator (RTX 4050 6 GB mutual exclusion + unload)
# ---------------------------------------------------------------------------


def test_v12_poc2c_gpu_coordinator_mutual_exclusion_and_vram_handoff(tmp_path: Path):
    coord = GPUCoordinator(db_path=tmp_path / "gpu_lease.sqlite")
    events: list[str] = []

    def unload_ollama() -> bool:
        events.append("unload_ollama")
        return True

    def unload_f5() -> bool:
        events.append("unload_f5")
        return True

    coord.register_unload_hook("llm_local", unload_ollama)
    coord.register_unload_hook("tts_f5", unload_f5)

    with coord.acquire("llm_local") as lease1:
        assert lease1.slot == "llm_local"
        assert lease1.fencing_token == 1
        assert coord.active_slot == "llm_local"
        with pytest.raises(GPUBusyError):
            with coord.acquire("tts_f5", blocking=False):
                pass

    # Switching slot triggers verified unload hook of previous slot before granting GPU
    with coord.acquire("tts_f5") as lease2:
        assert events == ["unload_ollama"]
        assert lease2.fencing_token == 2
        assert coord.active_slot == "tts_f5"

    with coord.acquire("llm_local") as lease3:
        assert events == ["unload_ollama", "unload_f5"]
        assert lease3.fencing_token == 3
