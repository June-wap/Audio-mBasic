from __future__ import annotations

import hashlib
import io
import math
import re
import struct
import wave
from dataclasses import dataclass, field
from typing import Callable

from backend.app.tts.base import BaseTTSProvider
from backend.app.tts.contracts import (
    ProviderCapabilities,
    TTSFault,
    TTSRequest,
    TTSResult,
    TTSUsage,
    WordTiming,
)

_WORD_RE = re.compile(r"\S+")


@dataclass
class MockFaultPlan:
    """Deterministic fault injection for offline retry & corruption tests."""

    failures_by_segment: dict[int, list[str]] = field(default_factory=dict)
    call_counts: dict[int, int] = field(default_factory=dict)

    def next_fault(self, segment_index: int) -> str | None:
        idx = self.call_counts.get(segment_index, 0)
        self.call_counts[segment_index] = idx + 1
        plan = self.failures_by_segment.get(segment_index, [])
        if idx < len(plan):
            return plan[idx]
        return None


class MockTTSProvider(BaseTTSProvider):
    """
    Local deterministic MOCK TTS provider.

    Generates valid PCM/WAV tone-modulated synthetic audio locally with zero external
    API calls and zero cost. Explicitly tagged as MOCK; does not represent real voice quality.
    """

    capabilities = ProviderCapabilities(
        provider_kind="mock",
        max_chars_per_request=4000,
        supported_formats=("wav", "pcm"),
        supported_sample_rates=(16000, 22050, 24000, 44100, 48000),
        supports_ssml=False,
        supports_word_timings=True,
        requires_api_key=False,
        is_paid_api=False,
        is_mock=True,
        allowed_hosts=(),
    )

    def __init__(
        self,
        *,
        words_per_minute: float = 230.0,
        duration_scale: float = 1.0,
        fault_plan: MockFaultPlan | None = None,
        on_synthesize: Callable[[TTSRequest, int], None] | None = None,
    ) -> None:
        super().__init__(require_approval_token=False)
        self.words_per_minute = max(60.0, words_per_minute)
        self.duration_scale = max(0.005, duration_scale)
        self.fault_plan = fault_plan
        self.on_synthesize = on_synthesize
        self.call_history: list[tuple[int, str]] = []

    def estimate_cost(self, text: str, model: str, execution_mode: str = "MOCK") -> TTSUsage:
        chars = len(text)
        return TTSUsage(
            characters=chars,
            billable_units=0,
            unit_price_microusd=0,
            cost_microusd=0,
            execution_mode="MOCK",
            is_mock=True,
            estimated=True,
        )

    def _maybe_inject_fault(self, request: TTSRequest) -> bytes | None:
        if self.fault_plan is None:
            return None
        fault = self.fault_plan.next_fault(request.segment_index)
        if fault is None or fault == "ok":
            return None
        if fault == "rate_limit":
            raise TTSFault(
                "RATE_LIMIT",
                "Simulated 429 rate limit from MockTTSProvider.",
                retryable=True,
                status=429,
                provider="mock",
                retry_after_seconds=0.01,
            )
        if fault == "timeout":
            raise TTSFault(
                "TIMEOUT",
                "Simulated timeout from MockTTSProvider.",
                retryable=True,
                status=504,
                provider="mock",
            )
        if fault == "server_error":
            raise TTSFault(
                "SERVER_ERROR",
                "Simulated 503 transient failure from MockTTSProvider.",
                retryable=True,
                status=503,
                provider="mock",
            )
        if fault == "auth_error":
            raise TTSFault(
                "AUTH_ERROR",
                "Simulated 401 unauthorized error.",
                retryable=False,
                status=401,
                provider="mock",
            )
        if fault == "corrupted_audio":
            return b"NOT_A_VALID_WAV_STREAM_CORRUPTED_BYTES"
        return None

    def _base_frequency_hz(self, voice_id: str, pitch: float) -> float:
        digest = hashlib.sha256(voice_id.encode("utf-8")).digest()
        base = 175.0 + (digest[0] % 120)
        # Pitch shift in semitones approximation
        return max(90.0, min(600.0, base * (2.0 ** (pitch / 12.0))))

    def _synthesize_pcm(
        self,
        text: str,
        *,
        voice_id: str,
        speaking_rate: float,
        pitch: float,
        sample_rate_hz: int,
    ) -> tuple[bytes, int, list[WordTiming]]:
        words = _WORD_RE.findall(text)
        if not words:
            words = ["..."]

        ms_per_word_base = (60_000.0 / self.words_per_minute) / speaking_rate
        ms_per_word_base *= self.duration_scale

        base_freq = self._base_frequency_hz(voice_id, pitch)
        pcm_frames = bytearray()
        word_timings: list[WordTiming] = []
        cursor_ms = 0

        for idx, word in enumerate(words):
            char_factor = max(0.65, min(1.75, len(word) / 4.2))
            word_ms = max(25, int(round(ms_per_word_base * char_factor)))
            # Small inter-word pause scaled by punctuation
            pause_ms = 12
            if word.endswith((",", ";", ":")):
                pause_ms = max(20, int(round(120 * self.duration_scale)))
            elif word.endswith((".", "!", "?", "…")):
                pause_ms = max(30, int(round(220 * self.duration_scale)))

            start_ms = cursor_ms
            end_ms = cursor_ms + word_ms
            word_timings.append(WordTiming(word=word, start_ms=start_ms, end_ms=end_ms))

            # Render tone burst for the word with smooth attack/release envelope
            word_samples = max(1, int(sample_rate_hz * word_ms / 1000))
            freq = base_freq + ((idx % 5) - 2) * 14.0
            two_pi_f = 2.0 * math.pi * freq / sample_rate_hz
            attack = max(1, min(int(sample_rate_hz * 0.008), word_samples // 4))
            release = max(1, min(int(sample_rate_hz * 0.012), word_samples // 4))
            amplitude = 9000.0

            word_buf = bytearray(word_samples * 2)
            for n in range(word_samples):
                env = 1.0
                if n < attack:
                    env = n / attack
                elif n >= word_samples - release:
                    env = (word_samples - n) / release
                sample = int(amplitude * env * math.sin(two_pi_f * n))
                struct.pack_into("<h", word_buf, n * 2, sample)
            pcm_frames.extend(word_buf)

            # Render silence gap
            pause_samples = int(sample_rate_hz * pause_ms / 1000)
            if pause_samples > 0:
                pcm_frames.extend(b"\x00\x00" * pause_samples)

            cursor_ms = end_ms + pause_ms

        total_samples = len(pcm_frames) // 2
        actual_duration_ms = max(1, int(round(total_samples * 1000.0 / sample_rate_hz)))
        if word_timings and word_timings[-1].end_ms > actual_duration_ms:
            last = word_timings[-1]
            word_timings[-1] = WordTiming(
                word=last.word,
                start_ms=min(last.start_ms, actual_duration_ms - 1),
                end_ms=actual_duration_ms,
            )
        return bytes(pcm_frames), actual_duration_ms, word_timings

    @staticmethod
    def _wrap_wav(pcm_bytes: bytes, sample_rate_hz: int, channels: int = 1) -> bytes:
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(channels)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate_hz)
            wf.writeframes(pcm_bytes)
        return buf.getvalue()

    def synthesize(self, request: TTSRequest) -> TTSResult:
        self.validate_request(request)
        self.call_history.append((request.segment_index, request.cache_fingerprint()))
        if self.on_synthesize is not None:
            self.on_synthesize(request, len(self.call_history))

        corrupted = self._maybe_inject_fault(request)
        if corrupted is not None:
            return TTSResult(
                audio_bytes=corrupted,
                audio_format=request.output_format,
                sample_rate_hz=request.sample_rate_hz,
                channels=1,
                duration_ms=0,
                sha256=hashlib.sha256(corrupted).hexdigest(),
                provider="mock",
                model=request.model,
                voice_id=request.voice_id,
                execution_mode="MOCK",
                is_mock=True,
                request_id=f"mock-corrupt-{request.segment_index}-{len(self.call_history)}",
                usage=TTSUsage(
                    characters=len(request.text),
                    billable_units=0,
                    unit_price_microusd=0,
                    cost_microusd=0,
                    execution_mode="MOCK",
                    is_mock=True,
                    estimated=False,
                ),
                metadata={
                    "mock_notice": "MOCK synthetic signal only; does not represent real voice quality.",
                    "injected_fault": "corrupted_audio",
                },
            )

        pcm_bytes, duration_ms, word_timings = self._synthesize_pcm(
            request.text,
            voice_id=request.voice_id,
            speaking_rate=request.speaking_rate,
            pitch=request.pitch,
            sample_rate_hz=request.sample_rate_hz,
        )
        audio_bytes = (
            self._wrap_wav(pcm_bytes, request.sample_rate_hz, channels=1)
            if request.output_format == "wav"
            else pcm_bytes
        )
        sha256 = hashlib.sha256(audio_bytes).hexdigest()
        req_id = f"mock-{request.segment_index}-{sha256[:12]}"

        return TTSResult(
            audio_bytes=audio_bytes,
            audio_format=request.output_format,
            sample_rate_hz=request.sample_rate_hz,
            channels=1,
            duration_ms=duration_ms,
            sha256=sha256,
            provider="mock",
            model=request.model,
            voice_id=request.voice_id,
            execution_mode="MOCK",
            is_mock=True,
            request_id=req_id,
            usage=TTSUsage(
                characters=len(request.text),
                billable_units=0,
                unit_price_microusd=0,
                cost_microusd=0,
                execution_mode="MOCK",
                is_mock=True,
                estimated=False,
            ),
            word_timings=word_timings,
            metadata={
                "mock_notice": "MOCK synthetic audio generated locally; not a real TTS voice.",
                "words_per_minute": self.words_per_minute,
                "duration_scale": self.duration_scale,
            },
        )
