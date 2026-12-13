from __future__ import annotations

import hashlib
import io
import wave
from typing import Callable

import httpx
from pydantic import SecretStr

from backend.app.tts.base import BaseTTSProvider
from backend.app.tts.contracts import (
    ProviderCapabilities,
    TTSFault,
    TTSRequest,
    TTSResult,
    TTSUsage,
)

# Reference pricing per 1,000,000 characters in micro-USD (configurable per deployment).
# tts-1: $15 / 1M chars -> 15 micro-USD per char; tts-1-hd: $30 / 1M chars -> 30 micro-USD per char.
DEFAULT_OPENAI_PRICE_PER_CHAR_MICROUSD: dict[str, int] = {
    "tts-1": 15,
    "tts-1-hd": 30,
    "gpt-4o-mini-tts": 15,
}

OPENAI_ALLOWED_VOICES = frozenset(
    {"alloy", "ash", "coral", "echo", "fable", "onyx", "nova", "sage", "shimmer"}
)


class OpenAITTSProvider(BaseTTSProvider):
    """Adapter for OpenAI Audio Speech API (/v1/audio/speech). Paid LIVE API only."""

    capabilities = ProviderCapabilities(
        provider_kind="openai",
        max_chars_per_request=4096,
        supported_formats=("wav", "mp3", "pcm"),
        supported_sample_rates=(24000,),
        supports_ssml=False,
        supports_word_timings=False,
        requires_api_key=True,
        is_paid_api=True,
        is_mock=False,
        allowed_hosts=("api.openai.com",),
    )

    def __init__(
        self,
        *,
        api_key: SecretStr | None = None,
        credential_loader: Callable[[], SecretStr | None] | None = None,
        endpoint_url: str = "https://api.openai.com/v1/audio/speech",
        timeout_seconds: float = 60.0,
        price_per_char_microusd: dict[str, int] | None = None,
        transport: httpx.BaseTransport | None = None,
        require_approval_token: bool = False,
    ) -> None:
        super().__init__(require_approval_token=require_approval_token)
        self._api_key = api_key
        self._credential_loader = credential_loader
        self.endpoint_url = endpoint_url
        self.validate_endpoint(self.endpoint_url)
        self.timeout_seconds = timeout_seconds
        self._pricing = dict(DEFAULT_OPENAI_PRICE_PER_CHAR_MICROUSD)
        if price_per_char_microusd:
            self._pricing.update(price_per_char_microusd)
        self._transport = transport

    def _resolve_api_key(self) -> str:
        secret = self._api_key
        if secret is None and self._credential_loader is not None:
            secret = self._credential_loader()
        if secret is None or not secret.get_secret_value().strip():
            raise TTSFault(
                "MISSING_API_KEY",
                "OpenAI TTS API key is not configured.",
                retryable=False,
                status=401,
                provider="openai",
            )
        return secret.get_secret_value().strip()

    def validate_request(self, request: TTSRequest) -> None:
        super().validate_request(request)
        if request.voice_id not in OPENAI_ALLOWED_VOICES:
            raise TTSFault(
                "UNSUPPORTED_VOICE",
                f"Voice '{request.voice_id}' is not in OpenAI supported voices.",
                retryable=False,
                status=400,
                provider="openai",
            )
        if not (0.25 <= request.speaking_rate <= 4.0):
            raise TTSFault(
                "INVALID_SPEAKING_RATE",
                "OpenAI TTS speaking_rate must be between 0.25 and 4.0.",
                retryable=False,
                status=400,
                provider="openai",
            )

    def estimate_cost(self, text: str, model: str, execution_mode: str = "LIVE") -> TTSUsage:
        chars = len(text)
        unit_price = self._pricing.get(model, 15)
        return TTSUsage(
            characters=chars,
            billable_units=chars,
            unit_price_microusd=unit_price,
            cost_microusd=chars * unit_price,
            execution_mode="LIVE",
            is_mock=False,
            estimated=True,
        )

    @staticmethod
    def _estimate_duration_ms(audio_bytes: bytes, fmt: str, sample_rate_hz: int) -> int:
        if fmt == "wav":
            try:
                with wave.open(io.BytesIO(audio_bytes), "rb") as wf:
                    frames = wf.getnframes()
                    rate = wf.getframerate() or sample_rate_hz
                    return max(1, int(round(frames * 1000.0 / rate)))
            except wave.Error:
                return 0
        if fmt == "pcm":
            samples = len(audio_bytes) // 2
            return max(0, int(round(samples * 1000.0 / sample_rate_hz)))
        return 0

    def synthesize(self, request: TTSRequest) -> TTSResult:
        self.validate_request(request)
        token = self._resolve_api_key()
        self.validate_endpoint(self.endpoint_url)

        payload = {
            "model": request.model,
            "voice": request.voice_id,
            "input": request.text,
            "response_format": request.output_format,
            "speed": request.speaking_rate,
        }
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

        try:
            with httpx.Client(
                follow_redirects=False,
                trust_env=False,
                timeout=self.timeout_seconds,
                transport=self._transport,
            ) as client:
                response = client.post(self.endpoint_url, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            raise TTSFault(
                "TIMEOUT",
                "OpenAI TTS request timed out.",
                retryable=True,
                status=504,
                provider="openai",
            ) from exc
        except httpx.HTTPError as exc:
            raise TTSFault(
                "NETWORK_ERROR",
                f"OpenAI TTS network error: {type(exc).__name__}",
                retryable=True,
                status=503,
                provider="openai",
            ) from exc

        if response.status_code in (401, 403):
            raise TTSFault(
                "AUTH_ERROR",
                f"OpenAI TTS authentication failed (HTTP {response.status_code}).",
                retryable=False,
                status=response.status_code,
                provider="openai",
            )
        if response.status_code == 429:
            retry_after = response.headers.get("retry-after")
            delay = float(retry_after) if retry_after and retry_after.isdigit() else None
            raise TTSFault(
                "RATE_LIMIT",
                "OpenAI TTS rate limit exceeded (HTTP 429).",
                retryable=True,
                status=429,
                provider="openai",
                retry_after_seconds=delay,
            )
        if response.status_code >= 500:
            raise TTSFault(
                "SERVER_ERROR",
                f"OpenAI TTS server error (HTTP {response.status_code}).",
                retryable=True,
                status=response.status_code,
                provider="openai",
            )
        if response.status_code != 200:
            raise TTSFault(
                "BAD_REQUEST",
                f"OpenAI TTS rejected request (HTTP {response.status_code}).",
                retryable=False,
                status=response.status_code,
                provider="openai",
            )

        audio_bytes = response.content
        if not audio_bytes:
            raise TTSFault(
                "EMPTY_AUDIO",
                "OpenAI TTS returned empty audio payload.",
                retryable=True,
                status=502,
                provider="openai",
            )

        est = self.estimate_cost(request.text, request.model, execution_mode="LIVE")
        usage = est.model_copy(update={"estimated": False})
        duration_ms = self._estimate_duration_ms(
            audio_bytes, request.output_format, request.sample_rate_hz
        )
        req_id = response.headers.get("x-request-id", f"openai-{request.segment_index}")

        return TTSResult(
            audio_bytes=audio_bytes,
            audio_format=request.output_format,
            sample_rate_hz=request.sample_rate_hz,
            channels=1,
            duration_ms=duration_ms,
            sha256=hashlib.sha256(audio_bytes).hexdigest(),
            provider="openai",
            model=request.model,
            voice_id=request.voice_id,
            execution_mode="LIVE",
            is_mock=False,
            request_id=req_id,
            usage=usage,
            metadata={"http_status": response.status_code},
        )
