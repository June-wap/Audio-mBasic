from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from backend.app.audio.assembler import AudioAssembler
from backend.app.audio.cache import AudioCache
from backend.app.audio.checkpoint import PipelineCheckpoint, RetryPolicy
from backend.app.audio.contracts import (
    ApprovedScriptContract,
    ExecutionControl,
    QualityGateGuard,
    RuntimeEnvironment,
    ScriptChapter,
)
from backend.app.audio.ffmpeg_processor import FFmpegAudioProcessor
from backend.app.audio.manifest import (
    AudioManifest,
    ManifestExportFile,
    ManifestSegment,
)
from backend.app.audio.normalizer import VietnameseTextNormalizer
from backend.app.audio.processor import TTSSegmentProcessor
from backend.app.audio.segmenter import AudioSegmenter
from backend.app.subtitles.engine import SubtitleEngine
from backend.app.subtitles.exporters import ASSStyleConfig, export_ass, export_srt
from backend.app.tts.base import BaseTTSProvider
from backend.app.tts.cost_tracker import TTSCostTracker
from backend.app.tts.voice_profiles import VoiceProfileManager


@dataclass(frozen=True)
class AudioPipelineConfig:
    segment_max_chars: int = 1200
    mp3_bitrate: str = "192k"
    mp3_sample_rate_hz: int = 44100
    apply_loudness_normalization: bool = True
    target_min_minutes: float = 30.0
    target_max_minutes: float = 60.0
    runtime_env: RuntimeEnvironment = "development"


@dataclass(frozen=True)
class AudioPipelineResult:
    manifest: AudioManifest
    manifest_path: Path
    wav_path: Path
    mp3_path: Path
    srt_path: Path
    ass_path: Path


