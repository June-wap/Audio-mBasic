from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from pydantic import Field

from backend.app.tts.contracts import StrictModel, TTSFault, TTSProviderKind


class VoiceProfile(StrictModel):
    profile_id: str = Field(min_length=1, max_length=120, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,119}$")
    name: str = Field(min_length=1, max_length=160)
    provider: TTSProviderKind
    model: str = Field(min_length=1, max_length=120)
    voice_id: str = Field(min_length=1, max_length=120)
    language: str = Field(default="vi-VN", pattern=r"^[a-z]{2}(-[A-Z]{2})?$")
    speaking_rate: float = Field(default=1.0, ge=0.5, le=2.0)
    pitch: float = Field(default=0.0, ge=-20.0, le=20.0)
    sample_rate_hz: int = Field(default=24000)
    target_lufs: float = Field(default=-16.0, ge=-24.0, le=-12.0)
    true_peak_dbtp: float = Field(default=-1.5, ge=-6.0, le=-0.5)
    pause_sentence_ms: int = Field(default=350, ge=0, le=3000)
    pause_paragraph_ms: int = Field(default=750, ge=0, le=5000)
    pause_chapter_ms: int = Field(default=1300, ge=0, le=6000)
    pronunciation_dict: dict[str, str] = Field(default_factory=dict)
    locked: bool = False
    description: str = Field(default="", max_length=500)
    extra_options: dict[str, Any] = Field(default_factory=dict)


DEFAULT_VOICE_PROFILES: tuple[VoiceProfile, ...] = (
    VoiceProfile(
        profile_id="vi-mock-narrator-north",
        name="MOCK Narrator Miền Bắc (Kỹ thuật)",
        provider="mock",
        model="mock-vi-v1",
        voice_id="vi-mock-narrator-north",
        language="vi-VN",
        speaking_rate=1.0,
        pitch=0.0,
        sample_rate_hz=24000,
        description="Profile giả lập cục bộ cho kiểm thử pipeline, không phải giọng đọc thật.",
    ),
    VoiceProfile(
        profile_id="vi-mock-narrator-south",
        name="MOCK Narrator Miền Nam (Kỹ thuật)",
        provider="mock",
        model="mock-vi-v1",
        voice_id="vi-mock-narrator-south",
        language="vi-VN",
        speaking_rate=0.96,
        pitch=-1.5,
        sample_rate_hz=24000,
        description="Profile giả lập cục bộ giọng trầm hơn cho kiểm thử đổi profile.",
    ),
    VoiceProfile(
        profile_id="vi-openai-onyx",
        name="OpenAI Onyx (LIVE)",
        provider="openai",
        model="tts-1-hd",
        voice_id="onyx",
        language="vi-VN",
        speaking_rate=1.0,
        sample_rate_hz=24000,
        description="OpenAI TTS HD narrator voice (yêu cầu phê duyệt LIVE).",
    ),
    VoiceProfile(
        profile_id="vi-gcp-neural2-a",
        name="Google Cloud Neural2-A Tiếng Việt (LIVE)",
        provider="google_cloud",
        model="neural2",
        voice_id="vi-VN-Neural2-A",
        language="vi-VN",
        speaking_rate=1.0,
        sample_rate_hz=24000,
        description="Google Cloud Neural2 giọng nữ tiếng Việt (yêu cầu phê duyệt LIVE).",
    ),
    VoiceProfile(
        profile_id="vi-gcp-wavenet-b",
        name="Google Cloud Wavenet-B Tiếng Việt (LIVE)",
        provider="google_cloud",
        model="wavenet",
        voice_id="vi-VN-Wavenet-B",
        language="vi-VN",
        speaking_rate=0.98,
        sample_rate_hz=24000,
        description="Google Cloud Wavenet giọng nam tiếng Việt (yêu cầu phê duyệt LIVE).",
    ),
)


