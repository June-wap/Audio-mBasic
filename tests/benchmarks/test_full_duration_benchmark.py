"""FULL_DURATION_RUNTIME_BENCHMARK: Real 30 / 45 / 60-Minute MP3 + FFprobe Verification (ASF-054)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from backend.app.automation import run_full_duration_runtime_benchmark
from backend.app.db import DATA


@pytest.mark.skipif(
    not (shutil.which("ffmpeg") and shutil.which("ffprobe")),
    reason="ffmpeg/ffprobe not found on PATH",
)
@pytest.mark.parametrize("duration_minutes", [30, 45, 60])
def test_full_duration_runtime_benchmark_30_45_60(duration_minutes: int):
    result = run_full_duration_runtime_benchmark(
        duration_minutes,  # type: ignore[arg-type]
        output_dir=DATA / "workspace" / "full_duration_bench",
    )

    assert result.benchmark_kind == "FULL_DURATION_RUNTIME_BENCHMARK"
    assert result.duration_minutes == duration_minutes
    assert result.target_duration_ms == duration_minutes * 60_000
    assert result.ffprobe_verified is True
    assert result.duration_drift_ms <= 1000
    assert result.sample_rate == 24000
    assert result.channels == 1
    assert result.codec == "mp3"
    assert result.size_bytes > 0
    assert result.simulation is True
    assert result.mode == "MOCK"
    assert result.live_extrapolation_prohibited is True

    out_dir = Path(__file__).resolve().parents[2] / ".runtime" / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"benchmark_full_{duration_minutes}m.json").write_text(
        json.dumps(result.to_dict(), indent=2), encoding="utf-8"
    )
