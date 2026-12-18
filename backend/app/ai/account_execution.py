"""Account-mode execution adapter & SQLite usage ledger for AI Story Factory V1.2.

Compatible with StoryExecution / LocalExecution:
- AccountUsageLedger(db_path)
- AccountExecution(provider, model=..., story_id=..., duration=..., request_cap=..., ledger=...)
  with .run(task, prompt, contract, args) and .attempts

Enforces ZERO-SURPRISE-BILLING:
- Never falls back to paid API providers.
- Never auto-purchases extra credits.
- Always records cost_microusd = 0 in ACCOUNT_MODE.
- Tracks quota & session states: CONNECTED, WAITING_QUOTA, SESSION_EXPIRED, REVOKED, RATE_LIMITED, RECOVERY.
"""

from __future__ import annotations

import json
import math
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

from ..story.live_execution import instructions, unpack, wire
from ..story.local_execution import _prefix, check_quality
from ..story.schemas import OUTPUT
from .contracts import Fault, Request
from .oauth_openai import QuotaExhaustedError
from .zero_billing_policy import PAID_API_PROVIDERS, assert_no_paid_fallback

ACCOUNT_STATES = frozenset(
    {
        "CONNECTED",
        "WAITING_QUOTA",
        "SESSION_EXPIRED",
        "REVOKED",
        "RATE_LIMITED",
        "RECOVERY",
    }
)

DEFAULT_ACCOUNT_MODEL = "gpt-5.3"
SUPPORTED_TASKS = frozenset({f"P{i:02}" for i in range(1, 12)})


