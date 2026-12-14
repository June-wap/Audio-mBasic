"""V1.2 Architecture & Integration Contract Tests (Agent C).

Covers:
- V12-004: Unified Execution Contract (ACCOUNT/LOCAL/API/MOCK) & orthogonality of
  connection_mode vs data_mode (MOCK/LIVE) + ZERO-SURPRISE-BILLING policy.
- V12-008: Multi-process GPUCoordinator (SQLite WAL lease, heartbeat, stale lease recovery,
  monotonic fencing token, and strict unload verification before granting GPU).
- V12-010: Migration 007 (`006 -> 007` clean upgrade without duplicate `base_url`),
  Agent isolation matrix, and Shared V1.2 System API endpoints.
"""

from __future__ import annotations

import multiprocessing
import sqlite3
import time
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from backend.app.api import app
from backend.app.core.execution_contract import (
    ExecutionContractError,
    execution_contract_snapshot,
    infer_connection_mode,
    resolve_execution_descriptor,
    validate_zero_surprise_billing,
)
from backend.app.core.gpu_coordinator import (
    GPUBusyError,
    GPUCoordinator,
    GPUFencingError,
    GPUUnloadError,
)


def _child_hold_gpu(db_path_str: str, ready_q, release_ev) -> None:
    """Spawned child process that acquires `llm_local` and holds it until signaled."""
    coord = GPUCoordinator(
        db_path=Path(db_path_str),
        default_lease_ttl_s=2.0,
        default_heartbeat_interval_s=0.15,
    )
    coord.register_unload_hook("llm_local", lambda: True, verify_hook=lambda: True)
    with coord.acquire("llm_local", owner_id="child-proc-1") as lease:
        ready_q.put((lease.owner_id, lease.fencing_token))
        release_ev.wait(timeout=10.0)


def _child_try_nonblocking(db_path_str: str, result_q) -> None:
    """Spawned child process that attempts non-blocking acquire while GPU is busy."""
    coord = GPUCoordinator(db_path=Path(db_path_str))
    coord.register_unload_hook("llm_local", lambda: True, verify_hook=lambda: True)
    try:
        with coord.acquire("llm_local", blocking=False, owner_id="child-proc-2"):
            result_q.put("ACQUIRED")
    except GPUBusyError:
        result_q.put("BUSY")


# ---------------------------------------------------------------------------
# V12-004: Unified Execution Contract & Zero-Surprise-Billing
# ---------------------------------------------------------------------------


def test_v12_004_unified_execution_contract_separates_connection_and_data_mode():
    mock_desc = resolve_execution_descriptor("MOCK")
    assert mock_desc.connection_mode == "MOCK"
    assert mock_desc.auth_mode == "MOCK"
    assert mock_desc.data_mode == "MOCK"
    assert mock_desc.simulation is True
    assert mock_desc.is_mock is True
    assert mock_desc.is_paid_api is False

    local_desc = resolve_execution_descriptor("LOCAL", unit_price_microusd=0)
    assert local_desc.connection_mode == "LOCAL"
    assert local_desc.auth_mode == "LOCAL_LOOPBACK"
    assert local_desc.data_mode == "LIVE"
    assert local_desc.simulation is False
    assert local_desc.is_mock is False
    assert local_desc.is_paid_api is False

    account_desc = resolve_execution_descriptor("ACCOUNT", unit_price_microusd=0)
    assert account_desc.connection_mode == "ACCOUNT"
    assert account_desc.auth_mode == "OAUTH_SIWC"
    assert account_desc.data_mode == "LIVE"
    assert account_desc.simulation is False
    assert account_desc.is_paid_api is False

    api_paid = resolve_execution_descriptor("API", unit_price_microusd=500)
    assert api_paid.connection_mode == "API"
    assert api_paid.auth_mode == "API_KEY"
    assert api_paid.data_mode == "LIVE"
    assert api_paid.is_paid_api is True

    # Invalid combinations rejected
    with pytest.raises(ExecutionContractError) as exc1:
        resolve_execution_descriptor("MOCK", data_mode="LIVE")
    assert exc1.value.code == "mode_mismatch"

    with pytest.raises(ExecutionContractError) as exc2:
        resolve_execution_descriptor("LOCAL", data_mode="MOCK")
    assert exc2.value.code == "mode_mismatch"

    assert infer_connection_mode("openai_account") == "ACCOUNT"
    assert infer_connection_mode("local_piper") == "LOCAL"
    assert infer_connection_mode("local_ollama") == "LOCAL"
    assert infer_connection_mode("openai") == "API"
    assert infer_connection_mode("mock") == "MOCK"


