"""Deterministic Batch 5 / 10 / 20 Audio-Only V1.1 Benchmark Suite (Task 9)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.app.automation import run_batch_benchmark
from backend.app.db import DATA
from tests.fixtures.production_fixtures import MockAudioEngineFixture


@pytest.mark.parametrize("quantity,seed", [(5, 5001), (10, 5010), (20, 5020)])
def test_benchmark_batch_5_10_20_audio_only(quantity: int, seed: int):
    fixture = MockAudioEngineFixture(data_root=DATA)
    result = run_batch_benchmark(
        quantity,
        audio_synthesizer=fixture.synthesize,
        seed=seed,
        duration=30,
        max_concurrency=4,
        data_root=DATA,
    )

    assert result.benchmark_kind == "FIXTURE_BENCHMARK"
    assert result.reference_story_reused_for_export_stress is True
    assert result.independent_stories_approved + result.needs_review_count == quantity
    assert result.quantity == quantity
    assert result.simulation is True
    assert result.mode == "MOCK"
    assert result.completed_count == quantity
    assert result.failed_count == 0
    assert result.elapsed_seconds > 0
    assert result.total_export_bytes > 0
    assert result.peak_concurrency <= 4
    assert result.live_extrapolation_prohibited is True

    # Persist benchmark metrics to .runtime/outputs for QA report traceability
    out_dir = Path(__file__).resolve().parents[2] / ".runtime" / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"benchmark_q{quantity}.json").write_text(
        json.dumps(result.to_dict(), indent=2), encoding="utf-8"
    )
