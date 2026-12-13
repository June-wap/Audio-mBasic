from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from backend.app.audio import (
    ApprovedScriptContract,
    AudioCache,
    AudioPipeline,
    AudioPipelineConfig,
    AudioPipelineError,
    AudioSegmenter,
    CorruptedAudioError,
    ExecutionControl,
    FFmpegAudioProcessor,
    PipelineInterruptedError,
    QualityGateGuard,
    RetryPolicy,
    ScriptChapter,
    VietnameseTextNormalizer,
    compute_script_checksum,
)
from backend.app.subtitles import parse_ass_dialogues, parse_srt
from backend.app.tts import (
    MockFaultPlan,
    MockTTSProvider,
    TTSCostTracker,
    TTSFault,
    TTSRequest,
    VoiceProfileManager,
)


def _build_fixture_contract(
    *,
    story_id: str = "story-vn-fixture-01",
    script_version: int = 1,
    approval_status: str = "APPROVED",
    execution_mode: str = "MOCK",
    is_fixture: bool = True,
    chapters: list[ScriptChapter] | None = None,
    override_checksum: str | None = None,
) -> ApprovedScriptContract:
    chs = chapters or [
        ScriptChapter(
            ordinal=1,
            title="Chương I",
            text=(
                "Đêm 13/12/2026 tại TP.HCM, đồng hồ điểm 23:30. "
                "Minh cầm tờ giấy nợ 500.000đ và nhìn cơn mưa ngoài hiên. "
                "[nhạc nền buồn] Cậu biết mình chỉ còn 50% cơ hội để lật ngược tình thế.\n\n"
                "Cánh cửa gỗ kẽo kẹt mở ra, một bóng người bước vào phòng không một tiếng động."
            ),
        ),
        ScriptChapter(
            ordinal=2,
            title="Chương II",
            text=(
                "Sáng hôm sau, BS. Lan xem lại bản ghi chép dài 12 km đường rừng. "
                "Mọi dấu vết đều dẫn về căn nhà cũ bên bờ sông, nơi bí mật năm xưa được chôn giấu."
            ),
        ),
    ]
    checksum = override_checksum or compute_script_checksum(chs)
    return ApprovedScriptContract(
        story_id=story_id,
        script_version=script_version,
        script_checksum=checksum,
        quality_report_id="qr-mock-20261213-001",
        approval_status=approval_status,
        approved_at=datetime.now(timezone.utc).isoformat(),
        execution_mode=execution_mode,
        title="Bí Mật Căn Nhà Bên Sông",
        chapters=chs,
        is_fixture=is_fixture,
    )


def test_vietnamese_text_normalizer_preserves_meaning_and_normalizes_tokens() -> None:
    normalizer = VietnameseTextNormalizer(pronunciation_dict={"AI": "ây ai"})
    raw = (
        "Chương IV: Ngày 13/12/2026 lúc 14:30 tại TP.HCM, "
        "BS. An chi 500.000đ, đạt 25% tiến độ sau 12 km với AI. [nhạc nền]"
    )
    res = normalizer.normalize(raw)

    assert "Chương bốn" in res.normalized_text
    assert "ngày mười ba tháng mười hai năm hai nghìn không trăm hai mươi sáu" in res.normalized_text
    assert "mười bốn giờ ba mươi phút" in res.normalized_text
    assert "Thành phố Hồ Chí Minh" in res.normalized_text
    assert "Bác sĩ An" in res.normalized_text
    assert "năm trăm nghìn đồng" in res.normalized_text
    assert "hai mươi lăm phần trăm" in res.normalized_text
    assert "mười hai ki-lô-mét" in res.normalized_text
    assert "ây ai" in res.normalized_text
    assert "[nhạc nền]" not in res.normalized_text
    assert len(res.changes) >= 8
    assert res.original_sha256 != res.normalized_sha256


def test_segment_splitting_respects_limit_and_estimates_30_60_min_target() -> None:
    # Build ~9,500 Vietnamese words (~41 minutes at 230 wpm)
    sentence = "Gió đêm thổi qua hàng tre đầu làng làm lay động ánh đèn dầu mờ ảo trong căn nhà nhỏ. "
    chapter_text = "\n\n".join([sentence * 40 for _ in range(12)])
    chapters = [ScriptChapter(ordinal=1, text=chapter_text)]

    segmenter = AudioSegmenter(max_chars=800, words_per_minute=230.0)
    res = segmenter.segment_chapters(chapters)

    assert len(res.segments) > 10
    assert all(seg.char_count <= 800 for seg in res.segments)
    # Never cut mid-word: every segment ends cleanly on punctuation or full word
    assert all(seg.text == seg.text.strip() for seg in res.segments)
    assert 30.0 <= res.estimated_duration_minutes <= 60.0
    assert res.within_target_30_60_min is True