def test_v12_004_zero_surprise_billing_blocks_unapproved_paid_fallback_and_auto_purchase():
    # Auto credit purchase is always forbidden
    with pytest.raises(ExecutionContractError) as auto_err:
        validate_zero_surprise_billing("ACCOUNT", None, auto_purchase_credits=True)
    assert auto_err.value.code == "auto_purchase_forbidden"

    # ACCOUNT -> paid API blocked when allow_paid_fallback=False
    with pytest.raises(ExecutionContractError) as blk1:
        validate_zero_surprise_billing(
            "ACCOUNT",
            "API",
            allow_fallback=True,
            allow_paid_fallback=False,
            paid_approved=True,
            fallback_unit_price_microusd=1000,
        )
    assert blk1.value.code == "paid_fallback_blocked"

    # LOCAL -> paid API blocked when paid_approved=False even if allow_paid_fallback=True
    with pytest.raises(ExecutionContractError) as blk2:
        validate_zero_surprise_billing(
            "LOCAL",
            "API",
            allow_fallback=True,
            allow_paid_fallback=True,
            paid_approved=False,
            fallback_unit_price_microusd=1000,
        )
    assert blk2.value.code == "paid_fallback_unapproved"

    # Budget exceeded blocked
    with pytest.raises(ExecutionContractError) as blk3:
        validate_zero_surprise_billing(
            "ACCOUNT",
            "API",
            allow_fallback=True,
            allow_paid_fallback=True,
            paid_approved=True,
            fallback_unit_price_microusd=1000,
            budget_available_microusd=500,
            estimated_cost_microusd=600,
        )
    assert blk3.value.code == "paid_fallback_budget_exceeded"

    # Mixing MOCK with non-MOCK blocked
    with pytest.raises(ExecutionContractError) as blk4:
        validate_zero_surprise_billing("MOCK", "LOCAL", allow_fallback=True)
    assert blk4.value.code == "mock_fallback_forbidden"

    # Explicitly approved + within budget passes
    validate_zero_surprise_billing(
        "ACCOUNT",
        "API",
        allow_fallback=True,
        allow_paid_fallback=True,
        paid_approved=True,
        fallback_unit_price_microusd=1000,
        budget_available_microusd=2000,
        estimated_cost_microusd=500,
    )

    # ACCOUNT -> LOCAL ($0) allowed when allow_fallback=True (no paid API)
    validate_zero_surprise_billing(
        "ACCOUNT",
        "LOCAL",
        allow_fallback=True,
        allow_paid_fallback=False,
    )


# ---------------------------------------------------------------------------
# V12-008: Multi-Process GPU Lease, Heartbeat, Recovery, Fencing & Unload Check
# ---------------------------------------------------------------------------


def test_v12_008_gpu_unload_verification_blocks_grant_until_verified(tmp_path: Path):
    coord = GPUCoordinator(db_path=tmp_path / "gpu_unload.sqlite")

    # Acquire llm_local initially (no prior slot -> no unload needed)
    with coord.acquire("llm_local") as lease1:
        assert lease1.fencing_token == 1
        assert lease1.unload_verified is True

    with sqlite3.connect(coord.db_path) as conn:
        conn.execute("UPDATE gpu_leases SET unload_verified=0")
    # 1. No unload hook registered -> MUST reject granting llm_local
    with pytest.raises(GPUUnloadError):
        with coord.acquire("llm_local"):
            pass
    assert coord.active_slot is None
    assert coord.status()["last_slot"] == "llm_local"
    assert coord.status()["unload_verified"] is False

    # 2. Unload hook returns False -> MUST reject granting llm_local
    coord.register_unload_hook("llm_local", lambda: False)
    with pytest.raises(GPUUnloadError):
        with coord.acquire("llm_local"):
            pass
    assert coord.active_slot is None
    assert coord.status()["unload_verified"] is False

    coord.register_unload_hook("llm_local", lambda: True)
    with pytest.raises(GPUUnloadError):
        with coord.acquire("llm_local"):
            pytest.fail()
    # 3. Unload hook returns True, but verify_hook returns False -> MUST reject
    coord.register_unload_hook("llm_local", lambda: True, verify_hook=lambda: False)
    with pytest.raises(GPUUnloadError):
        with coord.acquire("llm_local"):
            pass
    assert coord.active_slot is None

    # 4. Both unload_hook and verify_hook return True -> GPU granted!
    coord.register_unload_hook("llm_local", lambda: True, verify_hook=lambda: True)
    with coord.acquire("llm_local") as lease2:
        assert lease2.slot == "llm_local"
        assert lease2.unload_verified is True
        assert lease2.fencing_token > lease1.fencing_token
        assert coord.active_slot == "llm_local"