class VoiceProfileManager:
    """
    Manages voice profiles and enforces voice consistency per story.

    Rule (MASTER_REQUIREMENTS): Never automatically switch voices mid-story.
    """

    def __init__(self, storage_path: Path | None = None, *, load_defaults: bool = True) -> None:
        self._storage_path = storage_path
        self._profiles: dict[str, VoiceProfile] = {}
        self._story_bindings: dict[str, str] = {}
        if load_defaults:
            for profile in DEFAULT_VOICE_PROFILES:
                self._profiles[profile.profile_id] = profile
        if storage_path is not None and storage_path.exists():
            self.load()

    def list_profiles(self, *, provider: TTSProviderKind | None = None) -> list[VoiceProfile]:
        items = list(self._profiles.values())
        if provider is not None:
            items = [p for p in items if p.provider == provider]
        return sorted(items, key=lambda p: p.profile_id)

    def get(self, profile_id: str) -> VoiceProfile:
        if profile_id not in self._profiles:
            raise TTSFault(
                "VOICE_PROFILE_NOT_FOUND",
                f"Voice profile '{profile_id}' does not exist.",
                retryable=False,
                status=404,
            )
        return self._profiles[profile_id]

    def register(self, profile: VoiceProfile, *, overwrite: bool = False) -> VoiceProfile:
        existing = self._profiles.get(profile.profile_id)
        if existing is not None:
            if existing.locked:
                raise TTSFault(
                    "VOICE_PROFILE_LOCKED",
                    f"Voice profile '{profile.profile_id}' is locked and cannot be modified.",
                    retryable=False,
                    status=409,
                )
            if not overwrite:
                raise TTSFault(
                    "VOICE_PROFILE_EXISTS",
                    f"Voice profile '{profile.profile_id}' already exists.",
                    retryable=False,
                    status=409,
                )
        self._profiles[profile.profile_id] = profile
        self._persist_if_configured()
        return profile

    def lock(self, profile_id: str) -> VoiceProfile:
        profile = self.get(profile_id)
        updated = profile.model_copy(update={"locked": True})
        self._profiles[profile_id] = updated
        self._persist_if_configured()
        return updated

    def delete(self, profile_id: str) -> None:
        profile = self.get(profile_id)
        if profile.locked:
            raise TTSFault(
                "VOICE_PROFILE_LOCKED",
                f"Voice profile '{profile_id}' is locked and cannot be deleted.",
                retryable=False,
                status=409,
            )
        if profile_id in self._story_bindings.values():
            raise TTSFault(
                "VOICE_PROFILE_IN_USE",
                f"Voice profile '{profile_id}' is bound to an active story.",
                retryable=False,
                status=409,
            )
        del self._profiles[profile_id]
        self._persist_if_configured()

    def bind_story_profile(
        self,
        story_id: str,
        profile_id: str,
        *,
        allow_override: bool = False,
    ) -> VoiceProfile:
        """Bind a story to a single consistent voice profile; block silent voice switching."""
        profile = self.get(profile_id)
        current = self._story_bindings.get(story_id)
        if current is not None and current != profile_id and not allow_override:
            raise TTSFault(
                "VOICE_CONSISTENCY_VIOLATION",
                (
                    f"Story '{story_id}' is already bound to voice profile '{current}'. "
                    f"Cannot automatically switch to '{profile_id}'."
                ),
                retryable=False,
                status=409,
            )
        self._story_bindings[story_id] = profile_id
        self._persist_if_configured()
        return profile

    def get_story_profile(self, story_id: str) -> VoiceProfile | None:
        pid = self._story_bindings.get(story_id)
        return self._profiles.get(pid) if pid else None

    def _persist_if_configured(self) -> None:
        if self._storage_path is None:
            return
        self._storage_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "profiles": {pid: p.model_dump() for pid, p in sorted(self._profiles.items())},
            "story_bindings": dict(sorted(self._story_bindings.items())),
        }
        data = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        fd, tmp_name = tempfile.mkstemp(dir=self._storage_path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_name, self._storage_path)
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise

    def load(self) -> None:
        if self._storage_path is None or not self._storage_path.exists():
            return
        raw = json.loads(self._storage_path.read_text(encoding="utf-8"))
        for pid, item in raw.get("profiles", {}).items():
            self._profiles[pid] = VoiceProfile.model_validate(item)
        self._story_bindings.update(raw.get("story_bindings", {}))
