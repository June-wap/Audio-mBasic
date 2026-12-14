"""PoC 2A — Local LLM Provider for Ollama and llama.cpp (OpenAI-compatible loopback).

Security & Hardware Invariants:
- Strict loopback-only host enforcement (`127.0.0.1` or `localhost`); rejects all remote URLs.
- Supports Structured Output via OpenAI-compatible `response_format: {type: "json_schema"}`.
- Supports `unload_model()` (`keep_alive: 0` on Ollama) so RTX 4050 6 GB VRAM is cleanly freed
  before Local F5-TTS loads.
- Always $0 API cost (`cost_microusd = 0`).
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

import httpx

from .contracts import Fault, Reply, Request
from .providers import BaseLLMProvider
from .zero_billing_policy import assert_local_only_model, is_cloud_model

ALLOWED_LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost"})


def validate_loopback_url(base_url: str) -> str:
    parsed = urlparse(base_url)
    if parsed.scheme != "http" or parsed.hostname not in ALLOWED_LOCAL_HOSTS:
        raise Fault(
            "local_endpoint",
            "Local LLM chỉ được phép kết nối http://127.0.0.1:<port> hoặc http://localhost:<port>.",
            400,
        )
    return base_url.rstrip("/")


class LocalOpenAIProvider(BaseLLMProvider):
    """OpenAI-compatible loopback adapter for Ollama (:11434) and llama-server (:8080)."""

    def __init__(
        self,
        *,
        base_url: str = "http://127.0.0.1:11434/v1",
        ollama_root_url: str = "http://127.0.0.1:11434",
        transport: httpx.BaseTransport | None = None,
        timeout: float = 180.0,
    ) -> None:
        self.base_url = validate_loopback_url(base_url)
        self.ollama_root_url = validate_loopback_url(ollama_root_url)
        self.transport = transport
        self.timeout = timeout

    def _client(self, base_url: str) -> httpx.Client:
        return httpx.Client(
            base_url=base_url,
            transport=self.transport,
            timeout=self.timeout,
            follow_redirects=False,
            trust_env=False,
        )

    def models(self) -> list[str]:
        with self._client(self.base_url) as client:
            res = client.get("/models")
        if res.status_code != 200:
            raise Fault("local_llm", f"Không thể lấy danh sách model cục bộ ({res.status_code}).", 502)
        data = res.json()
        return sorted(
            {
                m["id"]
                for m in data.get("data", [])
                if isinstance(m.get("id"), str) and not is_cloud_model(m["id"])
            }
        )

    def generate(self, name: str, request: Request) -> Reply:
        local_name = assert_local_only_model(name)
        body: dict[str, Any] = {
            "model": local_name,
            "messages": [{"role": "user", "content": request.prompt}],
            "max_tokens": request.max_tokens,
            "temperature": 0.7,
        }
        if request.output_schema is not None:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "asf_output",
                    "strict": True,
                    "schema": request.output_schema,
                },
            }
        with self._client(self.base_url) as client:
            res = client.post("/chat/completions", json=body)
        if res.status_code != 200:
            raise Fault("local_llm", f"Local LLM trả lỗi ({res.status_code}).", 502)
        data = res.json()
        choices = data.get("choices") or []
        if not choices:
            raise Fault("local_llm", "Local LLM không trả về choices.", 502)
        msg = choices[0].get("message") or {}
        usage = data.get("usage") or {}
        return Reply(
            text=str(msg.get("content") or ""),
            inputs=int(usage.get("prompt_tokens", 0)),
            outputs=int(usage.get("completion_tokens", 0)),
            complete=choices[0].get("finish_reason") == "stop",
        )

    def unload_model(self, name: str) -> bool:
        """Request Ollama to evict the model from GPU VRAM immediately (`keep_alive: 0`)."""
        local_name = assert_local_only_model(name)
        try:
            with self._client(self.ollama_root_url) as client:
                res = client.post("/api/generate", json={"model": local_name, "keep_alive": 0})
                return res.status_code == 200
        except httpx.HTTPError:
            return False
