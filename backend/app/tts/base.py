from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any
from urllib.parse import urlparse

from backend.app.tts.contracts import (
    ProviderCapabilities,
    TTSFault,
    TTSRequest,
    TTSResult,
    TTSUsage,
)


class BaseTTSProvider(ABC):
    """Abstract base contract for all TTS providers (MOCK, Cloud LIVE, Local)."""

    capabilities: ProviderCapabilities

    def __init__(self, *, require_approval_token: bool = False) -> None:
        self._require_approval_token = require_approval_token

    @property
    def provider_kind(self) -> str:
        return self.capabilities.provider_kind

    def validate_request(self, request: TTSRequest) -> None:
        if request.provider != self.capabilities.provider_kind:
            raise TTSFault(
                "PROVIDER_MISMATCH",
                f"Request targets '{request.provider}', but provider is '{self.capabilities.provider_kind}'.",
                retryable=False,
                status=400,
                provider=self.capabilities.provider_kind,
            )

        if len(request.text) > self.capabilities.max_chars_per_request:
            raise TTSFault(
                "TEXT_TOO_LONG",
                (
                    f"Text length {len(request.text)} exceeds provider limit "
                    f"{self.capabilities.max_chars_per_request}."
                ),
                retryable=False,
                status=400,
                provider=self.capabilities.provider_kind,
            )

        if request.output_format not in self.capabilities.supported_formats:
            raise TTSFault(
                "UNSUPPORTED_FORMAT",
                f"Format '{request.output_format}' is not supported by '{self.capabilities.provider_kind}'.",
                retryable=False,
                status=400,
                provider=self.capabilities.provider_kind,
            )

        if request.sample_rate_hz not in self.capabilities.supported_sample_rates:
            raise TTSFault(
                "UNSUPPORTED_SAMPLE_RATE",
                f"Sample rate {request.sample_rate_hz}Hz is not supported by '{self.capabilities.provider_kind}'.",
                retryable=False,
                status=400,
                provider=self.capabilities.provider_kind,
            )

        if self.capabilities.is_mock:
            if request.execution_mode != "MOCK":
                raise TTSFault(
                    "MOCK_LIVE_MODE_MISMATCH",
                    "MockTTSProvider cannot execute in LIVE mode.",
                    retryable=False,
                    status=400,
                    provider=self.capabilities.provider_kind,
                )
        else:
            if self.capabilities.is_paid_api:
                if request.execution_mode != "LIVE":
                    raise TTSFault(
                        "MODE_MISMATCH",
                        f"Paid provider '{self.capabilities.provider_kind}' requires execution_mode='LIVE'.",
                        retryable=False,
                        status=400,
                        provider=self.capabilities.provider_kind,
                    )
                if not request.live_approved:
                    raise TTSFault(
                        "LIVE_NOT_APPROVED",
                        (
                            f"Paid TTS API call to '{self.capabilities.provider_kind}' is blocked "
                            "because live_approved is False."
                        ),
                        retryable=False,
                        status=403,
                        provider=self.capabilities.provider_kind,
                    )
                if self._require_approval_token and not request.approval_token:
                    raise TTSFault(
                        "APPROVAL_TOKEN_REQUIRED",
                        f"Paid TTS API call to '{self.capabilities.provider_kind}' requires approval_token.",
                        retryable=False,
                        status=403,
                        provider=self.capabilities.provider_kind,
                    )

    def validate_endpoint(self, url: str) -> None:
        parsed = urlparse(url)
        if not self.capabilities.allowed_hosts:
            return
        host = (parsed.hostname or "").lower()
        is_loopback = host in {"127.0.0.1", "localhost", "::1"}
        if not is_loopback and parsed.scheme != "https":
            raise TTSFault(
                "INSECURE_ENDPOINT",
                f"Provider '{self.capabilities.provider_kind}' requires HTTPS endpoint.",
                retryable=False,
                status=400,
                provider=self.capabilities.provider_kind,
            )
        if host not in self.capabilities.allowed_hosts:
            raise TTSFault(
                "DISALLOWED_ENDPOINT",
                f"Host '{host}' is not in allowlist for '{self.capabilities.provider_kind}'.",
                retryable=False,
                status=400,
                provider=self.capabilities.provider_kind,
            )

    @abstractmethod
    def estimate_cost(self, text: str, model: str, execution_mode: str = "MOCK") -> TTSUsage:
        raise NotImplementedError

    @abstractmethod
    def synthesize(self, request: TTSRequest) -> TTSResult:
        raise NotImplementedError

    def health_check(self) -> dict[str, Any]:
        return {
            "provider": self.capabilities.provider_kind,
            "is_mock": self.capabilities.is_mock,
            "is_paid_api": self.capabilities.is_paid_api,
            "max_chars_per_request": self.capabilities.max_chars_per_request,
            "status": "ready",
        }
