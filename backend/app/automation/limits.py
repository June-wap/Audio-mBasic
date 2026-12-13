"""Persistent Budget Guard (ASF-044) and Synchronized Rate Limiter (ASF-045).

- Production runtime uses SQLite WAL-backed `PersistentBudgetGuard` and `PersistentRateLimiter`
  that synchronize with Core AI Gateway (`providers`, `usage`) and TTS usage ledgers.
- In-memory `BudgetGuard` / `RateLimiter` remain available solely as lightweight test helpers.
- Critical ASF-044 rule: Reservations with unknown actual cost are NEVER released; they stay
  held as `unknown:<reason>` until explicit reconciliation.
- Critical ASF-045 rule: LIVE providers without configured quota are blocked (fail-closed)
  unless explicitly opted into the approved conservative safe default policy.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from time import monotonic, time
from typing import Callable, Literal
from uuid import uuid4

from backend.app.ai.accounting import balance as core_provider_balance
from backend.app.db import DATA, transaction

from .db_utils import automation_tx, ensure_wal_once


class RateLimitExceeded(Exception):
    """Raised when a provider exceeds configured RPM or unit-per-minute quota."""

    def __init__(self, provider: str, retry_after_s: float, reason: str = "rate_limit"):
        self.provider = provider
        self.retry_after_s = max(0.0, retry_after_s)
        self.reason = reason
        super().__init__(
            f"Rate limit exceeded for {provider} ({reason}); retry after {self.retry_after_s:.2f}s"
        )


class RateLimitConfigError(ValueError):
    """Raised when a LIVE provider lacks an approved rate limit configuration (ASF-045)."""

    def __init__(self, provider: str, message: str = "LIVE provider has no configured quota"):
        self.provider = provider
        super().__init__(f"{provider}: {message}")


class BudgetExceededError(Exception):
    """Raised when a reservation would exceed available micro-USD budget or budget is in overrun."""

    def __init__(
        self,
        scope: str,
        requested_microusd: int,
        available_microusd: int,
        reason: str = "budget_exceeded",
    ):
        self.scope = scope
        self.requested_microusd = requested_microusd
        self.available_microusd = available_microusd
        self.reason = reason
        super().__init__(
            f"Budget blocked for {scope} ({reason}): requested={requested_microusd} available={available_microusd}"
        )


@dataclass(frozen=True)
class RateLimitPolicy:
    requests_per_minute: int = 60
    units_per_minute: int = 100_000
    window_seconds: float = 60.0


# Approved conservative fallback for LIVE providers ONLY when explicitly opted-in.
APPROVED_SAFE_LIVE_DEFAULT = RateLimitPolicy(
    requests_per_minute=5,
    units_per_minute=10_000,
    window_seconds=60.0,
)


LIMITS_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS budget_scopes (
    scope TEXT PRIMARY KEY,
    limit_microusd INTEGER NOT NULL CHECK(limit_microusd >= 0),
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS budget_reservations (
    reservation_id TEXT PRIMARY KEY,
    scope TEXT NOT NULL,
    provider TEXT NOT NULL,
    mode TEXT NOT NULL CHECK(mode IN ('MOCK', 'LIVE')),
    status TEXT NOT NULL,
    initial_hold INTEGER NOT NULL CHECK(initial_hold >= 0),
    reserved INTEGER NOT NULL CHECK(reserved >= 0),
    cost_microusd INTEGER,
    budget_excess INTEGER NOT NULL DEFAULT 0,
    note TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_budget_res_scope ON budget_reservations(scope, status);

CREATE TABLE IF NOT EXISTS rate_limit_policies (
    provider TEXT PRIMARY KEY,
    requests_per_minute INTEGER NOT NULL CHECK(requests_per_minute >= 1),
    units_per_minute INTEGER NOT NULL CHECK(units_per_minute >= 1),
    window_seconds REAL NOT NULL CHECK(window_seconds > 0),
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS rate_limit_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider TEXT NOT NULL,
    units INTEGER NOT NULL CHECK(units >= 0),
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_rl_events_provider_time ON rate_limit_events(provider, created_at);
"""


