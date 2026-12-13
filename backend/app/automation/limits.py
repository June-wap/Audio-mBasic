"""Unified Persistent Budget Guard & Rate Limiter (ASF-044, ASF-045, ASF-055..ASF-059).

Enforces:
- ASF-055: Fail-closed LIVE budget checks (missing scope, zero budget, invalid/disabled provider,
  indeterminate cost, exhausted budget, unhandled overrun).
- ASF-056: Typed `AccountingVerificationError` on Core DB lock/unavailable/query error in LIVE
  (never silently catches and allows provider calls).
- ASF-057: Unified persistent accounting across AI, TTS, and Automation without double-counting
  or concurrent overspend race conditions.
- ASF-058: Unified rate limiting counting story-scoped usage, rejecting disabled providers, and
  blocking unapproved LIVE defaults.
- ASF-059: Lease-aware reservation recovery using `owner_id`, `fencing_token`, and `lease_until`
  so active worker reservations are NEVER prematurely marked `unknown`.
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


class AccountingVerificationError(RuntimeError):
    """Typed error raised when Core/Automation accounting cannot be verified (ASF-056)."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(f"{code}: {message}")


class BudgetConfigError(ValueError):
    """Raised when LIVE budget configuration is missing or invalid (ASF-055)."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(f"{code}: {message}")


class ProviderDisabledError(RuntimeError):
    """Raised when a target provider is disabled in Core `providers` (ASF-055, ASF-058)."""

    def __init__(self, provider: str):
        self.provider = provider
        super().__init__(f"Provider '{provider}' is disabled and blocked from execution.")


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
    """Raised when a LIVE provider lacks a Project-Owner-approved quota configuration (ASF-058)."""

    def __init__(self, provider: str, message: str = "LIVE provider has no approved quota"):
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
    approved_by_owner: bool = False


# Conservative fallback ONLY when explicitly approved by Project Owner (`owner_approved_live_default=True`).
APPROVED_SAFE_LIVE_DEFAULT = RateLimitPolicy(
    requests_per_minute=5,
    units_per_minute=10_000,
    window_seconds=60.0,
    approved_by_owner=True,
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
    component TEXT NOT NULL DEFAULT 'automation' CHECK(component IN ('ai', 'tts', 'automation')),
    mode TEXT NOT NULL CHECK(mode IN ('MOCK', 'LIVE')),
    status TEXT NOT NULL,
    initial_hold INTEGER NOT NULL CHECK(initial_hold >= 0),
    reserved INTEGER NOT NULL CHECK(reserved >= 0),
    cost_microusd INTEGER,
    budget_excess INTEGER NOT NULL DEFAULT 0,
    owner_id TEXT NOT NULL DEFAULT 'default-owner',
    fencing_token INTEGER NOT NULL DEFAULT 1,
    lease_until REAL NOT NULL DEFAULT 0,
    core_attempt_id TEXT,
    note TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_budget_res_scope ON budget_reservations(scope, status);
CREATE INDEX IF NOT EXISTS idx_budget_res_provider ON budget_reservations(provider, status);
CREATE INDEX IF NOT EXISTS idx_budget_res_lease ON budget_reservations(status, lease_until);

CREATE TABLE IF NOT EXISTS rate_limit_policies (
    provider TEXT PRIMARY KEY,
    requests_per_minute INTEGER NOT NULL CHECK(requests_per_minute >= 1),
    units_per_minute INTEGER NOT NULL CHECK(units_per_minute >= 1),
    window_seconds REAL NOT NULL CHECK(window_seconds > 0),
    approved_by_owner INTEGER NOT NULL DEFAULT 0,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS rate_limit_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider TEXT NOT NULL,
    component TEXT NOT NULL DEFAULT 'automation',
    units INTEGER NOT NULL CHECK(units >= 0),
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_rl_events_provider_time ON rate_limit_events(provider, created_at);
"""


def _classify_db_error(exc: BaseException) -> AccountingVerificationError:
    msg = str(exc).lower()
    if "locked" in msg or "busy" in msg:
        return AccountingVerificationError("db_locked", str(exc))
    if "unable to open" in msg or "no such file" in msg or "unavailable" in msg:
        return AccountingVerificationError("db_unavailable", str(exc))
    return AccountingVerificationError("accounting_query_error", str(exc))


