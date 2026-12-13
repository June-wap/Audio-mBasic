from __future__ import annotations

from typing import Any, Callable
from urllib.parse import urlparse

from pydantic import SecretStr

from backend.app.tts.base import BaseTTSProvider
from backend.app.tts.contracts import (
    ProviderCapabilities,
    TTSFault,
    TTSProviderKind,
    TTSRequest,
    TTSResult,
    TTSUsage,
)


class FptAiTTSProvider(BaseTTSProvider):
    """
    Extension interface for FPT.AI Vietnamese TTS (https://api.fpt.ai/hmi/tts/v5).

    Supports Vietnamese voices (banmai, leminh, thuminh, giahuy, ngoclam, myan, lannhi, linhsan).
    Concrete HTTP/async-polling implementation can override `_dispatch_synthesize`.
    """

    capabilities = ProviderCapabilities(
        provider_kind="fpt_ai",
        max_chars_per_request=4500,
        supported_formats=("mp3", "wav"),
        supported_sample_rates=(16000, 22050, 24000),
        supports_ssml=False,
        supports_word_timings=False,
        requires_api_key=True,
        is_paid_api=True,
        is_mock=False,
        allowed_hosts=("api.fpt.ai",),
    )

    SUPPORTED_VOICES = frozenset(
        {"banmai", "leminh", "thuminh", "giahuy", "ngoclam", "myan", "lannhi", "linhsan"}
    )

    def __init__(
        self,
        *,
        api_key: SecretStr | None = None,
        endpoint_url: str = "https://api.fpt.ai/hmi/tts/v5",
        price_per_char_microusd: int = 12,
        require_approval_token: bool = False,
    ) -> None:
        super().__init__(require_approval_token=require_approval_token)
        self._api_key = api_key
        self.endpoint_url = endpoint_url
        self.validate_endpoint(endpoint_url)
        self.price_per_char_microusd = price_per_char_microusd

    def estimate_cost(self, text: str, model: str, execution_mode: str = "LIVE") -> TTSUsage:
        chars = len(text)
        return TTSUsage(
            characters=chars,
            billable_units=chars,
            unit_price_microusd=self.price_per_char_microusd,
            cost_microusd=chars * self.price_per_char_microusd,
            execution_mode="LIVE",
            is_mock=False,
            estimated=True,
        )

    def build_provider_payload(self, request: TTSRequest) -> dict[str, Any]:
        self.validate_request(request)
        if request.voice_id not in self.SUPPORTED_VOICES:
            raise TTSFault(
                "UNSUPPORTED_VOICE",
                f"Voice '{request.voice_id}' is not in FPT.AI supported Vietnamese voices.",
                retryable=False,
                status=400,
                provider="fpt_ai",
            )
        # FPT speed maps roughly [-3..3] around 0
        fpt_speed = max(-3.0, min(3.0, round((request.speaking_rate - 1.0) * 3.0, 2)))
        return {
            "endpoint": self.endpoint_url,
            "headers": {"voice": request.voice_id, "speed": str(fpt_speed), "format": request.output_format},
            "body_text": request.text,
        }

    def synthesize(self, request: TTSRequest) -> TTSResult:
        self.build_provider_payload(request)
        raise TTSFault(
            "PROVIDER_EXTENSION_NOT_BOUND",
            "FptAiTTSProvider is an extension interface; bind a concrete transport/client before LIVE execution.",
            retryable=False,
            status=501,
            provider="fpt_ai",
        )


