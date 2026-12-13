from __future__ import annotations

import hashlib
import json
import os
import random
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from pydantic import Field

from backend.app.audio.contracts import AudioPipelineError, StrictAudioModel
from backend.app.tts.contracts import ExecutionMode, TTSFault

SegmentStatus = Literal["pending", "completed", "failed"]


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 3
    base_delay_seconds: float = 0.25
    max_delay_seconds: float = 10.0
    backoff_factor: float = 2.0
    jitter_seconds: float = 0.05

    def should_retry(self, error: Exception, attempt: int) -> bool:
        if attempt >= self.max_attempts:
            return False
        if isinstance(error, TTSFault):
            return error.retryable
        if isinstance(error, AudioPipelineError):
            return error.retryable
        return False

    def compute_delay(self, error: Exception, attempt: int) -> float:
        if isinstance(error, TTSFault) and error.retry_after_seconds is not None:
            return min(self.max_delay_seconds, max(0.0, error.retry_after_seconds))
        exp = self.base_delay_seconds * (self.backoff_factor ** max(0, attempt - 1))
        jitter = random.uniform(0.0, self.jitter_seconds) if self.jitter_seconds > 0 else 0.0
        return min(self.max_delay_seconds, exp + jitter)


class SegmentCheckpointRecord(StrictAudioModel):
    segment_index: int = Field(ge=0)
    chapter_ordinal: int = Field(ge=1)
    text_sha256: str
    cache_key: str = ""
    status: SegmentStatus = "pending"
    audio_path: str = ""
    audio_sha256: str = ""
    duration_ms: int = Field(default=0, ge=0)
    attempts: int = Field(default=0, ge=0)
    cache_hit: bool = False
    last_error: str = ""
    updated_at: str = ""


