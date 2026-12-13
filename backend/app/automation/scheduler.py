"""Persistent Production Scheduler with restart deduplication (Phase 7, Audio-Only V1.1).

Stores its own isolated SQLite WAL database under `DATA / "automation" / "scheduler.sqlite"`
so Agent D never modifies Core migrations (001..005) or creates migration 006.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from time import time
from typing import Callable, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.app.db import DATA


class ScheduleSpec(BaseModel):
    """Audio-Only V1.1 schedule definition. Rejects video/MP4 fields."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    kind: Literal["interval", "daily"] = "interval"
    interval_seconds: int = Field(default=3600, ge=60, le=86400 * 7)
    daily_utc_hhmm: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    quantity: int = Field(default=1, ge=1, le=20)
    duration: int = Field(default=30, ge=30, le=90)
    genre: str = Field(default="Tự động", min_length=1, max_length=80)
    trope: str = Field(default="Tự động", min_length=1, max_length=80)
    voice_profile_id: str = Field(default="mock-voice-01", min_length=1, max_length=80)
    mode: Literal["MOCK", "LIVE"] = "MOCK"
    seed: int | None = Field(default=None, ge=0, le=2**31 - 1)
    max_runs: int | None = Field(default=None, ge=1, le=10000)

    @field_validator("daily_utc_hhmm")
    @classmethod
    def check_hhmm(cls, val: str | None) -> str | None:
        if val is not None:
            hh, mm = map(int, val.split(":"))
            if not (0 <= hh <= 23 and 0 <= mm <= 59):
                raise ValueError("daily_utc_hhmm must be valid 00:00..23:59")
        return val


SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;
PRAGMA busy_timeout=5000;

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
    status TEXT NOT NULL CHECK(status IN ('RESERVED', 'DISPATCHED', 'FAILED')),
    error TEXT,
    triggered_at REAL NOT NULL,
    UNIQUE(schedule_id, window_key)
);
CREATE INDEX IF NOT EXISTS idx_triggers_schedule ON schedule_triggers(schedule_id, triggered_at DESC);
"""


def compute_window_key(spec: ScheduleSpec, now_ts: float) -> str | None:
    """Compute a deterministic dedup window key for the given timestamp.

    Returns None if a daily schedule has not reached its HH:MM yet for the current UTC day.
    """
    if spec.kind == "interval":
        bucket = int(now_ts // spec.interval_seconds)
        return f"interval:{spec.interval_seconds}:{bucket}"
    if spec.kind == "daily":
        if not spec.daily_utc_hhmm:
            raise ValueError("daily schedule requires daily_utc_hhmm")
        hh, mm = map(int, spec.daily_utc_hhmm.split(":"))
        dt = datetime.fromtimestamp(now_ts, tz=timezone.utc)
        if (dt.hour, dt.minute) < (hh, mm):
            return None
        return f"daily:{dt.strftime('%Y-%m-%d')}:{spec.daily_utc_hhmm}"
    raise ValueError(f"Unsupported schedule kind: {spec.kind}")


class ProductionScheduler:
    """Restart-safe local scheduler that guarantees zero duplicate jobs per window."""

    def __init__(
        self,
        db_path: Path | None = None,
        clock: Callable[[], float] | None = None,
    ):
        self.db_path = (db_path or (DATA / "automation" / "scheduler.sqlite")).resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._clock = clock or time
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=5000")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    @contextmanager
    def _tx(self, write: bool = False):
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield conn
            conn.execute("COMMIT")
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()

    def _init_db(self) -> None:
        conn = self._connect()
        try:
            conn.executescript(SCHEMA_SQL)
        finally:
            conn.close()

    def create_schedule(self, spec: ScheduleSpec) -> dict:
        sid = uuid4().hex
        now = self._clock()
        with self._tx(write=True) as conn:
            conn.execute(
                "INSERT INTO schedules VALUES(?,?,?,?,0,?,?)",
                (sid, spec.name, spec.model_dump_json(), "ACTIVE", now, now),
            )
            row = conn.execute("SELECT * FROM schedules WHERE id=?", (sid,)).fetchone()
        return self._format_schedule(dict(row))

    def list_schedules(self) -> list[dict]:
        with self._tx(write=False) as conn:
            rows = conn.execute("SELECT * FROM schedules ORDER BY created_at DESC").fetchall()
        return [self._format_schedule(dict(r)) for r in rows]

    def set_status(
        self, schedule_id: str, status: Literal["ACTIVE", "PAUSED", "CANCELLED"]
    ) -> dict:
        now = self._clock()
        with self._tx(write=True) as conn:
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
        with self._tx(write=False) as conn:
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

    def tick(self, dispatcher: Callable[[ScheduleSpec, str], str]) -> list[dict]:
        """Evaluate all ACTIVE schedules and dispatch at most once per (schedule_id, window_key).

        Important: Never holds a SQLite write lock while calling `dispatcher`.
        """
        now = self._clock()
        with self._tx(write=False) as conn:
            active_rows = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM schedules WHERE status='ACTIVE' ORDER BY created_at ASC"
                ).fetchall()
            ]

        dispatched: list[dict] = []
        for row in active_rows:
            spec = ScheduleSpec.model_validate_json(row["spec_json"])
            if spec.max_runs is not None and row["run_count"] >= spec.max_runs:
                continue
            window_key = compute_window_key(spec, now)
            if window_key is None:
                continue

            idem_key = sha256(f"{row['id']}:{window_key}".encode("utf-8")).hexdigest()
            trigger_id = uuid4().hex

            # Phase 1: short BEGIN IMMEDIATE transaction to claim the window atomically
            claimed = False
            with self._tx(write=True) as conn:
                try:
                    conn.execute(
                        """INSERT INTO schedule_triggers(
                            id, schedule_id, window_key, idempotency_key, batch_id, status, error, triggered_at
                        ) VALUES(?,?,?,?,NULL,'RESERVED',NULL,?)""",
                        (trigger_id, row["id"], window_key, idem_key, now),
                    )
                    claimed = True
                except sqlite3.IntegrityError:
                    # Already triggered in this window (restart dedup!)
                    claimed = False

            if not claimed:
                continue

            # Phase 2: dispatch outside SQLite transaction
            try:
                batch_id = dispatcher(spec, idem_key)
            except Exception as exc:
                with self._tx(write=True) as conn:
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

            # Phase 3: short BEGIN IMMEDIATE transaction to finalize trigger & increment run_count
            with self._tx(write=True) as conn:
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