class ViettelAiTTSProvider(BaseTTSProvider):
    """
    Extension interface for Viettel AI Vietnamese TTS.
    """

    capabilities = ProviderCapabilities(
        provider_kind="viettel_ai",
        max_chars_per_request=3000,
        supported_formats=("wav", "mp3"),
        supported_sample_rates=(16000, 22050, 24000),
        supports_ssml=False,
        supports_word_timings=False,
        requires_api_key=True,
        is_paid_api=True,
        is_mock=False,
        allowed_hosts=("viettelai.vn", "viettelgroup.ai"),
    )

    SUPPORTED_VOICES = frozenset(
        {"hn-quynhanh", "hcm-diemmy", "hue-maingoc", "hn-phuongtrang", "hcm-minhquan", "hn-tienquan"}
    )

    def __init__(
        self,
        *,
        api_key: SecretStr | None = None,
        endpoint_url: str = "https://viettelai.vn/tts/speech_synthesis",
        price_per_char_microusd: int = 10,
        require_approval_token: bool = False,
    ) -> None:
        super().__init__(require_approval_token=require_approval_token)
        self._api_key = api_key
        self.endpoint_url = endpoint_url
        self.validate_endpoint(endpoint_url)
        self.price_per_char_microusd = price_per_char_microusd

    def estimate_cost(self, text: str, model: str, execution_mode: str = "LIVE") -> TTSUsage:
        chars = len(text)
        return TTSUsage(
            characters=chars,
            billable_units=chars,
            unit_price_microusd=self.price_per_char_microusd,
            cost_microusd=chars * self.price_per_char_microusd,
            execution_mode="LIVE",
            is_mock=False,
            estimated=True,
        )

    def build_provider_payload(self, request: TTSRequest) -> dict[str, Any]:
        self.validate_request(request)
        if request.voice_id not in self.SUPPORTED_VOICES:
            raise TTSFault(
                "UNSUPPORTED_VOICE",
                f"Voice '{request.voice_id}' is not in Viettel AI supported voices.",
                retryable=False,
                status=400,
                provider="viettel_ai",
            )
        return {
            "endpoint": self.endpoint_url,
            "json": {
                "text": request.text,
                "voice": request.voice_id,
                "speed": request.speaking_rate,
                "tts_return_option": 2 if request.output_format == "wav" else 3,
                "without_filter": False,
            },
        }

    def synthesize(self, request: TTSRequest) -> TTSResult:
        self.build_provider_payload(request)
        raise TTSFault(
            "PROVIDER_EXTENSION_NOT_BOUND",
            "ViettelAiTTSProvider is an extension interface; bind a concrete transport/client before LIVE execution.",
            retryable=False,
            status=501,
            provider="viettel_ai",
        )


class AzureSpeechTTSProvider(BaseTTSProvider):
    """
    Extension interface for Microsoft Azure AI Speech TTS (vi-VN-HoaiMyNeural, vi-VN-NamMinhNeural).
    """

    capabilities = ProviderCapabilities(
        provider_kind="azure",
        max_chars_per_request=4500,
        supported_formats=("wav", "mp3", "pcm"),
        supported_sample_rates=(16000, 24000, 48000),
        supports_ssml=True,
        supports_word_timings=True,
        requires_api_key=True,
        is_paid_api=True,
        is_mock=False,
        allowed_hosts=(),
    )

    def __init__(
        self,
        *,
        region: str = "southeastasia",
        api_key: SecretStr | None = None,
        price_per_char_microusd: int = 16,
        require_approval_token: bool = False,
    ) -> None:
        super().__init__(require_approval_token=require_approval_token)
        if not region or not region.replace("-", "").isalnum():
            raise TTSFault(
                "INVALID_REGION",
                f"Invalid Azure Speech region: '{region}'.",
                retryable=False,
                status=400,
                provider="azure",
            )
        self.region = region
        self._api_key = api_key
        self.endpoint_url = f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1"
        self.price_per_char_microusd = price_per_char_microusd

    def estimate_cost(self, text: str, model: str, execution_mode: str = "LIVE") -> TTSUsage:
        chars = len(text)
        return TTSUsage(
            characters=chars,
            billable_units=chars,
            unit_price_microusd=self.price_per_char_microusd,
            cost_microusd=chars * self.price_per_char_microusd,
            execution_mode="LIVE",
            is_mock=False,
            estimated=True,
        )

    def build_ssml(self, request: TTSRequest) -> str:
        self.validate_request(request)
        escaped = (
            request.text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
        )
        rate_pct = int(round((request.speaking_rate - 1.0) * 100))
        pitch_pct = int(round(request.pitch * 2))
        return (
            f"<speak version='1.0' xml:lang='{request.language}'>"
            f"<voice name='{request.voice_id}'>"
            f"<prosody rate='{rate_pct:+d}%' pitch='{pitch_pct:+d}%'>{escaped}</prosody>"
            "</voice></speak>"
        )

    def synthesize(self, request: TTSRequest) -> TTSResult:
        self.build_ssml(request)
        raise TTSFault(
            "PROVIDER_EXTENSION_NOT_BOUND",
            "AzureSpeechTTSProvider is an extension interface; bind a concrete transport/client before LIVE execution.",
            retryable=False,
            status=501,
            provider="azure",
        )


