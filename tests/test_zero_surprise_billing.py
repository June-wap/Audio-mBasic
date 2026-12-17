"""P3 ZERO-SURPRISE-BILLING Backend Policy Enforcement Tests (V1.2)."""

from __future__ import annotations

import httpx
import pytest

from backend.app.ai.contracts import Fault, Request
from backend.app.ai.local_llm import LOCAL_DIGESTS, LocalOpenAIProvider, validate_loopback_url
from backend.app.ai.oauth_openai import (
    ChatGPTOAuthProvider,
    OpenAIOAuthManager,
    QuotaExhaustedError,
    VAULT_KEY_OPENAI_OAUTH,
)
from backend.app.ai.zero_billing_policy import (
    assert_local_only_model,
    assert_no_paid_fallback,
    is_cloud_model,
)


class _MemVault:
    def __init__(self) -> None:
        self._store: dict[str, str] = {}

    def get(self, key: str) -> str | None:
        return self._store.get(key)

    def put(self, key: str, value: str) -> None:
        self._store[key] = value

    def delete(self, key: str) -> None:
        self._store.pop(key, None)


@pytest.mark.parametrize(
    "cloud_model",
    [
        "qwen3:cloud",
        "deepseek-v3.1:671b-cloud",
        "gpt-oss:120b-cloud",
        "cloud/qwen2.5:7b",
        "ollama.com/library/llama3",
        "https://ollama.com/api/chat",
        "remote/mistral",
    ],
)
def test_p3_rejects_ollama_cloud_models_at_backend(cloud_model: str):
    """ZERO-SURPRISE-BILLING: Ollama Cloud models must be rejected before any HTTP call."""
    assert is_cloud_model(cloud_model) is True
    with pytest.raises(Fault) as exc_info:
        assert_local_only_model(cloud_model)
    assert exc_info.value.code == "cloud_model_forbidden"
    assert exc_info.value.status == 403

    called: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        called.append(str(req.url))
        return httpx.Response(200, json={"choices": []})

    provider = LocalOpenAIProvider(transport=httpx.MockTransport(handler))
    with pytest.raises(Fault) as gen_exc:
        provider.generate(cloud_model, Request(task="P01", prompt="Xin chào", max_tokens=64))
    assert gen_exc.value.code == "cloud_model_forbidden"
    assert called == [], "Cloud model must be blocked BEFORE issuing any HTTP request"


def test_p3_local_models_list_filters_out_cloud_models_and_rejects_remote_endpoints():
    """LocalOpenAIProvider.models() filters cloud tags and rejects non-loopback endpoints."""
    with pytest.raises(Fault) as url_exc:
        validate_loopback_url("https://ollama.com/v1")
    assert url_exc.value.code == "local_endpoint"

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/api/status":
            return httpx.Response(200, json={"cloud": {"disabled": True}})
        assert req.url.path == "/api/tags"
        name = "qwen2.5:7b-instruct-q4_K_M"
        return httpx.Response(200, json={"models": [
            {"name": model, "digest": LOCAL_DIGESTS[name]}
            for model in (name, "deepseek-v3.1:671b-cloud", "gpt-oss:120b-cloud", "llama3.1:8b")
        ]})

    provider = LocalOpenAIProvider(transport=httpx.MockTransport(handler))
    models = provider.models()
    assert models == ["qwen2.5:7b-instruct-q4_K_M"]


def test_p3_no_paid_api_request_when_local_llm_unavailable():
    """When Local LLM is unavailable (503/404), fail closed with ZERO requests to Paid APIs."""
    seen_hosts: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen_hosts.append(req.url.host or "")
        return httpx.Response(503, json={"error": "local daemon unavailable"})

    provider = LocalOpenAIProvider(transport=httpx.MockTransport(handler))
    with pytest.raises(Fault):
        provider.generate("gemma3:4b", Request(task="P01", prompt="Test", max_tokens=64))

    assert seen_hosts
    assert all(h in ("127.0.0.1", "localhost") for h in seen_hosts)
    assert "api.openai.com" not in seen_hosts
    assert "generativelanguage.googleapis.com" not in seen_hosts


def test_p3_no_paid_api_fallback_on_account_quota_exhausted():
    """When ChatGPT Account Mode hits 429 quota exhaustion, fail closed without paid API fallback."""
    vault = _MemVault()
    import json
    import time

    vault.put(
        VAULT_KEY_OPENAI_OAUTH,
        json.dumps(
            {
                "access_token": "acct-token-123", "id_token_verified": True,
                "scope": "chatgpt.tokens.use.direct",
                "refresh_token": "ref-123",
                "expires_at": time.time() + 3600,
            }
        ),
    )

    seen_urls: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen_urls.append(str(req.url))
        return httpx.Response(
            429,
            headers={"Retry-After": "120"},
            json={"error": {"message": "You have reached your ChatGPT plan limit"}},
        )

    mgr = OpenAIOAuthManager(vault=vault, transport=httpx.MockTransport(handler))
    acct = ChatGPTOAuthProvider(mgr, transport=httpx.MockTransport(handler))

    with pytest.raises(QuotaExhaustedError) as exc_info:
        acct.generate("gpt-5.1", Request(task="P01", prompt="Test", max_tokens=64))

    assert exc_info.value.code == "account_quota_exhausted"
    assert exc_info.value.status == 429
    # Exactly 1 request attempted on Account endpoint; zero secondary/fallback requests
    assert len(seen_urls) == 1
    assert not any("billing" in u or "credits" in u or "googleapis" in u for u in seen_urls)


@pytest.mark.parametrize(
    "primary,fallback",
    [
        ("local_llm", "openai"),
        ("ollama", "gemini"),
        ("openai_account", "openai"),
        ("mock", "openai"),
        ("piper", "openai_tts"),
        ("f5_tts", "google_cloud"),
    ],
)
def test_p3_forbids_routing_fallback_from_free_or_local_to_paid_api(primary: str, fallback: str):
    """Backend policy rejects any fallback configuration from local/account/mock to Paid APIs."""
    with pytest.raises(Fault) as exc_info:
        assert_no_paid_fallback(primary, fallback)
    assert exc_info.value.code == "paid_fallback_forbidden"
    assert exc_info.value.status == 403