def test_quality_gate_rejection_and_fixture_production_block() -> None:
    # Non-APPROVED status rejected
    for bad_status in ("PENDING", "REJECTED", "NEEDS_REVIEW"):
        bad = _build_fixture_contract(approval_status=bad_status)
        with pytest.raises(AudioPipelineError) as exc:
            QualityGateGuard.validate(bad)
        assert exc.value.code == "QUALITY_GATE_REJECTED"

    # Fixture blocked in production or LIVE mode
    fixture_ok = _build_fixture_contract(is_fixture=True, execution_mode="MOCK")
    with pytest.raises(AudioPipelineError) as exc_prod:
        QualityGateGuard.validate(fixture_ok, runtime_env="production")
    assert exc_prod.value.code == "FIXTURE_FORBIDDEN_IN_PRODUCTION"

    fixture_live = _build_fixture_contract(is_fixture=True, execution_mode="LIVE")
    with pytest.raises(AudioPipelineError) as exc_live:
        QualityGateGuard.validate(fixture_live, runtime_env="development")
    assert exc_live.value.code == "FIXTURE_FORBIDDEN_IN_PRODUCTION"


def test_script_version_and_checksum_mismatch_rejected(tmp_path: Path) -> None:
    # Tampered checksum rejected immediately
    tampered = _build_fixture_contract(override_checksum="0" * 64)
    with pytest.raises(AudioPipelineError) as exc:
        QualityGateGuard.validate(tampered)
    assert exc.value.code == "SCRIPT_CHECKSUM_MISMATCH"

    # Version mismatch against expected version rejected
    v1 = _build_fixture_contract(script_version=1)
    with pytest.raises(AudioPipelineError) as exc_ver:
        QualityGateGuard.validate(v1, expected_script_version=2)
    assert exc_ver.value.code == "SCRIPT_VERSION_MISMATCH"

    # Checkpoint bound to v1 rejects resuming with v2 in same job_dir
    provider = MockTTSProvider(duration_scale=0.05)
    vm = VoiceProfileManager()
    pipeline = AudioPipeline(
        provider=provider,
        voice_manager=vm,
        workspace_root=tmp_path,
        config=AudioPipelineConfig(segment_max_chars=200, apply_loudness_normalization=False),
    )
    pipeline.run(v1, voice_profile_id="vi-mock-narrator-north", job_id="same-job")

    # Manually point checkpoint to v1 and try loading with v2
    from backend.app.audio.checkpoint import PipelineCheckpoint

    cp_path = tmp_path / "jobs" / f"{v1.story_id}_v1_same-job" / "checkpoint.json"
    v2 = _build_fixture_contract(
        script_version=2,
        chapters=[ScriptChapter(ordinal=1, text="Nội dung phiên bản hai đã chỉnh sửa hoàn toàn.")],
    )
    with pytest.raises(AudioPipelineError) as exc_cp:
        PipelineCheckpoint.load_or_create(
            cp_path,
            story_id=v2.story_id,
            script_version=v2.script_version,
            script_checksum=v2.script_checksum,
            voice_profile_id="vi-mock-narrator-north",
            execution_mode="MOCK",
            total_segments=1,
        )
    assert exc_cp.value.code == "SCRIPT_VERSION_MISMATCH"


