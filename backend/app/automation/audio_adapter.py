"""Runtime Audio Service Adapter for BatchOrchestrator (ASF-043).

Connects Phase 7 Automation to the integrated Audio Service (`backend.app.audio.service`,
persistent `audio_runs` queue & worker) without modifying Agent B/C modules and without
ever referencing `MockAudioEngineFixture` in production runtime.
"""

from __future__ import annotations

import importlib
import json
from pathlib import Path
from typing import Any, Callable, Literal, Protocol
from uuid import uuid4

from .state_machine import ScriptBinding


class AudioRuntimeUnavailableError(RuntimeError):
    """Raised when RuntimeAudioAdapter is invoked before Audio Service is integrated."""


class AudioServiceAdapter(Protocol):
    """Contract between BatchOrchestrator and the Audio Engine runtime."""

    def synthesize(
        self,
        binding: ScriptBinding,
        voice_profile_id: str,
        mode: Literal["MOCK", "LIVE"],
        *,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]: ...


class RuntimeAudioAdapter:
    """Production adapter targeting `backend.app.audio.service` (Integration Milestone 01, 55f5b43).

    Uses persistent `audio_runs` enqueue -> worker `resume(worker_id)` -> verified export files.
    Never imports or uses any test fixture.
    """

    EXPORT_FILENAMES = (
        "normalized_script.json",
        "master.mp3",
        "subtitles.srt",
        "subtitles.ass",
        "audio_manifest.json",
    )

    def __init__(
        self,
        *,
        service_module: Any | None = None,
        worker_id: str | None = None,
        max_worker_ticks: int = 200,
    ):
        self._service = service_module
        self.worker_id = worker_id or f"asf-auto-audio-{uuid4().hex[:8]}"
        self.max_worker_ticks = max_worker_ticks

    def _load_service(self) -> Any:
        if self._service is not None:
            return self._service
        try:
            self._service = importlib.import_module("backend.app.audio.service")
        except ModuleNotFoundError as exc:
            raise AudioRuntimeUnavailableError(
                "Integrated backend.app.audio.service is not present on this branch. "
                "Agent C must merge Integration Milestone 01 (55f5b43) or pass a runtime service."
            ) from exc
        return self._service

    def enqueue(
        self,
        binding: ScriptBinding,
        voice_profile_id: str,
        mode: Literal["MOCK", "LIVE"],
        *,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        svc = self._load_service()
        key = idempotency_key or f"auto-audio-{binding.story_id}-v{binding.script_version}-{uuid4().hex[:8]}"
        req = svc.AudioRunRequest(
            script_version=binding.script_version,
            voice_profile_id=voice_profile_id,
            mode=mode,
            format="mp3",
            subtitles=["srt", "ass"],
        )
        return svc.enqueue_audio_run(binding.story_id, req, key)

    def drain_audio_worker(self, audio_run_id: str) -> dict[str, Any]:
        svc = self._load_service()
        terminal = {"COMPLETED", "FAILED", "CANCELLED"}
        for _ in range(self.max_worker_ticks):
            detail = svc.get_audio_run(audio_run_id)
            if detail["status"] in terminal:
                return detail
            progressed = svc.resume(self.worker_id)
            if not progressed:
                detail = svc.get_audio_run(audio_run_id)
                if detail["status"] in terminal:
                    return detail
                break
        return svc.get_audio_run(audio_run_id)

    def synthesize(
        self,
        binding: ScriptBinding,
        voice_profile_id: str,
        mode: Literal["MOCK", "LIVE"],
        *,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        svc = self._load_service()
        enqueued = self.enqueue(
            binding, voice_profile_id, mode, idempotency_key=idempotency_key
        )
        run_id = enqueued["audio_run_id"]
        detail = self.drain_audio_worker(run_id)
        if detail["status"] != "COMPLETED":
            err = detail.get("error") or f"Audio run ended in status={detail['status']}"
            raise RuntimeError(f"audio_run {run_id} failed: {err}")

        files: dict[str, Path] = {}
        for fname in self.EXPORT_FILENAMES:
            fpath, _sha = svc.get_export_file(run_id, fname)
            files[fname] = Path(fpath)

        manifest = detail.get("manifest")
        if not manifest:
            manifest = json.loads(files["audio_manifest.json"].read_text(encoding="utf-8"))

        return {
            "audio_run_id": run_id,
            "manifest": manifest,
            "files": files,
            "stale": bool(detail.get("stale", False)),
            "cost_microusd": int(detail.get("cost_microusd", manifest.get("cost_microusd", 0))),
        }

    def list_story_audio(self, story_id: str) -> dict[str, Any]:
        return self._load_service().list_story_audio(story_id)

    def control(self, audio_run_id: str, action: str) -> dict[str, Any]:
        return self._load_service().control_audio_run(audio_run_id, action)

    def list_tts_usage(self, story_id: str | None = None) -> dict[str, Any]:
        return self._load_service().list_tts_usage(story_id)


class CallableAudioAdapter:
    """Explicit test-only adapter wrapping a callable synthesizer for offline unit/integration tests."""

    def __init__(self, fn: Callable[[ScriptBinding, str, Literal["MOCK", "LIVE"]], dict[str, Any]]):
        self._fn = fn

    def synthesize(
        self,
        binding: ScriptBinding,
        voice_profile_id: str,
        mode: Literal["MOCK", "LIVE"],
        *,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        return self._fn(binding, voice_profile_id, mode)
