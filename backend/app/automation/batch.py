"""Batch Production Orchestrator for 1–20 Audio-Only Stories (Phase 7)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from backend.app import queue, worker
from backend.app.db import DATA, transaction
from backend.app.story import api as story_api, catalog, quality as story_quality

from .exporter import assemble_production_package
from .limits import BudgetGuard, RateLimiter
from .pool import ConcurrencyLimits, WorkerPool
from .recovery import RecoveryOrchestrator, RetryPolicy
from .state_machine import (
    ScriptBinding,
    is_audio_stale,
    resolve_production_status,
    verify_audio_entry_gate,
)


class BatchProductionSpec(BaseModel):
    """Strict 1–20 story batch specification (Audio-Only V1.1, no video fields)."""

    model_config = ConfigDict(extra="forbid")

    quantity: int = Field(default=1, ge=1, le=20)
    duration: int = Field(default=30, ge=30, le=90)
    genre: str = Field(default="Tự động", min_length=1, max_length=80)
    trope: str = Field(default="Tự động", min_length=1, max_length=80)
    seed: int = Field(default=42, ge=0, le=2**31 - 1)
    voice_profile_id: str = Field(default="mock-voice-01", min_length=1, max_length=80)
    mode: Literal["MOCK", "LIVE"] = "MOCK"
    budget_limit_microusd: int = Field(default=10_000_000, ge=0)
    auto_approve_mock: bool = True
    max_concurrency: int = Field(default=4, ge=1, le=8)


@dataclass
class StoryProductionOutcome:
    story_id: str
    job_id: str
    script_version: int
    production_status: str
    approved_script_id: str | None = None
    audio_run_id: str | None = None
    audio_stale: bool = False
    export_package: dict | None = None
    cost_microusd: int = 0
    error: str | None = None


@dataclass
class BatchProductionReport:
    batch_id: str
    idempotency_key: str
    simulation: bool
    mode: str
    quantity: int
    outcomes: list[StoryProductionOutcome] = field(default_factory=list)
    pool_metrics: dict = field(default_factory=dict)

    @property
    def status_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for item in self.outcomes:
            counts[item.production_status] = counts.get(item.production_status, 0) + 1
        return counts

    @property
    def completed_count(self) -> int:
        return sum(1 for item in self.outcomes if item.production_status == "COMPLETED")

    @property
    def total_cost_microusd(self) -> int:
        return sum(item.cost_microusd for item in self.outcomes)

    def to_dict(self) -> dict:
        return {
            "batch_id": self.batch_id,
            "idempotency_key": self.idempotency_key,
            "simulation": self.simulation,
            "mode": self.mode,
            "quantity": self.quantity,
            "completed_count": self.completed_count,
            "status_counts": self.status_counts,
            "total_cost_microusd": self.total_cost_microusd,
            "pool_metrics": self.pool_metrics,
            "outcomes": [
                {
                    "story_id": o.story_id,
                    "job_id": o.job_id,
                    "script_version": o.script_version,
                    "production_status": o.production_status,
                    "approved_script_id": o.approved_script_id,
                    "audio_run_id": o.audio_run_id,
                    "audio_stale": o.audio_stale,
                    "export_id": o.export_package["export_id"] if o.export_package else None,
                    "cost_microusd": o.cost_microusd,
                    "error": o.error,
                }
                for o in self.outcomes
            ],
        }


AudioSynthesizerFn = Callable[[ScriptBinding, str, Literal["MOCK", "LIVE"]], dict]


class BatchOrchestrator:
    """End-to-end batch orchestrator: Story (Core) -> Quality -> Approval Gate -> Audio -> Export."""

    def __init__(
        self,
        *,
        audio_synthesizer: AudioSynthesizerFn | None = None,
        rate_limiter: RateLimiter | None = None,
        budget_guard: BudgetGuard | None = None,
        retry_policy: RetryPolicy | None = None,
        data_root: Path | None = None,
    ):
        self.audio_synthesizer = audio_synthesizer
        self.rate_limiter = rate_limiter or RateLimiter()
        self.budget_guard = budget_guard or BudgetGuard()
        self.recovery = RecoveryOrchestrator(policy=retry_policy or RetryPolicy())
        self.data_root = (data_root or DATA).resolve()

    def submit_story_batch(
        self, spec: BatchProductionSpec, idempotency_key: str | None = None
    ) -> tuple[str, list[dict]]:
        """Submit a 1–20 story batch to the Core queue using deterministic seeding."""
        if spec.mode == "LIVE":
            raise ValueError("LIVE mode is disabled in Agent D offline/MOCK automation")
        key = idempotency_key or uuid4().hex
        story_batch = catalog.StoryBatch(
            quantity=spec.quantity,
            duration=spec.duration,
            genre=spec.genre,
            trope=spec.trope,
            seed=spec.seed,
            budget_usd=spec.budget_limit_microusd / 1_000_000,
        )
        batch_id = queue.submit(story_batch, key)
        with transaction() as q:
            rows = [
                dict(r)
                for r in q(
                    "SELECT id AS job_id, story_id FROM jobs WHERE batch_id=? ORDER BY created_at ASC, rowid ASC",
                    batch_id,
                ).all()
            ]
        return batch_id, rows

    def drain_story_worker(self, max_ticks: int = 2000) -> int:
        """Advance Core worker ticks until all queued story/quality steps reach idle."""
        ticks = 0
        for _ in range(max_ticks):
            if not worker.tick(delay=0):
                return ticks
            ticks += 1
        raise RuntimeError(f"Core worker did not reach idle within {max_ticks} ticks")

    def run_batch(
        self,
        spec: BatchProductionSpec,
        *,
        idempotency_key: str | None = None,
        run_audio: bool = True,
        export_packages: bool = True,
    ) -> BatchProductionReport:
        """Execute full Audio-Only V1.1 batch production (1–20 stories)."""
        key = idempotency_key or uuid4().hex
        self.budget_guard.set_limit(f"batch:{key}", spec.budget_limit_microusd)
        batch_id, jobs = self.submit_story_batch(spec, idempotency_key=key)

        # Stage 1: Story generation (Core worker)
        self.drain_story_worker(max_ticks=max(400, spec.quantity * 120))

        # Stage 2: Quality check & Approval Gate (serial against SQLite to avoid lock contention,
        # and consistent corpus dedup snapshot)
        outcomes: list[StoryProductionOutcome] = []
        approved_bindings: list[tuple[StoryProductionOutcome, ScriptBinding]] = []

        for item in jobs:
            sid = item["story_id"]
            jid = item["job_id"]
            outcome = StoryProductionOutcome(
                story_id=sid,
                job_id=jid,
                script_version=0,
                production_status="QUEUED",
            )
            try:
                with transaction() as q:
                    story = q(
                        "SELECT id, script_version, approved_script_id, stale_from FROM stories WHERE id=?",
                        sid,
                    ).first()
                    job = q("SELECT status FROM jobs WHERE id=?", jid).first()
                outcome.script_version = story["script_version"]

                # Run quality check via sanctioned Story Quality entrypoint
                q_res = story_quality.run(sid, outcome.script_version, auto=False)
                stage = q_res["stage"]

                if stage == "READY" and spec.auto_approve_mock:
                    story_api.approve(sid, story_api.Approval(script_version=outcome.script_version))

                with transaction() as q:
                    story_after = q(
                        "SELECT id, script_version, approved_script_id, stale_from FROM stories WHERE id=?",
                        sid,
                    ).first()
                    q_run = q(
                        "SELECT stage FROM quality_runs WHERE story_id=?", sid
                    ).first()

                outcome.approved_script_id = story_after["approved_script_id"]
                outcome.production_status = resolve_production_status(
                    job_status=job["status"],
                    quality_stage=q_run["stage"] if q_run else "UNCHECKED",
                    stale_from=story_after["stale_from"],
                    approved_script_id=story_after["approved_script_id"],
                )

                if outcome.approved_script_id and run_audio and self.audio_synthesizer is not None:
                    with transaction() as q:
                        binding = verify_audio_entry_gate(
                            q,
                            sid,
                            outcome.script_version,
                            requested_mode=spec.mode,
                            data_root=self.data_root,
                        )
                    approved_bindings.append((outcome, binding))
            except Exception as exc:
                outcome.production_status = "FAILED"
                outcome.error = str(exc)
            outcomes.append(outcome)

        # Stage 3 & 4: Bounded worker pool for Audio Synthesis & Production Export
        pool_metrics: dict = {}
        if approved_bindings and self.audio_synthesizer is not None:
            limits = ConcurrencyLimits(
                max_total_workers=spec.max_concurrency,
                max_story_workers=min(2, spec.max_concurrency),
                max_quality_workers=min(2, spec.max_concurrency),
                max_audio_workers=min(spec.max_concurrency, 4),
                max_export_workers=min(spec.max_concurrency, 4),
            )
            with WorkerPool(limits) as pool:
                futures = [
                    pool.submit(
                        "audio",
                        self._make_audio_export_task(
                            outcome,
                            binding,
                            spec,
                            batch_key=key,
                            export_packages=export_packages,
                        ),
                    )
                    for outcome, binding in approved_bindings
                ]
                for fut in futures:
                    fut.result()
                pool_metrics = pool.snapshot()

        return BatchProductionReport(
            batch_id=batch_id,
            idempotency_key=key,
            simulation=spec.mode == "MOCK",
            mode=spec.mode,
            quantity=spec.quantity,
            outcomes=outcomes,
            pool_metrics=pool_metrics,
        )

    def _make_audio_export_task(
        self,
        outcome: StoryProductionOutcome,
        binding: ScriptBinding,
        spec: BatchProductionSpec,
        *,
        batch_key: str,
        export_packages: bool,
    ) -> Callable[[], None]:
        def _run() -> None:
            def _attempt(_n: int) -> dict:
                # 1. Rate limit & Budget reserve before calling synthesizer
                self.rate_limiter.acquire("tts", units=1)
                res = self.budget_guard.reserve(f"batch:{batch_key}", 0 if spec.mode == "MOCK" else 1000)
                try:
                    # 2. Claim-time Tier-2 Approval Gate check
                    with transaction() as q:
                        verify_audio_entry_gate(
                            q,
                            binding.story_id,
                            binding.script_version,
                            requested_mode=spec.mode,
                            expected_binding=binding,
                            data_root=self.data_root,
                        )
                    # 3. Execute synthesizer outside SQLite lock
                    assert self.audio_synthesizer is not None
                    audio_result = self.audio_synthesizer(binding, spec.voice_profile_id, spec.mode)
                    # 4. Pre-publish Tier-2 Approval Gate check
                    with transaction() as q:
                        verify_audio_entry_gate(
                            q,
                            binding.story_id,
                            binding.script_version,
                            requested_mode=spec.mode,
                            expected_binding=binding,
                            data_root=self.data_root,
                        )
                    self.budget_guard.settle(
                        res.reservation_id, int(audio_result["manifest"].get("cost_microusd", 0))
                    )
                    return audio_result
                except BaseException:
                    self.budget_guard.release(res.reservation_id)
                    raise

            rec = self.recovery.execute_with_recovery(_attempt)
            if not rec.succeeded:
                outcome.production_status = "FAILED"
                outcome.error = rec.last_decision.reason if rec.last_decision else "audio_failed"
                with transaction() as q:
                    st = q(
                        "SELECT approved_script_id, stale_from FROM stories WHERE id=?",
                        binding.story_id,
                    ).first()
                outcome.audio_stale = is_audio_stale(
                    current_approved_script_id=st["approved_script_id"] if st else None,
                    stale_from=st["stale_from"] if st else None,
                    audio_run_approved_script_id=binding.approved_script_id,
                )
                return

            audio_result = rec.value
            assert isinstance(audio_result, dict)
            manifest = audio_result["manifest"]
            outcome.audio_run_id = manifest["audio_run_id"]
            outcome.cost_microusd = int(manifest.get("cost_microusd", 0))

            if export_packages:
                with transaction() as q:
                    story_row = q(
                        "SELECT title, genre_json FROM stories WHERE id=?",
                        binding.story_id,
                    ).first()
                    chap_rows = [
                        {"ordinal": r["ordinal"], "title": f"Chương {r['ordinal']}"}
                        for r in q(
                            "SELECT ordinal FROM chapters WHERE story_id=? ORDER BY ordinal",
                            binding.story_id,
                        ).all()
                    ]
                    art_rows = [
                        dict(r)
                        for r in q(
                            """SELECT kind, path FROM artifacts
                            WHERE story_id=? AND version=? AND kind IN ('full_script.txt','full_script.json','manifest.json')""",
                            binding.story_id,
                            binding.script_version,
                        ).all()
                    ]
                genre_info = json.loads(story_row["genre_json"]) if story_row["genre_json"] else {}
                script_files = {r["kind"]: (self.data_root / r["path"]).resolve() for r in art_rows}
                outcome.export_package = assemble_production_package(
                    story_id=binding.story_id,
                    script_version=binding.script_version,
                    approved_script_id=binding.approved_script_id,
                    script_files=script_files,
                    audio_files=audio_result["files"],
                    audio_manifest=manifest,
                    story_title=story_row["title"],
                    genre=genre_info.get("genre", "Tự động") if isinstance(genre_info, dict) else str(genre_info),
                    trope=genre_info.get("trope", "Tự động") if isinstance(genre_info, dict) else "Tự động",
                    chapters=chap_rows,
                    data_root=self.data_root,
                )

            outcome.production_status = resolve_production_status(
                job_status="COMPLETED",
                quality_stage="READY",
                stale_from=None,
                approved_script_id=binding.approved_script_id,
                audio_run={
                    "status": "COMPLETED",
                    "approved_script_id": binding.approved_script_id,
                },
            )

        return _run