def _ensure_limits_schema(db_path: Path) -> None:
    """Initialize WAL + tables and safely upgrade local limits.sqlite if older columns exist."""
    ensure_wal_once(db_path, LIMITS_SCHEMA_SQL)
    with automation_tx(db_path, write=True) as conn:
        cols = {
            r["name"]
            for r in conn.execute("PRAGMA table_info(budget_reservations)").fetchall()
        }
        upgrades = [
            ("component", "ALTER TABLE budget_reservations ADD COLUMN component TEXT NOT NULL DEFAULT 'automation'"),
            ("owner_id", "ALTER TABLE budget_reservations ADD COLUMN owner_id TEXT NOT NULL DEFAULT 'default-owner'"),
            ("fencing_token", "ALTER TABLE budget_reservations ADD COLUMN fencing_token INTEGER NOT NULL DEFAULT 1"),
            ("lease_until", "ALTER TABLE budget_reservations ADD COLUMN lease_until REAL NOT NULL DEFAULT 0"),
            ("core_attempt_id", "ALTER TABLE budget_reservations ADD COLUMN core_attempt_id TEXT"),
        ]
        for col, ddl in upgrades:
            if col not in cols:
                conn.execute(ddl)

        rl_cols = {
            r["name"]
            for r in conn.execute("PRAGMA table_info(rate_limit_policies)").fetchall()
        }
        if "approved_by_owner" not in rl_cols:
            conn.execute(
                "ALTER TABLE rate_limit_policies ADD COLUMN approved_by_owner INTEGER NOT NULL DEFAULT 0"
            )
        ev_cols = {
            r["name"]
            for r in conn.execute("PRAGMA table_info(rate_limit_events)").fetchall()
        }
        if "component" not in ev_cols:
            conn.execute(
                "ALTER TABLE rate_limit_events ADD COLUMN component TEXT NOT NULL DEFAULT 'automation'"
            )


# ---------------------------------------------------------------------------
# ASF-045 & ASF-058: Unified Persistent Rate Limiter
# ---------------------------------------------------------------------------


