"""Persistent Production Scheduler & Runtime Lifecycle (ASF-047, ASF-048, ASF-049).

Features:
- Isolated SQLite WAL database under `DATA / "automation" / "scheduler.sqlite"` (no migration 006).
- Timezone-aware daily/interval schedules supporting `Asia/Ho_Chi_Minh` (UTC+7) and `UTC`.
- Single-instance process lease (`scheduler_leases`) preventing duplicate schedulers across processes.
- Crash-recovery for interrupted `RESERVED` triggers using the same `idempotency_key`.
- Missed-schedule grace window (`misfire_grace_seconds`) preventing surprise late storms.
- Duration strictly synced to V1.1 `30..60` minutes (`ASF-048`).
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone, tzinfo
from hashlib import sha256
from pathlib import Path
from threading import Event, Thread
from time import time
from typing import Callable, Literal
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.app.db import DATA

from .db_utils import automation_tx, ensure_wal_once

_FIXED_TZ_FALLBACKS: dict[str, tzinfo] = {
    "UTC": timezone.utc,
    "Asia/Ho_Chi_Minh": timezone(timedelta(hours=7), "Asia/Ho_Chi_Minh"),
    "Asia/Saigon": timezone(timedelta(hours=7), "Asia/Ho_Chi_Minh"),
}


def resolve_timezone(tz_name: str) -> tzinfo:
    """Resolve IANA timezone name with safe Windows fallback when `tzdata` is not installed."""
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        if tz_name in _FIXED_TZ_FALLBACKS:
            return _FIXED_TZ_FALLBACKS[tz_name]
        raise ValueError(f"Unsupported timezone on this host: {tz_name}") from None


class ScheduleSpec(BaseModel):
    """Audio-Only V1.1 schedule definition (duration 30–60 min, rejects video fields)."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    kind: Literal["interval", "daily"] = "interval"
    interval_seconds: int = Field(default=3600, ge=60, le=86400 * 7)
    daily_utc_hhmm: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    daily_hhmm: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    timezone: str = Field(default="Asia/Ho_Chi_Minh", min_length=1, max_length=64)
    misfire_grace_seconds: int = Field(default=3600, ge=0, le=86400)
    quantity: int = Field(default=1, ge=1, le=20)
    duration: int = Field(default=45, ge=30, le=60)
    genre: str = Field(default="Tự động", min_length=1, max_length=80)
    trope: str = Field(default="Tự động", min_length=1, max_length=80)
    voice_profile_id: str = Field(default="mock-voice-01", min_length=1, max_length=80)
    mode: Literal["MOCK", "LIVE"] = "MOCK"
    seed: int | None = Field(default=None, ge=0, le=2**31 - 1)
    max_runs: int | None = Field(default=None, ge=1, le=10000)

    @field_validator("daily_utc_hhmm", "daily_hhmm")
    @classmethod
    def check_hhmm(cls, val: str | None) -> str | None:
        if val is not None:
            hh, mm = map(int, val.split(":"))
            if not (0 <= hh <= 23 and 0 <= mm <= 59):
                raise ValueError("daily HH:MM must be valid 00:00..23:59")
        return val

    @field_validator("timezone")
    @classmethod
    def check_tz(cls, val: str) -> str:
        resolve_timezone(val)
        return val


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS schedules (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    spec_json TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('ACTIVE', 'PAUSED', 'CANCELLED')),
    run_count INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS schedule_triggers (
    id TEXT PRIMARY KEY,
    schedule_id TEXT NOT NULL REFERENCES schedules(id) ON DELETE CASCADE,
    window_key TEXT NOT NULL,
    idempotency_key TEXT NOT NULL UNIQUE,
    batch_id TEXT,
    status TEXT NOT NULL CHECK(status IN ('RESERVED', 'DISPATCHED', 'FAILED', 'SKIPPED_MISSED')),
    error TEXT,
    triggered_at REAL NOT NULL,
    UNIQUE(schedule_id, window_key)
);
CREATE INDEX IF NOT EXISTS idx_triggers_schedule ON schedule_triggers(schedule_id, triggered_at DESC);

