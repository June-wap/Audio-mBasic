"""V1.2 Multi-Process GPU / VRAM Lease Coordinator for RTX 4050 6 GB (V12-008).

Guarantees:
1. Cross-process mutual exclusion backed by SQLite WAL (`BEGIN IMMEDIATE`).
2. Monotonic `fencing_token` to invalidate stale/zombied GPU holders.
3. Automatic background heartbeat renewing `lease_until` while active.
4. Stale lease recovery when a holder crashes or stops heartbeating.
5. Strict unload verification: GPU is NEVER granted to a recovered worker
   unless the previous slot's unload hook AND verification hook explicitly return `True`.
"""

from __future__ import annotations

import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterator, Literal
from uuid import uuid4

from ..db import DATA

GPUSlot = Literal["llm_local","tts_f5","whisper"]
VALID_GPU_SLOTS: frozenset[str] = frozenset({"llm_local","tts_f5","whisper"})


class GPUBusyError(RuntimeError):
    """Raised when GPU slot is already held by another active lease."""


class GPUUnloadError(RuntimeError):
    """Raised when switching GPU slots fails to verify VRAM unload of the previous slot."""


class GPUFencingError(RuntimeError):
    """Raised when a caller attempts to use or renew a lease with a stale fencing token."""


@dataclass(frozen=True)
class GPULease:
    """Active GPU lease handle returned by `GPUCoordinator.acquire()`."""

    slot: GPUSlot
    owner_id: str
    fencing_token: int
    acquired_at: float
    lease_until: float
    unload_verified: bool
    _coordinator: GPUCoordinator

    def verify(self) -> bool:
        """Check against SQLite WAL that this owner + fencing token still holds the GPU."""
        return self._coordinator.verify_fencing(self.owner_id, self.fencing_token)

    def assert_valid(self) -> None:
        if not self.verify():
            raise GPUFencingError(
                f"GPU lease fencing token {self.fencing_token} cho owner '{self.owner_id}' đã hết hiệu lực."
            )


def _default_gpu_lease_db() -> Path:
    env_path = os.getenv("ASF_GPU_LEASE_DB")
    if env_path:
        if not Path(env_path).is_absolute():
            raise ValueError("ASF_GPU_LEASE_DB must be absolute")
        return Path(env_path).resolve()
    return (DATA / "automation" / "gpu_lease.sqlite").resolve()