class PersistentRateLimiter:
    """SQLite WAL-backed rate limiter unified across AI Gateway, TTS, and Automation (ASF-058).

    - Counts ALL Core `usage` rows including story-scoped usage (no `story_id IS NULL` omission).
    - Blocks disabled providers (`providers.enabled == 0`) with `ProviderDisabledError`.
    - Fails closed (`AccountingVerificationError`) if Core DB cannot be queried in `LIVE` mode.
    - Blocks unconfigured LIVE providers unless Project Owner explicitly approved a policy
      (`approved_by_owner=True` or `owner_approved_live_default=True`).
    """

    def __init__(
        self,
        db_path: Path | None = None,
        *,
        clock: Callable[[], float] | None = None,
        allow_safe_live_default: bool = False,
        owner_approved_live_default: bool | None = None,
        sync_core_gateway: bool = True,
        core_tx_factory: Callable | None = None,
    ):
        self.db_path = (db_path or (DATA / "automation" / "limits.sqlite")).resolve()
        self._clock = clock or time
        self.owner_approved_live_default = (
            owner_approved_live_default
            if owner_approved_live_default is not None
            else allow_safe_live_default
        )
        self.sync_core_gateway = sync_core_gateway
        self._core_tx = core_tx_factory or transaction
        _ensure_limits_schema(self.db_path)

    def configure(self, provider: str, policy: RateLimitPolicy) -> None:
        now = self._clock()
        with automation_tx(self.db_path, write=True) as conn:
            conn.execute(
                """INSERT INTO rate_limit_policies(
                    provider, requests_per_minute, units_per_minute, window_seconds, approved_by_owner, updated_at
                ) VALUES(?,?,?,?,?,?)
                ON CONFLICT(provider) DO UPDATE SET
                    requests_per_minute=excluded.requests_per_minute,
                    units_per_minute=excluded.units_per_minute,
                    window_seconds=excluded.window_seconds,
                    approved_by_owner=excluded.approved_by_owner,
                    updated_at=excluded.updated_at""",
                (
                    provider,
                    policy.requests_per_minute,
                    policy.units_per_minute,
                    policy.window_seconds,
                    int(policy.approved_by_owner),
                    now,
                ),
            )

    def _query_core_provider_quota(
        self, provider: str, now: float, *, mode: Literal["MOCK", "LIVE"]
    ) -> tuple[int | None, int]:
        """Read (rpm_limit, recent_60s_all_usage) from Core DB.

        Counts BOTH standalone AND story-scoped usage (`ASF-058`).
        Raises `ProviderDisabledError` if provider is disabled.
        Raises `AccountingVerificationError` on DB failure in LIVE mode (`ASF-056`).
        """
        if not self.sync_core_gateway:
            return None, 0
        try:
            with self._core_tx() as q:
                prov = q("SELECT rpm, enabled FROM providers WHERE id=?", provider).first()
                if not prov:
                    return None, 0
                if not prov["enabled"]:
                    raise ProviderDisabledError(provider)
                # ASF-058: Count ALL usage for this provider in the last 60s (including story_id IS NOT NULL)
                recent = q(
                    "SELECT COUNT(*) AS n FROM usage WHERE provider=? AND created_at>?",
                    provider,
                    now - 60.0,
                ).first()["n"]
                return int(prov["rpm"]), int(recent)
        except ProviderDisabledError:
            raise
        except Exception as exc:
            if mode == "LIVE":
                raise _classify_db_error(exc) from exc
            return None, 0

    def acquire(
        self,
        provider: str,
        units: int = 1,
        *,
        mode: Literal["MOCK", "LIVE"] = "MOCK",
        component: Literal["ai", "tts", "automation"] = "automation",
    ) -> None:
        if units < 0:
            raise ValueError("units must be non-negative")
        now = self._clock()

        # Serialize cross-component/cross-process check+record via BEGIN IMMEDIATE on limits.sqlite
        with automation_tx(self.db_path, write=True) as conn:
            core_rpm, core_recent = self._query_core_provider_quota(provider, now, mode=mode)
            row = conn.execute(
                """SELECT requests_per_minute, units_per_minute, window_seconds, approved_by_owner
                FROM rate_limit_policies WHERE provider=?""",
                (provider,),
            ).fetchone()

            if row is not None:
                if mode == "LIVE" and core_rpm is None and not bool(row["approved_by_owner"]):
                    raise RateLimitConfigError(
                        provider,
                        "LIVE rate limit policy is not approved by Project Owner (ASF-058).",
                    )
                policy = RateLimitPolicy(
                    requests_per_minute=int(row["requests_per_minute"]),
                    units_per_minute=int(row["units_per_minute"]),
                    window_seconds=float(row["window_seconds"]),
                    approved_by_owner=bool(row["approved_by_owner"]),
                )
            elif core_rpm is not None:
                policy = RateLimitPolicy(
                    requests_per_minute=core_rpm,
                    units_per_minute=1_000_000,
                    window_seconds=60.0,
                    approved_by_owner=True,
                )
            elif mode == "LIVE":
                if not self.owner_approved_live_default:
                    raise RateLimitConfigError(
                        provider,
                        "LIVE provider quota is unconfigured and default is not approved by Project Owner (ASF-058).",
                    )
                policy = APPROVED_SAFE_LIVE_DEFAULT
            else:
                conn.execute(
                    "INSERT INTO rate_limit_events(provider, component, units, created_at) VALUES(?,?,?,?)",
                    (provider, component, units, now),
                )
                return

            effective_rpm = (
                min(policy.requests_per_minute, core_rpm)
                if core_rpm is not None
                else policy.requests_per_minute
            )
            cutoff = now - policy.window_seconds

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
            retry_after = (
                (float(oldest) + policy.window_seconds - now)
                if oldest is not None
                else policy.window_seconds
            )

            if active_requests + 1 > effective_rpm:
                raise RateLimitExceeded(provider, retry_after, reason="rpm_exceeded")
            if active_units + units > policy.units_per_minute:
                raise RateLimitExceeded(provider, retry_after, reason="units_exceeded")

            conn.execute(
                "INSERT INTO rate_limit_events(provider, component, units, created_at) VALUES(?,?,?,?)",
                (provider, component, units, now),
            )

    def snapshot(self, provider: str) -> dict:
        now = self._clock()
        core_rpm, core_recent = self._query_core_provider_quota(provider, now, mode="MOCK")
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
# ASF-044, ASF-055, ASF-056, ASF-057, ASF-059: Unified Persistent Budget Guard
# ---------------------------------------------------------------------------


@dataclass
class BudgetReservation:
    reservation_id: str
    scope: str
    reserved_microusd: int
    settled_microusd: int | None = None
    released: bool = False
    status: str = "pending"
    owner_id: str = "default-owner"
    fencing_token: int = 1
    lease_until: float = 0.0
    component: str = "automation"


