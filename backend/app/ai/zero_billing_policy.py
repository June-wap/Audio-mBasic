"""V1.2 ZERO-SURPRISE-BILLING Policy (Backend Enforcement — P3).

Mandatory invariants enforced strictly on the backend (never Frontend-only):
1. Ollama / Local LLM may ONLY run genuine local models on loopback (`127.0.0.1` / `localhost`).
2. Ollama Cloud models (`:cloud`, `-cloud`, `cloud/`, `ollama.com`, remote URLs) are strictly rejected.
3. Account Mode (OAuth) and Local LLM/TTS NEVER fall back to Paid API providers when quota is
   exhausted or local runtime is unavailable, and NEVER auto-purchase credits.
"""

from __future__ import annotations

import re

from .contracts import Fault

FREE_OR_LOCAL_PROVIDERS = frozenset(
    {
        "mock",
        "mock_tts",
        "local",
        "local_llm",
        "ollama",
        "llama_cpp",
        "piper",
        "f5_tts",
        "openai_account",
        "account_openai",
    }
)

PAID_API_PROVIDERS = frozenset(
    {
        "openai",
        "gemini",
        "anthropic",
        "openai_tts",
        "google_cloud",
        "google_cloud_tts",
        "elevenlabs",
    }
)

_CLOUD_MODEL_PATTERNS = (
    re.compile(r":cloud$", re.IGNORECASE),
    re.compile(r"-cloud$", re.IGNORECASE),
    re.compile(r"(^|/)cloud(/|:|$)", re.IGNORECASE),
    re.compile(r"ollama\.com", re.IGNORECASE),
    re.compile(r"https?://", re.IGNORECASE),
    re.compile(r"(^|/)remote(/|:|$)", re.IGNORECASE),
)


def is_cloud_model(model_name: str) -> bool:
    """Return True if a model identifier references Ollama Cloud or a remote hosted endpoint."""
    cleaned = (model_name or "").strip()
    if not cleaned:
        return True
    return any(pat.search(cleaned) for pat in _CLOUD_MODEL_PATTERNS)


def assert_local_only_model(model_name: str) -> str:
    """Reject any Ollama Cloud / remote model identifier with HTTP 403 Fault."""
    cleaned = (model_name or "").strip()
    if not cleaned:
        raise Fault("cloud_model_forbidden", "Tên model cục bộ không được để trống.", 400)
    if is_cloud_model(cleaned):
        raise Fault(
            "cloud_model_forbidden",
            f"Chính sách ZERO-SURPRISE-BILLING từ chối model cloud '{cleaned}'. Chỉ cho phép model chạy cục bộ trên máy.",
            403,
        )
    return cleaned


def assert_no_paid_fallback(primary_provider: str, fallback_provider: str | None) -> None:
    """Reject any route or runtime fallback from local/account/mock providers to a paid API."""
    if not fallback_provider:
        return
    p_norm = primary_provider.strip().lower()
    f_norm = fallback_provider.strip().lower()
    if p_norm in FREE_OR_LOCAL_PROVIDERS and f_norm in PAID_API_PROVIDERS:
        raise Fault(
            "paid_fallback_forbidden",
            f"Chính sách ZERO-SURPRISE-BILLING cấm fallback từ '{primary_provider}' sang Paid API '{fallback_provider}'.",
            403,
        )