class GPUCoordinator:
    """Multi-process SQLite WAL exclusive GPU lease manager with heartbeat, fencing, and unload verification."""

    def __init__(
        self,
        db_path: Path | str | None = None,
        *,
        default_lease_ttl_s: float = 30.0,
        default_heartbeat_interval_s: float = 5.0,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.db_path = Path(db_path).resolve() if db_path is not None else _default_gpu_lease_db()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.default_lease_ttl_s = max(0.2, float(default_lease_ttl_s))
        self.default_heartbeat_interval_s = max(0.05, float(default_heartbeat_interval_s))
        self._clock = clock or time.time
        self._local_lock = threading.RLock()
        self._unload_hooks: dict[GPUSlot, Callable[[], bool]] = {}
        self._verify_hooks: dict[GPUSlot, Callable[[], bool]] = {}
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=5.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=5000")
        conn.execute("PRAGMA synchronous=NORMAL")
        return conn

    def _init_schema(self) -> None:
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS gpu_leases (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    slot TEXT,
                    last_slot TEXT,
                    owner_id TEXT,
                    fencing_token INTEGER NOT NULL DEFAULT 0,
                    lease_until REAL,
                    heartbeat_at REAL,
                    acquired_at REAL,
                    unload_verified INTEGER NOT NULL DEFAULT 1,
                    recovered_count INTEGER NOT NULL DEFAULT 0,
                    updated_at REAL NOT NULL
                )
                """
            )
            conn.execute(
                """
                INSERT OR IGNORE INTO gpu_leases (
                    id, slot, last_slot, owner_id, fencing_token,
                    lease_until, heartbeat_at, acquired_at,
                    unload_verified, recovered_count, updated_at
                ) VALUES (1, NULL, NULL, NULL, 0, NULL, NULL, NULL, 1, 0, ?)
                """,
                (self._clock(),),
            )
            conn.execute("COMMIT")
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()

    def register_unload_hook(
        self,
        slot: GPUSlot,
        hook: Callable[[], bool],
        *,
        verify_hook: Callable[[], bool] | None = None,
    ) -> None:
        if slot not in VALID_GPU_SLOTS:
            raise ValueError(f"Unsupported GPU slot: {slot}")
        with self._local_lock:
            self._unload_hooks[slot] = hook
            if verify_hook is not None:
                self._verify_hooks[slot] = verify_hook
            else:
                self._verify_hooks.pop(slot, None)

    def register_verify_hook(self, slot: GPUSlot, verify_hook: Callable[[], bool]) -> None:
        if slot not in VALID_GPU_SLOTS:
            raise ValueError(f"Unsupported GPU slot: {slot}")
        with self._local_lock:
            self._verify_hooks[slot] = verify_hook

    def status(self) -> dict[str, Any]:
        """Return current multi-process GPU lease state (safe for diagnostics API)."""
        now = self._clock()
        conn = self._connect()
        try:
            row = conn.execute("SELECT * FROM gpu_leases WHERE id = 1").fetchone()
            if row is None:
                return {
                    "active_slot": None,
                    "last_slot": None,
                    "owner_id": None,
                    "fencing_token": 0,
                    "lease_expired": False,
                    "unload_verified": True,
                    "recovered_count": 0,
                    "db_path": str(self.db_path),
                }
            active_slot = row["slot"]
            lease_until = row["lease_until"]
            expired = bool(active_slot is not None and lease_until is not None and lease_until <= now)
            return {
                "active_slot": None if expired else active_slot,
                "raw_slot": active_slot,
                "last_slot": row["last_slot"],
                "owner_id": None if expired else row["owner_id"],
                "fencing_token": int(row["fencing_token"]),
                "lease_until": lease_until,
                "heartbeat_at": row["heartbeat_at"],
                "acquired_at": row["acquired_at"],
                "lease_expired": expired,
                "unload_verified": bool(row["unload_verified"]),
                "recovered_count": int(row["recovered_count"]),
                "db_path": str(self.db_path),
            }
        finally:
            conn.close()

    @property
    def active_slot(self) -> GPUSlot | None:
        return self.status()["active_slot"]

    def verify_fencing(self, owner_id: str, fencing_token: int) -> bool:
        """Verify that (owner_id, fencing_token) currently holds an unexpired GPU lease."""
        now = self._clock()
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT owner_id, fencing_token, slot, lease_until FROM gpu_leases WHERE id = 1"
            ).fetchone()
            if row is None or row["slot"] is None:
                return False
            if row["owner_id"] != owner_id or int(row["fencing_token"]) != int(fencing_token):
                return False
            return row["lease_until"] is not None and float(row["lease_until"]) > now
        finally:
            conn.close()

    def renew(self, owner_id: str, fencing_token: int, lease_ttl_s: float | None = None) -> bool:
        """Heartbeat-extend the active lease only if owner_id and fencing_token still match."""
        ttl = self.default_lease_ttl_s if lease_ttl_s is None else max(0.2, float(lease_ttl_s))
        now = self._clock()
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            cur = conn.execute(
                """
                UPDATE gpu_leases
                SET lease_until = ?, heartbeat_at = ?, updated_at = ?
                WHERE id = 1
                  AND slot IS NOT NULL
                  AND owner_id = ?
                  AND fencing_token = ?
                  AND lease_until > ?
                """,
                (now + ttl, now, now, owner_id, int(fencing_token), now),
            )
            changed = cur.rowcount == 1
            conn.execute("COMMIT")
            return changed
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()

    def recover_stale_lease(self) -> bool:
        """Reclaim an expired GPU lease from a crashed/stalled process and bump fencing token."""
        now = self._clock()
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM gpu_leases WHERE id = 1").fetchone()
            if row is None or row["slot"] is None or row["lease_until"] is None or float(row["lease_until"]) > now:
                conn.execute("COMMIT")
                return False
            expired_slot = row["slot"]
            next_token = int(row["fencing_token"]) + 1
            conn.execute(
                """
                UPDATE gpu_leases
                SET slot = NULL,
                    last_slot = ?,
                    owner_id = NULL,
                    fencing_token = ?,
                    lease_until = NULL,
                    heartbeat_at = NULL,
                    acquired_at = NULL,
                    unload_verified = 0,
                    recovered_count = recovered_count + 1,
                    updated_at = ?
                WHERE id = 1
                """,
                (expired_slot, next_token, now),
            )
            conn.execute("COMMIT")
            return True
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()

    def _try_claim_slot(
        self,
        slot: GPUSlot,
        owner_id: str,
        lease_ttl_s: float,
    ) -> tuple[bool, int, GPUSlot | None, bool, str | None]:
        """Atomically claim the GPU row or report active holder.

        Returns `(claimed, fencing_token, prev_slot, needs_unload, busy_slot)`.
        """
        now = self._clock()
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM gpu_leases WHERE id = 1").fetchone()
            assert row is not None
            current_slot = row["slot"]
            lease_until = row["lease_until"]
            last_slot = row["last_slot"]
            unload_verified = bool(row["unload_verified"])
            recovered_inc = 0

            if current_slot is not None:
                if lease_until is not None and float(lease_until) > now:
                    conn.execute("COMMIT")
                    return (False, int(row["fencing_token"]), last_slot, False, str(current_slot))
                # Stale lease detected -> recover atomically
                last_slot = current_slot
                unload_verified = False
                recovered_inc = 1

            next_token = int(row["fencing_token"]) + 1
            needs_unload = bool(last_slot is not None and (last_slot != slot or not unload_verified))

            # Reserve the row under this owner_id while unload verification runs so no other
            # process can race into the GPU during VRAM eviction.
            conn.execute(
                """
                UPDATE gpu_leases
                SET slot = ?,
                    last_slot = ?,
                    owner_id = ?,
                    fencing_token = ?,
                    lease_until = ?,
                    heartbeat_at = ?,
                    acquired_at = ?,
                    unload_verified = ?,
                    recovered_count = recovered_count + ?,
                    updated_at = ?
                WHERE id = 1
                """,
                (
                    slot,
                    last_slot,
                    owner_id,
                    next_token,
                    now + lease_ttl_s,
                    now,
                    now,
                    0 if needs_unload else 1,
                    recovered_inc,
                    now,
                ),
            )
            conn.execute("COMMIT")
            return (True, next_token, last_slot, needs_unload, None)
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()

    def _mark_unload_verified(self, owner_id: str, fencing_token: int) -> None:
        now = self._clock()
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            cur = conn.execute(
                """
                UPDATE gpu_leases
                SET unload_verified = 1, updated_at = ?
                WHERE id = 1 AND owner_id = ? AND fencing_token = ?
                """,
                (now, owner_id, int(fencing_token)),
            )
            if cur.rowcount != 1:
                raise GPUFencingError("GPU lease bị thu hồi trong lúc xác minh unload.")
            conn.execute("COMMIT")
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()

    def _abort_failed_unload(self, owner_id: str, fencing_token: int, failed_prev_slot: GPUSlot) -> None:
        """Release reservation after unload failure while preserving `last_slot` and `unload_verified=0`."""
        now = self._clock()
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """
                UPDATE gpu_leases
                SET slot = NULL,
                    last_slot = ?,
                    owner_id = NULL,
                    lease_until = NULL,
                    heartbeat_at = NULL,
                    acquired_at = NULL,
                    unload_verified = 0,
                    updated_at = ?
                WHERE id = 1 AND owner_id = ? AND fencing_token = ?
                """,
                (failed_prev_slot, now, owner_id, int(fencing_token)),
            )
            conn.execute("COMMIT")
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()

    def release(self, owner_id: str, fencing_token: int, *, slot: GPUSlot) -> bool:
        """Release the GPU lease only if owner_id and fencing_token still match."""
        now = self._clock()
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            cur = conn.execute(
                """
                UPDATE gpu_leases
                SET slot = NULL,
                    last_slot = ?,
                    owner_id = NULL,
                    lease_until = NULL,
                    heartbeat_at = NULL,
                    acquired_at = NULL,
                    unload_verified = CASE WHEN lease_until > ? THEN 1 ELSE 0 END,
                    updated_at = ?
                WHERE id = 1 AND owner_id = ? AND fencing_token = ?
                """,
                (slot, now, now, owner_id, int(fencing_token)),
            )
            changed = cur.rowcount == 1
            conn.execute("COMMIT")
            return changed
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()

    def _run_and_verify_unload(self, prev_slot: GPUSlot) -> None:
        with self._local_lock:
            hook = self._unload_hooks.get(prev_slot)
            verify_hook = self._verify_hooks.get(prev_slot)
        if hook is None or verify_hook is None:
            raise GPUUnloadError("Thiếu xác minh giải phóng VRAM.")
        try:
            ok = hook()
        except Exception as exc:
            raise GPUUnloadError(f"Unload VRAM cho slot '{prev_slot}' gặp lỗi: {exc}") from exc
        if ok is not True:
            raise GPUUnloadError(
                f"Unload VRAM cho slot '{prev_slot}' không trả về xác nhận thành công (got {ok!r})."
            )
        if verify_hook is not None:
            try:
                verified = verify_hook()
            except Exception as exc:
                raise GPUUnloadError(f"Xác minh sau unload cho slot '{prev_slot}' gặp lỗi: {exc}") from exc
            if verified is not True:
                raise GPUUnloadError(
                    f"Xác minh VRAM trống sau unload cho slot '{prev_slot}' thất bại (got {verified!r})."
                )

    @contextmanager
    def acquire(
        self,
        slot: GPUSlot,
        *,
        owner_id: str | None = None,
        blocking: bool = True,
        timeout: float = 30.0,
        lease_ttl_s: float | None = None,
        heartbeat_interval_s: float | None = None,
        poll_interval_s: float = 0.05,
    ) -> Iterator[GPULease]:
        if slot not in VALID_GPU_SLOTS:
            raise ValueError(f"Unsupported GPU slot: {slot}")
        owner = owner_id or f"pid:{os.getpid()}:{uuid4().hex[:8]}"
        ttl = self.default_lease_ttl_s if lease_ttl_s is None else max(0.2, float(lease_ttl_s))
        hb_interval = (
            self.default_heartbeat_interval_s
            if heartbeat_interval_s is None
            else max(0.05, float(heartbeat_interval_s))
        )
        deadline = self._clock() + max(0.0, float(timeout))

        claimed = False
        fencing_token = 0
        prev_slot: GPUSlot | None = None
        needs_unload = False
        busy_slot: str | None = None

        while True:
            claimed, fencing_token, prev_slot, needs_unload, busy_slot = self._try_claim_slot(
                slot, owner, ttl
            )
            if claimed:
                break
            if not blocking or self._clock() >= deadline:
                raise GPUBusyError(
                    f"GPU đang bận bởi slot '{busy_slot}', không thể cấp cho '{slot}'."
                )
            time.sleep(min(poll_interval_s, max(0.01, deadline - self._clock())))

        stop_hb = threading.Event()

        def _heartbeat_loop() -> None:
            while not stop_hb.wait(min(hb_interval, ttl / 3)):
                if not self.renew(owner, fencing_token, ttl):
                    break

        hb_thread = threading.Thread(
            target=_heartbeat_loop,
            name=f"asf-gpu-hb-{slot}",
            daemon=True,
        )
        hb_thread.start()

        if needs_unload and prev_slot is not None:
            try:
                self._run_and_verify_unload(prev_slot)
                self._mark_unload_verified(owner, fencing_token)
            except BaseException:
                stop_hb.set()
                hb_thread.join(timeout=1)
                self._abort_failed_unload(owner, fencing_token, prev_slot)
                raise

        now = self._clock()
        lease = GPULease(
            slot=slot,
            owner_id=owner,
            fencing_token=fencing_token,
            acquired_at=now,
            lease_until=now + ttl,
            unload_verified=True,
            _coordinator=self,
        )
        try:
            lease.assert_valid()
            yield lease
            lease.assert_valid()
        finally:
            stop_hb.set()
            hb_thread.join(timeout=1.0)
            self.release(owner, fencing_token, slot=slot)


_default_gpu_coordinator: GPUCoordinator | None = None


def get_gpu_coordinator() -> GPUCoordinator:
    global _default_gpu_coordinator
    if _default_gpu_coordinator is None:
        _default_gpu_coordinator = GPUCoordinator()
    return _default_gpu_coordinator
