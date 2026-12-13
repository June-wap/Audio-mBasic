"""Deterministic Batch Benchmark Runner (5 / 10 / 20 Audio-Only Jobs)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter

from backend.app.db import DATA, transaction

from .batch import AudioSynthesizerFn, BatchOrchestrator, BatchProductionSpec
from .exporter import assemble_production_package
from .pool import ConcurrencyLimits, WorkerPool
from .state_machine import verify_audio_entry_gate


@dataclass(frozen=True)
class BenchmarkResult:
    quantity: int
    seed: int
    elapsed_seconds: float
    story_batch_seconds: float
    audio_export_seconds: float
    completed_count: int
    failed_count: int
    dedup_flagged_count: int
    jobs_per_minute: float
    projected_jobs_per_24h: float
    total_export_bytes: int
    avg_export_bytes: int
    peak_concurrency: int
    simulation: bool
    mode: str

    def to_dict(self) -> dict:
        return {
            "quantity": self.quantity,
            "seed": self.seed,
            "elapsed_seconds": round(self.elapsed_seconds, 4),
            "story_batch_seconds": round(self.story_batch_seconds, 4),
            "audio_export_seconds": round(self.audio_export_seconds, 4),
            "completed_count": self.completed_count,
            "failed_count": self.failed_count,
            "dedup_flagged_count": self.dedup_flagged_count,
            "jobs_per_minute": round(self.jobs_per_minute, 2),
            "projected_jobs_per_24h": round(self.projected_jobs_per_24h, 1),
            "total_export_bytes": self.total_export_bytes,
            "avg_export_bytes": self.avg_export_bytes,
            "peak_concurrency": self.peak_concurrency,
            "simulation": self.simulation,
            "mode": self.mode,
        }


def run_batch_benchmark(
    quantity: int,
    *,
    audio_synthesizer: AudioSynthesizerFn,
    seed: int = 1000,
    duration: int = 30,
    max_concurrency: int = 4,
    data_root: Path | None = None,
) -> BenchmarkResult:
    """Run a deterministic offline MOCK benchmark for `quantity` (1..20) audio-only jobs.

    Stage A: Runs an approved reference story through Story -> Quality -> Approval Gate
             so Tier-2 Approval Gate binding is 100% genuine.
    Stage B: Submits & processes a real `quantity`-story batch through Core Queue + Story
             Engine + Quality Engine (measuring SQLite WAL + worker + dedup throughput).
    Stage C: Executes `quantity` concurrent Audio Synthesis + P13 Metadata + Immutable
             Production Export jobs in a bounded WorkerPool (`max_concurrency`).
    """
    root = (data_root or DATA).resolve()
    orch = BatchOrchestrator(audio_synthesizer=audio_synthesizer, data_root=root)

    t_total = perf_counter()

    # Stage A: Produce 1 clean approved reference story (before corpus fills with identical MOCK templates)
    ref_spec = BatchProductionSpec(
        quantity=1,
        duration=duration,
        seed=seed,
        mode="MOCK",
        max_concurrency=max_concurrency,
        auto_approve_mock=True,
    )
    ref_report = orch.run_batch(
        ref_spec,
        idempotency_key=f"bench-ref-q{quantity}-s{seed}",
        run_audio=False,
        export_packages=False,
    )
    ref_outcome = ref_report.outcomes[0]
    assert ref_outcome.approved_script_id is not None, "Reference story must pass Tier-1 Approval Gate"

    with transaction() as q:
        ref_binding = verify_audio_entry_gate(
            q,
            ref_outcome.story_id,
            ref_outcome.script_version,
            requested_mode="MOCK",
            data_root=root,
        )
        story_row = q(
            "SELECT title, genre_json FROM stories WHERE id=?", ref_outcome.story_id
        ).first()
        chap_rows = [
            {"ordinal": r["ordinal"], "title": f"Chương {r['ordinal']}"}
            for r in q(
                "SELECT ordinal FROM chapters WHERE story_id=? ORDER BY ordinal",
                ref_outcome.story_id,
            ).all()
        ]
        art_rows = [
            dict(r)
            for r in q(
                """SELECT kind, path FROM artifacts
                WHERE story_id=? AND version=? AND kind IN ('full_script.txt','full_script.json','manifest.json')""",
                ref_outcome.story_id,
                ref_outcome.script_version,
            ).all()
        ]
    genre_info = json.loads(story_row["genre_json"]) if story_row["genre_json"] else {}
    script_files = {r["kind"]: (root / r["path"]).resolve() for r in art_rows}

    # Stage B: Real Core Batch of `quantity` stories (Queue -> Story Worker -> Quality Check)
    t_story = perf_counter()
    batch_spec = BatchProductionSpec(
        quantity=quantity,
        duration=duration,
        seed=seed + 100,
        mode="MOCK",
        max_concurrency=max_concurrency,
        auto_approve_mock=True,
    )
    story_report = orch.run_batch(
        batch_spec,
        idempotency_key=f"bench-q{quantity}-s{seed}",
        run_audio=False,
        export_packages=False,
    )
    story_batch_seconds = max(0.0001, perf_counter() - t_story)
    dedup_flagged = sum(
        1 for o in story_report.outcomes if o.production_status == "NEEDS_REVIEW"
    )

    # Stage C: Bounded WorkerPool executing `quantity` Audio + P13 Metadata + Export Packages
    t_audio = perf_counter()
    limits = ConcurrencyLimits(
        max_total_workers=max_concurrency,
        max_audio_workers=max_concurrency,
        max_export_workers=max_concurrency,
    )
    packages: list[dict] = []
    errors: list[str] = []

    def _run_audio_export_unit(idx: int) -> dict:
        audio_res = audio_synthesizer(ref_binding, f"mock-voice-{idx:02d}", "MOCK")
        return assemble_production_package(
            story_id=ref_binding.story_id,
            script_version=ref_binding.script_version,
            approved_script_id=ref_binding.approved_script_id,
            script_files=script_files,
            audio_files=audio_res["files"],
            audio_manifest=audio_res["manifest"],
            story_title=story_row["title"],
            genre=genre_info.get("genre", "Tự động") if isinstance(genre_info, dict) else str(genre_info),
            trope=genre_info.get("trope", "Tự động") if isinstance(genre_info, dict) else "Tự động",
            chapters=chap_rows,
            data_root=root,
            export_id=f"bench-q{quantity}-job{idx:02d}-s{seed}",
        )

    with WorkerPool(limits) as pool:
        futs = [pool.submit("audio", (lambda i=i: _run_audio_export_unit(i))) for i in range(1, quantity + 1)]
        for fut in futs:
            try:
                packages.append(fut.result())
            except Exception as exc:
                errors.append(f"{type(exc).__name__}: {exc}")
        pool_metrics = pool.snapshot()
    failed = len(errors)
    if errors:
        raise RuntimeError(f"Benchmark audio/export errors ({failed}): {errors[:3]}")

    audio_export_seconds = max(0.0001, perf_counter() - t_audio)
    elapsed = max(0.0001, perf_counter() - t_total)

    completed = len(packages)
    total_bytes = sum(pkg["total_size_bytes"] for pkg in packages)
    jpm = (completed / elapsed) * 60.0
    proj_24h = (completed / elapsed) * 86400.0
    peak = int(pool_metrics.get("peak_total", 0))

    return BenchmarkResult(
        quantity=quantity,
        seed=seed,
        elapsed_seconds=elapsed,
        story_batch_seconds=story_batch_seconds,
        audio_export_seconds=audio_export_seconds,
        completed_count=completed,
        failed_count=failed,
        dedup_flagged_count=dedup_flagged,
        jobs_per_minute=jpm,
        projected_jobs_per_24h=proj_24h,
        total_export_bytes=total_bytes,
        avg_export_bytes=total_bytes // max(1, completed),
        peak_concurrency=peak,
        simulation=True,
        mode="MOCK",
    )
