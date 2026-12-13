from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from pydantic import Field

from backend.app.tts.contracts import (
    CostStatus,
    ExecutionMode,
    StrictModel,
    TTSFault,
    TTSProviderKind,
    TTSUsage,
)


class TTSCostRecord(StrictModel):
    record_id: str
    story_id: str
    job_id: str = ""
    segment_index: int = Field(ge=0)
    provider: TTSProviderKind
    model: str
    execution_mode: ExecutionMode
    is_mock: bool
    characters: int = Field(ge=0)
    billable_units: int = Field(ge=0)
    cost_microusd: int = Field(ge=0)
    saved_microusd: int = Field(default=0, ge=0)
    cache_hit: bool = False
    status: CostStatus = "committed"
    created_at: str


class TTSCostTracker:
    """
    Tracks TTS cost per segment/story with pre-request budget reservation,
    unknown-cost tracking on timeouts, cache savings, and strict MOCK/LIVE separation.
    """

    def __init__(self, *, budget_limit_microusd: int | None = None) -> None:
        self.budget_limit_microusd = budget_limit_microusd
        self._records: list[TTSCostRecord] = []
        self._reserved: dict[str, TTSCostRecord] = {}

    @staticmethod
    def _now_iso() -> str:
        return datetime.now(timezone.utc).isoformat()

    @property
    def records(self) -> list[TTSCostRecord]:
        return list(self._records)

    def committed_microusd(self, *, execution_mode: ExecutionMode | None = None) -> int:
        return sum(
            r.cost_microusd
            for r in self._records
            if r.status == "committed"
            and (execution_mode is None or r.execution_mode == execution_mode)
        )

    def reserved_microusd(self) -> int:
        return sum(r.cost_microusd for r in self._reserved.values())

    def unknown_microusd(self) -> int:
        return sum(r.cost_microusd for r in self._records if r.status == "unknown")

    def saved_by_cache_microusd(self) -> int:
        return sum(r.saved_microusd for r in self._records if r.cache_hit)

    def reserve(
        self,
        *,
        story_id: str,
        job_id: str,
        segment_index: int,
        provider: TTSProviderKind,
        model: str,
        usage: TTSUsage,
    ) -> str:
        """Atomically check budget and reserve estimated cost before a TTS call."""
        cost = 0 if usage.is_mock or usage.execution_mode == "MOCK" else usage.cost_microusd
        if self.budget_limit_microusd is not None and cost > 0:
            projected = (
                self.committed_microusd(execution_mode="LIVE")
                + self.reserved_microusd()
                + self.unknown_microusd()
                + cost
            )
            if projected > self.budget_limit_microusd:
                raise TTSFault(
                    "BUDGET_EXCEEDED",
                    (
                        f"Projected LIVE TTS cost ({projected} microUSD) exceeds "
                        f"budget limit ({self.budget_limit_microusd} microUSD)."
                    ),
                    retryable=False,
                    status=402,
                    provider=provider,
                )

        record_id = f"tts-cost-{uuid4().hex[:12]}"
        rec = TTSCostRecord(
            record_id=record_id,
            story_id=story_id,
            job_id=job_id,
            segment_index=segment_index,
            provider=provider,
            model=model,
            execution_mode=usage.execution_mode,
            is_mock=usage.is_mock or usage.execution_mode == "MOCK",
            characters=usage.characters,
            billable_units=0 if usage.is_mock else usage.billable_units,
            cost_microusd=cost,
            cache_hit=False,
            status="reserved",
            created_at=self._now_iso(),
        )
        self._reserved[record_id] = rec
        return record_id

    def commit(self, record_id: str, *, actual_usage: TTSUsage | None = None) -> TTSCostRecord:
        rec = self._reserved.pop(record_id, None)
        if rec is None:
            raise TTSFault(
                "COST_RESERVATION_NOT_FOUND",
                f"Cost reservation '{record_id}' was not found.",
                retryable=False,
                status=404,
            )
        if actual_usage is not None:
            is_mock = actual_usage.is_mock or actual_usage.execution_mode == "MOCK"
            rec = rec.model_copy(
                update={
                    "characters": actual_usage.characters,
                    "billable_units": 0 if is_mock else actual_usage.billable_units,
                    "cost_microusd": 0 if is_mock else actual_usage.cost_microusd,
                    "is_mock": is_mock,
                    "execution_mode": actual_usage.execution_mode,
                    "status": "committed",
                }
            )
        else:
            rec = rec.model_copy(update={"status": "committed"})
        self._records.append(rec)
        return rec

    def mark_unknown(self, record_id: str) -> TTSCostRecord:
        """Retain reserved amount as unknown when a paid API times out or fails ambiguously."""
        rec = self._reserved.pop(record_id, None)
        if rec is None:
            raise TTSFault(
                "COST_RESERVATION_NOT_FOUND",
                f"Cost reservation '{record_id}' was not found.",
                retryable=False,
                status=404,
            )
        rec = rec.model_copy(update={"status": "unknown"})
        self._records.append(rec)
        return rec

    def release(self, record_id: str) -> None:
        """Release a reservation when a request failed before being billed (e.g. 400/401)."""
        rec = self._reserved.pop(record_id, None)
        if rec is not None:
            self._records.append(rec.model_copy(update={"cost_microusd": 0, "status": "refunded"}))

    def record_cache_hit(
        self,
        *,
        story_id: str,
        job_id: str,
        segment_index: int,
        provider: TTSProviderKind,
        model: str,
        execution_mode: ExecutionMode,
        characters: int,
        saved_microusd: int = 0,
    ) -> TTSCostRecord:
        is_mock = execution_mode == "MOCK"
        rec = TTSCostRecord(
            record_id=f"tts-cache-{uuid4().hex[:12]}",
            story_id=story_id,
            job_id=job_id,
            segment_index=segment_index,
            provider=provider,
            model=model,
            execution_mode=execution_mode,
            is_mock=is_mock,
            characters=characters,
            billable_units=0,
            cost_microusd=0,
            saved_microusd=0 if is_mock else max(0, saved_microusd),
            cache_hit=True,
            status="committed",
            created_at=self._now_iso(),
        )
        self._records.append(rec)
        return rec

    def summary(self, *, story_id: str | None = None) -> dict[str, Any]:
        filtered = [r for r in self._records if story_id is None or r.story_id == story_id]
        committed_live = sum(
            r.cost_microusd for r in filtered if r.status == "committed" and not r.is_mock
        )
        unknown_live = sum(
            r.cost_microusd for r in filtered if r.status == "unknown" and not r.is_mock
        )
        saved = sum(r.saved_microusd for r in filtered if r.cache_hit)
        total_chars = sum(r.characters for r in filtered if r.status in ("committed", "unknown"))
        cache_hits = sum(1 for r in filtered if r.cache_hit)
        provider_calls = sum(
            1 for r in filtered if not r.cache_hit and r.status in ("committed", "unknown")
        )
        return {
            "story_id": story_id,
            "total_characters": total_chars,
            "provider_calls": provider_calls,
            "cache_hits": cache_hits,
            "committed_live_microusd": committed_live,
            "unknown_live_microusd": unknown_live,
            "mock_cost_microusd": 0,
            "saved_by_cache_microusd": saved,
            "budget_limit_microusd": self.budget_limit_microusd,
            "currency": "USD",
        }
