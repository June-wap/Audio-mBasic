"""Final Hardening Regression & Concurrency Tests (ASF-055, ASF-056, ASF-057, ASF-058, ASF-059)."""

from __future__ import annotations

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

import pytest

from backend.app.automation import (
    AccountingVerificationError,
    BudgetConfigError,
    BudgetExceededError,
    PersistentBudgetGuard,
    PersistentRateLimiter,
    ProviderDisabledError,
    RateLimitConfigError,
    RateLimitExceeded,
    RateLimitPolicy,
)
from backend.app.db import transaction


# ---------------------------------------------------------------------------
# ASF-055: Missing Budget Scope, Zero Budget, Invalid Provider, Indeterminate Cost
# ---------------------------------------------------------------------------


def test_asf055_live_fail_closed_missing_scope_zero_budget_and_invalid_provider(tmp_path):
    db_path = tmp_path / "asf055.sqlite"
    guard = PersistentBudgetGuard(db_path=db_path, sync_core_accounting=True)

    # 1. Missing budget scope -> BudgetConfigError (fail-closed)
    with pytest.raises(BudgetConfigError) as exc1:
        guard.reserve("batch:missing", 100, provider="openai", mode="LIVE")
    assert exc1.value.code == "missing_budget_scope"

    # 2. Indeterminate cost (None) -> BudgetConfigError
    guard.set_limit("batch:zero", 0)
    with pytest.raises(BudgetConfigError) as exc2:
        guard.reserve("batch:zero", None, provider="openai", mode="LIVE")
    assert exc2.value.code == "indeterminate_cost"

    # 3. Zero budget -> BudgetExceededError(zero_budget)
    with pytest.raises(BudgetExceededError) as exc3:
        guard.reserve("batch:zero", 10, provider="openai", mode="LIVE")
    assert exc3.value.reason == "zero_budget"

    # 4. Unregistered / invalid LIVE provider -> BudgetConfigError(invalid_provider)
    guard.set_limit("batch:ok", 5000)
    with pytest.raises(BudgetConfigError) as exc4:
        guard.reserve("batch:ok", 100, provider="unknown_provider", mode="LIVE")
    assert exc4.value.code == "invalid_provider"

    # 5. Disabled Core provider -> ProviderDisabledError
    with transaction(True) as q:
        q("INSERT INTO providers(id,kind,enabled,rpm,budget) VALUES('openai','openai',0,10,5000)")
    with pytest.raises(ProviderDisabledError):
        guard.reserve("batch:ok", 100, provider="openai", mode="LIVE")


# ---------------------------------------------------------------------------
# ASF-056: Accounting Failure in LIVE (db_locked, db_unavailable, query_error)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "exc_factory,expected_code",
    [
        (lambda: sqlite3.OperationalError("database is locked"), "db_locked"),
        (lambda: sqlite3.OperationalError("unable to open database file"), "db_unavailable"),
        (lambda: RuntimeError("malformed accounting query"), "accounting_query_error"),
    ],
)
def test_asf056_live_accounting_failure_blocks_provider_call(tmp_path, exc_factory, expected_code):
    @contextmanager
    def failing_tx(*_args, **_kwargs):
        raise exc_factory()
        yield  # pragma: no cover

    db_path = tmp_path / f"asf056_{expected_code}.sqlite"
    guard = PersistentBudgetGuard(
        db_path=db_path, sync_core_accounting=True, core_tx_factory=failing_tx
    )
    guard.set_limit("batch:live", 10_000)

    provider_called = False
    with pytest.raises(AccountingVerificationError) as exc_info:
        guard.reserve("batch:live", 100, provider="openai", mode="LIVE")
        provider_called = True  # pragma: no cover
    assert exc_info.value.code == expected_code
    assert provider_called is False


# ---------------------------------------------------------------------------
# ASF-057: Unified Persistent Accounting (Concurrent AI/TTS/Automation, Zero Double-Count)
# ---------------------------------------------------------------------------


def test_asf057_unified_accounting_concurrent_components_and_no_double_counting(tmp_path):
    db_path = tmp_path / "asf057.sqlite"
    with transaction(True) as q:
        q("INSERT INTO providers(id,kind,enabled,rpm,budget) VALUES('openai','openai',1,100,500)")
        # Existing Core AI Gateway usage: 200 charged (attempt 'core-a1')
        q(
            """INSERT INTO usage(attempt_id,provider,model,status,task,created_at,reserved,cost_microusd)
            VALUES('core-a1','openai','gpt-4o-mini','ok','P01',1700000000.0,0,200)"""
        )

    guard = PersistentBudgetGuard(db_path=db_path, sync_core_accounting=True)
    guard.set_limit("batch:unified", 1000)

    # Record a mirrored entry referencing core_attempt_id='core-a1' -> MUST NOT double-count 200!
    mirrored = guard.reserve(
        "batch:unified",
        200,
        provider="openai",
        mode="LIVE",
        component="ai",
        core_attempt_id="core-a1",
    )
    guard.settle(mirrored.reservation_id, 200)

    # Remaining Core provider budget is 500 - 200 = 300 (NOT 100!)
    # Race 9 concurrent AI + TTS + Automation requests of 100 microUSD each -> exactly 3 succeed!
    components = ["ai", "tts", "automation"] * 3

    def _try(idx: int) -> bool:
        try:
            guard.reserve(
                "batch:unified",
                100,
                provider="openai",
                mode="LIVE",
                component=components[idx],  # type: ignore[arg-type]
            )
            return True
        except BudgetExceededError:
            return False

    with ThreadPoolExecutor(max_workers=9) as pool:
        results = list(pool.map(_try, range(9)))

    assert sum(results) == 3


