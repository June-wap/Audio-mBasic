"""SQLite WAL initialization and concurrent-access helpers for Automation (ASF-049).

Agent D does not modify `backend/app/db.py` (Core Frozen). All automation-owned SQLite
databases initialize WAL mode exactly once on startup and use bounded retry on transient
lock contention under concurrent worker threads.
"""

from __future__ import annotations

import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from threading import Lock
from typing import Callable, TypeVar

T = TypeVar("T")

_WAL_INITIALIZED: set[Path] = set()
_WAL_LOCK = Lock()


def ensure_wal_once(db_path: Path, schema_sql: str | None = None) -> None:
    """Initialize WAL journal mode (and optional schema) once per DB path."""
    resolved = db_path.resolve()
    resolved.parent.mkdir(parents=True, exist_ok=True)
    with _WAL_LOCK:
        if resolved in _WAL_INITIALIZED and resolved.exists() and schema_sql is None:
            return
        conn = sqlite3.connect(str(resolved), isolation_level=None, timeout=10.0)
        try:
            conn.execute("PRAGMA busy_timeout=5000")
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            if schema_sql:
                conn.executescript(schema_sql)
            _WAL_INITIALIZED.add(resolved)
        finally:
            conn.close()


def connect_automation_sqlite(db_path: Path) -> sqlite3.Connection:
    """Open a connection to an automation SQLite DB without re-running PRAGMA journal_mode=WAL."""
    resolved = db_path.resolve()
    if resolved not in _WAL_INITIALIZED or not resolved.exists():
        ensure_wal_once(resolved)
    conn = sqlite3.connect(str(resolved), isolation_level=None, timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def automation_tx(db_path: Path, *, write: bool = False):
    """Short SQLite transaction with bounded retry on transient SQLITE_BUSY/LOCKED."""
    conn = connect_automation_sqlite(db_path)
    try:
        for attempt in range(5):
            try:
                conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                break
            except sqlite3.OperationalError as exc:
                if "locked" not in str(exc).lower() or attempt == 4:
                    raise
                time.sleep(0.01 * (attempt + 1))
        yield conn
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


def retry_sqlite_locked(fn: Callable[[], T], *, max_attempts: int = 5) -> T:
    """Execute a short Core/automation DB callable with bounded retry on transient lock errors."""
    for attempt in range(max_attempts):
        try:
            return fn()
        except Exception as exc:
            msg = str(exc).lower()
            if ("locked" in msg or "busy" in msg) and attempt < max_attempts - 1:
                time.sleep(0.015 * (attempt + 1))
                continue
            raise
    raise AssertionError("Unreachable retry_sqlite_locked exit")
