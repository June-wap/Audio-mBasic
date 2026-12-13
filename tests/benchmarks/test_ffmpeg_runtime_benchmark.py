"""Real FFmpeg + FFprobe + MockTTSProvider Runtime Benchmark (Batch 5/10/20, ASF-050).

Strictly offline MOCK TTS + real local FFmpeg/FFprobe audio pipeline.
Does NOT extrapolate MOCK results into LIVE API throughput.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from backend.app.automation import run_ffmpeg_audio_benchmark
from backend.app.db import DATA


@pytest.mark.skipif(
    not (shutil.which("ffmpeg") and shutil.which("ffprobe")),
    reason="ffmpeg/ffprobe not found on PATH",
)
@pytest.mark.parametrize("quantity,seed", [(5, 7005), (10, 7010), (20, 7020)])
def test_benchmark_ffmpeg_runtime_5_10_20(quantity: int, seed: int):
    result = run_ffmpeg_audio_benchmark(
        quantity,
        seed=seed,
        duration=45,
        max_concurrency=4,
        data_root=DATA,
    )

    assert result.benchmark_kind == "SHORT_AUDIO_FFMPEG_BENCHMARK"
    assert result.is_full_duration_production is False
    assert result.chunk_duration_ms == 250
    assert result.target_duration_ms == 45 * 60_000
    assert 0 < result.actual_duration_ms < result.target_duration_ms
    assert result.quantity == quantity
    assert result.simulation is True
    assert result.mode == "MOCK"
    assert result.live_extrapolation_prohibited is True
    assert result.completed_count == quantity
    assert result.error_count == 0
    assert result.ffmpeg_verified is True
    assert result.ffprobe_verified is True
    assert result.elapsed_seconds > 0
    assert result.cpu_seconds >= 0
    assert result.peak_python_alloc_mb > 0
    assert result.total_export_bytes > 0
    assert result.cache_hits > 0
    assert 0.0 < result.cache_hit_rate <= 1.0
    assert result.peak_concurrency <= 4

    out_dir = Path(__file__).resolve().parents[2] / ".runtime" / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"benchmark_ffmpeg_q{quantity}.json").write_text(
        json.dumps(result.to_dict(), indent=2), encoding="utf-8"
    )
