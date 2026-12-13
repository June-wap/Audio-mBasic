from __future__ import annotations

import hashlib
import threading
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.app.tts.contracts import ExecutionMode

ApprovalStatus = Literal["APPROVED", "PENDING", "REJECTED", "NEEDS_REVIEW"]
RuntimeEnvironment = Literal["development", "test", "staging", "production"]


class AudioPipelineError(Exception):
    """Structured error raised by the Phase 5 Audio Engine."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        status: int = 400,
        retryable: bool = False,
    ) -> None:
        self.code = code
        self.message = message
        self.status = status
        self.retryable = retryable
        super().__init__(message)


class PipelineInterruptedError(AudioPipelineError):
    """Raised when a worker cooperatively pauses or cancels execution."""

    def __init__(self, reason: Literal["PAUSED", "CANCELLED"]) -> None:
        self.reason = reason
        super().__init__(
            code=f"EXECUTION_{reason}",
            message=f"Audio pipeline execution was {reason.lower()}.",
            status=409,
            retryable=(reason == "PAUSED"),
        )


class CorruptedAudioError(AudioPipelineError):
    """Raised when an audio file fails FFprobe/PCM integrity validation."""

    def __init__(self, message: str, *, retryable: bool = True) -> None:
        super().__init__(
            code="CORRUPTED_AUDIO",
            message=message,
            status=422,
            retryable=retryable,
        )


class StrictAudioModel(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class ScriptChapter(StrictAudioModel):
    ordinal: int = Field(ge=1)
    title: str = Field(default="", max_length=240)
    text: str = Field(min_length=1)


def compute_script_checksum(chapters: list[ScriptChapter]) -> str:
    """
    Deterministic SHA-256 checksum over ordered chapter text (canonical UTF-8).
    Provisional Phase 5 contract — to be aligned with Phase 4 Quality Agent & Architect.
    """
    ordered = sorted(chapters, key=lambda c: c.ordinal)
    joined = "\n\n".join(c.text.strip() for c in ordered)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


class ApprovedScriptContract(StrictAudioModel):
    """
    Provisional integration contract between Phase 4 Quality Engine and Phase 5 Audio Engine.
    Contains the 7 required handoff fields plus chapter payload.
    """

    story_id: str = Field(min_length=1, max_length=120)
    script_version: int = Field(ge=1)
    script_checksum: str = Field(pattern=r"^[a-f0-9]{64}$")
    quality_report_id: str = Field(min_length=1, max_length=120)
    approval_status: ApprovalStatus
    approved_at: str = Field(min_length=1, max_length=64)
    execution_mode: ExecutionMode = "MOCK"

    # Script payload & governance metadata
    title: str = Field(default="Untitled Story", min_length=1, max_length=300)
    chapters: list[ScriptChapter] = Field(min_length=1)
    is_fixture: bool = False
    contract_version: str = "phase5-provisional-v1"

    @model_validator(mode="after")
    def validate_ordinals(self) -> "ApprovedScriptContract":
        ordinals = [c.ordinal for c in self.chapters]
        if len(ordinals) != len(set(ordinals)):
            raise ValueError("Duplicate chapter ordinals in ApprovedScriptContract")
        return self

    def full_text(self) -> str:
        ordered = sorted(self.chapters, key=lambda c: c.ordinal)
        return "\n\n".join(c.text.strip() for c in ordered)


class QualityGateGuard:
    """
    Enforces Quality Gate approval, checksum integrity, and blocks fixture bypasses
    in production or LIVE execution.
    """

    @staticmethod
    def validate(
        contract: ApprovedScriptContract,
        *,
        runtime_env: RuntimeEnvironment = "development",
        expected_script_version: int | None = None,
        expected_script_checksum: str | None = None,
    ) -> None:
        if contract.is_fixture and (
            runtime_env == "production" or contract.execution_mode == "LIVE"
        ):
            raise AudioPipelineError(
                "FIXTURE_FORBIDDEN_IN_PRODUCTION",
                "Fixture approval contracts cannot bypass Quality Gate in production or LIVE mode.",
                status=403,
                retryable=False,
            )

        if contract.approval_status != "APPROVED":
            raise AudioPipelineError(
                "QUALITY_GATE_REJECTED",
                (
                    f"Story '{contract.story_id}' v{contract.script_version} cannot enter Audio Engine "
                    f"because approval_status is '{contract.approval_status}'."
                ),
                status=409,
                retryable=False,
            )

        if not contract.quality_report_id.strip():
            raise AudioPipelineError(
                "MISSING_QUALITY_REPORT",
                "quality_report_id is required before audio generation.",
                status=400,
                retryable=False,
            )

        try:
            datetime.fromisoformat(contract.approved_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise AudioPipelineError(
                "INVALID_APPROVED_AT",
                f"approved_at must be a valid ISO-8601 timestamp: '{contract.approved_at}'.",
                status=400,
                retryable=False,
            ) from exc

        actual_checksum = compute_script_checksum(contract.chapters)
        if actual_checksum != contract.script_checksum:
            raise AudioPipelineError(
                "SCRIPT_CHECKSUM_MISMATCH",
                (
                    f"Script checksum mismatch for story '{contract.story_id}' v{contract.script_version}: "
                    f"expected {contract.script_checksum}, computed {actual_checksum}."
                ),
                status=409,
                retryable=False,
            )

        if expected_script_version is not None and contract.script_version != expected_script_version:
            raise AudioPipelineError(
                "SCRIPT_VERSION_MISMATCH",
                (
                    f"Expected script_version={expected_script_version}, "
                    f"got script_version={contract.script_version}."
                ),
                status=409,
                retryable=False,
            )

        if (
            expected_script_checksum is not None
            and contract.script_checksum != expected_script_checksum
        ):
            raise AudioPipelineError(
                "SCRIPT_CHECKSUM_MISMATCH",
                "Contract script_checksum does not match expected approved checksum.",
                status=409,
                retryable=False,
            )


class ExecutionControl:
    """
    Thread-safe cooperative pause/cancel/recovery control token for audio workers.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._paused = False
        self._cancelled = False

    def pause(self) -> None:
        with self._lock:
            self._paused = True

    def resume(self) -> None:
        with self._lock:
            self._paused = False

    def cancel(self) -> None:
        with self._lock:
            self._cancelled = True

    def is_paused(self) -> bool:
        with self._lock:
            return self._paused

    def is_cancelled(self) -> bool:
        with self._lock:
            return self._cancelled

    def check_control(self) -> None:
        with self._lock:
            if self._cancelled:
                raise PipelineInterruptedError("CANCELLED")
            if self._paused:
                raise PipelineInterruptedError("PAUSED")