# ---------------------------------------------------------------------------
# ASF-045: Persistent & Gateway-Synchronized Rate Limiter
# ---------------------------------------------------------------------------


class PersistentRateLimiter:
    """SQLite WAL-backed rate limiter synchronized with Core AI Gateway `providers.rpm` & `usage`.

    - Shared across threads and processes via SQLite `BEGIN IMMEDIATE`.
    - Reads Core `providers.rpm` & `usage` window when provider exists in Core AI Gateway.
    - Blocks unconfigured LIVE providers (fail-closed) unless `allow_safe_live_default=True`.
    """

    def __init__(
        self,
        db_path: Path | None = None,
        *,
        clock: Callable[[], float] | None = None,
        allow_safe_live_default: bool = False,
        sync_core_gateway: bool = True,
    ):
        self.db_path = (db_path or (DATA / "automation" / "limits.sqlite")).resolve()
        self._clock = clock or time
        self.allow_safe_live_default = allow_safe_live_default
        self.sync_core_gateway = sync_core_gateway
        ensure_wal_once(self.db_path, LIMITS_SCHEMA_SQL)

    def configure(self, provider: str, policy: RateLimitPolicy) -> None:
        now = self._clock()
        with automation_tx(self.db_path, write=True) as conn:
            conn.execute(
                """INSERT INTO rate_limit_policies(provider, requests_per_minute, units_per_minute, window_seconds, updated_at)
                VALUES(?,?,?,?,?)
                ON CONFLICT(provider) DO UPDATE SET
                    requests_per_minute=excluded.requests_per_minute,
                    units_per_minute=excluded.units_per_minute,
                    window_seconds=excluded.window_seconds,
                    updated_at=excluded.updated_at""",
                (provider, policy.requests_per_minute, policy.units_per_minute, policy.window_seconds, now),
            )

    def _core_gateway_rpm(self, provider: str, now: float) -> tuple[int | None, int]:
        """Read (rpm_limit, recent_60s_count) from Core AI Gateway tables if present."""
        if not self.sync_core_gateway:
            return None, 0
        try:
            with transaction() as q:
                prov = q("SELECT rpm, enabled FROM providers WHERE id=?", provider).first()
                if not prov:
                    return None, 0
                recent = q(
                    "SELECT COUNT(*) AS n FROM usage WHERE provider=? AND created_at>? AND story_id IS NULL",
                    provider,
                    now - 60.0,
                ).first()["n"]
                return int(prov["rpm"]), int(recent)
        except Exception:
            return None, 0

    def acquire(
        self,
        provider: str,
        units: int = 1,
        *,
        mode: Literal["MOCK", "LIVE"] = "MOCK",
    ) -> None:
        if units < 0:
            raise ValueError("units must be non-negative")
        now = self._clock()
        core_rpm, core_recent = self._core_gateway_rpm(provider, now)

        with automation_tx(self.db_path, write=True) as conn:
            row = conn.execute(
                "SELECT requests_per_minute, units_per_minute, window_seconds FROM rate_limit_policies WHERE provider=?",
                (provider,),
            ).fetchone()

            if row is not None:
                policy = RateLimitPolicy(
                    requests_per_minute=int(row["requests_per_minute"]),
                    units_per_minute=int(row["units_per_minute"]),
                    window_seconds=float(row["window_seconds"]),
                )
            elif core_rpm is not None:
                policy = RateLimitPolicy(
                    requests_per_minute=core_rpm,
                    units_per_minute=1_000_000,
                    window_seconds=60.0,
                )
            elif mode == "LIVE":
                if not self.allow_safe_live_default:
                    raise RateLimitConfigError(
                        provider,
                        "LIVE provider quota is not configured; blocked by ASF-045 fail-closed policy.",
                    )
                policy = APPROVED_SAFE_LIVE_DEFAULT
            else:
                # Offline MOCK provider without explicit cap: record event for observability and allow
                conn.execute(
                    "INSERT INTO rate_limit_events(provider, units, created_at) VALUES(?,?,?)",
                    (provider, units, now),
                )
                return

            # Enforce strictest RPM between local policy and Core AI Gateway provider table
            effective_rpm = min(policy.requests_per_minute, core_rpm) if core_rpm is not None else policy.requests_per_minute
            cutoff = now - policy.window_seconds

            # Prune expired events for this provider
            conn.execute(
                "DELETE FROM rate_limit_events WHERE provider=? AND created_at<=?",
                (provider, cutoff),
            )
            agg = conn.execute(
                """SELECT COUNT(*) AS n, COALESCE(SUM(units), 0) AS total_units, MIN(created_at) AS oldest
                FROM rate_limit_events WHERE provider=? AND created_at>?""",
                (provider, cutoff),
            ).fetchone()

            active_requests = int(agg["n"]) + core_recent
            active_units = int(agg["total_units"])
            oldest = agg["oldest"]
            retry_after = (float(oldest) + policy.window_seconds - now) if oldest is not None else policy.window_seconds

            if active_requests + 1 > effective_rpm:
                raise RateLimitExceeded(provider, retry_after, reason="rpm_exceeded")
            if active_units + units > policy.units_per_minute:
                raise RateLimitExceeded(provider, retry_after, reason="units_exceeded")

            conn.execute(
                "INSERT INTO rate_limit_events(provider, units, created_at) VALUES(?,?,?)",
                (provider, units, now),
            )

    def snapshot(self, provider: str) -> dict:
        now = self._clock()
        core_rpm, core_recent = self._core_gateway_rpm(provider, now)
        with automation_tx(self.db_path, write=False) as conn:
            row = conn.execute(
                "SELECT requests_per_minute, units_per_minute, window_seconds FROM rate_limit_policies WHERE provider=?",
                (provider,),
            ).fetchone()
            window = float(row["window_seconds"]) if row else 60.0
            agg = conn.execute(
                """SELECT COUNT(*) AS n, COALESCE(SUM(units), 0) AS total_units
                FROM rate_limit_events WHERE provider=? AND created_at>?""",
                (provider, now - window),
            ).fetchone()
        return {
            "provider": provider,
            "active_requests": int(agg["n"]) + core_recent,
            "active_units": int(agg["total_units"]),
            "rpm_limit": int(row["requests_per_minute"]) if row else core_rpm,
            "units_limit": int(row["units_per_minute"]) if row else None,
            "core_gateway_rpm": core_rpm,
        }