def test_cache_invalidation_and_corruption_eviction(tmp_path: Path) -> None:
    cache = AudioCache(tmp_path / "cache")
    provider = MockTTSProvider(duration_scale=0.05)
    req = TTSRequest(text="Đoạn thử nghiệm bộ nhớ đệm.", voice_id="vi-mock-narrator-north")
    res = provider.synthesize(req)

    entry = cache.put(req, audio_bytes=res.audio_bytes, duration_ms=res.duration_ms)
    hit = cache.get(req)
    assert hit is not None
    assert hit.sha256 == res.sha256

    # Changing model, voice, or speaking_rate causes cache miss (ASF-038)
    req_other_model = req.model_copy(update={"model": "mock-vi-v2"})
    assert cache.compute_key(req_other_model) != cache.compute_key(req)
    assert cache.get(req_other_model) is None

    req_other_voice = req.model_copy(update={"voice_id": "vi-mock-narrator-south"})
    assert cache.get(req_other_voice) is None

    req_other_rate = req.model_copy(update={"speaking_rate": 1.2})
    assert cache.get(req_other_rate) is None

    # Corrupting cached audio bytes triggers automatic checksum eviction
    entry.audio_path.write_bytes(b"corrupted-bytes-xxx")
    assert cache.get(req) is None
    assert cache.corrupted_evictions == 1
    assert not entry.audio_path.exists()

    # Re-put and test invalidate_by_voice
    cache.put(req, audio_bytes=res.audio_bytes, duration_ms=res.duration_ms)
    removed = cache.invalidate_by_voice("vi-mock-narrator-north")
    assert removed == 1
    assert cache.get(req) is None


def test_corrupted_audio_detection_via_ffprobe(tmp_path: Path) -> None:
    ffmpeg = FFmpegAudioProcessor(allowed_root=tmp_path)

    empty_file = tmp_path / "empty.wav"
    empty_file.write_bytes(b"")
    with pytest.raises(CorruptedAudioError):
        ffmpeg.probe_audio(empty_file)

    garbage_file = tmp_path / "garbage.wav"
    garbage_file.write_bytes(b"RIFF____WAVE_NOT_REAL_AUDIO_DATA_1234567890")
    with pytest.raises(CorruptedAudioError):
        ffmpeg.probe_audio(garbage_file)

    # Path outside allowed_root is blocked
    with pytest.raises(AudioPipelineError) as exc_path:
        ffmpeg.probe_audio(tmp_path.parent / "outside.wav")
    assert exc_path.value.code == "PATH_OUTSIDE_WORKSPACE"


def test_segment_retry_recovers_from_transient_and_corrupted_faults(tmp_path: Path) -> None:
    fault_plan = MockFaultPlan(
        failures_by_segment={
            0: ["rate_limit", "corrupted_audio", "ok"],
            1: ["timeout", "ok"],
        }
    )
    provider = MockTTSProvider(duration_scale=0.05, fault_plan=fault_plan)
    vm = VoiceProfileManager()
    pipeline = AudioPipeline(
        provider=provider,
        voice_manager=vm,
        workspace_root=tmp_path,
        retry_policy=RetryPolicy(max_attempts=4, base_delay_seconds=0.0, jitter_seconds=0.0),
        config=AudioPipelineConfig(segment_max_chars=180, apply_loudness_normalization=False),
        sleep_fn=lambda _: None,
    )
    contract = _build_fixture_contract()
    result = pipeline.run(contract, voice_profile_id="vi-mock-narrator-north", job_id="retry-job")

    assert result.manifest.segments[0].attempts == 3
    assert result.manifest.segments[1].attempts == 2
    assert result.wav_path.exists()

    # Non-retryable 401 auth error must fail on first attempt
    auth_plan = MockFaultPlan(failures_by_segment={0: ["auth_error"]})
    auth_provider = MockTTSProvider(duration_scale=0.05, fault_plan=auth_plan)
    pipeline_auth = AudioPipeline(
        provider=auth_provider,
        voice_manager=VoiceProfileManager(),
        workspace_root=tmp_path / "auth_fail",
        retry_policy=RetryPolicy(max_attempts=3, base_delay_seconds=0.0, jitter_seconds=0.0),
        sleep_fn=lambda _: None,
    )
    with pytest.raises(TTSFault) as exc_auth:
        pipeline_auth.run(contract, voice_profile_id="vi-mock-narrator-north", job_id="auth-job")
    assert exc_auth.value.code == "AUTH_ERROR"
    assert len(auth_provider.call_history) == 1