def test_v12_008_gpu_heartbeat_stale_recovery_and_fencing_invalidation(tmp_path: Path):
    now = [1000.0]

    def fake_clock() -> float:
        return now[0]

    coord = GPUCoordinator(
        db_path=tmp_path / "gpu_recovery.sqlite",
        default_lease_ttl_s=10.0,
        default_heartbeat_interval_s=60.0,  # manual renew test
        clock=fake_clock,
    )
    coord.register_unload_hook("llm_local", lambda: True, verify_hook=lambda: True)

    # Claim manually via low-level to simulate a crashed holder that stops renewing
    claimed, token1, _, _, _ = coord._try_claim_slot("llm_local", "crashed-worker", 10.0)
    assert claimed is True
    assert token1 == 1
    assert coord.verify_fencing("crashed-worker", token1) is True

    # Heartbeat renew extends lease_until
    now[0] = 1005.0
    assert coord.renew("crashed-worker", token1, lease_ttl_s=10.0) is True
    assert coord.status()["lease_until"] == pytest.approx(1015.0)

    # Advance past lease_until -> crashed-worker lease expires
    now[0] = 1020.0
    assert coord.verify_fencing("crashed-worker", token1) is False
    assert coord.renew("crashed-worker", token1) is False

    # New worker acquires llm_local -> automatically recovers stale lease, bumps fencing token,
    # and runs verified unload of crashed-worker's `llm_local`
    with coord.acquire("llm_local", owner_id="healthy-worker", lease_ttl_s=15.0) as lease2:
        assert lease2.fencing_token > token1
        assert lease2.verify() is True
        assert coord.status()["recovered_count"] == 1

        # Stale worker cannot release or renew healthy-worker's lease
        assert coord.release("crashed-worker", token1, slot="llm_local") is False
        assert lease2.verify() is True

    # After healthy-worker exits, lease is released and fencing token invalidated
    with pytest.raises(GPUFencingError):
        lease2.assert_valid()


def test_v12_008_gpu_multiprocess_mutual_exclusion_and_heartbeat(tmp_path: Path):
    db_file = tmp_path / "mp_gpu_lease.sqlite"
    ctx = multiprocessing.get_context("spawn")
    ready_q = ctx.Queue()
    release_ev = ctx.Event()
    result_q = ctx.Queue()

    p1 = ctx.Process(target=_child_hold_gpu, args=(str(db_file), ready_q, release_ev))
    p1.start()
    try:
        owner1, token1 = ready_q.get(timeout=10.0)
        assert owner1 == "child-proc-1"
        assert token1 == 1

        # Second independent OS process must see GPU as BUSY
        p2 = ctx.Process(target=_child_try_nonblocking, args=(str(db_file), result_q))
        p2.start()
        p2.join(timeout=10.0)
        assert p2.exitcode == 0
        assert result_q.get(timeout=5.0) == "BUSY"

        # Wait slightly for child heartbeat to renew lease_until
        coord = GPUCoordinator(db_path=db_file)
        st_before = coord.status()
        time.sleep(0.35)
        st_after = coord.status()
        assert st_after["heartbeat_at"] >= st_before["heartbeat_at"]
        assert st_after["active_slot"] == "llm_local"
    finally:
        release_ev.set()
        p1.join(timeout=10.0)

    assert p1.exitcode == 0
    coord_final = GPUCoordinator(db_path=db_file)
    assert coord_final.active_slot is None


# ---------------------------------------------------------------------------
# V12-010: Migration 007 & Shared V1.2 API + Agent Isolation
# ---------------------------------------------------------------------------