# ---------------------------------------------------------------------------
# ASF-044: Persistent Budget Guard (SQLite WAL + Core Accounting + Unknown Cost)
# ---------------------------------------------------------------------------


@dataclass
class BudgetReservation:
    reservation_id: str
    scope: str
    reserved_microusd: int
    settled_microusd: int | None = None
    released: bool = False
    status: str = "pending"


class PersistentBudgetGuard:
    """SQLite WAL-backed budget ledger synchronized with AI Gateway & TTS accounting (ASF-044).

    Guarantees:
    - Survives process restarts (state persisted in SQLite WAL).
    - Serializes concurrent workers via `BEGIN IMMEDIATE`.
    - `recover_pending()` marks interrupted `pending` rows as `unknown:interrupted` WITHOUT
      releasing held reservations.
    - `mark_unknown()` retains `reserved` hold when actual provider cost is indeterminate.
    - `reconcile()` finalizes `unknown:*` rows once actual cost is verified.
    - Blocks new reservations if `overrun > 0` or `requested > available` (including Core
      provider balance check when `provider` exists in Core `providers` table).
    """

    def __init__(
        self,
        db_path: Path | None = None,
        *,
        clock: Callable[[], float] | None = None,
        sync_core_accounting: bool = True,
    ):
        self.db_path = (db_path or (DATA / "automation" / "limits.sqlite")).resolve()
        self._clock = clock or time
        self.sync_core_accounting = sync_core_accounting
        ensure_wal_once(self.db_path, LIMITS_SCHEMA_SQL)

    def set_limit(self, scope: str, limit_microusd: int) -> None:
        if limit_microusd < 0:
            raise ValueError("limit_microusd must be non-negative")
        now = self._clock()
        with automation_tx(self.db_path, write=True) as conn:
            conn.execute(
                """INSERT INTO budget_scopes(scope, limit_microusd, updated_at) VALUES(?,?,?)
                ON CONFLICT(scope) DO UPDATE SET limit_microusd=excluded.limit_microusd, updated_at=excluded.updated_at""",
                (scope, limit_microusd, now),
            )

    def recover_pending(self) -> int:
        """Mark all interrupted `pending` reservations as `unknown:interrupted` (keep hold!)."""
        now = self._clock()
        with automation_tx(self.db_path, write=True) as conn:
            cur = conn.execute(
                """UPDATE budget_reservations
                SET status='unknown:interrupted', updated_at=?, note='Recovered after restart with unknown cost'
                WHERE status='pending'""",
                (now,),
            )
            return cur.rowcount

    def _balance_in_conn(self, conn, scope: str) -> dict[str, int]:
        limit_row = conn.execute(
            "SELECT limit_microusd FROM budget_scopes WHERE scope=?", (scope,)
        ).fetchone()
        limit = int(limit_row["limit_microusd"]) if limit_row is not None else 0
        agg = conn.execute(
            """SELECT
                COALESCE(SUM(cost_microusd), 0) AS charged,
                COALESCE(SUM(reserved), 0) AS held,
                COALESCE(SUM(CASE WHEN status LIKE 'unknown%' THEN 1 ELSE 0 END), 0) AS unresolved,
                COALESCE(SUM(CASE WHEN status LIKE 'unknown%' THEN reserved ELSE 0 END), 0) AS uncertain
            FROM budget_reservations WHERE scope=?""",
            (scope,),
        ).fetchone()
        charged = int(agg["charged"])
        held = int(agg["held"])
        spent = charged + held
        return {
            "limit": limit,
            "charged": charged,
            "held": held,
            "spent": spent,
            "unresolved": int(agg["unresolved"]),
            "uncertain": int(agg["uncertain"]),
            "overrun": max(0, charged - limit),
            "exposure": max(0, spent - limit),
            "available": max(0, limit - spent),
        }

    def balance(self, scope: str) -> dict[str, int]:
        with automation_tx(self.db_path, write=False) as conn:
            return self._balance_in_conn(conn, scope)

    def _check_core_provider_budget(self, provider: str, estimated_microusd: int) -> None:
        if not self.sync_core_accounting:
            return
        try:
            with transaction() as q:
                exists = q("SELECT 1 FROM providers WHERE id=?", provider).first()
                if not exists:
                    return
                totals = core_provider_balance(q, provider)
        except Exception:
            return
        if totals["overrun"] > 0:
            raise BudgetExceededError(
                f"provider:{provider}",
                estimated_microusd,
                totals["available"],
                reason="core_provider_overrun",
            )
        if estimated_microusd > totals["available"]:
            raise BudgetExceededError(
                f"provider:{provider}",
                estimated_microusd,
                totals["available"],
                reason="core_provider_budget",
            )

    def reserve(
        self,
        scope: str,
        estimated_microusd: int,
        *,
        provider: str = "mock_tts",
        mode: Literal["MOCK", "LIVE"] = "MOCK",
    ) -> BudgetReservation:
        if estimated_microusd < 0:
            raise ValueError("estimated_microusd must be non-negative")
        if mode == "LIVE" and estimated_microusd > 0:
            self._check_core_provider_budget(provider, estimated_microusd)

        now = self._clock()
        rid = uuid4().hex
        with automation_tx(self.db_path, write=True) as conn:
            limit_row = conn.execute(
                "SELECT limit_microusd FROM budget_scopes WHERE scope=?", (scope,)
            ).fetchone()
            if limit_row is not None:
                totals = self._balance_in_conn(conn, scope)
                if totals["overrun"] > 0:
                    raise BudgetExceededError(
                        scope, estimated_microusd, totals["available"], reason="budget_overrun"
                    )
                if estimated_microusd > totals["available"]:
                    raise BudgetExceededError(
                        scope, estimated_microusd, totals["available"], reason="insufficient_budget"
                    )
            conn.execute(
                """INSERT INTO budget_reservations(
                    reservation_id, scope, provider, mode, status, initial_hold, reserved,
                    cost_microusd, budget_excess, note, created_at, updated_at
                ) VALUES(?,?,?,?, 'pending', ?, ?, NULL, 0, NULL, ?, ?)""",
                (rid, scope, provider, mode, estimated_microusd, estimated_microusd, now, now),
            )
        return BudgetReservation(
            reservation_id=rid,
            scope=scope,
            reserved_microusd=estimated_microusd,
            status="pending",
        )

    def settle(self, reservation_id: str, actual_microusd: int) -> dict[str, int]:
        if actual_microusd < 0:
            raise ValueError("actual_microusd must be non-negative")
        now = self._clock()
        with automation_tx(self.db_path, write=True) as conn:
            row = conn.execute(
                "SELECT * FROM budget_reservations WHERE reservation_id=?", (reservation_id,)
            ).fetchone()
            if row is None:
                raise KeyError(f"Unknown reservation_id: {reservation_id}")
            if row["status"] != "pending":
                raise ValueError(f"Reservation not pending (status={row['status']}): {reservation_id}")
            conn.execute(
                """UPDATE budget_reservations
                SET status='settled', cost_microusd=?, reserved=0, updated_at=?
                WHERE reservation_id=?""",
                (actual_microusd, now, reservation_id),
            )
            totals = self._balance_in_conn(conn, row["scope"])
            conn.execute(
                "UPDATE budget_reservations SET budget_excess=? WHERE reservation_id=?",
                (totals["overrun"], reservation_id),
            )
            return {
                "reservation_id": reservation_id,
                "reserved_microusd": int(row["initial_hold"]),
                "actual_microusd": actual_microusd,
                "reservation_excess": max(0, actual_microusd - int(row["initial_hold"])),
                "budget_excess": totals["overrun"],
            }

    def mark_unknown(self, reservation_id: str, reason: str = "timeout") -> dict:
        """Keep reservation held when actual cost is unknown (ASF-044 mandatory invariant)."""
        now = self._clock()
        status = f"unknown:{reason}" if not reason.startswith("unknown") else reason
        with automation_tx(self.db_path, write=True) as conn:
            row = conn.execute(
                "SELECT * FROM budget_reservations WHERE reservation_id=?", (reservation_id,)
            ).fetchone()
            if row is None:
                raise KeyError(f"Unknown reservation_id: {reservation_id}")
            if row["status"] != "pending":
                raise ValueError(f"Reservation not pending (status={row['status']}): {reservation_id}")
            conn.execute(
                """UPDATE budget_reservations
                SET status=?, cost_microusd=NULL, updated_at=?, note=?
                WHERE reservation_id=?""",
                (status, now, f"Cost unknown ({reason}); reservation retained", reservation_id),
            )
            totals = self._balance_in_conn(conn, row["scope"])
        return {
            "reservation_id": reservation_id,
            "status": status,
            "reserved_retained": int(row["reserved"]),
            "balance": totals,
        }

    def reconcile(self, reservation_id: str, actual_microusd: int, note: str = "reconciled") -> dict[str, int]:
        """Reconcile an `unknown:*` reservation once actual cost is verified."""
        if actual_microusd < 0:
            raise ValueError("actual_microusd must be non-negative")
        now = self._clock()
        with automation_tx(self.db_path, write=True) as conn:
            row = conn.execute(
                "SELECT * FROM budget_reservations WHERE reservation_id=?", (reservation_id,)
            ).fetchone()
            if row is None:
                raise KeyError(f"Unknown reservation_id: {reservation_id}")
            if not str(row["status"]).startswith("unknown"):
                raise ValueError(f"Only unknown reservations can be reconciled (status={row['status']})")
            conn.execute(
                """UPDATE budget_reservations
                SET status='reconciled', cost_microusd=?, reserved=0, note=?, updated_at=?
                WHERE reservation_id=?""",
                (actual_microusd, note, now, reservation_id),
            )
            totals = self._balance_in_conn(conn, row["scope"])
            conn.execute(
                "UPDATE budget_reservations SET budget_excess=? WHERE reservation_id=?",
                (totals["overrun"], reservation_id),
            )
            return {
                "reservation_id": reservation_id,
                "actual_microusd": actual_microusd,
                "reservation_excess": max(0, actual_microusd - int(row["initial_hold"])),
                "budget_excess": totals["overrun"],
            }

    def release(self, reservation_id: str, *, verified_no_provider_call: bool = True) -> None:
        """Release a pending reservation ONLY when verified that no provider call was made.

        If `verified_no_provider_call` is False, converts to `unknown:unverified_abort`
        instead of releasing funds (ASF-044).
        """
        if not verified_no_provider_call:
            self.mark_unknown(reservation_id, reason="unverified_abort")
            return
        now = self._clock()
        with automation_tx(self.db_path, write=True) as conn:
            row = conn.execute(
                "SELECT status FROM budget_reservations WHERE reservation_id=?", (reservation_id,)
            ).fetchone()
            if row is None:
                raise KeyError(f"Unknown reservation_id: {reservation_id}")
            if row["status"] != "pending":
                return
            conn.execute(
                """UPDATE budget_reservations
                SET status='released', reserved=0, cost_microusd=0, updated_at=?
                WHERE reservation_id=?""",
                (now, reservation_id),
            )