# ---------------------------------------------------------------------------
# ASF-058: Unified Rate Limit (Story-Scoped Usage, Disabled Provider, Unapproved LIVE, Concurrency)
# ---------------------------------------------------------------------------


def test_asf058_unified_rate_limit_story_usage_disabled_provider_and_concurrency(tmp_path):
    db_path = tmp_path / "asf058.sqlite"
    now = [1_700_000_000.0]

    # 1. Story-scoped usage (story_id IS NOT NULL) MUST be counted toward provider RPM!
    with transaction(True) as q:
        q("INSERT INTO providers(id,kind,enabled,rpm,budget) VALUES('openai','openai',1,3,1000000)")
        q("INSERT INTO stories(id,title) VALUES('story-rl-1','Test')")
        q(
            """INSERT INTO usage(attempt_id,provider,model,status,task,created_at,reserved,cost_microusd,story_id)
            VALUES('u-story-1','openai','gpt-4o-mini','ok','P06',?,0,10,'story-rl-1')""",
            now[0] - 5.0,
        )

    limiter = PersistentRateLimiter(db_path=db_path, clock=lambda: now[0], sync_core_gateway=True)
    # RPM is 3 and 1 story-scoped usage already exists -> only 2 more concurrent requests may pass!
    def _try(_i: int) -> bool:
        try:
            limiter.acquire("openai", units=1, mode="LIVE", component="tts")
            return True
        except RateLimitExceeded:
            return False

    with ThreadPoolExecutor(max_workers=6) as pool:
        outcomes = list(pool.map(_try, range(6)))
    assert sum(outcomes) == 2

    # 2. Disabled provider MUST be blocked immediately
    with transaction(True) as q:
        q("UPDATE providers SET enabled=0 WHERE id='openai'")
    with pytest.raises(ProviderDisabledError):
        limiter.acquire("openai", units=1, mode="LIVE")

    # 3. Unapproved LIVE policy (approved_by_owner=False) MUST be rejected
    limiter_unapproved = PersistentRateLimiter(
        db_path=db_path, clock=lambda: now[0], sync_core_gateway=False, owner_approved_live_default=False
    )
    limiter_unapproved.configure(
        "gemini_live", RateLimitPolicy(requests_per_minute=10, approved_by_owner=False)
    )
    with pytest.raises(RateLimitConfigError):
        limiter_unapproved.acquire("gemini_live", units=1, mode="LIVE")


# ---------------------------------------------------------------------------
# ASF-059: Lease-Aware Reservation Recovery & Concurrent Multi-Process Startup
# ---------------------------------------------------------------------------


def test_asf059_lease_aware_recovery_protects_active_workers_on_concurrent_startup(tmp_path):
    db_path = tmp_path / "asf059.sqlite"
    now = [1_700_000_000.0]

    worker_a = PersistentBudgetGuard(
        db_path=db_path, clock=lambda: now[0], sync_core_accounting=False, owner_id="proc-A", default_lease_seconds=30.0
    )
    worker_b = PersistentBudgetGuard(
        db_path=db_path, clock=lambda: now[0], sync_core_accounting=False, owner_id="proc-B", default_lease_seconds=30.0
    )
    worker_a.set_limit("batch:lease", 2000)

    # Worker A acquires active lease (valid until now+30)
    r_active = worker_a.reserve("batch:lease", 400, provider="openai", mode="LIVE", lease_seconds=30.0)
    # Worker A also has a settled reservation
    r_settled = worker_a.reserve("batch:lease", 200, provider="openai", mode="LIVE", lease_seconds=30.0)
    worker_a.settle(r_settled.reservation_id, 180)
    # Worker A has an unknown provider result
    r_unknown = worker_a.reserve("batch:lease", 150, provider="openai", mode="LIVE", lease_seconds=30.0)
    worker_a.mark_unknown(r_unknown.reservation_id, reason="http_504")

    assert worker_a.reservation_state(r_active.reservation_id) == "ACTIVE_LEASE"
    assert worker_a.reservation_state(r_settled.reservation_id) == "SETTLED"
    assert worker_a.reservation_state(r_unknown.reservation_id) == "UNKNOWN_PROVIDER_RESULT"

    # Concurrent startup: Worker B runs recover_pending() while Worker A's lease is STILL ACTIVE!
    # MUST NOT touch Worker A's active lease!
    assert worker_b.recover_pending() == 0
    assert worker_a.reservation_state(r_active.reservation_id) == "ACTIVE_LEASE"

    # Worker B cannot renew Worker A's lease (wrong owner_id / fencing_token)
    assert worker_b.renew_lease(r_active.reservation_id, owner_id="proc-B", fencing_token=1) is False
    # Worker A CAN renew its own active lease
    assert worker_a.renew_lease(r_active.reservation_id, owner_id="proc-A", fencing_token=1, lease_seconds=20.0) is True

    # Advance clock past renewed lease (now + 25s) -> lease expired -> recovery transitions ONLY expired lease
    now[0] += 25.0
    assert worker_a.reservation_state(r_active.reservation_id) == "EXPIRED_LEASE"
    assert worker_b.recover_pending() == 1
    assert worker_b.reservation_state(r_active.reservation_id) == "EXPIRED_LEASE"
    # Hold is preserved until reconciled
    assert worker_b.balance("batch:lease")["held"] == 400 + 150

    # Interrupted process recovery via recover_owner()
    r_dead = worker_b.reserve("batch:lease", 100, provider="openai", mode="LIVE", lease_seconds=60.0)
    assert worker_a.recover_owner("proc-B") == 1
    assert worker_a.reservation_state(r_dead.reservation_id) == "INTERRUPTED"
    assert worker_a.balance("batch:lease")["held"] == 400 + 150 + 100