def test_v12_010_migration_007_upgrade_and_schema_integrity(tmp_path: Path, monkeypatch):
    # Test clean upgrade 001 -> 006 -> 007 on an isolated SQLite database
    from sqlalchemy import URL, create_engine

    db_path = tmp_path / "mig_test.sqlite"
    isolated_engine = create_engine(URL.create("sqlite", database=str(db_path)))
    monkeypatch.setattr("backend.app.db.engine", isolated_engine)
    cfg = Config("alembic.ini")

    try:
        # Upgrade to 006 first, insert V1.1 mock provider/model/route, then upgrade to 007
        command.upgrade(cfg, "006")
        conn = sqlite3.connect(str(db_path))
        try:
            conn.execute(
                "INSERT INTO providers(id,kind,base_url,credential_ref,enabled,timeout,budget,rpm) "
                "VALUES('mock','mock',NULL,NULL,1,30,0,60)"
            )
            conn.execute(
                "INSERT INTO models(id,provider,name,input_price,output_price) "
                "VALUES('m-mock','mock','mock-1',0,0)"
            )
            conn.execute(
                "INSERT INTO routes(task,primary_model,fallback_model,options_json) "
                "VALUES('P01','m-mock',NULL,'{\"allow_fallback\":false}')"
            )
            conn.commit()
        finally:
            conn.close()

        command.upgrade(cfg, "head")

        conn = sqlite3.connect(str(db_path))
        try:
            assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
            rev = conn.execute("SELECT version_num FROM alembic_version").fetchone()[0]
            assert rev == "009"
            assert conn.execute("SELECT COUNT(*) FROM script_queue").fetchone()[0] == 0
            assert {"elapsed_ms", "retry_index"} <= {r[1] for r in conn.execute("PRAGMA table_info(usage)")}

            prov_cols = {r[1] for r in conn.execute("PRAGMA table_info(providers)").fetchall()}
            assert {"base_url", "auth_mode"}.issubset(prov_cols)
            route_cols = {r[1] for r in conn.execute("PRAGMA table_info(routes)").fetchall()}
            assert "execution_mode" in route_cols
            sess_cols = {r[1] for r in conn.execute("PRAGMA table_info(account_sessions)").fetchall()}
            assert {"provider", "auth_mode", "account_id", "email", "scope", "status", "quota_reset_at", "updated_at"}.issubset(sess_cols)
            # Ensure no raw token columns exist in SQLite
            assert "access_token" not in sess_cols
            assert "refresh_token" not in sess_cols

            # Backfill verified
            assert conn.execute("SELECT auth_mode FROM providers WHERE id='mock'").fetchone()[0] == "MOCK"
            assert conn.execute("SELECT execution_mode FROM routes WHERE task='P01'").fetchone()[0] == "MOCK"
        finally:
            conn.close()
    finally:
        isolated_engine.dispose()


def test_v12_010_shared_api_and_agent_isolation_uniqueness():
    snap = execution_contract_snapshot()
    assert snap["contract_version"] == "1.2.0"
    assert snap["v11_baseline_preserved"] is True
    assert snap["parallel_development_policy"]["local_tts_depends_on_account_mode"] is False
    assert snap["billing_policy"]["zero_surprise_billing"] is True

    # Verify every agent has unique worktree, port, database, and output_dir
    agents = snap["agent_isolation"]
    assert set(agents.keys()) == {"agent_a", "agent_b", "agent_c", "agent_d", "agent_e"}
    ports = [a["port"] for a in agents.values()]
    worktrees = [a["worktree"] for a in agents.values()]
    dbs = [a["database"] for a in agents.values()]
    outputs = [a["output_dir"] for a in agents.values()]
    assert len(set(ports)) == len(ports)
    assert len(set(worktrees)) == len(worktrees)
    assert len(set(dbs)) == len(dbs)
    assert len(set(outputs)) == len(outputs)

    # Shared API endpoints accessible with standard session guard
    with TestClient(app, base_url="http://127.0.0.1:8100") as client:
        sess = client.get("/api/v1/session")
        assert sess.status_code == 200

        r_contract = client.get("/api/v1/system/execution-contract")
        assert r_contract.status_code == 200
        assert r_contract.json()["contract_version"] == "1.2.0"

        r_gpu = client.get("/api/v1/system/gpu-lease")
        assert r_gpu.status_code == 200
        assert "fencing_token" in r_gpu.json()
        assert r_gpu.json()["active_slot"] is None

        r_diag = client.get("/api/v1/system/diagnostics")
        assert r_diag.status_code == 200
        diag = r_diag.json()
        assert diag["database"]["schema_revision"] == "009"
        assert "gpu_lease" in diag
        assert diag["v12_contract_version"] == "1.2.0"
