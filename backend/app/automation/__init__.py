"""AI Story Factory — Phase 7 Automation & QA Module (Audio-Only V1.1)."""

from .batch import BatchOrchestrator, BatchProductionReport, BatchProductionSpec, StoryProductionOutcome
from .benchmark import BenchmarkResult, run_batch_benchmark
from .exporter import (
    AUDIO_ONLY_REQUIRED_FILES,
    FORBIDDEN_VIDEO_EXTENSIONS,
    ExportValidationError,
    assemble_production_package,
    build_p13_metadata,
    scan_for_secrets,
    validate_relative_path,
)
from .limits import (
    BudgetExceededError,
    BudgetGuard,
    BudgetReservation,
    RateLimitExceeded,
    RateLimiter,
    RateLimitPolicy,
)
from .pool import ConcurrencyLimits, PoolMetrics, WorkerPool
from .recovery import (
    InjectedFault,
    RecoveryOrchestrator,
    RecoveryResult,
    RetryDecision,
    RetryPolicy,
    classify_exception,
    compute_backoff,
    decide_retry,
)
from .scheduler import ProductionScheduler, ScheduleSpec, compute_window_key
from .state_machine import (
    ALLOWED_TRANSITIONS,
    ApprovalGateError,
    ScriptBinding,
    StateTransitionError,
    is_audio_stale,
    resolve_production_status,
    validate_transition,
    verify_audio_entry_gate,
)

__all__ = [
    "ALLOWED_TRANSITIONS",
    "AUDIO_ONLY_REQUIRED_FILES",
    "ApprovalGateError",
    "BatchOrchestrator",
    "BatchProductionReport",
    "BatchProductionSpec",
    "BenchmarkResult",
    "BudgetExceededError",
    "BudgetGuard",
    "BudgetReservation",
    "ConcurrencyLimits",
    "ExportValidationError",
    "FORBIDDEN_VIDEO_EXTENSIONS",
    "InjectedFault",
    "PoolMetrics",
    "ProductionScheduler",
    "RateLimitExceeded",
    "RateLimitPolicy",
    "RateLimiter",
    "RecoveryOrchestrator",
    "RecoveryResult",
    "RetryDecision",
    "RetryPolicy",
    "ScheduleSpec",
    "ScriptBinding",
    "StateTransitionError",
    "StoryProductionOutcome",
    "WorkerPool",
    "assemble_production_package",
    "build_p13_metadata",
    "classify_exception",
    "compute_backoff",
    "compute_window_key",
    "decide_retry",
    "is_audio_stale",
    "resolve_production_status",
    "run_batch_benchmark",
    "scan_for_secrets",
    "validate_relative_path",
    "validate_transition",
    "verify_audio_entry_gate",
]