class PersistentBudgetGuard:
    """Unified SQLite WAL-backed budget coordinator (ASF-044, ASF-055..057, ASF-059)."""

    def __init__(
        self,
        db_path: Path | None = None,
        *,
        clock: Callable[[], float] | None = None,
        sync_core_accounting: bool = True,
        owner_id: str | None = None,
        default_lease_seconds: float = 60.0,
        core_tx_factory: Callable | None = None,
    ):
        self.db_path = (db_path or (DATA / "automation" / "limits.sqlite")).resolve()
        self._clock = clock or time
        self.sync_core_accounting = sync_core_accounting
        self.owner_id = owner_id or f"worker-{uuid4().hex[:10]}"
        self.default_lease_seconds = default_lease_seconds
        self._core_tx = core_tx_factory or transaction
        _ensure_limits_schema(self.db_path)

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
        """Recover ONLY expired-lease pending reservations (`ASF-059`).

        Active leases (`lease_until > now`) belonging to live workers are NEVER touched.
        """
        now = self._clock()
        with automation_tx(self.db_path, write=True) as conn:
            cur = conn.execute(
                """UPDATE budget_reservations
                SET status='unknown:lease_expired', updated_at=?,
                    note='Lease expired without settlement; reservation retained'
                WHERE status='pending' AND lease_until <= ?""",
                (now, now),
            )
            return cur.rowcount

    def recover_owner(self, dead_owner_id: str) -> int:
        """Mark pending reservations of a confirmed dead/interrupted process as `unknown:interrupted`."""
        now = self._clock()
        with automation_tx(self.db_path, write=True) as conn:
            cur = conn.execute(
                """UPDATE budget_reservations
                SET status='unknown:interrupted', updated_at=?,
                    note='Owner process interrupted; reservation retained'
                WHERE status='pending' AND owner_id=?""",
                (now, dead_owner_id),
            )
            return cur.rowcount

    def renew_lease(
        self,
        reservation_id: str,
        *,
        owner_id: str | None = None,
        fencing_token: int,
        lease_seconds: float | None = None,
    ) -> bool:
        """Renew an active reservation lease only if `(owner_id, fencing_token)` match."""
        now = self._clock()
        owner = owner_id or self.owner_id
        new_until = now + (lease_seconds if lease_seconds is not None else self.default_lease_seconds)
        with automation_tx(self.db_path, write=True) as conn:
            cur = conn.execute(
                """UPDATE budget_reservations
                SET lease_until=?, updated_at=?
                WHERE reservation_id=? AND status='pending' AND owner_id=? AND fencing_token=? AND lease_until>?""",
                (new_until, now, reservation_id, owner, fencing_token, now),
            )
            return cur.rowcount == 1

    def reservation_state(self, reservation_id: str) -> str:
        """Classify reservation into ASF-059 canonical states."""
        now = self._clock()
        with automation_tx(self.db_path, write=False) as conn:
            row = conn.execute(
                "SELECT status, lease_until FROM budget_reservations WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(f"Unknown reservation_id: {reservation_id}")
        status = str(row["status"])
        if status == "pending":
            return "ACTIVE_LEASE" if float(row["lease_until"]) > now else "EXPIRED_LEASE"
        if status == "unknown:interrupted":
            return "INTERRUPTED"
        if status == "unknown:lease_expired":
            return "EXPIRED_LEASE"
        if status.startswith("unknown"):
            return "UNKNOWN_PROVIDER_RESULT"
        if status in ("settled", "reconciled"):
            return "SETTLED"
        return "RELEASED"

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

    def _verify_unified_core_provider_budget(
        self, conn, provider: str, estimated_microusd: int
    ) -> None:
        """Atomically verify shared Core provider budget + unmirrored Automation holds (`ASF-056`, `ASF-057`).

        Never swallows DB exceptions in LIVE mode; never double-counts mirrored `core_attempt_id` rows.
        """
        if not self.sync_core_accounting:
            return
        try:
            with self._core_tx() as q:
                prov = q("SELECT id, enabled, budget FROM providers WHERE id=?", provider).first()
                if not prov:
                    raise BudgetConfigError(
                        "invalid_provider", f"LIVE provider '{provider}' is not registered in Core providers."
                    )
                if not prov["enabled"]:
                    raise ProviderDisabledError(provider)
                core_totals = core_provider_balance(q, provider)
        except (BudgetConfigError, ProviderDisabledError):
            raise
        except Exception as exc:
            raise _classify_db_error(exc) from exc

        # Add ONLY automation reservations for this provider that are NOT already mirrored in Core `usage`
        unmirrored = conn.execute(
            """SELECT COALESCE(SUM(cost_microusd), 0) AS charged, COALESCE(SUM(reserved), 0) AS held
            FROM budget_reservations
            WHERE provider=? AND core_attempt_id IS NULL""",
            (provider,),
        ).fetchone()
        extra_charged = int(unmirrored["charged"])
        extra_held = int(unmirrored["held"])

        limit = int(core_totals["charged"] + core_totals["held"] + core_totals["available"]) - int(
            core_totals["exposure"]
        )
        unified_charged = int(core_totals["charged"]) + extra_charged
        unified_spent = unified_charged + int(core_totals["held"]) + extra_held
        unified_overrun = max(0, unified_charged - limit)
        unified_available = max(0, limit - unified_spent)

        if limit <= 0:
            raise BudgetExceededError(
                f"provider:{provider}", estimated_microusd, 0, reason="zero_budget"
            )
        if unified_overrun > 0:
            raise BudgetExceededError(
                f"provider:{provider}", estimated_microusd, unified_available, reason="core_provider_overrun"
            )
        if estimated_microusd > unified_available:
            raise BudgetExceededError(
                f"provider:{provider}", estimated_microusd, unified_available, reason="core_provider_budget"
            )

    def reserve(
        self,
        scope: str,
        estimated_microusd: int | None,
        *,
        provider: str = "mock_tts",
        mode: Literal["MOCK", "LIVE"] = "MOCK",
        component: Literal["ai", "tts", "automation"] = "automation",
        owner_id: str | None = None,
        lease_seconds: float | None = None,
        core_attempt_id: str | None = None,
    ) -> BudgetReservation:
        # ASF-055: Fail-closed for indeterminate cost or invalid provider in LIVE
        if estimated_microusd is None:
            raise BudgetConfigError("indeterminate_cost", "Estimated cost must be specified before reservation.")
        if estimated_microusd < 0:
            raise ValueError("estimated_microusd must be non-negative")
        if mode == "LIVE" and (not provider or not provider.strip()):
            raise BudgetConfigError("invalid_provider", "LIVE reservation requires a valid provider id.")

        now = self._clock()
        owner = owner_id or self.owner_id
        lease_until = now + (lease_seconds if lease_seconds is not None else self.default_lease_seconds)
        rid = uuid4().hex

        with automation_tx(self.db_path, write=True) as conn:
            limit_row = conn.execute(
                "SELECT limit_microusd FROM budget_scopes WHERE scope=?", (scope,)
            ).fetchone()

            if mode == "LIVE":
                # ASF-055: Fail-closed when budget scope is missing or zero
                if limit_row is None:
                    raise BudgetConfigError(
                        "missing_budget_scope",
                        f"LIVE budget scope '{scope}' is not configured (fail-closed ASF-055).",
                    )
                if int(limit_row["limit_microusd"]) == 0:
                    raise BudgetExceededError(scope, estimated_microusd, 0, reason="zero_budget")
                # ASF-056 & ASF-057: Atomic unified verification against Core provider ledger
                self._verify_unified_core_provider_budget(conn, provider, estimated_microusd)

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
                    reservation_id, scope, provider, component, mode, status, initial_hold, reserved,
                    cost_microusd, budget_excess, owner_id, fencing_token, lease_until, core_attempt_id,
                    note, created_at, updated_at
                ) VALUES(?,?,?,?,?, 'pending', ?, ?, NULL, 0, ?, 1, ?, ?, NULL, ?, ?)""",
                (
                    rid,
                    scope,
                    provider,
                    component,
                    mode,
                    estimated_microusd,
                    estimated_microusd,
                    owner,
                    lease_until,
                    core_attempt_id,
                    now,
                    now,
                ),
            )
        return BudgetReservation(
            reservation_id=rid,
            scope=scope,
            reserved_microusd=estimated_microusd,
            status="pending",
            owner_id=owner,
            fencing_token=1,
            lease_until=lease_until,
            component=component,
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
        """Keep reservation held when actual provider result is unknown."""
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
        """Release a pending reservation ONLY when verified that no provider call was made."""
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
        component: Literal["ai", "tts", "automation"] = "automation",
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
        estimated_microusd: int | None,
        *,
        provider: str = "mock_tts",
        mode: Literal["MOCK", "LIVE"] = "MOCK",
        component: Literal["ai", "tts", "automation"] = "automation",
        owner_id: str | None = None,
        lease_seconds: float | None = None,
        core_attempt_id: str | None = None,
    ) -> BudgetReservation:
        if estimated_microusd is None:
            raise BudgetConfigError("indeterminate_cost", "Estimated cost required.")
        if estimated_microusd < 0:
            raise ValueError("estimated_microusd must be non-negative")
        with self._lock:
            limit = self._limits.get(scope)
            if mode == "LIVE" and limit is None:
                raise BudgetConfigError("missing_budget_scope", f"Missing scope {scope}")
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
                component=component,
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