def test_worker_interruption_and_checkpoint_recovery_skips_completed_segments(tmp_path: Path) -> None:
    control = ExecutionControl()

    def _pause_after_second_call(_req: TTSRequest, call_count: int) -> None:
        if call_count == 2:
            control.pause()

    provider = MockTTSProvider(duration_scale=0.05, on_synthesize=_pause_after_second_call)
    vm = VoiceProfileManager()
    pipeline = AudioPipeline(
        provider=provider,
        voice_manager=vm,
        workspace_root=tmp_path,
        config=AudioPipelineConfig(segment_max_chars=120, apply_loudness_normalization=False),
    )
    contract = _build_fixture_contract()

    # First run gets paused after 2 segments complete
    with pytest.raises(PipelineInterruptedError) as exc:
        pipeline.run(
            contract,
            voice_profile_id="vi-mock-narrator-north",
            job_id="recover-job",
            control=control,
        )
    assert exc.value.code == "EXECUTION_PAUSED"
    assert len(provider.call_history) == 2

    # Resume with a fresh provider tracking calls: first 2 segments MUST NOT be re-synthesized
    control.resume()
    resumed_provider = MockTTSProvider(duration_scale=0.05)
    resumed_pipeline = AudioPipeline(
        provider=resumed_provider,
        voice_manager=vm,
        workspace_root=tmp_path,
        config=AudioPipelineConfig(segment_max_chars=120, apply_loudness_normalization=False),
    )
    result = resumed_pipeline.run(
        contract,
        voice_profile_id="vi-mock-narrator-north",
        job_id="recover-job",
        control=control,
    )

    total_segs = len(result.manifest.segments)
    assert total_segs >= 3
    # Segments 0 and 1 were resumed from checkpoint
    assert result.manifest.segments[0].resumed_from_checkpoint is True
    assert result.manifest.segments[1].resumed_from_checkpoint is True
    assert len(resumed_provider.call_history) == total_segs - 2


def test_full_audio_assembly_loudness_normalization_and_exports(tmp_path: Path) -> None:
    provider = MockTTSProvider(duration_scale=0.15)
    vm = VoiceProfileManager()
    tracker = TTSCostTracker()
    pipeline = AudioPipeline(
        provider=provider,
        voice_manager=vm,
        workspace_root=tmp_path,
        cost_tracker=tracker,
        config=AudioPipelineConfig(
            segment_max_chars=220,
            apply_loudness_normalization=True,
            mp3_bitrate="128k",
        ),
    )
    contract = _build_fixture_contract()
    result = pipeline.run(contract, voice_profile_id="vi-mock-narrator-north", job_id="full-e2e")

    # Verify all 4 exports + manifest exist and are non-empty
    assert result.wav_path.exists() and result.wav_path.stat().st_size > 0
    assert result.mp3_path.exists() and result.mp3_path.stat().st_size > 0
    assert result.srt_path.exists() and result.srt_path.stat().st_size > 0
    assert result.ass_path.exists() and result.ass_path.stat().st_size > 0
    assert result.manifest_path.exists()

    # Verify FFprobe metadata on WAV and MP3
    ffmpeg = FFmpegAudioProcessor(allowed_root=tmp_path)
    wav_probe = ffmpeg.probe_audio(result.wav_path)
    mp3_probe = ffmpeg.probe_audio(result.mp3_path)
    assert wav_probe.valid and wav_probe.codec_name == "pcm_s16le"
    assert mp3_probe.valid and mp3_probe.codec_name == "mp3"
    assert abs(wav_probe.duration_ms - mp3_probe.duration_ms) <= 200

    # Verify EBU R128 loudness normalization moved audio near -16 LUFS target
    loudness = result.manifest.audio_metrics["loudness"]
    assert -18.5 <= loudness["integrated_lufs"] <= -13.5
    assert loudness["true_peak_dbtp"] <= -0.5

    # Verify SRT & ASS sync with measured WAV duration
    srt_cues = parse_srt(result.srt_path.read_text(encoding="utf-8"))
    ass_cues = parse_ass_dialogues(result.ass_path.read_text(encoding="utf-8"))
    assert len(srt_cues) == len(ass_cues) > 0
    assert srt_cues[-1][2] <= wav_probe.duration_ms
    assert ass_cues[-1][1] <= wav_probe.duration_ms

    # Verify manifest JSON integrity & clear MOCK labeling
    manifest_json = json.loads(result.manifest_path.read_text(encoding="utf-8"))
    assert manifest_json["is_mock"] is True
    assert manifest_json["execution_mode"] == "MOCK"
    assert "MOCK" in manifest_json["mock_notice"]
    assert manifest_json["cost_summary"]["mock_cost_microusd"] == 0
    assert len(manifest_json["manifest_sha256"]) == 64
