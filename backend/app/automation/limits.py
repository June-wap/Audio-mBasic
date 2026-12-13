"""Rate limiting and integer micro-USD budget guard interfaces for Automation (Phase 7)."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from threading import Lock
from time import monotonic
from typing import Callable
from uuid import uuid4


class RateLimitExceeded(Exception):
    """Raised when a provider exceeds configured RPM or unit-per-minute quota."""

    def __init__(self, provider: str, retry_after_s: float, reason: str = "rate_limit"):
        self.provider = provider
        self.retry_after_s = max(0.0, retry_after_s)
        self.reason = reason
        super().__init__(
            f"Rate limit exceeded for {provider} ({reason}); retry after {self.retry_after_s:.2f}s"
        )


class BudgetExceededError(Exception):
    """Raised when a reservation would exceed the configured micro-USD budget."""

    def __init__(self, scope: str, requested_microusd: int, available_microusd: int):
        self.scope = scope
        self.requested_microusd = requested_microusd
        self.available_microusd = available_microusd
        super().__init__(
            f"Budget exceeded for {scope}: requested={requested_microusd} available={available_microusd}"
        )


@dataclass(frozen=True)
class RateLimitPolicy:
    requests_per_minute: int = 60
    units_per_minute: int = 100_000
    window_seconds: float = 60.0


class RateLimiter:
    """Thread-safe sliding-window rate limiter with injectable clock for deterministic tests."""

    def __init__(
        self,
        policies: dict[str, RateLimitPolicy] | None = None,
        clock: Callable[[], float] | None = None,
    ):
        self._policies: dict[str, RateLimitPolicy] = dict(policies or {})
        self._clock = clock or monotonic
        self._events: dict[str, deque[tuple[float, int]]] = {}
        self._lock = Lock()

    def configure(self, provider: str, policy: RateLimitPolicy) -> None:
        with self._lock:
            self._policies[provider] = policy

    def acquire(self, provider: str, units: int = 1) -> None:
        if units < 0:
            raise ValueError("units must be non-negative")
        with self._lock:
            policy = self._policies.get(provider)
            if policy is None:
                return
            now = self._clock()
            cutoff = now - policy.window_seconds
            bucket = self._events.setdefault(provider, deque())
            while bucket and bucket[0][0] <= cutoff:
                bucket.popleft()

            if len(bucket) + 1 > policy.requests_per_minute:
                retry_after = (bucket[0][0] + policy.window_seconds) - now if bucket else policy.window_seconds
                raise RateLimitExceeded(provider, retry_after, reason="rpm_exceeded")

            used_units = sum(item[1] for item in bucket)
            if used_units + units > policy.units_per_minute:
                retry_after = (bucket[0][0] + policy.window_seconds) - now if bucket else policy.window_seconds
                raise RateLimitExceeded(provider, retry_after, reason="units_exceeded")

            bucket.append((now, units))

    def snapshot(self, provider: str) -> dict:
        with self._lock:
            policy = self._policies.get(provider)
            now = self._clock()
            bucket = self._events.get(provider, deque())
            if policy:
                cutoff = now - policy.window_seconds
                while bucket and bucket[0][0] <= cutoff:
                    bucket.popleft()
            return {
                "provider": provider,
                "active_requests": len(bucket),
                "active_units": sum(item[1] for item in bucket),
                "rpm_limit": policy.requests_per_minute if policy else None,
                "units_limit": policy.units_per_minute if policy else None,
            }


@dataclass
class BudgetReservation:
    reservation_id: str
    scope: str
    reserved_microusd: int
    settled_microusd: int | None = None
    released: bool = False


class BudgetGuard:
    """Pre-call reservation and post-call settlement budget ledger (integer micro-USD).

    Matches `backend/app/ai/accounting.py` integer micro-USD semantics:
    1 USD = 1_000_000 micro-USD.
    """

    def __init__(self, limits_microusd: dict[str, int] | None = None):
        self._limits: dict[str, int] = dict(limits_microusd or {})
        self._charged: dict[str, int] = {}
        self._held: dict[str, int] = {}
        self._reservations: dict[str, BudgetReservation] = {}
        self._lock = Lock()

    def set_limit(self, scope: str, limit_microusd: int) -> None:
        if limit_microusd < 0:
            raise ValueError("limit_microusd must be non-negative")
        with self._lock:
            self._limits[scope] = limit_microusd

    def balance(self, scope: str) -> dict[str, int]:
        with self._lock:
            limit = self._limits.get(scope, 0)
            charged = self._charged.get(scope, 0)
            held = self._held.get(scope, 0)
            spent = charged + held
            return {
                "limit": limit,
                "charged": charged,
                "held": held,
                "spent": spent,
                "overrun": max(0, charged - limit),
                "exposure": max(0, spent - limit),
                "available": max(0, limit - spent),
            }

    def reserve(self, scope: str, estimated_microusd: int) -> BudgetReservation:
        if estimated_microusd < 0:
            raise ValueError("estimated_microusd must be non-negative")
        with self._lock:
            limit = self._limits.get(scope)
            charged = self._charged.get(scope, 0)
            held = self._held.get(scope, 0)
            if limit is not None:
                available = max(0, limit - (charged + held))
                if estimated_microusd > available:
                    raise BudgetExceededError(scope, estimated_microusd, available)
            rid = uuid4().hex
            res = BudgetReservation(
                reservation_id=rid,
                scope=scope,
                reserved_microusd=estimated_microusd,
            )
            self._reservations[rid] = res
            self._held[scope] = held + estimated_microusd
            return res

    def settle(self, reservation_id: str, actual_microusd: int) -> dict[str, int]:
        if actual_microusd < 0:
            raise ValueError("actual_microusd must be non-negative")
        with self._lock:
            res = self._reservations.get(reservation_id)
            if res is None:
                raise KeyError(f"Unknown reservation_id: {reservation_id}")
            if res.released or res.settled_microusd is not None:
                raise ValueError(f"Reservation already finalized: {reservation_id}")
            res.settled_microusd = actual_microusd
            self._held[res.scope] = max(0, self._held.get(res.scope, 0) - res.reserved_microusd)
            self._charged[res.scope] = self._charged.get(res.scope, 0) + actual_microusd
            return {
                "reservation_id": reservation_id,
                "reserved_microusd": res.reserved_microusd,
                "actual_microusd": actual_microusd,
                "reservation_excess": max(0, actual_microusd - res.reserved_microusd),
            }

    def release(self, reservation_id: str) -> None:
        with self._lock:
            res = self._reservations.get(reservation_id)
            if res is None:
                raise KeyError(f"Unknown reservation_id: {reservation_id}")
            if res.released or res.settled_microusd is not None:
                return
            res.released = True
            self._held[res.scope] = max(0, self._held.get(res.scope, 0) - res.reserved_microusd)