class AudioPipeline:
    """
    End-to-end Phase 5 Audio Engine pipeline (audio-only, no video).

    Flow:
    ApprovedScriptContract -> QualityGateGuard -> VoiceProfile binding ->
    VietnameseTextNormalizer -> AudioSegmenter -> TTSSegmentProcessor (Checkpoint/Cache/Retry/Cost) ->
    AudioAssembler (Concat + EBU R128 Loudness) -> WAV/MP3 Export (FFprobe verified) ->
    SubtitleEngine (SRT/ASS Export) -> AudioManifest.
    """

    def __init__(
        self,
        *,
        provider: BaseTTSProvider,
        voice_manager: VoiceProfileManager,
        workspace_root: Path,
        cache_dir: Path | None = None,
        cost_tracker: TTSCostTracker | None = None,
        ffmpeg: FFmpegAudioProcessor | None = None,
        retry_policy: RetryPolicy | None = None,
        config: AudioPipelineConfig | None = None,
        sleep_fn=None,
    ) -> None:
        self.provider = provider
        self.voice_manager = voice_manager
        self.workspace_root = Path(workspace_root).resolve()
        self.workspace_root.mkdir(parents=True, exist_ok=True)
        self.cache = AudioCache(cache_dir or (self.workspace_root / "audio_cache"))
        self.cost_tracker = cost_tracker or TTSCostTracker()
        self.ffmpeg = ffmpeg or FFmpegAudioProcessor(allowed_root=self.workspace_root)
        self.retry_policy = retry_policy or RetryPolicy()
        self.config = config or AudioPipelineConfig()
        self._sleep_fn = sleep_fn

    def run(
        self,
        contract: ApprovedScriptContract,
        *,
        voice_profile_id: str,
        job_id: str = "audio-job-1",
        live_approved: bool = False,
        approval_token: str | None = None,
        expected_script_version: int | None = None,
        expected_script_checksum: str | None = None,
        control: ExecutionControl | None = None,
    ) -> AudioPipelineResult:
        # 1. Quality Gate & Contract verification
        QualityGateGuard.validate(
            contract,
            runtime_env=self.config.runtime_env,
            expected_script_version=expected_script_version,
            expected_script_checksum=expected_script_checksum,
        )

        # 2. Enforce voice profile consistency for this story
        voice_profile = self.voice_manager.bind_story_profile(contract.story_id, voice_profile_id)

        # 3. Vietnamese text normalization (P12)
        normalizer = VietnameseTextNormalizer(pronunciation_dict=voice_profile.pronunciation_dict)
        normalized_chapters: list[ScriptChapter] = []
        total_changes = 0
        uncertain_terms: set[str] = set()
        for ch in sorted(contract.chapters, key=lambda c: c.ordinal):
            norm = normalizer.normalize(ch.text)
            total_changes += len(norm.changes)
            uncertain_terms.update(norm.uncertain_pronunciations)
            normalized_chapters.append(
                ScriptChapter(ordinal=ch.ordinal, title=ch.title, text=norm.normalized_text)
            )

        normalized_full = "\n\n".join(c.text for c in normalized_chapters)
        normalized_sha = hashlib.sha256(normalized_full.encode("utf-8")).hexdigest()

        # 4. Segmentation respecting provider limits
        effective_max_chars = min(
            self.config.segment_max_chars,
            self.provider.capabilities.max_chars_per_request,
        )
        segmenter = AudioSegmenter(
            max_chars=effective_max_chars,
            pause_sentence_ms=voice_profile.pause_sentence_ms,
            pause_paragraph_ms=voice_profile.pause_paragraph_ms,
            pause_chapter_ms=voice_profile.pause_chapter_ms,
        )
        seg_result = segmenter.segment_chapters(normalized_chapters)

        # 5. Isolated per-story/job directories inside workspace_root
        job_dir = self.workspace_root / "jobs" / f"{contract.story_id}_v{contract.script_version}_{job_id}"
        segments_dir = job_dir / "segments"
        assembly_dir = job_dir / "assembly"
        exports_dir = job_dir / "exports"
        checkpoint_path = job_dir / "checkpoint.json"

        checkpoint = PipelineCheckpoint.load_or_create(
            checkpoint_path,
            story_id=contract.story_id,
            script_version=contract.script_version,
            script_checksum=contract.script_checksum,
            voice_profile_id=voice_profile.profile_id,
            execution_mode=contract.execution_mode,
            total_segments=len(seg_result.segments),
        )

        # 6. Process segments (checkpoint + cache + retry + cost + FFprobe)
        processor_kwargs = dict(
            provider=self.provider,
            ffmpeg=self.ffmpeg,
            cache=self.cache,
            cost_tracker=self.cost_tracker,
            retry_policy=self.retry_policy,
        )
        if self._sleep_fn is not None:
            processor_kwargs["sleep_fn"] = self._sleep_fn
        processor = TTSSegmentProcessor(**processor_kwargs)

        processed = processor.process_segments(
            seg_result.segments,
            story_id=contract.story_id,
            job_id=job_id,
            voice_profile=voice_profile,
            execution_mode=contract.execution_mode,
            checkpoint=checkpoint,
            segments_dir=segments_dir,
            live_approved=live_approved,
            approval_token=approval_token,
            control=control,
        )

        if control is not None:
            control.check_control()

        # 7. Audio Assembly + Loudness Normalization
        assembler = AudioAssembler(self.ffmpeg)
        assembly = assembler.assemble(
            processed,
            work_dir=assembly_dir,
            voice_profile=voice_profile,
            apply_loudness_normalization=self.config.apply_loudness_normalization,
        )

        # 8. Export WAV & MP3 (audio-only)
        base_name = f"{contract.story_id}_v{contract.script_version}"
        wav_path = exports_dir / f"{base_name}.wav"
        mp3_path = exports_dir / f"{base_name}.mp3"
        srt_path = exports_dir / f"{base_name}.srt"
        ass_path = exports_dir / f"{base_name}.ass"
        manifest_path = exports_dir / f"{base_name}.manifest.json"

        wav_probe = self.ffmpeg.export_wav(
            assembly.master_wav_path,
            wav_path,
            sample_rate_hz=voice_profile.sample_rate_hz,
            channels=1,
        )
        mp3_probe = self.ffmpeg.export_mp3(
            assembly.master_wav_path,
            mp3_path,
            bitrate=self.config.mp3_bitrate,
            sample_rate_hz=self.config.mp3_sample_rate_hz,
            channels=1,
            metadata={
                "title": contract.title,
                "comment": f"story_id={contract.story_id};v={contract.script_version};mode={contract.execution_mode}",
            },
        )

        # 9. Subtitle generation & SRT/ASS export aligned to real measured audio duration
        subtitle_engine = SubtitleEngine()
        cues = subtitle_engine.generate(
            assembly.timeline,
            total_audio_duration_ms=wav_probe.duration_ms,
        )
        srt_export = export_srt(cues, srt_path)
        ass_export = export_ass(
            cues,
            ass_path,
            style=ASSStyleConfig(title=contract.title),
        )

        # 10. Audio Manifest
        duration_minutes = round(wav_probe.duration_ms / 60_000.0, 3)
        within_target = (
            self.config.target_min_minutes <= duration_minutes <= self.config.target_max_minutes
        )
        is_mock = self.provider.capabilities.is_mock or contract.execution_mode == "MOCK"
        mock_notice = (
            "MOCK EXECUTION: Generated locally with synthetic audio signal. "
            "Does not represent real TTS voice quality."
            if is_mock
            else ""
        )

        timeline_by_idx = {t.segment_index: t for t in assembly.timeline}
        manifest_segments = [
            ManifestSegment(
                segment_index=ps.segment.segment_index,
                chapter_ordinal=ps.segment.chapter_ordinal,
                text_sha256=ps.segment.text_sha256,
                audio_sha256=ps.audio_sha256,
                start_ms=timeline_by_idx[ps.segment.segment_index].start_ms,
                end_ms=timeline_by_idx[ps.segment.segment_index].end_ms,
                duration_ms=timeline_by_idx[ps.segment.segment_index].audio_duration_ms,
                pause_after_ms=ps.segment.pause_after_ms,
                cache_hit=ps.cache_hit,
                resumed_from_checkpoint=ps.resumed_from_checkpoint,
                attempts=ps.attempts,
            )
            for ps in processed
        ]

        manifest = AudioManifest(
            story_id=contract.story_id,
            job_id=job_id,
            title=contract.title,
            script_version=contract.script_version,
            script_checksum=contract.script_checksum,
            quality_report_id=contract.quality_report_id,
            approval_status=contract.approval_status,
            approved_at=contract.approved_at,
            execution_mode=contract.execution_mode,
            is_mock=is_mock,
            mock_notice=mock_notice,
            voice_profile=voice_profile.model_dump(),
            normalization={
                "changes_count": total_changes,
                "normalized_sha256": normalized_sha,
                "uncertain_pronunciations": sorted(uncertain_terms),
            },
            audio_metrics={
                "total_duration_ms": wav_probe.duration_ms,
                "total_duration_minutes": duration_minutes,
                "target_min_minutes": self.config.target_min_minutes,
                "target_max_minutes": self.config.target_max_minutes,
                "within_target_30_60_min": within_target,
                "segment_count": len(processed),
                "total_words": seg_result.total_words,
                "total_chars": seg_result.total_chars,
                "loudness": assembly.loudness.to_dict(),
            },
            segments=manifest_segments,
            exports={
                "wav": ManifestExportFile(
                    format="wav",
                    path=str(wav_path),
                    sha256=wav_probe.sha256,
                    size_bytes=wav_probe.file_size_bytes,
                    probe=wav_probe.to_dict(),
                ),
                "mp3": ManifestExportFile(
                    format="mp3",
                    path=str(mp3_path),
                    sha256=mp3_probe.sha256,
                    size_bytes=mp3_probe.file_size_bytes,
                    probe=mp3_probe.to_dict(),
                ),
                "srt": ManifestExportFile(
                    format="srt",
                    path=str(srt_export.path),
                    sha256=srt_export.sha256,
                    size_bytes=srt_export.size_bytes,
                    probe={"cue_count": srt_export.cue_count},
                ),
                "ass": ManifestExportFile(
                    format="ass",
                    path=str(ass_export.path),
                    sha256=ass_export.sha256,
                    size_bytes=ass_export.size_bytes,
                    probe={"cue_count": ass_export.cue_count},
                ),
            },
            subtitle_summary={
                "cue_count": len(cues),
                "first_cue_start_ms": cues[0].start_ms,
                "last_cue_end_ms": cues[-1].end_ms,
                "max_audio_duration_ms": wav_probe.duration_ms,
            },
            cost_summary=self.cost_tracker.summary(story_id=contract.story_id),
            cache_stats=self.cache.stats(),
            created_at=AudioManifest.now_iso(),
        ).with_computed_checksum()

        manifest.write_json(manifest_path)

        return AudioPipelineResult(
            manifest=manifest,
            manifest_path=manifest_path,
            wav_path=wav_path,
            mp3_path=mp3_path,
            srt_path=srt_path,
            ass_path=ass_path,
        )