CREATE TABLE IF NOT EXISTS scheduler_leases (
    lease_name TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL,
    fencing_token INTEGER NOT NULL DEFAULT 1,
    lease_until REAL NOT NULL,
    updated_at REAL NOT NULL
);
"""


def compute_window_key(spec: ScheduleSpec, now_ts: float) -> tuple[str | None, bool]:
    """Compute `(window_key, is_missed)` for the given timestamp.

    - For `interval`: deterministic bucket `interval:<sec>:<bucket>`.
    - For `daily`:
      - If `daily_hhmm` is set, evaluates in `spec.timezone` (default `Asia/Ho_Chi_Minh`).
      - Else if `daily_utc_hhmm` is set, evaluates in `UTC` for backward compatibility.
      - If `now` is past target by more than `misfire_grace_seconds`, returns `(window_key, True)`
        so the scheduler can explicitly record `SKIPPED_MISSED` instead of firing late.
    """
    if spec.kind == "interval":
        bucket = int(now_ts // spec.interval_seconds)
        return f"interval:{spec.interval_seconds}:{bucket}", False

    if spec.kind == "daily":
        if spec.daily_hhmm is not None:
            hhmm = spec.daily_hhmm
            tz = resolve_timezone(spec.timezone)
            tz_label = spec.timezone
        elif spec.daily_utc_hhmm is not None:
            hhmm = spec.daily_utc_hhmm
            tz = timezone.utc
            tz_label = "UTC"
        else:
            raise ValueError("daily schedule requires daily_hhmm or daily_utc_hhmm")

        hh, mm = map(int, hhmm.split(":"))
        dt = datetime.fromtimestamp(now_ts, tz=tz)
        scheduled_dt = dt.replace(hour=hh, minute=mm, second=0, microsecond=0)
        delta_s = (dt - scheduled_dt).total_seconds()
        if delta_s < 0:
            return None, False
        key = f"daily:{tz_label}:{dt.strftime('%Y-%m-%d')}:{hhmm}"
        is_missed = delta_s > spec.misfire_grace_seconds
        return key, is_missed

    raise ValueError(f"Unsupported schedule kind: {spec.kind}")


class ProductionScheduler:
    """Restart-safe local scheduler with multi-process lease & crash-recovery (ASF-047)."""

    LEASE_NAME = "production_scheduler_primary"

    def __init__(
        self,
        db_path: Path | None = None,
        clock: Callable[[], float] | None = None,
        *,
        owner_id: str | None = None,
        lease_seconds: float = 30.0,
        reserved_recovery_seconds: float = 15.0,
    ):
        self.db_path = (db_path or (DATA / "automation" / "scheduler.sqlite")).resolve()
        self._clock = clock or time
        self.owner_id = owner_id or f"sched-{uuid4().hex[:12]}"
        self.lease_seconds = lease_seconds
        self.reserved_recovery_seconds = reserved_recovery_seconds
        ensure_wal_once(self.db_path, SCHEMA_SQL)

    # -----------------------------------------------------------------------
    # Multi-process single-instance lease (prevents duplicate schedulers)
    # -----------------------------------------------------------------------

    def acquire_lease(self) -> tuple[bool, int]:
        """Atomically acquire or renew the single-instance scheduler lease."""
        now = self._clock()
        lease_until = now + self.lease_seconds
        with automation_tx(self.db_path, write=True) as conn:
            row = conn.execute(
                "SELECT owner_id, fencing_token, lease_until FROM scheduler_leases WHERE lease_name=?",
                (self.LEASE_NAME,),
            ).fetchone()
            if row is None:
                conn.execute(
                    "INSERT INTO scheduler_leases VALUES(?,?,?,?,?)",
                    (self.LEASE_NAME, self.owner_id, 1, lease_until, now),
                )
                return True, 1
            if row["owner_id"] == self.owner_id:
                conn.execute(
                    "UPDATE scheduler_leases SET lease_until=?, updated_at=? WHERE lease_name=?",
                    (lease_until, now, self.LEASE_NAME),
                )
                return True, int(row["fencing_token"])
            if float(row["lease_until"]) <= now:
                new_token = int(row["fencing_token"]) + 1
                conn.execute(
                    """UPDATE scheduler_leases
                    SET owner_id=?, fencing_token=?, lease_until=?, updated_at=?
                    WHERE lease_name=?""",
                    (self.owner_id, new_token, lease_until, now, self.LEASE_NAME),
                )
                return True, new_token
            return False, int(row["fencing_token"])

    def release_lease(self) -> None:
        with automation_tx(self.db_path, write=True) as conn:
            conn.execute(
                "DELETE FROM scheduler_leases WHERE lease_name=? AND owner_id=?",
                (self.LEASE_NAME, self.owner_id),
            )

    def create_schedule(self, spec: ScheduleSpec) -> dict:
        sid = uuid4().hex
        now = self._clock()
        with automation_tx(self.db_path, write=True) as conn:
            conn.execute(
                "INSERT INTO schedules VALUES(?,?,?,?,0,?,?)",
                (sid, spec.name, spec.model_dump_json(), "ACTIVE", now, now),
            )
            row = conn.execute("SELECT * FROM schedules WHERE id=?", (sid,)).fetchone()
        return self._format_schedule(dict(row))

    def list_schedules(self) -> list[dict]:
        with automation_tx(self.db_path, write=False) as conn:
            rows = conn.execute("SELECT * FROM schedules ORDER BY created_at DESC").fetchall()
        return [self._format_schedule(dict(r)) for r in rows]

    def set_status(
        self, schedule_id: str, status: Literal["ACTIVE", "PAUSED", "CANCELLED"]
    ) -> dict:
        now = self._clock()
        with automation_tx(self.db_path, write=True) as conn:
            row = conn.execute("SELECT * FROM schedules WHERE id=?", (schedule_id,)).fetchone()
            if not row:
                raise KeyError(schedule_id)
            if row["status"] == "CANCELLED" and status != "CANCELLED":
                raise ValueError("Cannot resume a CANCELLED schedule")
            conn.execute(
                "UPDATE schedules SET status=?, updated_at=? WHERE id=?",
                (status, now, schedule_id),
            )
            updated = conn.execute("SELECT * FROM schedules WHERE id=?", (schedule_id,)).fetchone()
        return self._format_schedule(dict(updated))

    def list_triggers(self, schedule_id: str | None = None) -> list[dict]:
        with automation_tx(self.db_path, write=False) as conn:
            if schedule_id:
                rows = conn.execute(
                    "SELECT * FROM schedule_triggers WHERE schedule_id=? ORDER BY triggered_at DESC",
                    (schedule_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM schedule_triggers ORDER BY triggered_at DESC"
                ).fetchall()
        return [dict(r) for r in rows]

    def reconcile_reserved_triggers(
        self, dispatcher: Callable[[ScheduleSpec, str], str]
    ) -> list[dict]:
        """Recover triggers interrupted between writing `RESERVED` and enqueueing the batch.

        Reuses the EXACT `idempotency_key` so Core queue returns the existing `batch_id`
        if enqueue already succeeded prior to crash, preventing duplicate jobs.
        """
        now = self._clock()
        cutoff = now - self.reserved_recovery_seconds
        with automation_tx(self.db_path, write=False) as conn:
            stale = [
                dict(r)
                for r in conn.execute(
                    """SELECT t.*, s.spec_json
                    FROM schedule_triggers t JOIN schedules s ON s.id = t.schedule_id
                    WHERE t.status='RESERVED' AND t.triggered_at <= ?
                    ORDER BY t.triggered_at ASC""",
                    (cutoff,),
                ).fetchall()
            ]
        recovered: list[dict] = []
        for row in stale:
            spec = ScheduleSpec.model_validate_json(row["spec_json"])
            try:
                batch_id = dispatcher(spec, row["idempotency_key"])
            except Exception as exc:
                with automation_tx(self.db_path, write=True) as conn:
                    conn.execute(
                        "UPDATE schedule_triggers SET status='FAILED', error=? WHERE id=? AND status='RESERVED'",
                        (str(exc), row["id"]),
                    )
                recovered.append(
                    {
                        "trigger_id": row["id"],
                        "schedule_id": row["schedule_id"],
                        "window_key": row["window_key"],
                        "idempotency_key": row["idempotency_key"],
                        "status": "FAILED",
                        "recovered": True,
                        "error": str(exc),
                    }
                )
                continue

            with automation_tx(self.db_path, write=True) as conn:
                cur = conn.execute(
                    "UPDATE schedule_triggers SET status='DISPATCHED', batch_id=? WHERE id=? AND status='RESERVED'",
                    (batch_id, row["id"]),
                )
                if cur.rowcount == 1:
                    conn.execute(
                        "UPDATE schedules SET run_count=run_count+1, updated_at=? WHERE id=?",
                        (self._clock(), row["schedule_id"]),
                    )
            recovered.append(
                {
                    "trigger_id": row["id"],
                    "schedule_id": row["schedule_id"],
                    "window_key": row["window_key"],
                    "idempotency_key": row["idempotency_key"],
                    "batch_id": batch_id,
                    "status": "DISPATCHED",
                    "recovered": True,
                    "simulation": spec.mode == "MOCK",
                    "mode": spec.mode,
                }
            )
        return recovered

    def tick(
        self,
        dispatcher: Callable[[ScheduleSpec, str], str],
        *,
        require_lease: bool = False,
    ) -> list[dict]:
        """Evaluate all ACTIVE schedules and dispatch at most once per (schedule_id, window_key).

        Important: Never holds a SQLite write lock while calling `dispatcher`.
        """
        if require_lease:
            acquired, _token = self.acquire_lease()
            if not acquired:
                return []

        now = self._clock()
        dispatched: list[dict] = self.reconcile_reserved_triggers(dispatcher)

        with automation_tx(self.db_path, write=False) as conn:
            active_rows = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM schedules WHERE status='ACTIVE' ORDER BY created_at ASC"
                ).fetchall()
            ]

        for row in active_rows:
            spec = ScheduleSpec.model_validate_json(row["spec_json"])
            if spec.max_runs is not None and row["run_count"] >= spec.max_runs:
                continue
            window_key, is_missed = compute_window_key(spec, now)
            if window_key is None:
                continue

            idem_key = sha256(f"{row['id']}:{window_key}".encode("utf-8")).hexdigest()
            trigger_id = uuid4().hex

            if is_missed:
                with automation_tx(self.db_path, write=True) as conn:
                    try:
                        conn.execute(
                            """INSERT INTO schedule_triggers(
                                id, schedule_id, window_key, idempotency_key, batch_id, status, error, triggered_at
                            ) VALUES(?,?,?,?,NULL,'SKIPPED_MISSED','Outside misfire_grace_seconds',?)""",
                            (trigger_id, row["id"], window_key, idem_key, now),
                        )
                        dispatched.append(
                            {
                                "trigger_id": trigger_id,
                                "schedule_id": row["id"],
                                "window_key": window_key,
                                "idempotency_key": idem_key,
                                "status": "SKIPPED_MISSED",
                            }
                        )
                    except sqlite3.IntegrityError:
                        pass
                continue

            # Phase 1: short BEGIN IMMEDIATE transaction to claim window atomically
            claimed = False
            with automation_tx(self.db_path, write=True) as conn:
                try:
                    conn.execute(
                        """INSERT INTO schedule_triggers(
                            id, schedule_id, window_key, idempotency_key, batch_id, status, error, triggered_at
                        ) VALUES(?,?,?,?,NULL,'RESERVED',NULL,?)""",
                        (trigger_id, row["id"], window_key, idem_key, now),
                    )
                    claimed = True
                except sqlite3.IntegrityError:
                    claimed = False

            if not claimed:
                continue

            # Phase 2: dispatch outside SQLite transaction
            try:
                batch_id = dispatcher(spec, idem_key)
            except Exception as exc:
                with automation_tx(self.db_path, write=True) as conn:
                    conn.execute(
                        "UPDATE schedule_triggers SET status='FAILED', error=? WHERE id=?",
                        (str(exc), trigger_id),
                    )
                dispatched.append(
                    {
                        "trigger_id": trigger_id,
                        "schedule_id": row["id"],
                        "window_key": window_key,
                        "idempotency_key": idem_key,
                        "status": "FAILED",
                        "error": str(exc),
                    }
                )
                continue

            # Phase 3: finalize trigger & increment run_count
            with automation_tx(self.db_path, write=True) as conn:
                conn.execute(
                    "UPDATE schedule_triggers SET status='DISPATCHED', batch_id=? WHERE id=?",
                    (batch_id, trigger_id),
                )
                conn.execute(
                    "UPDATE schedules SET run_count=run_count+1, updated_at=? WHERE id=?",
                    (self._clock(), row["id"]),
                )
            dispatched.append(
                {
                    "trigger_id": trigger_id,
                    "schedule_id": row["id"],
                    "window_key": window_key,
                    "idempotency_key": idem_key,
                    "batch_id": batch_id,
                    "status": "DISPATCHED",
                    "simulation": spec.mode == "MOCK",
                    "mode": spec.mode,
                }
            )
        return dispatched

    @staticmethod
    def _format_schedule(row: dict) -> dict:
        spec = json.loads(row["spec_json"])
        return {
            "id": row["id"],
            "name": row["name"],
            "spec": spec,
            "status": row["status"],
            "run_count": row["run_count"],
            "simulation": spec.get("mode", "MOCK") == "MOCK",
            "mode": spec.get("mode", "MOCK"),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }


class SchedulerRuntime:
    """Lifecycle controller for Agent C runtime integration (startup/shutdown/restart, ASF-047)."""

    def __init__(
        self,
        scheduler: ProductionScheduler,
        dispatcher: Callable[[ScheduleSpec, str], str],
        *,
        poll_interval_s: float = 5.0,
    ):
        self.scheduler = scheduler
        self.dispatcher = dispatcher
        self.poll_interval_s = poll_interval_s
        self._stop = Event()
        self._thread: Thread | None = None
        self._running = False

    def start(self) -> bool:
        """Acquire single-instance lease and start background polling loop."""
        if self._running:
            return True
        acquired, _token = self.scheduler.acquire_lease()
        if not acquired:
            return False
        self._stop.clear()
        self._running = True
        self._thread = Thread(target=self._loop, name="asf-scheduler-runtime", daemon=True)
        self._thread.start()
        return True

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.scheduler.tick(self.dispatcher, require_lease=True)
            except Exception:
                pass
            self._stop.wait(self.poll_interval_s)

    def tick_once(self) -> list[dict]:
        return self.scheduler.tick(self.dispatcher, require_lease=True)

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout)
        self._running = False
        self.scheduler.release_lease()

    def restart(self) -> bool:
        self.stop()
        return self.start()

    def status(self) -> dict:
        return {
            "running": self._running,
            "owner_id": self.scheduler.owner_id,
            "poll_interval_s": self.poll_interval_s,
            "db_path": str(self.scheduler.db_path),
        }
