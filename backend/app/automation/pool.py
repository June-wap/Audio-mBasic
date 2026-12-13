"""Bounded Worker Pool with per-stage and global concurrency limits."""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from threading import Lock, Semaphore
from typing import Callable, Iterable, TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class ConcurrencyLimits:
    max_total_workers: int = 4
    max_story_workers: int = 2
    max_quality_workers: int = 2
    max_audio_workers: int = 2
    max_export_workers: int = 2

    def __post_init__(self) -> None:
        for name in (
            "max_total_workers",
            "max_story_workers",
            "max_quality_workers",
            "max_audio_workers",
            "max_export_workers",
        ):
            val = getattr(self, name)
            if val < 1:
                raise ValueError(f"{name} must be >= 1")


@dataclass
class PoolMetrics:
    submitted: int = 0
    completed: int = 0
    failed: int = 0
    active_total: int = 0
    peak_total: int = 0
    active_by_stage: dict[str, int] = field(default_factory=dict)
    peak_by_stage: dict[str, int] = field(default_factory=dict)


class WorkerPool:
    """Bounded worker pool enforcing both global and per-stage concurrency caps.

    Important: Workers must NEVER hold SQLite write transactions across work calls.
    """

    def __init__(self, limits: ConcurrencyLimits | None = None):
        self.limits = limits or ConcurrencyLimits()
        self._executor = ThreadPoolExecutor(
            max_workers=self.limits.max_total_workers,
            thread_name_prefix="asf-auto",
        )
        self._total_sem = Semaphore(self.limits.max_total_workers)
        self._stage_sems: dict[str, Semaphore] = {
            "story": Semaphore(self.limits.max_story_workers),
            "quality": Semaphore(self.limits.max_quality_workers),
            "audio": Semaphore(self.limits.max_audio_workers),
            "export": Semaphore(self.limits.max_export_workers),
        }
        self._lock = Lock()
        self._metrics = PoolMetrics()
        self._closed = False

    def _run_bounded(self, stage: str, fn: Callable[[], T]) -> T:
        stage_sem = self._stage_sems.get(stage)
        if stage_sem is None:
            raise ValueError(f"Unknown worker stage: {stage}")
        with stage_sem:
            with self._total_sem:
                with self._lock:
                    self._metrics.active_total += 1
                    self._metrics.peak_total = max(
                        self._metrics.peak_total, self._metrics.active_total
                    )
                    cur = self._metrics.active_by_stage.get(stage, 0) + 1
                    self._metrics.active_by_stage[stage] = cur
                    self._metrics.peak_by_stage[stage] = max(
                        self._metrics.peak_by_stage.get(stage, 0), cur
                    )
                try:
                    result = fn()
                except BaseException:
                    with self._lock:
                        self._metrics.failed += 1
                    raise
                else:
                    with self._lock:
                        self._metrics.completed += 1
                    return result
                finally:
                    with self._lock:
                        self._metrics.active_total -= 1
                        self._metrics.active_by_stage[stage] -= 1

    def submit(self, stage: str, fn: Callable[[], T]) -> Future[T]:
        if self._closed:
            raise RuntimeError("WorkerPool is shut down")
        if stage not in self._stage_sems:
            raise ValueError(f"Unknown worker stage: {stage}")
        with self._lock:
            self._metrics.submitted += 1
        return self._executor.submit(self._run_bounded, stage, fn)

    def map_stage(self, stage: str, items: Iterable[Callable[[], T]]) -> list[T]:
        futures = [self.submit(stage, fn) for fn in items]
        results: list[T] = []
        for fut in futures:
            results.append(fut.result())
        return results

    def drain(self, futures: list[Future[T]]) -> list[T]:
        out: list[T] = []
        for fut in as_completed(futures):
            out.append(fut.result())
        return out

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "submitted": self._metrics.submitted,
                "completed": self._metrics.completed,
                "failed": self._metrics.failed,
                "active_total": self._metrics.active_total,
                "peak_total": self._metrics.peak_total,
                "active_by_stage": dict(self._metrics.active_by_stage),
                "peak_by_stage": dict(self._metrics.peak_by_stage),
                "limits": {
                    "max_total_workers": self.limits.max_total_workers,
                    "max_story_workers": self.limits.max_story_workers,
                    "max_quality_workers": self.limits.max_quality_workers,
                    "max_audio_workers": self.limits.max_audio_workers,
                    "max_export_workers": self.limits.max_export_workers,
                },
            }

    def shutdown(self, wait: bool = True) -> None:
        self._closed = True
        self._executor.shutdown(wait=wait)

    def __enter__(self) -> WorkerPool:
        return self

    def __exit__(self, *args) -> None:
        self.shutdown(wait=True)
