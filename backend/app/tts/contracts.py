from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..core.execution_contract import ConnectionMode, DataMode

# V1.1 backward-compatible data-state mode ("MOCK" vs "LIVE").
# V1.2 separates `connection_mode` ("MOCK" | "LOCAL" | "ACCOUNT" | "API") from `DataMode` ("MOCK" | "LIVE").
ExecutionMode = DataMode
TTSProviderKind = Literal[
    "mock",
    "openai",
    "google_cloud",
    "fpt_ai",
    "viettel_ai",
    "azure",
    "local",
]
AudioFormat = Literal["wav", "mp3", "pcm"]
CostStatus = Literal["estimated", "reserved", "committed", "unknown", "refunded"]


class TTSFault(Exception):
    """Normalized TTS error with retryability and HTTP-like status."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        retryable: bool = False,
        status: int = 400,
        provider: str = "",
        retry_after_seconds: float | None = None,
    ) -> None:
        self.code = code
        self.message = message
        self.retryable = retryable
        self.status = status
        self.provider = provider
        self.retry_after_seconds = retry_after_seconds
        super().__init__(message)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class TTSRequest(StrictModel):
    text: str = Field(min_length=1, max_length=10000)
    provider: TTSProviderKind = "mock"
    model: str = Field(default="mock-vi-v1", min_length=1, max_length=120)
    voice_id: str = Field(default="vi-mock-narrator-north", min_length=1, max_length=120)
    language: str = Field(default="vi-VN", pattern=r"^[a-z]{2}(-[A-Z]{2})?$")
    speaking_rate: float = Field(default=1.0, ge=0.5, le=2.0)
    pitch: float = Field(default=0.0, ge=-20.0, le=20.0)
    sample_rate_hz: int = Field(default=24000)
    output_format: AudioFormat = "wav"
    execution_mode: ExecutionMode = "MOCK"
    connection_mode: ConnectionMode | None = None
    live_approved: bool = False
    approval_token: str | None = Field(default=None, max_length=256)
    segment_index: int = Field(default=0, ge=0)
    extra_options: dict[str, Any] = Field(default_factory=dict)

    @field_validator("text")
    @classmethod
    def validate_non_whitespace_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("TTS text must not be empty or whitespace-only")
        return value

    @field_validator("sample_rate_hz")
    @classmethod
    def validate_sample_rate(cls, value: int) -> int:
        allowed = {16000, 22050, 24000, 44100, 48000}
        if value not in allowed:
            raise ValueError(f"Unsupported sample_rate_hz: {value}. Allowed: {sorted(allowed)}")
        return value

    def canonical_cache_payload(self) -> dict[str, Any]:
        return {
            "cache_key_version": "v2",
            "text": self.text,
            "provider": self.provider,
            "model": self.model,
            "voice_id": self.voice_id,
            "language": self.language,
            "speaking_rate": round(self.speaking_rate, 4),
            "pitch": round(self.pitch, 4),
            "sample_rate_hz": self.sample_rate_hz,
            "output_format": self.output_format,
            "execution_mode": self.execution_mode,
            "extra_options": self.extra_options,
        }

    def cache_fingerprint(self) -> str:
        payload = json.dumps(
            self.canonical_cache_payload(),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class WordTiming(StrictModel):
    word: str = Field(min_length=1)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(ge=0)


class TTSUsage(StrictModel):
    characters: int = Field(ge=0)
    billable_units: int = Field(ge=0)
    unit_price_microusd: int = Field(default=0, ge=0)
    cost_microusd: int = Field(default=0, ge=0)
    currency: Literal["USD"] = "USD"
    execution_mode: ExecutionMode = "MOCK"
    is_mock: bool = True
    estimated: bool = False


@dataclass(frozen=True)
class ProviderCapabilities:
    provider_kind: TTSProviderKind
    max_chars_per_request: int
    supported_formats: tuple[AudioFormat, ...]
    supported_sample_rates: tuple[int, ...]
    supports_ssml: bool = False
    supports_word_timings: bool = False
    requires_api_key: bool = True
    is_paid_api: bool = True
    is_mock: bool = False
    allowed_hosts: tuple[str, ...] = ()


@dataclass(frozen=True)
class TTSResult:
    audio_bytes: bytes
    audio_format: AudioFormat
    sample_rate_hz: int
    channels: int
    duration_ms: int
    sha256: str
    provider: TTSProviderKind
    model: str
    voice_id: str
    execution_mode: ExecutionMode
    is_mock: bool
    request_id: str
    usage: TTSUsage
    connection_mode: ConnectionMode | None = None
    word_timings: list[WordTiming] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
