"""PoC 2B — Offline Local Vietnamese TTS Provider using Piper (VITS ONNX, CPU-friendly).

Security & Policy Invariants:
- 100% offline open-source (Piper ONNX, MIT/GPL). Zero network calls, zero API cost.
- Never uses edge-tts or any undocumented Microsoft/cloud endpoint.
- Always invokes subprocess with `shell=False` and list arguments.
- Enforces model file containment inside `models_dir` (no path traversal).
"""

from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Callable
from uuid import uuid4

from ..ai.contracts import Fault
from .base import BaseTTSProvider
from .contracts import (
    ProviderCapabilities,
    TTSFault,
    TTSRequest,
    TTSResult,
    TTSUsage,
)


class PiperTTSProvider(BaseTTSProvider):
    """Local offline Vietnamese TTS via Piper CLI + `.onnx` voice model (0 USD, 0 VRAM)."""

    capabilities = ProviderCapabilities(
        provider_kind="local",
        max_chars_per_request=2000,
        supported_formats=("wav",),
        supported_sample_rates=(16000, 22050, 24000),
        supports_ssml=False,
        supports_word_timings=False,
        requires_api_key=False,
        is_paid_api=False,
        is_mock=False,
        allowed_hosts=(),
    )

    def __init__(
        self,
        *,
        models_dir: Path,
        piper_bin: str | None = None,
        timeout_seconds: float = 60.0,
        runner: Callable[..., subprocess.CompletedProcess] | None = None,
    ) -> None:
        super().__init__(require_approval_token=False)
        self.models_dir = Path(models_dir).resolve()
        self.piper_bin = piper_bin or shutil.which("piper") or "piper"
        self.timeout_seconds = timeout_seconds
        self._runner = runner or subprocess.run

    def resolve_model_path(self, voice_id: str) -> Path:
        if "/" in voice_id or "\\" in voice_id or ".." in voice_id or not voice_id.strip():
            raise TTSFault("INVALID_VOICE_ID", "voice_id chứa ký tự đường dẫn không hợp lệ.", retryable=False, status=400, provider="local")
        filename = voice_id if voice_id.endswith(".onnx") else f"{voice_id}.onnx"
        candidate = (self.models_dir / filename).resolve()
        if not candidate.is_relative_to(self.models_dir):
            raise TTSFault("PATH_TRAVERSAL", "Đường dẫn model Piper vượt ra ngoài models_dir.", retryable=False, status=400, provider="local")
        if not candidate.is_file():
            raise TTSFault("MODEL_NOT_FOUND", f"Không tìm thấy model Piper ONNX: {filename}", retryable=False, status=404, provider="local")
        return candidate

    def estimate_cost(self, text: str, model: str, execution_mode: str = "LOCAL") -> TTSUsage:
        return TTSUsage(
            characters=len(text),
            billable_units=0,
            unit_price_microusd=0,
            cost_microusd=0,
            execution_mode="MOCK" if execution_mode == "MOCK" else "LIVE",
            is_mock=False,
            estimated=False,
        )

    def synthesize(self, request: TTSRequest) -> TTSResult:
        self.validate_request(request)
        model_path = self.resolve_model_path(request.voice_id)
        length_scale = round(1.0 / max(0.5, min(2.0, request.speaking_rate)), 4)

        with tempfile.TemporaryDirectory(prefix="asf-piper-") as tmp:
            out_wav = Path(tmp) / "out.wav"
            cmd = [
                self.piper_bin,
                "--model",
                str(model_path),
                "--length_scale",
                str(length_scale),
                "--output_file",
                str(out_wav),
            ]
            try:
                proc = self._runner(
                    cmd,
                    input=request.text.encode("utf-8"),
                    capture_output=True,
                    timeout=self.timeout_seconds,
                    shell=False,
                    check=False,
                )
            except FileNotFoundError as exc:
                raise TTSFault(
                    "PIPER_NOT_INSTALLED",
                    f"Chưa cài đặt binary Piper ({self.piper_bin}).",
                    retryable=False,
                    status=503,
                    provider="local",
                ) from exc
            except subprocess.TimeoutExpired as exc:
                raise TTSFault("TIMEOUT", "Piper TTS vượt quá thời gian xử lý.", retryable=True, status=504, provider="local") from exc

            if proc.returncode != 0 or not out_wav.is_file():
                raise TTSFault("PIPER_ERROR", f"Piper TTS thất bại ({proc.returncode}).", retryable=True, status=500, provider="local")

            audio_bytes = out_wav.read_bytes()
            with wave.open(str(out_wav), "rb") as wf:
                sr = wf.getframerate()
                ch = wf.getnchannels()
                duration_ms = round((wf.getnframes() / max(1, sr)) * 1000)

        return TTSResult(
            audio_bytes=audio_bytes,
            audio_format="wav",
            sample_rate_hz=sr,
            channels=ch,
            duration_ms=duration_ms,
            sha256=hashlib.sha256(audio_bytes).hexdigest(),
            provider="local",
            model=model_path.name,
            voice_id=request.voice_id,
            execution_mode=request.execution_mode,
            is_mock=False,
            request_id=uuid4().hex,
            usage=self.estimate_cost(request.text, model_path.name, "LOCAL"),
            metadata={"engine": "piper_onnx", "uses_gpu": False, "cost_usd": 0},
        )

def piper_files(root: Path):
    binary = (root / "data/tools/piper/piper.exe").resolve()
    models = (root / "data/models/piper").resolve()
    if not binary.is_relative_to(root) or not models.is_relative_to(root):
        raise Fault("path", "Piper phải nằm trong dự án.", 403)
    voices = []
    for path in sorted(models.glob("*.onnx")):
        config = path.with_suffix(".onnx.json")
        if (re.fullmatch(r"[\w-]{1,100}", path.stem)
                and all(p.is_file() and p.resolve() == p for p in (path, config))):
            voices.append(path.stem)
    return binary, models, voices


def project_piper(root: Path, voice_id: str) -> PiperTTSProvider:
    binary, models, voices = piper_files(root)
    if not binary.is_file() or voice_id not in voices:
        raise Fault("piper_missing", "Chưa cài Piper và giọng đã chọn trong dự án.", 503)
    return PiperTTSProvider(models_dir=models, piper_bin=str(binary))
