from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import Field

from backend.app.audio.contracts import ApprovalStatus, StrictAudioModel
from backend.app.tts.contracts import ExecutionMode


class ManifestSegment(StrictAudioModel):
    segment_index: int = Field(ge=0)
    chapter_ordinal: int = Field(ge=1)
    text_sha256: str
    audio_sha256: str
    start_ms: int = Field(ge=0)
    end_ms: int = Field(ge=0)
    duration_ms: int = Field(ge=0)
    pause_after_ms: int = Field(ge=0)
    cache_hit: bool
    resumed_from_checkpoint: bool
    attempts: int = Field(ge=0)


class ManifestExportFile(StrictAudioModel):
    format: str
    path: str
    sha256: str
    size_bytes: int = Field(ge=0)
    probe: dict[str, Any] = Field(default_factory=dict)


class AudioManifest(StrictAudioModel):
    manifest_version: str = "1.0"
    contract_version: str = "phase5-provisional-v1"
    story_id: str
    job_id: str
    title: str
    script_version: int = Field(ge=1)
    script_checksum: str
    quality_report_id: str
    approval_status: ApprovalStatus
    approved_at: str
    execution_mode: ExecutionMode
    is_mock: bool
    mock_notice: str = ""
    voice_profile: dict[str, Any]
    normalization: dict[str, Any]
    audio_metrics: dict[str, Any]
    segments: list[ManifestSegment]
    exports: dict[str, ManifestExportFile]
    subtitle_summary: dict[str, Any]
    cost_summary: dict[str, Any]
    cache_stats: dict[str, int]
    created_at: str
    manifest_sha256: str = ""

    def with_computed_checksum(self) -> "AudioManifest":
        body = self.model_dump()
        body["manifest_sha256"] = ""
        canonical = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        return self.model_copy(update={"manifest_sha256": digest})

    def write_json(self, path: Path) -> Path:
        resolved = Path(path).resolve()
        resolved.parent.mkdir(parents=True, exist_ok=True)
        signed = self.with_computed_checksum()
        payload = json.dumps(signed.model_dump(), ensure_ascii=False, indent=2).encode("utf-8")
        fd, tmp_name = tempfile.mkstemp(dir=resolved.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_name, resolved)
            return resolved
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise

    @staticmethod
    def now_iso() -> str:
        return datetime.now(timezone.utc).isoformat()