# ---------------------------------------------------------------------------
# Lightweight In-Memory Helpers (retained strictly for isolated unit tests)
# ---------------------------------------------------------------------------


class RateLimiter:
    """In-memory sliding-window rate limiter (unit-test helper; use PersistentRateLimiter in runtime)."""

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

    def acquire(
        self,
        provider: str,
        units: int = 1,
        *,
        mode: Literal["MOCK", "LIVE"] = "MOCK",
    ) -> None:
        if units < 0:
            raise ValueError("units must be non-negative")
        with self._lock:
            policy = self._policies.get(provider)
            if policy is None:
                if mode == "LIVE":
                    raise RateLimitConfigError(provider)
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


class BudgetGuard:
    """In-memory budget ledger (unit-test helper; use PersistentBudgetGuard in runtime)."""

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

    def reserve(
        self,
        scope: str,
        estimated_microusd: int,
        *,
        provider: str = "mock_tts",
        mode: Literal["MOCK", "LIVE"] = "MOCK",
    ) -> BudgetReservation:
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
            res.status = "settled"
            self._held[res.scope] = max(0, self._held.get(res.scope, 0) - res.reserved_microusd)
            self._charged[res.scope] = self._charged.get(res.scope, 0) + actual_microusd
            return {
                "reservation_id": reservation_id,
                "reserved_microusd": res.reserved_microusd,
                "actual_microusd": actual_microusd,
                "reservation_excess": max(0, actual_microusd - res.reserved_microusd),
            }

    def mark_unknown(self, reservation_id: str, reason: str = "timeout") -> dict:
        with self._lock:
            res = self._reservations.get(reservation_id)
            if res is None:
                raise KeyError(f"Unknown reservation_id: {reservation_id}")
            res.status = f"unknown:{reason}"
            return {"reservation_id": reservation_id, "status": res.status, "reserved_retained": res.reserved_microusd}

    def release(self, reservation_id: str, *, verified_no_provider_call: bool = True) -> None:
        if not verified_no_provider_call:
            self.mark_unknown(reservation_id, reason="unverified_abort")
            return
        with self._lock:
            res = self._reservations.get(reservation_id)
            if res is None:
                raise KeyError(f"Unknown reservation_id: {reservation_id}")
            if res.released or res.settled_microusd is not None:
                return
            res.released = True
            res.status = "released"
            self._held[res.scope] = max(0, self._held.get(res.scope, 0) - res.reserved_microusd)
