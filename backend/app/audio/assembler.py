from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from backend.app.audio.contracts import AudioPipelineError
from backend.app.audio.ffmpeg_processor import (
    AudioProbeResult,
    FFmpegAudioProcessor,
    LoudnessMetrics,
    sha256_file,
)
from backend.app.audio.processor import ProcessedSegment
from backend.app.tts.contracts import WordTiming
from backend.app.tts.voice_profiles import VoiceProfile


@dataclass(frozen=True)
class SegmentTimelineEntry:
    segment_index: int
    chapter_ordinal: int
    text: str
    start_ms: int
    end_ms: int
    audio_duration_ms: int
    pause_after_ms: int
    word_timings: list[WordTiming]


@dataclass(frozen=True)
class AssemblyResult:
    master_wav_path: Path
    probe: AudioProbeResult
    loudness: LoudnessMetrics
    timeline: list[SegmentTimelineEntry]
    total_duration_ms: int


class AudioAssembler:
    """
    Assembles ordered processed segments with inter-segment pauses into a single
    loudness-normalized master WAV and computes exact audio-measured segment timelines.
    """

    def __init__(self, ffmpeg: FFmpegAudioProcessor) -> None:
        self.ffmpeg = ffmpeg

    def assemble(
        self,
        processed_segments: list[ProcessedSegment],
        *,
        work_dir: Path,
        voice_profile: VoiceProfile,
        apply_loudness_normalization: bool = True,
    ) -> AssemblyResult:
        if not processed_segments:
            raise AudioPipelineError(
                "EMPTY_ASSEMBLY",
                "Cannot assemble audio from an empty segment list.",
                status=400,
            )

        ordered = sorted(processed_segments, key=lambda ps: ps.segment.segment_index)
        expected_indices = list(range(len(ordered)))
        actual_indices = [ps.segment.segment_index for ps in ordered]
        if actual_indices != expected_indices:
            raise AudioPipelineError(
                "SEGMENT_SEQUENCE_GAP",
                f"Expected contiguous segment indices {expected_indices}, got {actual_indices}.",
                status=422,
            )

        work_dir.mkdir(parents=True, exist_ok=True)
        silence_dir = work_dir / "silences"
        silence_dir.mkdir(parents=True, exist_ok=True)

        concat_inputs: list[Path] = []
        timeline: list[SegmentTimelineEntry] = []
        cursor_ms = 0

        for ps in ordered:
            # Re-verify checksum before assembly
            if not ps.audio_path.exists():
                raise AudioPipelineError(
                    "MISSING_SEGMENT_FILE",
                    f"Segment {ps.segment.segment_index} file missing: {ps.audio_path}",
                    status=500,
                )
            if sha256_file(ps.audio_path) != ps.audio_sha256:
                raise AudioPipelineError(
                    "SEGMENT_CHECKSUM_MISMATCH",
                    f"Segment {ps.segment.segment_index} failed checksum verification before assembly.",
                    status=422,
                )

            probe = self.ffmpeg.probe_audio(ps.audio_path)
            seg_duration_ms = probe.duration_ms
            start_ms = cursor_ms
            end_ms = start_ms + seg_duration_ms

            shifted_words = [
                WordTiming(
                    word=wt.word,
                    start_ms=min(end_ms, start_ms + wt.start_ms),
                    end_ms=min(end_ms, start_ms + wt.end_ms),
                )
                for wt in ps.word_timings
            ]

            timeline.append(
                SegmentTimelineEntry(
                    segment_index=ps.segment.segment_index,
                    chapter_ordinal=ps.segment.chapter_ordinal,
                    text=ps.segment.text,
                    start_ms=start_ms,
                    end_ms=end_ms,
                    audio_duration_ms=seg_duration_ms,
                    pause_after_ms=ps.segment.pause_after_ms,
                    word_timings=shifted_words,
                )
            )
            concat_inputs.append(ps.audio_path)
            cursor_ms = end_ms

            if ps.segment.pause_after_ms > 0:
                silence_path = silence_dir / f"silence_{ps.segment.pause_after_ms}ms.wav"
                if not silence_path.exists():
                    self.ffmpeg.generate_silence_wav(
                        silence_path,
                        duration_ms=ps.segment.pause_after_ms,
                        sample_rate_hz=voice_profile.sample_rate_hz,
                        channels=1,
                    )
                concat_inputs.append(silence_path)
                cursor_ms += ps.segment.pause_after_ms

        raw_master = work_dir / "master_raw.wav"
        raw_probe = self.ffmpeg.concat_pcm_wavs(
            concat_inputs,
            raw_master,
            sample_rate_hz=voice_profile.sample_rate_hz,
            channels=1,
        )

        master_wav = work_dir / "master_normalized.wav"
        if apply_loudness_normalization:
            final_probe, loudness = self.ffmpeg.normalize_loudness(
                raw_master,
                master_wav,
                target_lufs=voice_profile.target_lufs,
                true_peak_dbtp=voice_profile.true_peak_dbtp,
                sample_rate_hz=voice_profile.sample_rate_hz,
                channels=1,
            )
        else:
            master_wav = raw_master
            final_probe = raw_probe
            loudness, _ = self.ffmpeg.measure_loudness(
                raw_master,
                target_lufs=voice_profile.target_lufs,
                true_peak_dbtp=voice_profile.true_peak_dbtp,
            )

        # Clamp timeline end_ms to actual FFprobe master duration (never exceed real audio duration)
        actual_total_ms = final_probe.duration_ms
        clamped_timeline: list[SegmentTimelineEntry] = []
        for entry in timeline:
            s_ms = min(entry.start_ms, max(0, actual_total_ms - 1))
            e_ms = min(entry.end_ms, actual_total_ms)
            if e_ms <= s_ms:
                e_ms = min(actual_total_ms, s_ms + 1)
            clamped_timeline.append(
                SegmentTimelineEntry(
                    segment_index=entry.segment_index,
                    chapter_ordinal=entry.chapter_ordinal,
                    text=entry.text,
                    start_ms=s_ms,
                    end_ms=e_ms,
                    audio_duration_ms=e_ms - s_ms,
                    pause_after_ms=entry.pause_after_ms,
                    word_timings=entry.word_timings,
                )
            )

        return AssemblyResult(
            master_wav_path=master_wav,
            probe=final_probe,
            loudness=loudness,
            timeline=clamped_timeline,
            total_duration_ms=actual_total_ms,
        )