class AccountUsageLedger:
    """SQLite-backed usage & quota/session state ledger for ACCOUNT_MODE."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = str(db_path)
        self._lock = threading.RLock()
        self._mem_conn: sqlite3.Connection | None = None
        if self.db_path == ":memory:":
            self._mem_conn = sqlite3.connect(":memory:", check_same_thread=False)
            self._mem_conn.row_factory = sqlite3.Row
        else:
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> tuple[sqlite3.Connection, bool]:
        if self._mem_conn is not None:
            return self._mem_conn, False
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        return conn, True

    def _init_schema(self) -> None:
        with self._lock:
            conn, should_close = self._connect()
            try:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS account_usage (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        story_id TEXT NOT NULL,
                        attempt_id TEXT NOT NULL,
                        provider TEXT NOT NULL,
                        model TEXT NOT NULL,
                        task TEXT NOT NULL,
                        retry_index INTEGER NOT NULL DEFAULT 0,
                        input_tokens INTEGER NOT NULL DEFAULT 0,
                        output_tokens INTEGER NOT NULL DEFAULT 0,
                        cost_microusd INTEGER NOT NULL DEFAULT 0,
                        status TEXT NOT NULL,
                        account_state TEXT NOT NULL,
                        elapsed_ms INTEGER NOT NULL DEFAULT 0,
                        created_at REAL NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_account_usage_story
                        ON account_usage(story_id, created_at);

                    CREATE TABLE IF NOT EXISTS account_state (
                        story_id TEXT PRIMARY KEY,
                        state TEXT NOT NULL,
                        retry_after INTEGER NOT NULL DEFAULT 0,
                        cooldown_until REAL NOT NULL DEFAULT 0.0,
                        last_error_code TEXT NOT NULL DEFAULT '',
                        last_error_message TEXT NOT NULL DEFAULT '',
                        requests_used INTEGER NOT NULL DEFAULT 0,
                        updated_at REAL NOT NULL
                    );
                    """
                )
                conn.commit()
            finally:
                if should_close:
                    conn.close()

    def record_attempt(
        self,
        *,
        story_id: str,
        attempt_id: str | None = None,
        provider: str = "openai_account",
        model: str,
        task: str,
        retry_index: int = 0,
        input_tokens: int = 0,
        output_tokens: int = 0,
        status: str,
        account_state: str = "CONNECTED",
        elapsed_ms: int = 0,
    ) -> None:
        if account_state not in ACCOUNT_STATES:
            raise ValueError(f"Invalid account_state: {account_state}")
        now = time.time()
        aid = attempt_id or uuid4().hex
        with self._lock:
            conn, should_close = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO account_usage(
                        story_id, attempt_id, provider, model, task, retry_index,
                        input_tokens, output_tokens, cost_microusd, status,
                        account_state, elapsed_ms, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?)
                    """,
                    (
                        story_id,
                        aid,
                        provider,
                        model,
                        task,
                        int(retry_index),
                        int(input_tokens),
                        int(output_tokens),
                        status,
                        account_state,
                        int(elapsed_ms),
                        now,
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO account_state(
                        story_id, state, retry_after, cooldown_until,
                        last_error_code, last_error_message, requests_used, updated_at
                    ) VALUES (?, ?, 0, 0.0, '', '', 1, ?)
                    ON CONFLICT(story_id) DO UPDATE SET
                        requests_used = account_state.requests_used + 1,
                        updated_at = excluded.updated_at
                    """,
                    (story_id, account_state, now),
                )
                conn.commit()
            finally:
                if should_close:
                    conn.close()

    def set_state(
        self,
        story_id: str,
        state: str,
        *,
        retry_after: int = 0,
        error_code: str = "",
        error_message: str = "",
    ) -> dict[str, Any]:
        if state not in ACCOUNT_STATES:
            raise ValueError(f"Invalid account_state: {state}")
        now = time.time()
        retry_s = max(0, int(retry_after))
        cooldown_until = (
            now + retry_s
            if state in ("WAITING_QUOTA", "RATE_LIMITED") and retry_s > 0
            else 0.0
        )
        with self._lock:
            conn, should_close = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO account_state(
                        story_id, state, retry_after, cooldown_until,
                        last_error_code, last_error_message, requests_used, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, 0, ?)
                    ON CONFLICT(story_id) DO UPDATE SET
                        state = excluded.state,
                        retry_after = excluded.retry_after,
                        cooldown_until = excluded.cooldown_until,
                        last_error_code = excluded.last_error_code,
                        last_error_message = excluded.last_error_message,
                        updated_at = excluded.updated_at
                    """,
                    (
                        story_id,
                        state,
                        retry_s,
                        cooldown_until,
                        error_code,
                        error_message[:500],
                        now,
                    ),
                )
                conn.commit()
            finally:
                if should_close:
                    conn.close()
        return self.get_state(story_id)

    def get_state(self, story_id: str) -> dict[str, Any]:
        with self._lock:
            conn, should_close = self._connect()
            try:
                row = conn.execute(
                    """
                    SELECT story_id, state, retry_after, cooldown_until,
                           last_error_code, last_error_message, requests_used, updated_at
                    FROM account_state WHERE story_id = ?
                    """,
                    (story_id,),
                ).fetchone()
            finally:
                if should_close:
                    conn.close()
        if row is None:
            return {
                "story_id": story_id,
                "state": "CONNECTED",
                "retry_after": 0,
                "cooldown_until": 0.0,
                "last_error_code": "",
                "last_error_message": "",
                "requests_used": 0,
                "updated_at": 0.0,
            }
        return dict(row)

    def requests_count(self, story_id: str) -> int:
        with self._lock:
            conn, should_close = self._connect()
            try:
                row = conn.execute(
                    "SELECT COUNT(*) AS n FROM account_usage WHERE story_id = ?",
                    (story_id,),
                ).fetchone()
            finally:
                if should_close:
                    conn.close()
        return int(row["n"]) if row else 0

    def summary(self, story_id: str) -> dict[str, Any]:
        with self._lock:
            conn, should_close = self._connect()
            try:
                row = conn.execute(
                    """
                    SELECT
                        COUNT(*) AS total_requests,
                        COALESCE(SUM(CASE WHEN status = 'ok' THEN 1 ELSE 0 END), 0) AS ok_requests,
                        COALESCE(SUM(input_tokens), 0) AS input_tokens,
                        COALESCE(SUM(output_tokens), 0) AS output_tokens,
                        COALESCE(SUM(cost_microusd), 0) AS cost_microusd
                    FROM account_usage WHERE story_id = ?
                    """,
                    (story_id,),
                ).fetchone()
            finally:
                if should_close:
                    conn.close()
        st = self.get_state(story_id)
        return {
            "story_id": story_id,
            "total_requests": int(row["total_requests"]) if row else 0,
            "ok_requests": int(row["ok_requests"]) if row else 0,
            "input_tokens": int(row["input_tokens"]) if row else 0,
            "output_tokens": int(row["output_tokens"]) if row else 0,
            "cost_microusd": 0,
            "state": st["state"],
        }

    def close(self) -> None:
        with self._lock:
            if self._mem_conn is not None:
                self._mem_conn.close()
                self._mem_conn = None


class AccountExecution:
    """StoryExecution-compatible adapter for ChatGPT OAuth Account Mode."""

    mode = "ACCOUNT"

    def __init__(
        self,
        provider: Any,
        *,
        model: str = DEFAULT_ACCOUNT_MODEL,
        story_id: str = "default",
        duration: int = 30,
        request_cap: int | None = None,
        ledger: AccountUsageLedger | None = None,
    ) -> None:
        self._assert_account_provider(provider)
        if request_cap is not None and int(request_cap) < 1:
            raise Fault("account_request_cap", "request_cap phải lớn hơn hoặc bằng 1.", 400)
        self.provider = provider
        self.model = model
        self.story_id = story_id
        self.duration = duration
        self.request_cap = int(request_cap) if request_cap is not None else None
        self.ledger = ledger
        self.attempts: list[tuple[str, int, int | None, int | None, float, str]] = []
        self.state = self.ledger.get_state(self.story_id)["state"] if self.ledger is not None else "CONNECTED"

    @staticmethod
    def _assert_account_provider(provider: Any) -> None:
        assert_no_paid_fallback("openai_account", getattr(provider, "kind", None))
        provider_kind = str(getattr(provider, "kind", "") or "").strip().lower()
        provider_mode = getattr(provider, "mode", None)
        if provider_kind in PAID_API_PROVIDERS or provider_mode not in ("ACCOUNT_MODE", "ACCOUNT"):
            raise Fault(
                "paid_fallback_forbidden",
                "Chính sách ZERO-SURPRISE-BILLING chỉ cho phép provider ACCOUNT_MODE trong AccountExecution.",
                403,
            )

    @staticmethod
    def _classify_fault(exc: Fault) -> str | None:
        if exc.code in ("oauth_consent_revoked", "oauth_scope_missing"):
            return "REVOKED"
        if exc.code in (
            "oauth_expired",
            "oauth_unauthenticated",
            "oauth_id_token_invalid",
            "oauth_auth",
            "oauth_refresh",
        ):
            return "SESSION_EXPIRED"
        if exc.code == "account_quota_exhausted":
            return "WAITING_QUOTA"
        return None

    def _record(
        self,
        *,
        task: str,
        retry: int,
        inputs: int | None,
        outputs: int | None,
        elapsed_s: float,
        reason: str,
        ledger_status: str,
        account_state: str,
    ) -> None:
        self.attempts.append((task, retry, inputs, outputs, elapsed_s, reason))
        if self.ledger is not None:
            self.ledger.record_attempt(
                story_id=self.story_id,
                provider="openai_account",
                model=self.model,
                task=task,
                retry_index=retry,
                input_tokens=int(inputs or 0),
                output_tokens=int(outputs or 0),
                status=ledger_status,
                account_state=account_state,
                elapsed_ms=round(elapsed_s * 1000),
            )

    def _requests_used(self) -> int:
        if self.ledger is not None:
            return self.ledger.requests_count(self.story_id)
        return len(self.attempts)

    def run(self, task: str, prompt: str, contract: type, args: tuple = ()) -> tuple[Any, dict[str, Any]]:
        self._assert_account_provider(self.provider)
        if task not in SUPPORTED_TASKS or OUTPUT.get(task) is not contract:
            raise Fault("schema", "Tác vụ không hỗ trợ.", 409)

        if self.ledger is not None:
            st = self.ledger.get_state(self.story_id)
            if st["state"] in ("WAITING_QUOTA", "RATE_LIMITED") and st["cooldown_until"] > time.time():
                rem = max(1, math.ceil(st["cooldown_until"] - time.time()))
                self.state = st["state"]
                raise QuotaExhaustedError(
                    f"Đang trong thời gian chờ hạn mức ({self.state}, còn {rem}s). Không fallback Paid API.",
                    retry_after=rem,
                    state=self.state,
                )
            if st["state"] in ("WAITING_QUOTA", "RATE_LIMITED", "SESSION_EXPIRED", "REVOKED", "RECOVERY"):
                self.state = "RECOVERY"
                self.ledger.set_state(self.story_id, "RECOVERY")

        spec = contract.model_json_schema()
        defs = spec.get("$defs", {})
        schema = wire(spec, defs)
        base_prompt = prompt + instructions(task, self.duration)
        prefix = ""
        inputs = outputs = 0

        for retry, limit in enumerate((4096, 8192)):
            if self.request_cap is not None and self._requests_used() >= self.request_cap:
                if retry > 0:
                    raise Fault("incomplete", "Phản hồi bị cắt ngang và đã chạm giới hạn lượt gọi.", 502)
                raise Fault(
                    "account_request_cap",
                    f"Đã đạt giới hạn {self.request_cap} lượt gọi cho truyện {self.story_id}.",
                    429,
                )

            suffix = ""
            if retry:
                suffix = "\nViết lại toàn bộ JSON hoàn chỉnh, không trả đoạn nối rời."
                if prefix:
                    suffix += (
                        "\nGiữ nguyên phần đầu trường text sau và viết tiếp đến hết chương.\n"
                        + json.dumps(prefix, ensure_ascii=False)
                    )
            full_prompt = base_prompt + suffix
            if len(full_prompt) > 50000:
                raise Fault("context", "Vượt giới hạn prompt, không cắt ngầm.", 409)

            request = Request(
                task=task,
                prompt=full_prompt,
                max_tokens=limit,
                single_attempt=True,
                output_schema=schema,
            )
            start = time.monotonic()
            try:
                reply = self.provider.generate(self.model, request)
            except QuotaExhaustedError as exc:
                elapsed = time.monotonic() - start
                self.state = exc.account_state
                self._record(
                    task=task,
                    retry=retry,
                    inputs=None,
                    outputs=None,
                    elapsed_s=elapsed,
                    reason="quota",
                    ledger_status=exc.account_state.lower(),
                    account_state=self.state,
                )
                if self.ledger is not None:
                    self.ledger.set_state(
                        self.story_id,
                        self.state,
                        retry_after=exc.delay,
                        error_code=exc.code,
                        error_message=str(exc),
                    )
                raise
            except Fault as exc:
                elapsed = time.monotonic() - start
                mapped = self._classify_fault(exc)
                if mapped is not None:
                    self.state = mapped
                self._record(
                    task=task,
                    retry=retry,
                    inputs=getattr(exc, "inputs", None),
                    outputs=getattr(exc, "outputs", None),
                    elapsed_s=elapsed,
                    reason="error",
                    ledger_status=mapped.lower() if mapped else "error",
                    account_state=self.state,
                )
                if mapped is not None and self.ledger is not None:
                    self.ledger.set_state(
                        self.story_id,
                        mapped,
                        error_code=exc.code,
                        error_message=str(exc),
                    )
                raise
            except Exception as exc:
                elapsed = time.monotonic() - start
                self._record(
                    task=task,
                    retry=retry,
                    inputs=getattr(exc, "inputs", None),
                    outputs=getattr(exc, "outputs", None),
                    elapsed_s=elapsed,
                    reason="error",
                    ledger_status="error",
                    account_state=self.state,
                )
                raise

            elapsed = time.monotonic() - start
            if not reply.complete:
                inputs += reply.inputs
                outputs += reply.outputs
                self._record(
                    task=task,
                    retry=retry,
                    inputs=reply.inputs,
                    outputs=reply.outputs,
                    elapsed_s=elapsed,
                    reason="length",
                    ledger_status="length",
                    account_state=self.state,
                )
                if retry:
                    raise Fault("incomplete", "Phản hồi bị cắt ngang (output truncated), chưa hoàn tất.", 502)
                if task == "P06" and args:
                    prefix = _prefix(reply.text, args[0].chapter_outline.ordinal)
                continue

            try:
                value = contract.model_validate(unpack(json.loads(reply.text), spec, defs), strict=True)
            except (ValueError, TypeError, KeyError, IndexError, AttributeError):
                self._record(
                    task=task,
                    retry=retry,
                    inputs=reply.inputs,
                    outputs=reply.outputs,
                    elapsed_s=elapsed,
                    reason="invalid",
                    ledger_status="invalid",
                    account_state=self.state,
                )
                raise Fault("schema", "JSON không khớp hợp đồng truyện.", 502) from None

            if prefix and not value.text.startswith(prefix):
                self._record(
                    task=task,
                    retry=retry,
                    inputs=reply.inputs,
                    outputs=reply.outputs,
                    elapsed_s=elapsed,
                    reason="invalid",
                    ledger_status="invalid",
                    account_state=self.state,
                )
                raise Fault("incomplete", "Chương viết tiếp không khớp phần đầu.", 502)

            try:
                check_quality(task, value, args, self.duration)
            except Fault:
                self._record(
                    task=task,
                    retry=retry,
                    inputs=reply.inputs,
                    outputs=reply.outputs,
                    elapsed_s=elapsed,
                    reason="invalid",
                    ledger_status="invalid",
                    account_state=self.state,
                )
                raise

            self.state = "CONNECTED"
            self._record(
                task=task,
                retry=retry,
                inputs=reply.inputs,
                outputs=reply.outputs,
                elapsed_s=elapsed,
                reason="stop",
                ledger_status="ok",
                account_state="CONNECTED",
            )
            if self.ledger is not None:
                self.ledger.set_state(self.story_id, "CONNECTED")

            return value, dict(
                provider="openai_account",
                model=self.model,
                request_id=uuid4().hex,
                input_tokens=inputs + reply.inputs,
                output_tokens=outputs + reply.outputs,
                cost_microusd=0,
                mode="ACCOUNT",
                simulation=False,
            )

        raise Fault("incomplete", "Phản hồi chưa hoàn tất.", 502)
