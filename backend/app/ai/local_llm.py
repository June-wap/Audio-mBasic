"""PoC 2A — Local LLM Provider for verified Ollama (OpenAI-compatible loopback).

Security & Hardware Invariants:
- Strict loopback-only host enforcement (`127.0.0.1` or `localhost`); rejects all remote URLs.
- Supports Structured Output via OpenAI-compatible `response_format: {type: "json_schema"}`.
- Classifies timeout, OOM, model-unavailable, and connection faults cleanly without paid fallback.
- Supports `unload_model()` (`keep_alive: 0` on Ollama) + mandatory `/api/ps` eviction verification
  and `GPUCoordinator` lease integration for stale worker recovery.
- Always $0 API cost (`cost_microusd = 0`).
"""

from __future__ import annotations

import json
import time
from jsonschema import Draft202012Validator
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse

import httpx

from .contracts import Fault, Reply, Request
from .providers import BaseLLMProvider
from .zero_billing_policy import is_cloud_model

if TYPE_CHECKING:
    from ..core.gpu_coordinator import GPUCoordinator

ALLOWED_LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost"})

DEFAULT_LOCAL_MODEL = "gemma3:4b"
# Exact digests from the two owner-approved installations. No automatic pull or tag upgrades.
LOCAL_DIGESTS = {
    DEFAULT_LOCAL_MODEL: "68ceab7e468a31c988b44d5a4984a0e21f58c4f7158c6ce29c1804babac38df7",
    "qwen2.5:7b-instruct-q4_K_M": "845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e",
}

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
    try:
        parsed = urlparse(base_url)
        valid = (
            parsed.scheme == "http" and parsed.hostname in ALLOWED_LOCAL_HOSTS
            and parsed.port and parsed.netloc == f"{parsed.hostname}:{parsed.port}"
            and parsed.path in ("", "/", "/v1", "/v1/")
            and not (parsed.query or parsed.fragment or parsed.params)
        )
    except ValueError:
        valid = False
    if not valid:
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
            f"Local LLM thiếu VRAM/RAM (HTTP {status}).",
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
            "Local LLM đang bận hoặc đang nạp model (HTTP 503).",
            503,
            delay=5,
        )
    return Fault(
        "local_llm",
        f"Local LLM trả lỗi ({status}).",
        502,
    )