class PipelineCheckpointState(StrictAudioModel):
    story_id: str
    script_version: int = Field(ge=1)
    script_checksum: str
    voice_profile_id: str
    execution_mode: ExecutionMode
    total_segments: int = Field(ge=1)
    segments: dict[str, SegmentCheckpointRecord] = Field(default_factory=dict)
    updated_at: str = ""


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class PipelineCheckpoint:
    """
    Persistent atomic checkpoint store for TTS segments.

    Guarantees:
    - Never re-synthesizes valid completed segments on recovery.
    - Rejects checkpoint reuse if script_version or script_checksum changed.
    - Automatically re-queues segments whose files are missing or corrupted.
    """

    def __init__(self, checkpoint_path: Path, state: PipelineCheckpointState) -> None:
        self.checkpoint_path = Path(checkpoint_path).resolve()
        self.state = state

    @staticmethod
    def _now_iso() -> str:
        return datetime.now(timezone.utc).isoformat()

    @classmethod
    def load_or_create(
        cls,
        checkpoint_path: Path,
        *,
        story_id: str,
        script_version: int,
        script_checksum: str,
        voice_profile_id: str,
        execution_mode: ExecutionMode,
        total_segments: int,
    ) -> "PipelineCheckpoint":
        resolved = Path(checkpoint_path).resolve()
        if resolved.exists():
            raw = json.loads(resolved.read_text(encoding="utf-8"))
            state = PipelineCheckpointState.model_validate(raw)
            if state.story_id != story_id:
                raise AudioPipelineError(
                    "CHECKPOINT_STORY_MISMATCH",
                    f"Checkpoint belongs to story '{state.story_id}', not '{story_id}'.",
                    status=409,
                )
            if state.script_version != script_version or state.script_checksum != script_checksum:
                raise AudioPipelineError(
                    "SCRIPT_VERSION_MISMATCH",
                    (
                        f"Checkpoint bound to script v{state.script_version} ({state.script_checksum[:12]}), "
                        f"but current script is v{script_version} ({script_checksum[:12]})."
                    ),
                    status=409,
                )
            if state.voice_profile_id != voice_profile_id:
                raise AudioPipelineError(
                    "VOICE_CONSISTENCY_VIOLATION",
                    (
                        f"Checkpoint bound to voice profile '{state.voice_profile_id}', "
                        f"cannot resume with '{voice_profile_id}'."
                    ),
                    status=409,
                )
            if state.execution_mode != execution_mode:
                raise AudioPipelineError(
                    "MODE_MISMATCH",
                    f"Checkpoint execution_mode is '{state.execution_mode}', cannot resume in '{execution_mode}'.",
                    status=409,
                )
            cp = cls(resolved, state)
            cp.verify_completed_segments()
            return cp

        state = PipelineCheckpointState(
            story_id=story_id,
            script_version=script_version,
            script_checksum=script_checksum,
            voice_profile_id=voice_profile_id,
            execution_mode=execution_mode,
            total_segments=total_segments,
            updated_at=cls._now_iso(),
        )
        cp = cls(resolved, state)
        cp.save()
        return cp

    def verify_completed_segments(self) -> list[int]:
        """Re-check SHA-256 of every completed segment file; downgrade missing/corrupt ones to pending."""
        invalidated: list[int] = []
        changed = False
        for key, rec in list(self.state.segments.items()):
            if rec.status != "completed":
                continue
            path = Path(rec.audio_path) if rec.audio_path else None
            if (
                path is None
                or not path.exists()
                or path.stat().st_size == 0
                or _sha256_file(path) != rec.audio_sha256
            ):
                self.state.segments[key] = rec.model_copy(
                    update={
                        "status": "pending",
                        "audio_path": "",
                        "audio_sha256": "",
                        "last_error": "Re-queued on recovery: missing or checksum mismatch",
                        "updated_at": self._now_iso(),
                    }
                )
                invalidated.append(rec.segment_index)
                changed = True
        if changed:
            self.save()
        return invalidated

    def get_valid_completed(self, segment_index: int, expected_text_sha: str) -> SegmentCheckpointRecord | None:
        rec = self.state.segments.get(str(segment_index))
        if rec is None or rec.status != "completed":
            return None
        if rec.text_sha256 != expected_text_sha:
            return None
        path = Path(rec.audio_path)
        if not path.exists() or path.stat().st_size == 0:
            return None
        if _sha256_file(path) != rec.audio_sha256:
            return None
        return rec

    def mark_completed(
        self,
        *,
        segment_index: int,
        chapter_ordinal: int,
        text_sha256: str,
        cache_key: str,
        audio_path: Path,
        audio_sha256: str,
        duration_ms: int,
        attempts: int,
        cache_hit: bool,
    ) -> SegmentCheckpointRecord:
        rec = SegmentCheckpointRecord(
            segment_index=segment_index,
            chapter_ordinal=chapter_ordinal,
            text_sha256=text_sha256,
            cache_key=cache_key,
            status="completed",
            audio_path=str(audio_path),
            audio_sha256=audio_sha256,
            duration_ms=duration_ms,
            attempts=attempts,
            cache_hit=cache_hit,
            last_error="",
            updated_at=self._now_iso(),
        )
        self.state.segments[str(segment_index)] = rec
        self.state.updated_at = self._now_iso()
        self.save()
        return rec

    def mark_failed(
        self,
        *,
        segment_index: int,
        chapter_ordinal: int,
        text_sha256: str,
        attempts: int,
        error_message: str,
    ) -> SegmentCheckpointRecord:
        rec = SegmentCheckpointRecord(
            segment_index=segment_index,
            chapter_ordinal=chapter_ordinal,
            text_sha256=text_sha256,
            status="failed",
            attempts=attempts,
            last_error=error_message[:500],
            updated_at=self._now_iso(),
        )
        self.state.segments[str(segment_index)] = rec
        self.state.updated_at = self._now_iso()
        self.save()
        return rec

    def save(self) -> None:
        self.checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.state.model_dump(), ensure_ascii=False, indent=2).encode("utf-8")
        fd, tmp_name = tempfile.mkstemp(dir=self.checkpoint_path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_name, self.checkpoint_path)
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise
