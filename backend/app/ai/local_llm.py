"""PoC 2A — Local LLM Provider for Ollama and llama.cpp (OpenAI-compatible loopback).

Security & Hardware Invariants:
- Strict loopback-only host enforcement (`127.0.0.1` or `localhost`); rejects all remote URLs.
- Supports Structured Output via OpenAI-compatible `response_format: {type: "json_schema"}`.
- Classifies timeout, OOM, model-unavailable, and connection faults cleanly without paid fallback.
- Supports `unload_model()` (`keep_alive: 0` on Ollama) + optional `/api/ps` eviction verification
  and `GPUCoordinator` lease integration so RTX 4050 6 GB VRAM is cleanly freed before Local F5-TTS.
- Always $0 API cost (`cost_microusd = 0`).
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse

import httpx

from .contracts import Fault, Reply, Request
from .providers import BaseLLMProvider

if TYPE_CHECKING:
    from ..core.gpu_coordinator import GPUCoordinator

ALLOWED_LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost"})

_OOM_MARKERS = (
    "out of memory",
    "cudamalloc",
    "requires more system memory",
    "unable to allocate",
    "not enough memory",
    "insufficient memory",
    "vram",
    "oom",
)

_MISSING_MODEL_MARKERS = (
    "not found",
    "does not exist",
    "no such model",
    "pull it first",
)


def validate_loopback_url(base_url: str) -> str:
    parsed = urlparse(base_url)
    if parsed.scheme != "http" or parsed.hostname not in ALLOWED_LOCAL_HOSTS:
        raise Fault(
            "local_endpoint",
            "Local LLM chỉ được phép kết nối http://127.0.0.1:<port> hoặc http://localhost:<port>.",
            400,
        )
    return base_url.rstrip("/")


def _extract_error_detail(res: httpx.Response) -> str:
    try:
        payload = res.json()
    except ValueError:
        return (res.text or "").strip()[:400]
    if isinstance(payload, dict):
        err = payload.get("error")
        if isinstance(err, dict):
            return str(err.get("message") or err.get("code") or payload)[:400]
        if isinstance(err, str):
            return err[:400]
    return str(payload)[:400]


def _classify_http_error(res: httpx.Response, *, model_name: str | None = None) -> Fault:
    status = res.status_code
    detail = _extract_error_detail(res)
    lower = detail.lower()
    if any(marker in lower for marker in _OOM_MARKERS):
        return Fault(
            "local_oom",
            f"Local LLM thiếu VRAM/RAM (OOM, HTTP {status}): {detail or 'out of memory'}",
            507,
        )
    if status == 404 or any(marker in lower for marker in _MISSING_MODEL_MARKERS):
        target = f" '{model_name}'" if model_name else ""
        return Fault(
            "model_unavailable",
            f"Model cục bộ{target} chưa sẵn sàng hoặc không tồn tại (HTTP {status}).",
            404,
        )
    if status == 503:
        return Fault(
            "local_busy",
            f"Local LLM đang bận hoặc đang nạp model (HTTP 503): {detail}",
            503,
            delay=5,
        )
    return Fault(
        "local_llm",
        f"Local LLM trả lỗi ({status}){': ' + detail if detail else '.'}",
        502,
    )


class LocalOpenAIProvider(BaseLLMProvider):
    """OpenAI-compatible loopback adapter for Ollama (:11434) and llama-server (:8080)."""

    def __init__(
        self,
        *,
        base_url: str = "http://127.0.0.1:11434/v1",
        ollama_root_url: str = "http://127.0.0.1:11434",
        transport: httpx.BaseTransport | None = None,
        timeout: float = 180.0,
        temperature: float = 0.7,
        num_ctx: int | None = None,
        gpu_coordinator: GPUCoordinator | None = None,
        gpu_acquire_timeout: float = 30.0,
    ) -> None:
        self.base_url = validate_loopback_url(base_url)
        self.ollama_root_url = validate_loopback_url(ollama_root_url)
        self.transport = transport
        self.timeout = timeout
        self.temperature = temperature
        self.num_ctx = num_ctx
        self.gpu_coordinator = gpu_coordinator
        self.gpu_acquire_timeout = gpu_acquire_timeout
        self._last_loaded_model: str | None = None
        if self.gpu_coordinator is not None:
            self.gpu_coordinator.register_unload_hook("llm_local", self._unload_last_model)

    def _unload_last_model(self) -> None:
        if self._last_loaded_model:
            self.unload_model(self._last_loaded_model)

    def _client(self, base_url: str, *, timeout: float | None = None) -> httpx.Client:
        return httpx.Client(
            base_url=base_url,
            transport=self.transport,
            timeout=self.timeout if timeout is None else timeout,
            follow_redirects=False,
            trust_env=False,
        )

    def health(self, *, timeout: float = 5.0) -> dict[str, Any]:
        """Check local runtime reachability and currently loaded VRAM models."""
        t0 = time.perf_counter()
        try:
            models = self.models(timeout=timeout)
        except Fault as exc:
            return {
                "ok": False,
                "error_code": exc.code,
                "error": str(exc),
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                "models": [],
                "loaded_models": [],
            }
        loaded = self.loaded_models(timeout=timeout)
        return {
            "ok": True,
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "models": models,
            "loaded_models": loaded,
        }

    def models(self, *, timeout: float | None = None) -> list[str]:
        try:
            with self._client(self.base_url, timeout=timeout) as client:
                res = client.get("/models")
        except httpx.TimeoutException:
            raise Fault("timeout", "Local LLM quá thời gian chờ khi lấy danh sách model.", 504) from None
        except httpx.HTTPError:
            raise Fault(
                "local_unavailable",
                "Không thể kết nối Local LLM runtime tại loopback endpoint.",
                503,
            ) from None
        if res.status_code != 200:
            raise _classify_http_error(res)
        try:
            data = res.json()
        except ValueError:
            raise Fault("invalid_response", "Phản hồi danh sách model không phải JSON hợp lệ.", 502) from None
        return sorted(
            {
                m["id"]
                for m in data.get("data", [])
                if isinstance(m, dict)
                and isinstance(m.get("id"), str)
                and not m["id"].lower().endswith(":cloud")
            }
        )

    def loaded_models(self, *, timeout: float = 5.0) -> list[dict[str, Any]]:
        """Query Ollama `/api/ps` for models currently resident in VRAM/RAM."""
        try:
            with self._client(self.ollama_root_url, timeout=timeout) as client:
                res = client.get("/api/ps")
            if res.status_code != 200:
                return []
            data = res.json()
            models = data.get("models")
            return [m for m in models if isinstance(m, dict)] if isinstance(models, list) else []
        except (httpx.HTTPError, ValueError):
            return []

    def _execute_generate(self, name: str, request: Request) -> Reply:
        if name.strip().lower().endswith(":cloud"):
            raise Fault(
                "local_endpoint",
                f"Model '{name}' là Ollama cloud model; LOCAL_MODE cấm gửi dữ liệu ra ngoài.",
                400,
            )
        body: dict[str, Any] = {
            "model": name,
            "messages": [{"role": "user", "content": request.prompt}],
            "max_tokens": request.max_tokens,
            "temperature": self.temperature,
        }
        if self.num_ctx is not None:
            body["options"] = {"num_ctx": self.num_ctx}
        if request.output_schema is not None:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "asf_output",
                    "strict": True,
                    "schema": request.output_schema,
                },
            }
        try:
            with self._client(self.base_url) as client:
                res = client.post("/chat/completions", json=body)
        except httpx.TimeoutException:
            raise Fault(
                "timeout",
                f"Local LLM quá thời gian chờ ({self.timeout}s) cho model '{name}'.",
                504,
            ) from None
        except httpx.HTTPError:
            raise Fault(
                "local_unavailable",
                f"Không thể kết nối Local LLM runtime tại {self.base_url}.",
                503,
            ) from None
        if res.status_code != 200:
            raise _classify_http_error(res, model_name=name)
        try:
            data = res.json()
        except ValueError:
            raise Fault("invalid_response", "Local LLM trả phản hồi không phải JSON hợp lệ.", 502) from None
        choices = data.get("choices") or []
        if not choices or not isinstance(choices[0], dict):
            raise Fault("local_llm", "Local LLM không trả về choices.", 502)
        msg = choices[0].get("message") or {}
        usage = data.get("usage") or {}
        self._last_loaded_model = name
        return Reply(
            text=str(msg.get("content") or ""),
            inputs=int(usage.get("prompt_tokens", 0)),
            outputs=int(usage.get("completion_tokens", 0)),
            complete=choices[0].get("finish_reason") == "stop",
        )

    def generate(self, name: str, request: Request) -> Reply:
        if self.gpu_coordinator is not None:
            with self.gpu_coordinator.acquire("llm_local", timeout=self.gpu_acquire_timeout):
                return self._execute_generate(name, request)
        return self._execute_generate(name, request)

    def unload_model(
        self,
        name: str,
        *,
        verify_evicted: bool = False,
        poll_timeout: float = 10.0,
    ) -> bool:
        """Request Ollama to evict the model from GPU VRAM immediately (`keep_alive: 0`)."""
        try:
            with self._client(self.ollama_root_url, timeout=min(self.timeout, 30.0)) as client:
                res = client.post("/api/generate", json={"model": name, "keep_alive": 0})
                if res.status_code != 200:
                    return False
        except httpx.HTTPError:
            return False

        if not verify_evicted:
            return True

        deadline = time.monotonic() + poll_timeout
        while time.monotonic() < deadline:
            resident = [
                str(m.get("name") or m.get("model") or "")
                for m in self.loaded_models(timeout=3.0)
            ]
            if not any(item == name or item.startswith(f"{name}:") for item in resident):
                return True
            time.sleep(0.2)
        return False

    def recover(self, name: str | None = None) -> dict[str, Any]:
        """Best-effort recovery after timeout/OOM: unload model from VRAM and re-verify health."""
        target = name or self._last_loaded_model
        unloaded = self.unload_model(target, verify_evicted=True) if target else False
        status = self.health(timeout=5.0)
        return {
            "recovered": bool(status["ok"]),
            "unloaded": unloaded,
            "target_model": target,
            "health": status,
        }