def _unique_keys(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def _invalid_number(_):
    raise ValueError


class TruncatedOutput(Fault):
    def __init__(self, partial, inputs, outputs):
        super().__init__("incomplete", "Đạt giới hạn token.", 502)
        self.partial = partial
        self.inputs = inputs
        self.outputs = outputs


class LocalOpenAIProvider(BaseLLMProvider):
    """OpenAI-compatible loopback adapter for verified Ollama runtimes."""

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
        if self.base_url != self.ollama_root_url + "/v1":
            raise Fault("local_endpoint", "Phải xác minh trên cùng máy chủ Ollama.", 400)
        self.transport = transport
        self.timeout = timeout
        self.temperature = temperature
        self.num_ctx = num_ctx
        from ..core.gpu_coordinator import get_gpu_coordinator
        self.gpu_coordinator = gpu_coordinator or get_gpu_coordinator()
        self.gpu_acquire_timeout = gpu_acquire_timeout
        self._last_loaded_model: str | None = None
        self.gpu_coordinator.register_unload_hook("llm_local", self._unload_last_model, verify_hook=lambda: not self.loaded_models(strict=True))

    def _unload_last_model(self) -> bool:
        names = {m.get("name") or m.get("model") for m in self.loaded_models(strict=True)}
        for name in names:
            if name not in LOCAL_DIGESTS or not self.unload_model(name, verify_evicted=True):
                raise Fault("local_busy", "Chưa giải phóng được GPU.", 503)
        if self.loaded_models(strict=True):
            raise Fault("local_busy", "GPU vẫn còn model.", 503)
        self._last_loaded_model = None
        return True

    def _client(self, base_url: str, *, timeout: float | None = None) -> httpx.Client:
        return httpx.Client(
            base_url=base_url.replace("://localhost:", "://127.0.0.1:"),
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
            with self._client(self.ollama_root_url, timeout=timeout) as client:
                def read(path):
                    response = client.get(path)
                    if response.status_code != 200:
                        raise _classify_http_error(response)
                    obj = response.json()
                    if not isinstance(obj, dict):
                        raise ValueError
                    return obj

                cloud = read("/api/status").get("cloud")
                if not isinstance(cloud, dict) or cloud.get("disabled") is not True:
                    raise Fault("local_cloud", "Chưa xác minh Ollama đã tắt Cloud.", 403)
                tags = read("/api/tags").get("models")
                if not isinstance(tags, list):
                    raise ValueError
                verified = []
                for name, digest in LOCAL_DIGESTS.items():
                    matches = [m for m in tags if isinstance(m, dict) and m.get("name") == name]
                    if len(matches) != 1:
                        continue
                    tag = matches[0]
                    if (tag.get("digest") == digest and tag.get("model", name) == name
                            and not tag.get("remote_host") and not tag.get("remote_model")):
                        verified.append(name)
                return verified
        except httpx.TimeoutException:
            raise Fault("timeout", "Hết thời gian xác minh Ollama.", 504) from None
        except httpx.HTTPError:
            raise Fault("local_unavailable", "Không kết nối được Ollama.", 503) from None
        except ValueError:
            raise Fault("invalid_response", "Metadata Ollama không hợp lệ.", 502) from None

    def _verify_model(self, name: str) -> None:
        if is_cloud_model(name):
            raise Fault("cloud_model_forbidden", "Không cho phép model Cloud.", 403)
        if name not in LOCAL_DIGESTS:
            raise Fault("local_endpoint", "Model chưa được phê duyệt.", 400)
        if name not in self.models():
            raise Fault("model_unavailable", "Không xác minh được model cục bộ.", 404)

    def loaded_models(self, *, timeout: float = 5.0, strict: bool = False) -> list[dict[str, Any]]:
        """Never interpret an unavailable runtime as an empty GPU during handoff."""
        try:
            with self._client(self.ollama_root_url, timeout=timeout) as client:
                res = client.get("/api/ps")
            res.raise_for_status()
            models = res.json()["models"]
            if not isinstance(models, list) or not all(
                isinstance(m, dict) and isinstance(m.get("name") or m.get("model"), str)
                for m in models
            ):
                raise ValueError
            return models
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            if strict:
                raise Fault("local_busy", "Không xác minh được VRAM.", 503) from None
            return []

    def _execute_generate(self, name: str, request: Request) -> Reply:
        self._verify_model(name)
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
        try:
            choice = data["choices"][0]
            text = choice["message"]["content"]
            usage = data["usage"]
            inputs, outputs = usage["prompt_tokens"], usage["completion_tokens"]
            if not isinstance(text, str) or any(type(n) is not int or n < 0 for n in (inputs, outputs)):
                raise ValueError
            reason = choice["finish_reason"]
        except (KeyError, IndexError, TypeError, ValueError):
            raise Fault("invalid_response", "Phản hồi Ollama thiếu dữ liệu.", 502) from None
        self._last_loaded_model = name
        if reason == "length":
            # Never expose a truncated answer as a successful Reply.
            raise TruncatedOutput(text, inputs, outputs)
        if reason != "stop" or not text.strip():
            error = Fault("incomplete", "Ollama chưa hoàn tất.", 502)
            error.inputs, error.outputs = inputs, outputs
            raise error
        if request.output_schema is not None:
            try:
                obj = json.loads(text, object_pairs_hook=_unique_keys, parse_constant=_invalid_number)
                if not Draft202012Validator(request.output_schema).is_valid(obj):
                    raise ValueError
            except (ValueError, RecursionError):
                error = Fault("schema", "JSON không khớp hợp đồng.", 502)
                error.inputs, error.outputs = inputs, outputs
                raise error from None
        return Reply(text=text, inputs=inputs, outputs=outputs)

    def generate(self, name: str, request: Request) -> Reply:
        with self.gpu_coordinator.acquire("llm_local", timeout=self.gpu_acquire_timeout):
            return self._execute_generate(name, request)

    def unload_model(
        self,
        name: str,
        *,
        verify_evicted: bool = True,
        poll_timeout: float = 10.0,
    ) -> bool:
        """Request Ollama to evict the model from GPU VRAM immediately (`keep_alive: 0`)."""
        self._verify_model(name)
        try:
            with self._client(self.ollama_root_url, timeout=min(self.timeout, 30.0)) as client:
                res = client.post("/api/generate", json={"model": name, "keep_alive": 0})
                if res.status_code != 200:
                    return False
        except httpx.HTTPError:
            return False

        if not verify_evicted:
            return False

        deadline = time.monotonic() + poll_timeout
        while time.monotonic() < deadline:
            resident = [
                str(m.get("name") or m.get("model") or "")
                for m in self.loaded_models(timeout=3.0, strict=True)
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
            "recovered": unloaded and bool(status["ok"]),
            "unloaded": unloaded,
            "target_model": target,
            "health": status,
        }
