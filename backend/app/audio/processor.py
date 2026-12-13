from __future__ import annotations

import os
import shutil
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from backend.app.audio.cache import AudioCache
from backend.app.audio.checkpoint import PipelineCheckpoint, RetryPolicy
from backend.app.audio.contracts import (
    AudioPipelineError,
    CorruptedAudioError,
    ExecutionControl,
)
from backend.app.audio.ffmpeg_processor import FFmpegAudioProcessor, sha256_file
from backend.app.audio.segmenter import AudioSegmentSpec
from backend.app.tts.base import BaseTTSProvider
from backend.app.tts.contracts import (
    ExecutionMode,
    TTSFault,
    TTSRequest,
    WordTiming,
)
from backend.app.tts.cost_tracker import TTSCostTracker
from backend.app.tts.voice_profiles import VoiceProfile


@dataclass(frozen=True)
class ProcessedSegment:
    segment: AudioSegmentSpec
    audio_path: Path
    audio_sha256: str
    duration_ms: int
    sample_rate_hz: int
    channels: int
    cache_key: str
    cache_hit: bool
    resumed_from_checkpoint: bool
    attempts: int
    word_timings: list[WordTiming]


class TTSSegmentProcessor:
    """
    Executes TTS synthesis for each AudioSegmentSpec with:
    - Checkpoint recovery (never regenerates valid completed segments)
    - Content+voice+settings AudioCache lookup & checksum verification
    - Bounded retry with backoff/jitter on transient faults
    - Pre-request budget reservation & cost tracking
    - FFprobe audio integrity validation
    - Cooperative pause/cancel via ExecutionControl
    """

    def __init__(
        self,
        *,
        provider: BaseTTSProvider,
        ffmpeg: FFmpegAudioProcessor,
        cache: AudioCache,
        cost_tracker: TTSCostTracker,
        retry_policy: RetryPolicy | None = None,
        sleep_fn=time.sleep,
    ) -> None:
        self.provider = provider
        self.ffmpeg = ffmpeg
        self.cache = cache
        self.cost_tracker = cost_tracker
        self.retry_policy = retry_policy or RetryPolicy()
        self._sleep = sleep_fn

    def _segment_output_path(self, segments_dir: Path, segment_index: int) -> Path:
        return segments_dir / f"seg_{segment_index:05d}.wav"

    def _build_request(
        self,
        segment: AudioSegmentSpec,
        *,
        voice_profile: VoiceProfile,
        execution_mode: ExecutionMode,
        live_approved: bool,
        approval_token: str | None,
    ) -> TTSRequest:
        return TTSRequest(
            text=segment.text,
            provider=voice_profile.provider,
            model=voice_profile.model,
            voice_id=voice_profile.voice_id,
            language=voice_profile.language,
            speaking_rate=voice_profile.speaking_rate,
            pitch=voice_profile.pitch,
            sample_rate_hz=voice_profile.sample_rate_hz,
            output_format="wav",
            execution_mode=execution_mode,
            live_approved=live_approved,
            approval_token=approval_token,
            segment_index=segment.segment_index,
            extra_options=dict(voice_profile.extra_options),
        )

    def _atomic_copy(self, src: Path, dst: Path) -> None:
        dst.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=dst.parent, suffix=".tmp")
        os.close(fd)
        tmp_path = Path(tmp_name)
        try:
            shutil.copyfile(src, tmp_path)
            os.replace(tmp_path, dst)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise

    def _write_and_normalize_segment(
        self,
        raw_bytes: bytes,
        raw_format: str,
        dst_wav: Path,
        *,
        sample_rate_hz: int,
    ) -> tuple[int, int, str]:
        dst_wav.parent.mkdir(parents=True, exist_ok=True)
        fd, raw_tmp = tempfile.mkstemp(dir=dst_wav.parent, suffix=f".{raw_format}")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(raw_bytes)
                fh.flush()
                os.fsync(fh.fileno())
            raw_path = Path(raw_tmp)
            # Validate raw output via FFprobe first (catches corrupted audio immediately)
            probe = self.ffmpeg.probe_audio(raw_path)
            if (
                probe.codec_name == "pcm_s16le"
                and probe.sample_rate_hz == sample_rate_hz
                and probe.channels == 1
                and raw_format == "wav"
            ):
                os.replace(raw_path, dst_wav)
                return probe.duration_ms, probe.channels, probe.sha256
            norm_probe = self.ffmpeg.convert_to_pcm_wav(
                raw_path, dst_wav, sample_rate_hz=sample_rate_hz, channels=1
            )
            raw_path.unlink(missing_ok=True)
            return norm_probe.duration_ms, norm_probe.channels, norm_probe.sha256
        except Exception:
            if os.path.exists(raw_tmp):
                os.unlink(raw_tmp)
            raise

    def process_segments(
        self,
        segments: list[AudioSegmentSpec],
        *,
        story_id: str,
        job_id: str,
        voice_profile: VoiceProfile,
        execution_mode: ExecutionMode,
        checkpoint: PipelineCheckpoint,
        segments_dir: Path,
        live_approved: bool = False,
        approval_token: str | None = None,
        control: ExecutionControl | None = None,
    ) -> list[ProcessedSegment]:
        segments_dir.mkdir(parents=True, exist_ok=True)
        results: list[ProcessedSegment] = []

        for segment in segments:
            if control is not None:
                control.check_control()

            dst_wav = self._segment_output_path(segments_dir, segment.segment_index)

            # 1. Checkpoint hit: never regenerate valid completed segments
            cp_rec = checkpoint.get_valid_completed(segment.segment_index, segment.text_sha256)
            if cp_rec is not None:
                cp_path = Path(cp_rec.audio_path)
                probe = self.ffmpeg.probe_audio(cp_path)
                results.append(
                    ProcessedSegment(
                        segment=segment,
                        audio_path=cp_path,
                        audio_sha256=probe.sha256,
                        duration_ms=probe.duration_ms,
                        sample_rate_hz=probe.sample_rate_hz,
                        channels=probe.channels,
                        cache_key=cp_rec.cache_key,
                        cache_hit=cp_rec.cache_hit,
                        resumed_from_checkpoint=True,
                        attempts=cp_rec.attempts,
                        word_timings=[],
                    )
                )
                continue

            request = self._build_request(
                segment,
                voice_profile=voice_profile,
                execution_mode=execution_mode,
                live_approved=live_approved,
                approval_token=approval_token,
            )
            # Validate request before cache lookup so invalid requests/unapproved LIVE are rejected upfront
            self.provider.validate_request(request)
            cache_key = self.cache.compute_key(request)

            # 2. Disk cache lookup with checksum verification
            cached = self.cache.get(request)
            if cached is not None:
                try:
                    probe = self.ffmpeg.probe_audio(cached.audio_path)
                    self._atomic_copy(cached.audio_path, dst_wav)
                    est = self.provider.estimate_cost(segment.text, request.model, execution_mode)
                    self.cost_tracker.record_cache_hit(
                        story_id=story_id,
                        job_id=job_id,
                        segment_index=segment.segment_index,
                        provider=request.provider,
                        model=request.model,
                        execution_mode=execution_mode,
                        characters=len(segment.text),
                        saved_microusd=est.cost_microusd,
                    )
                    dst_sha = sha256_file(dst_wav)
                    checkpoint.mark_completed(
                        segment_index=segment.segment_index,
                        chapter_ordinal=segment.chapter_ordinal,
                        text_sha256=segment.text_sha256,
                        cache_key=cache_key,
                        audio_path=dst_wav,
                        audio_sha256=dst_sha,
                        duration_ms=probe.duration_ms,
                        attempts=0,
                        cache_hit=True,
                    )
                    results.append(
                        ProcessedSegment(
                            segment=segment,
                            audio_path=dst_wav,
                            audio_sha256=dst_sha,
                            duration_ms=probe.duration_ms,
                            sample_rate_hz=probe.sample_rate_hz,
                            channels=probe.channels,
                            cache_key=cache_key,
                            cache_hit=True,
                            resumed_from_checkpoint=False,
                            attempts=0,
                            word_timings=[],
                        )
                    )
                    continue
                except CorruptedAudioError:
                    self.cache.invalidate(request)

            # 3. Synthesize with bounded retries + budget tracking
            attempt = 0
            last_error: Exception | None = None
            while True:
                if control is not None:
                    control.check_control()
                attempt += 1
                est_usage = self.provider.estimate_cost(segment.text, request.model, execution_mode)
                reservation_id = self.cost_tracker.reserve(
                    story_id=story_id,
                    job_id=job_id,
                    segment_index=segment.segment_index,
                    provider=request.provider,
                    model=request.model,
                    usage=est_usage,
                )
                try:
                    tts_result = self.provider.synthesize(request)
                    duration_ms, channels, dst_sha = self._write_and_normalize_segment(
                        tts_result.audio_bytes,
                        tts_result.audio_format,
                        dst_wav,
                        sample_rate_hz=voice_profile.sample_rate_hz,
                    )
                    self.cost_tracker.commit(reservation_id, actual_usage=tts_result.usage)

                    normalized_bytes = dst_wav.read_bytes()
                    self.cache.put(
                        request,
                        audio_bytes=normalized_bytes,
                        duration_ms=duration_ms,
                        channels=channels,
                        metadata=tts_result.metadata,
                    )
                    checkpoint.mark_completed(
                        segment_index=segment.segment_index,
                        chapter_ordinal=segment.chapter_ordinal,
                        text_sha256=segment.text_sha256,
                        cache_key=cache_key,
                        audio_path=dst_wav,
                        audio_sha256=dst_sha,
                        duration_ms=duration_ms,
                        attempts=attempt,
                        cache_hit=False,
                    )
                    results.append(
                        ProcessedSegment(
                            segment=segment,
                            audio_path=dst_wav,
                            audio_sha256=dst_sha,
                            duration_ms=duration_ms,
                            sample_rate_hz=voice_profile.sample_rate_hz,
                            channels=channels,
                            cache_key=cache_key,
                            cache_hit=False,
                            resumed_from_checkpoint=False,
                            attempts=attempt,
                            word_timings=tts_result.word_timings,
                        )
                    )
                    break
                except (TTSFault, CorruptedAudioError, AudioPipelineError) as exc:
                    last_error = exc
                    if isinstance(exc, TTSFault) and exc.code in ("TIMEOUT", "SERVER_ERROR"):
                        self.cost_tracker.mark_unknown(reservation_id)
                    else:
                        self.cost_tracker.release(reservation_id)

                    if self.retry_policy.should_retry(exc, attempt):
                        delay = self.retry_policy.compute_delay(exc, attempt)
                        if delay > 0:
                            self._sleep(delay)
                        continue

                    checkpoint.mark_failed(
                        segment_index=segment.segment_index,
                        chapter_ordinal=segment.chapter_ordinal,
                        text_sha256=segment.text_sha256,
                        attempts=attempt,
                        error_message=str(exc),
                    )
                    raise

        return results