class LocalTTSProvider(BaseTTSProvider):
    """
    Extension interface for local offline Vietnamese TTS engines (Piper, VITS, Coqui/XTTS)
    running on loopback (127.0.0.1) or local subprocess without shell.
    """

    capabilities = ProviderCapabilities(
        provider_kind="local",
        max_chars_per_request=4000,
        supported_formats=("wav", "pcm"),
        supported_sample_rates=(16000, 22050, 24000, 44100),
        supports_ssml=False,
        supports_word_timings=False,
        requires_api_key=False,
        is_paid_api=False,
        is_mock=False,
        allowed_hosts=("127.0.0.1", "localhost"),
    )

    def __init__(
        self,
        *,
        endpoint_url: str = "http://127.0.0.1:5050/synthesize",
        engine_name: str = "piper-vi",
        synthesizer_fn: Callable[[TTSRequest], TTSResult] | None = None,
    ) -> None:
        super().__init__(require_approval_token=False)
        parsed = urlparse(endpoint_url)
        if (parsed.hostname or "").lower() not in {"127.0.0.1", "localhost"}:
            raise TTSFault(
                "DISALLOWED_ENDPOINT",
                "LocalTTSProvider only allows loopback endpoints (127.0.0.1 / localhost).",
                retryable=False,
                status=400,
                provider="local",
            )
        self.endpoint_url = endpoint_url
        self.engine_name = engine_name
        self._synthesizer_fn = synthesizer_fn

    def estimate_cost(self, text: str, model: str, execution_mode: str = "LIVE") -> TTSUsage:
        return TTSUsage(
            characters=len(text),
            billable_units=0,
            unit_price_microusd=0,
            cost_microusd=0,
            execution_mode="LIVE" if execution_mode == "LIVE" else "MOCK",
            is_mock=False,
            estimated=True,
        )

    def synthesize(self, request: TTSRequest) -> TTSResult:
        self.validate_request(request)
        if self._synthesizer_fn is not None:
            return self._synthesizer_fn(request)
        raise TTSFault(
            "LOCAL_ENGINE_NOT_BOUND",
            f"LocalTTSProvider ({self.engine_name}) requires a bound local synthesizer or loopback service.",
            retryable=False,
            status=501,
            provider="local",
        )


class TTSProviderRegistry:
    """Registry for looking up configured TTS providers by kind."""

    def __init__(self) -> None:
        self._providers: dict[TTSProviderKind, BaseTTSProvider] = {}

    def register(self, provider: BaseTTSProvider) -> None:
        self._providers[provider.capabilities.provider_kind] = provider

    def get(self, kind: TTSProviderKind) -> BaseTTSProvider:
        if kind not in self._providers:
            raise TTSFault(
                "PROVIDER_NOT_REGISTERED",
                f"TTS provider '{kind}' is not registered.",
                retryable=False,
                status=404,
                provider=kind,
            )
        return self._providers[kind]

    def list_kinds(self) -> list[TTSProviderKind]:
        return sorted(self._providers.keys())
