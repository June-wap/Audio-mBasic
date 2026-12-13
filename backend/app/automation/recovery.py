"""Fault classification, deterministic backoff, and checkpoint recovery orchestration."""

from __future__ import annotations

import errno
import random
from dataclasses import dataclass
from typing import Callable, TypeVar

from .limits import BudgetExceededError, RateLimitExceeded
from .state_machine import ApprovalGateError

T = TypeVar("T")

RETRYABLE_FAULT_CODES = frozenset(
    {
        "http_429",
        "rate_limit",
        "timeout",
        "http_500",
        "http_502",
        "http_503",
        "http_504",
        "worker_killed",
        "lease_expired",
        "transient_io",
    }
)

NON_RETRYABLE_FAULT_CODES = frozenset(
    {
        "http_401",
        "auth_error",
        "invalid_json",
        "out_of_budget",
        "disk_full",
        "mode_mismatch",
        "approval_invalidated",
        "binding_invalidated",
        "not_approved",
        "stale_script",
        "checksum_mismatch",
    }
)


class InjectedFault(Exception):
    """Structured fault used across automation and fault-injection QA suites."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int = 500,
        retry_after_s: float | None = None,
    ):
        self.code = code
        self.message = message
        self.status_code = status_code
        self.retry_after_s = retry_after_s
        super().__init__(f"{code}: {message}")


@dataclass(frozen=True)
class RetryDecision:
    retryable: bool
    code: str
    delay_seconds: float
    next_status: str  # "WAITING_RETRY" | "FAILED"
    reason: str


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 3
    base_delay_s: float = 1.0
    max_delay_s: float = 30.0
    jitter_ratio: float = 0.2
    seed: int = 42


def classify_exception(exc: BaseException) -> tuple[str, bool, float | None]:
    """Classify an exception into (code, retryable, retry_after_s)."""
    if isinstance(exc, RateLimitExceeded):
        return "rate_limit", True, exc.retry_after_s
    if isinstance(exc, BudgetExceededError):
        return "out_of_budget", False, None
    if isinstance(exc, ApprovalGateError):
        return exc.code, False, None
    if isinstance(exc, InjectedFault):
        if exc.code in RETRYABLE_FAULT_CODES:
            return exc.code, True, exc.retry_after_s
        return exc.code, False, None
    if isinstance(exc, TimeoutError):
        return "timeout", True, None
    if isinstance(exc, OSError):
        if exc.errno == errno.ENOSPC:
            return "disk_full", False, None
        return "transient_io", True, None
    return f"unhandled_{type(exc).__name__}", False, None


def compute_backoff(attempt: int, policy: RetryPolicy, retry_after_s: float | None = None) -> float:
    """Compute bounded exponential backoff with deterministic jitter."""
    if retry_after_s is not None and retry_after_s > 0:
        return min(policy.max_delay_s, retry_after_s)
    exp_delay = min(policy.max_delay_s, policy.base_delay_s * (2 ** max(0, attempt - 1)))
    rng = random.Random(policy.seed + attempt)
    jitter = exp_delay * policy.jitter_ratio * rng.random()
    return round(min(policy.max_delay_s, exp_delay + jitter), 4)


def decide_retry(exc: BaseException, attempt: int, policy: RetryPolicy | None = None) -> RetryDecision:
    """Decide whether a failed step/chunk should retry or terminate as FAILED."""
    pol = policy or RetryPolicy()
    code, is_retryable, retry_after_s = classify_exception(exc)
    if is_retryable and attempt < pol.max_attempts:
        delay = compute_backoff(attempt, pol, retry_after_s=retry_after_s)
        return RetryDecision(
            retryable=True,
            code=code,
            delay_seconds=delay,
            next_status="WAITING_RETRY",
            reason=str(exc),
        )
    return RetryDecision(
        retryable=False,
        code=code,
        delay_seconds=0.0,
        next_status="FAILED",
        reason=str(exc),
    )


@dataclass
class RecoveryResult:
    succeeded: bool
    attempts: int
    value: object | None = None
    last_decision: RetryDecision | None = None
    delays: list[float] | None = None


class RecoveryOrchestrator:
    """Orchestrates bounded retries with checkpoint preservation and deterministic sleep hook."""

    def __init__(
        self,
        policy: RetryPolicy | None = None,
        sleeper: Callable[[float], None] | None = None,
    ):
        self.policy = policy or RetryPolicy()
        self._sleep = sleeper or (lambda _s: None)

    def execute_with_recovery(self, fn: Callable[[int], T]) -> RecoveryResult:
        delays: list[float] = []
        for attempt in range(1, self.policy.max_attempts + 1):
            try:
                value = fn(attempt)
                return RecoveryResult(
                    succeeded=True,
                    attempts=attempt,
                    value=value,
                    last_decision=None,
                    delays=delays,
                )
            except Exception as exc:
                decision = decide_retry(exc, attempt, self.policy)
                if not decision.retryable:
                    return RecoveryResult(
                        succeeded=False,
                        attempts=attempt,
                        value=None,
                        last_decision=decision,
                        delays=delays,
                    )
                delays.append(decision.delay_seconds)
                self._sleep(decision.delay_seconds)
        raise AssertionError("Unreachable recovery loop exit")
