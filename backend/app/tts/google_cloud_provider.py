from __future__ import annotations

import base64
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
DEFAULT_GOOGLE_PRICE_PER_CHAR_MICROUSD: dict[str, int] = {
    "standard": 4,
    "wavenet": 16,
    "neural2": 16,
    "chirp3-hd": 30,
}

_FORMAT_TO_GOOGLE_ENCODING = {
    "wav": "LINEAR16",
    "mp3": "MP3",
    "pcm": "LINEAR16",
}


class GoogleCloudTTSProvider(BaseTTSProvider):
    """Adapter for Google Cloud Text-to-Speech v1 REST API. Paid LIVE API only."""

    capabilities = ProviderCapabilities(
        provider_kind="google_cloud",
        max_chars_per_request=4800,
        supported_formats=("wav", "mp3", "pcm"),
        supported_sample_rates=(16000, 22050, 24000, 44100, 48000),
        supports_ssml=True,
        supports_word_timings=False,
        requires_api_key=True,
        is_paid_api=True,
        is_mock=False,
        allowed_hosts=("texttospeech.googleapis.com",),
    )

    def __init__(
        self,
        *,
        api_key: SecretStr | None = None,
        credential_loader: Callable[[], SecretStr | None] | None = None,
        endpoint_url: str = "https://texttospeech.googleapis.com/v1/text:synthesize",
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
        self._pricing = dict(DEFAULT_GOOGLE_PRICE_PER_CHAR_MICROUSD)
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
                "Google Cloud TTS API key is not configured.",
                retryable=False,
                status=401,
                provider="google_cloud",
            )
        return secret.get_secret_value().strip()

    def estimate_cost(self, text: str, model: str, execution_mode: str = "LIVE") -> TTSUsage:
        # Google Cloud bills by UTF-8 bytes for some voices and characters for others; use UTF-8 byte count conservatively.
        units = len(text.encode("utf-8"))
        tier = model.lower()
        unit_price = self._pricing.get(tier, 16)
        return TTSUsage(
            characters=len(text),
            billable_units=units,
            unit_price_microusd=unit_price,
            cost_microusd=units * unit_price,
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
        return 0

    def synthesize(self, request: TTSRequest) -> TTSResult:
        self.validate_request(request)
        api_key = self._resolve_api_key()
        self.validate_endpoint(self.endpoint_url)

        encoding = _FORMAT_TO_GOOGLE_ENCODING[request.output_format]
        payload = {
            "input": {"text": request.text},
            "voice": {
                "languageCode": request.language,
                "name": request.voice_id,
            },
            "audioConfig": {
                "audioEncoding": encoding,
                "speakingRate": request.speaking_rate,
                "pitch": request.pitch,
                "sampleRateHertz": request.sample_rate_hz,
            },
        }
        headers = {
            "X-Goog-Api-Key": api_key,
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
                "Google Cloud TTS request timed out.",
                retryable=True,
                status=504,
                provider="google_cloud",
            ) from exc
        except httpx.HTTPError as exc:
            raise TTSFault(
                "NETWORK_ERROR",
                f"Google Cloud TTS network error: {type(exc).__name__}",
                retryable=True,
                status=503,
                provider="google_cloud",
            ) from exc

        if response.status_code in (401, 403):
            raise TTSFault(
                "AUTH_ERROR",
                f"Google Cloud TTS authentication failed (HTTP {response.status_code}).",
                retryable=False,
                status=response.status_code,
                provider="google_cloud",
            )
        if response.status_code == 429:
            raise TTSFault(
                "RATE_LIMIT",
                "Google Cloud TTS rate limit exceeded (HTTP 429).",
                retryable=True,
                status=429,
                provider="google_cloud",
            )
        if response.status_code >= 500:
            raise TTSFault(
                "SERVER_ERROR",
                f"Google Cloud TTS server error (HTTP {response.status_code}).",
                retryable=True,
                status=response.status_code,
                provider="google_cloud",
            )
        if response.status_code != 200:
            raise TTSFault(
                "BAD_REQUEST",
                f"Google Cloud TTS rejected request (HTTP {response.status_code}).",
                retryable=False,
                status=response.status_code,
                provider="google_cloud",
            )

        try:
            body = response.json()
        except ValueError as exc:
            raise TTSFault(
                "INVALID_JSON",
                "Google Cloud TTS returned malformed JSON.",
                retryable=True,
                status=502,
                provider="google_cloud",
            ) from exc

        audio_b64 = body.get("audioContent")
        if not isinstance(audio_b64, str) or not audio_b64:
            raise TTSFault(
                "EMPTY_AUDIO",
                "Google Cloud TTS response missing audioContent.",
                retryable=True,
                status=502,
                provider="google_cloud",
            )

        try:
            audio_bytes = base64.b64decode(audio_b64, validate=True)
        except ValueError as exc:
            raise TTSFault(
                "CORRUPTED_AUDIO",
                "Google Cloud TTS audioContent is not valid base64.",
                retryable=True,
                status=502,
                provider="google_cloud",
            ) from exc

        if not audio_bytes:
            raise TTSFault(
                "EMPTY_AUDIO",
                "Decoded Google Cloud TTS audio is empty.",
                retryable=True,
                status=502,
                provider="google_cloud",
            )

        est = self.estimate_cost(request.text, request.model, execution_mode="LIVE")
        usage = est.model_copy(update={"estimated": False})
        duration_ms = self._estimate_duration_ms(
            audio_bytes, request.output_format, request.sample_rate_hz
        )
        req_id = response.headers.get("x-request-id", f"gcp-tts-{request.segment_index}")

        return TTSResult(
            audio_bytes=audio_bytes,
            audio_format=request.output_format,
            sample_rate_hz=request.sample_rate_hz,
            channels=1,
            duration_ms=duration_ms,
            sha256=hashlib.sha256(audio_bytes).hexdigest(),
            provider="google_cloud",
            model=request.model,
            voice_id=request.voice_id,
            execution_mode="LIVE",
            is_mock=False,
            request_id=req_id,
            usage=usage,
            metadata={"encoding": encoding, "http_status": response.status_code},
        )
