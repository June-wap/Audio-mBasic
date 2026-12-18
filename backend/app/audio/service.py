from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, SecretStr

from backend.app.ai.contracts import Fault
from backend.app.ai.vault import WindowsVault
from backend.app.audio.assembler import AudioAssembler
from backend.app.audio.cache import AudioCache
from backend.app.audio.listening import inspect_pcm
from backend.app.audio.contracts import CorruptedAudioError, ScriptChapter
from backend.app.audio.ffmpeg_processor import FFmpegAudioProcessor, sha256_file
from backend.app.audio.normalizer import VietnameseTextNormalizer
from backend.app.audio.processor import ProcessedSegment
from backend.app.audio.segmenter import AudioSegmenter
from backend.app.db import DATA, ROOT, transaction
from backend.app.story.binding import approved_binding
from backend.app.subtitles.engine import SubtitleEngine
from backend.app.subtitles.exporters import ASSStyleConfig, export_ass, export_srt
from backend.app.tts.base import BaseTTSProvider
from backend.app.tts.contracts import TTSFault, TTSRequest
from backend.app.tts.google_cloud_provider import GoogleCloudTTSProvider
from backend.app.tts.local_piper import project_piper
from backend.app.tts.mock_provider import MockTTSProvider
from backend.app.tts.openai_provider import OpenAITTSProvider
from backend.app.tts.voice_profiles import VoiceProfile as EngineVoiceProfile

LEASE_SECONDS = 30.0
MAX_CHUNK_ATTEMPTS = 3

VALID_EXPORT_FILES = frozenset(
    {
        "normalized_script.json",
        "master.mp3",
        "master.wav",
        "subtitles.srt",
        "subtitles.ass",
        "audio_manifest.json",
    }
)

# Optional hook for tests to inject custom providers (e.g., fault-injecting MockTTSProvider)
_PROVIDER_FACTORY: Callable[[dict[str, Any], WindowsVault], BaseTTSProvider] | None = None
_MOCK_DURATION_SCALE: float = 0.08


def set_test_hooks(
    *,
    provider_factory: Callable[[dict[str, Any], WindowsVault], BaseTTSProvider] | None = None,
    mock_duration_scale: float = 0.08,
) -> None:
    global _PROVIDER_FACTORY, _MOCK_DURATION_SCALE
    _PROVIDER_FACTORY = provider_factory
    _MOCK_DURATION_SCALE = mock_duration_scale


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class VoiceProfileInput(StrictInput):
    name: str = Field(min_length=1, max_length=120)
    provider: Literal["mock_tts", "mock", "openai", "google_cloud", "local"] = "mock_tts"
    model: str = Field(default="mock-vi-v1", min_length=1, max_length=120)
    voice_id: str = Field(min_length=1, max_length=120)
    language: str = Field(default="vi-VN", pattern=r"^[a-z]{2}(-[A-Z]{2})?$")
    speaking_rate: float = Field(default=1.0, ge=0.5, le=2.0)
    pitch: float = Field(default=0.0, ge=-12.0, le=12.0)
    sample_rate: int = Field(default=24000)
    options: dict[str, Any] = Field(default_factory=dict)
    description: str = Field(default="", max_length=400)
    api_key: SecretStr | None = None
    enabled: bool = True


class AudioRunRequest(StrictInput):
    script_version: int = Field(ge=1)
    voice_profile_id: str = Field(min_length=1, max_length=120)
    mode: Literal["MOCK", "LIVE"] = "MOCK"
    format: Literal["mp3", "wav"] = "mp3"
    subtitles: list[Literal["srt", "ass"]] = Field(default_factory=lambda: ["srt", "ass"])
    live_approved: bool = False
    budget_microusd: int | None = Field(default=None, ge=0)


def _canonical_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha256_str(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def _voice_settings_sha256(voice: dict[str, Any]) -> str:
    options = voice.get("options") if isinstance(voice.get("options"), dict) else json.loads(voice.get("options_json") or "{}")
    payload = {
        "cache_key_version": "v2",
        "model": voice.get("model") or "mock-vi-v1",
        "language": voice.get("language", "vi-VN"),
        "speaking_rate": round(float(voice.get("speaking_rate", 1.0)), 4),
        "pitch": round(float(voice.get("pitch", 0.0)), 4),
        "sample_rate": int(voice.get("sample_rate", 24000)),
        "format": "wav",
        "options": options,
        "normalizer_version": "p12-v1",
    }
    if voice.get("provider") == "local":
        provider = project_piper(ROOT, voice["voice_id"])
        model = provider.resolve_model_path(voice["voice_id"])
        payload["piper_files"] = [sha256_file(path) for path in
                                  (model, model.with_suffix(".onnx.json"), Path(provider.piper_bin))]
    return _sha256_str(_canonical_json(payload))


def _chunk_cache_key(text_sha256: str, voice_snapshot: dict[str, Any]) -> str:
    raw = (
        f"{text_sha256}:{voice_snapshot['provider']}:"
        f"{voice_snapshot['voice_id']}:{voice_snapshot['settings_sha256']}"
    )
    return _sha256_str(raw)


def _normalize_provider_kind(provider: str) -> Literal["mock", "openai", "google_cloud", "local"]:
    if provider in ("mock", "mock_tts"):
        return "mock"
    if provider == "openai":
        return "openai"
    if provider == "google_cloud":
        return "google_cloud"
    return "local"


def _row_to_voice_dict(row: Any) -> dict[str, Any]:
    d = dict(row)
    options = json.loads(d.get("options_json") or "{}")
    return {
        "id": d["id"],
        "name": d["name"],
        "provider": d["provider"],
        "model": d.get("model") or "mock-vi-v1",
        "voice_id": d["voice_id"],
        "language": d["language"],
        "speaking_rate": float(d["speaking_rate"]),
        "pitch": float(d["pitch"]),
        "sample_rate": int(d["sample_rate"]),
        "options": options,
        "has_credential": bool(d.get("credential_ref")),
        "description": d.get("description") or "",
        "enabled": bool(d["enabled"]),
        "simulation": d["provider"] in ("mock", "mock_tts"),
        "created_at": d["created_at"],
        "updated_at": d["updated_at"],
    }


def ensure_default_voices(q) -> None:
    count = q("SELECT COUNT(*) AS c FROM voice_profiles").first()["c"]
    if count > 0:
        return
    now = time.time()
    defaults = [
        (
            "vp-mock-north",
            "Giọng kể miền Bắc (MOCK)",
            "mock_tts",
            "mock-vi-v1",
            "vi-VN-mock-01",
            "vi-VN",
            1.0,
            0.0,
            24000,
            "{}",
            None,
            "Giọng mô phỏng cục bộ cho kiểm thử kỹ thuật (không phải giọng đọc thật).",
            1,
            now,
            now,
        ),
        (
            "vp-mock-south",
            "Giọng kể miền Nam trầm (MOCK)",
            "mock_tts",
            "mock-vi-v1",
            "vi-VN-mock-02",
            "vi-VN",
            0.96,
            -1.5,
            24000,
            "{}",
            None,
            "Giọng mô phỏng cục bộ tốc độ chậm hơn.",
            1,
            now,
            now,
        ),
    ]
    for item in defaults:
        q(
            """INSERT OR IGNORE INTO voice_profiles(
                id, name, provider, model, voice_id, language, speaking_rate, pitch,
                sample_rate, options_json, credential_ref, description, enabled, created_at, updated_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            *item,
        )


def list_voices() -> list[dict[str, Any]]:
    with transaction(write=True) as q:
        ensure_default_voices(q)
        rows = q("SELECT * FROM voice_profiles ORDER BY created_at ASC, name ASC")
        return [_row_to_voice_dict(r) for r in rows]


def create_voice(data: VoiceProfileInput) -> dict[str, Any]:
    if data.sample_rate not in (16000, 22050, 24000, 44100, 48000):
        raise Fault("validation", "Sample rate không được hỗ trợ.", 422)
    vid = "vp-" + uuid4().hex[:12]
    now = time.time()
    cred_ref = None
    if data.api_key is not None and data.api_key.get_secret_value().strip():
        cred_ref = f"ASF:tts:{vid}"
        WindowsVault().put(cred_ref, data.api_key.get_secret_value().strip())

    try:
        with transaction(write=True) as q:
            if q("SELECT 1 FROM voice_profiles WHERE name=?", data.name).first():
                raise Fault("conflict", f"Tên giọng đọc '{data.name}' đã tồn tại.", 409)
            q(
                """INSERT INTO voice_profiles(
                    id, name, provider, model, voice_id, language, speaking_rate, pitch,
                    sample_rate, options_json, credential_ref, description, enabled, created_at, updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                vid,
                data.name,
                data.provider,
                data.model,
                data.voice_id,
                data.language,
                data.speaking_rate,
                data.pitch,
                data.sample_rate,
                _canonical_json(data.options),
                cred_ref,
                data.description,
                1 if data.enabled else 0,
                now,
                now,
            )
            row = q("SELECT * FROM voice_profiles WHERE id=?", vid).first()
            return _row_to_voice_dict(row)
    except Exception:
        if cred_ref:
            try:
                WindowsVault().delete(cred_ref)
            except Exception:
                pass
        raise


def update_voice(voice_id: str, data: VoiceProfileInput) -> dict[str, Any]:
    if data.sample_rate not in (16000, 22050, 24000, 44100, 48000):
        raise Fault("validation", "Sample rate không được hỗ trợ.", 422)
    now = time.time()
    with transaction(write=True) as q:
        existing = q("SELECT * FROM voice_profiles WHERE id=?", voice_id).first()
        if not existing:
            raise Fault("not_found", "Không tìm thấy hồ sơ giọng đọc.", 404)
        dup = q("SELECT id FROM voice_profiles WHERE name=? AND id<>?", data.name, voice_id).first()
        if dup:
            raise Fault("conflict", f"Tên giọng đọc '{data.name}' đã tồn tại.", 409)
        cred_ref = existing["credential_ref"]
        if data.api_key is not None and data.api_key.get_secret_value().strip():
            cred_ref = cred_ref or f"ASF:tts:{voice_id}"
            WindowsVault().put(cred_ref, data.api_key.get_secret_value().strip())
        q(
            """UPDATE voice_profiles
               SET name=?, provider=?, model=?, voice_id=?, language=?, speaking_rate=?,
                   pitch=?, sample_rate=?, options_json=?, credential_ref=?, description=?,
                   enabled=?, updated_at=?
               WHERE id=?""",
            data.name,
            data.provider,
            data.model,
            data.voice_id,
            data.language,
            data.speaking_rate,
            data.pitch,
            data.sample_rate,
            _canonical_json(data.options),
            cred_ref,
            data.description,
            1 if data.enabled else 0,
            now,
            voice_id,
        )
        row = q("SELECT * FROM voice_profiles WHERE id=?", voice_id).first()
        return _row_to_voice_dict(row)


def delete_voice(voice_id: str) -> dict[str, Any]:
    with transaction(write=True) as q:
        existing = q("SELECT * FROM voice_profiles WHERE id=?", voice_id).first()
        if not existing:
            raise Fault("not_found", "Không tìm thấy hồ sơ giọng đọc.", 404)
        active = q(
            """SELECT 1 FROM audio_runs
               WHERE voice_profile_id=? AND status IN (
                   'QUEUED','NORMALIZING','SYNTHESIZING','MERGING','ALIGNING','WAITING_RETRY','PAUSED'
               )""",
            voice_id,
        ).first()
        if active:
            raise Fault("conflict", "Không thể xóa giọng đọc đang có phiên tạo audio hoạt động.", 409)
        used = q("SELECT 1 FROM audio_runs WHERE voice_profile_id=?", voice_id).first()
        if used:
            raise Fault("conflict", "Không thể xóa giọng đọc đã gắn lịch sử audio.", 409)
        cred_ref = existing["credential_ref"]
        q("DELETE FROM voice_profiles WHERE id=?", voice_id)
    if cred_ref:
        WindowsVault().delete(cred_ref)
    return {"deleted": True}


def verify_approval_gate(
    q,
    story_id: str,
    script_version: int,
    requested_mode: Literal["MOCK", "LIVE"],
    *,
    expected_binding: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """
    Unified Tier-2 Approval Entry Gate (ASF-040).
    Delegates verification to backend.app.story.binding.approved_binding() inside the
    caller's transaction so Enqueue, Worker Claim, and Pre-Publish share one source of truth.
    """
    story = q("SELECT id FROM stories WHERE id=?", story_id).first()
    if not story:
        raise Fault("not_found", "Không tìm thấy truyện.", 404)

    binding = approved_binding(
        q,
        story_id,
        script_version,
        mode=requested_mode,
        expected=expected_binding,
    )
    art = q("SELECT path FROM artifacts WHERE id=?", binding["approved_script_id"]).first()
    path = (DATA / art["path"]).resolve()
    script_doc = json.loads(path.read_bytes().decode("utf-8"))
    return binding, script_doc


def enqueue_audio_run(
    story_id: str,
    req: AudioRunRequest,
    idempotency_key: str,
) -> dict[str, Any]:
    req_hash = _sha256_str(
        _canonical_json({"story_id": story_id, "payload": req.model_dump(mode="json")})
    )
    now = time.time()

    with transaction(write=True) as q:
        ensure_default_voices(q)

        existing = q("SELECT * FROM audio_runs WHERE request_key=?", idempotency_key).first()
        if existing:
            if existing["story_id"] != story_id or existing["request_hash"] != req_hash:
                raise Fault("conflict", "Idempotency-Key đã dùng cho truyện hoặc nội dung khác.", 409)
            return _format_enqueue_response(dict(existing))

        binding, script = verify_approval_gate(q, story_id, req.script_version, req.mode)

        voice_row = q("SELECT * FROM voice_profiles WHERE id=?", req.voice_profile_id).first()
        if not voice_row or not voice_row["enabled"]:
            raise Fault("not_found", "Không tìm thấy hồ sơ giọng đọc đang bật.", 404)

        voice_dict = _row_to_voice_dict(voice_row)
        if script.get("mode") == "LOCAL":
            cfg = json.loads(q("SELECT config_snapshot FROM jobs WHERE story_id=?", story_id).first()["config_snapshot"])
            if voice_dict["provider"] != "local" or voice_dict["voice_id"] != cfg["studio"]["voice"]:
                raise Fault("voice", "Yêu cầu đúng giọng Piper đã chọn khi tạo truyện.", 409)
        is_mock_provider = voice_dict["provider"] in ("mock", "mock_tts")
        if req.mode == "MOCK" and not is_mock_provider:
            raise Fault("mode_mismatch", "Chế độ MOCK chỉ được dùng với mock_tts provider.", 409)
        if req.mode == "LIVE" and is_mock_provider:
            raise Fault("mode_mismatch", "mock_tts không thể chạy ở chế độ LIVE.", 409)
        if req.mode == "LIVE" and not req.live_approved:
            raise Fault("live_not_approved", "Cần xác nhận live_approved=true trước khi chạy LIVE TTS.", 403)

        voice_snapshot = {
            "id": voice_dict["id"],
            "name": voice_dict["name"],
            "provider": voice_dict["provider"],
            "model": voice_dict["model"],
            "voice_id": voice_dict["voice_id"],
            "language": voice_dict["language"],
            "speaking_rate": voice_dict["speaking_rate"],
            "pitch": voice_dict["pitch"],
            "sample_rate": voice_dict["sample_rate"],
            "options": voice_dict["options"],
            "credential_ref": voice_row["credential_ref"],
            "settings_sha256": _voice_settings_sha256(voice_dict),
        }

        run_id = uuid4().hex
        q(
            """INSERT INTO audio_runs(
                id, request_key, request_hash, story_id, script_version, approved_script_id,
                script_sha256, voice_profile_id, voice_snapshot_json, mode, status, progress,
                attempts, fencing_token, next_retry_at, budget_microusd, cost_microusd,
                created_at, updated_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            run_id,
            idempotency_key,
            req_hash,
            story_id,
            req.script_version,
            binding["approved_script_id"],
            binding["script_sha256"],
            voice_dict["id"],
            _canonical_json(voice_snapshot),
            req.mode,
            "QUEUED",
            0,
            0,
            0,
            0.0,
            req.budget_microusd,
            0,
            now,
            now,
        )
        row = q("SELECT * FROM audio_runs WHERE id=?", run_id).first()
        return _format_enqueue_response(dict(row))


def _format_enqueue_response(run: dict[str, Any]) -> dict[str, Any]:
    return {
        "audio_run_id": run["id"],
        "story_id": run["story_id"],
        "script_version": run["script_version"],
        "approved_script_id": run["approved_script_id"],
        "script_sha256": run["script_sha256"],
        "mode": run["mode"],
        "status": run["status"],
        "simulation": run["mode"] == "MOCK",
    }


def resolve_production_status(
    *,
    job_status: str,
    quality_stage: str,
    stale_from: int | None,
    approved_script_id: str | None,
    audio_run: dict[str, Any] | None = None,
) -> str:
    if job_status == "CANCELLED":
        return "CANCELLED"
    if job_status == "FAILED":
        return "FAILED"
    if job_status == "PAUSED":
        return "PAUSED"
    if job_status == "WAITING_RETRY":
        return "WAITING_RETRY"
    if job_status == "QUEUED":
        return "QUEUED"
    if job_status == "RUNNING":
        return "WRITING"
    if job_status == "WAITING_APPROVAL":
        return "WAITING_APPROVAL"

    if audio_run:
        bound = (
            approved_script_id is not None
            and stale_from is None
            and audio_run.get("approved_script_id") == approved_script_id
        )
        status = audio_run["status"]
        if bound:
            if status == "COMPLETED":
                return "COMPLETED"
            if status == "FAILED":
                return "FAILED"
            if status == "PAUSED":
                return "PAUSED"
            if status == "WAITING_RETRY":
                return "WAITING_RETRY"
            if status == "QUEUED":
                return "AUDIO_QUEUED"
            if status in ("NORMALIZING", "SYNTHESIZING", "MERGING", "ALIGNING"):
                return "AUDIO_RUNNING"
        elif status == "COMPLETED":
            return "AUDIO_STALE"

    if stale_from is not None or quality_stage == "UNCHECKED":
        return "NEEDS_QUALITY_CHECK"
    if quality_stage in ("CHECK", "LIVE_CHECK"):
        return "QUALITY_CHECKING"
    if quality_stage == "REWRITE":
        return "REWRITING"
    if quality_stage == "NEEDS_REVIEW":
        return "NEEDS_REVIEW"
    if quality_stage == "READY" and approved_script_id is None:
        return "WAITING_APPROVAL"
    if approved_script_id is not None:
        return "APPROVED"
    return "NEEDS_QUALITY_CHECK"


def resolve_production_action(
    *,
    production_status: str,
    job_status: str,
    job_stage: str,
    quality_stage: str,
    stale_from: int | None,
    approved_script_id: str | None,
    audio_run: dict[str, Any] | None = None,
) -> dict[str, str | None]:
    """
    ASF-079: Distinguish waiting contexts without inventing non-contract statuses.
    Separates AI cost consent, Quality Review, and Final Script Approval via metadata.
    """
    if job_status == "WAITING_APPROVAL":
        stage = job_stage or "SELECTION"
        if stage == "SELECTION":
            return {
                "production_stage": stage,
                "waiting_reason": "LIVE_STEP_SELECTION",
                "next_action": "ADVANCE_SELECTION",
                "action_label": "Xác nhận bước SELECTION để chuẩn bị kịch bản LIVE",
            }
        return {
            "production_stage": stage,
            "waiting_reason": "AI_COST_CONSENT",
            "next_action": "CONFIRM_AI_COST",
            "action_label": f"Chờ xác nhận chi phí AI cho bước {stage}",
        }

    if production_status == "WAITING_APPROVAL" and quality_stage == "READY" and approved_script_id is None:
        return {
            "production_stage": "FINAL_APPROVAL",
            "waiting_reason": "FINAL_SCRIPT_APPROVAL",
            "next_action": "APPROVE_FINAL_SCRIPT",
            "action_label": "Chờ duyệt kịch bản cuối để mở khóa Audio",
        }

    if production_status == "NEEDS_QUALITY_CHECK":
        return {
            "production_stage": "QUALITY_CHECK",
            "waiting_reason": "APPROVAL_STALE" if stale_from is not None else "QUALITY_CHECK_REQUIRED",
            "next_action": "RUN_QUALITY_CHECK",
            "action_label": "Chờ chạy kiểm duyệt Quality Engine",
        }

    if production_status == "NEEDS_REVIEW":
        return {
            "production_stage": "QUALITY_REVIEW",
            "waiting_reason": "QUALITY_REVIEW_REQUIRED",
            "next_action": "REVIEW_QUALITY",
            "action_label": "Chờ rà soát và xử lý lỗi Quality Review",
        }

    if production_status == "QUALITY_CHECKING":
        return {
            "production_stage": quality_stage,
            "waiting_reason": "QUALITY_IN_PROGRESS",
            "next_action": "WAIT_QUALITY",
            "action_label": "Đang chạy kiểm duyệt chất lượng",
        }

    if production_status == "REWRITING":
        return {
            "production_stage": "REWRITE",
            "waiting_reason": "QUALITY_REWRITE_IN_PROGRESS",
            "next_action": "WAIT_REWRITE",
            "action_label": "Đang sửa chương theo báo cáo Quality",
        }

    if production_status == "AUDIO_STALE":
        return {
            "production_stage": "SCRIPT_EDITED",
            "waiting_reason": "APPROVAL_STALE",
            "next_action": "RECHECK_QUALITY",
            "action_label": "Kịch bản đã sửa — kiểm duyệt và duyệt lại để tạo Audio mới",
        }

    if production_status == "APPROVED":
        return {
            "production_stage": "AUDIO_READY",
            "waiting_reason": None,
            "next_action": "START_AUDIO",
            "action_label": "Kịch bản đã duyệt — sẵn sàng tạo Audio",
        }

    if production_status in ("AUDIO_QUEUED", "AUDIO_RUNNING"):
        return {
            "production_stage": audio_run["status"] if audio_run else "AUDIO",
            "waiting_reason": None,
            "next_action": "WAIT_AUDIO",
            "action_label": "Đang tổng hợp Audio và phụ đề",
        }

    if production_status == "COMPLETED":
        return {
            "production_stage": "EXPORT_READY",
            "waiting_reason": None,
            "next_action": "DOWNLOAD_EXPORTS",
            "action_label": "Hoàn tất — sẵn sàng tải MP3/WAV/SRT/ASS",
        }

    if production_status in ("QUEUED", "WRITING"):
        return {
            "production_stage": job_stage or "WRITING",
            "waiting_reason": None,
            "next_action": "WAIT_STORY",
            "action_label": "Đang sinh kịch bản",
        }

    return {
        "production_stage": job_stage or (audio_run["status"] if audio_run else production_status),
        "waiting_reason": None,
        "next_action": "INSPECT_STATUS",
        "action_label": None,
    }


def _run_is_stale(run: dict[str, Any], story: dict[str, Any]) -> bool:
    if story["stale_from"] is not None:
        return True
    if not story["approved_script_id"]:
        return True
    return (
        run["approved_script_id"] != story["approved_script_id"]
        or run["script_version"] != story["script_version"]
    )


def get_audio_run(audio_run_id: str) -> dict[str, Any]:
    with transaction() as q:
        run_row = q("SELECT * FROM audio_runs WHERE id=?", audio_run_id).first()
        if not run_row:
            raise Fault("not_found", "Không tìm thấy phiên tạo audio.", 404)
        run = dict(run_row)
        story = dict(
            q(
                "SELECT id, title, script_version, approved_script_id, stale_from FROM stories WHERE id=?",
                run["story_id"],
            ).first()
        )
        chunks = [
            dict(r)
            for r in q(
                "SELECT ordinal, chapter_ordinal, text_sha256, cache_key, cache_hit, status, attempts, start_ms, end_ms, duration_ms, error FROM audio_chunks WHERE audio_run_id=? ORDER BY ordinal",
                audio_run_id,
            )
        ]
        exports = [
            dict(r)
            for r in q(
                """SELECT e.kind, a.sha256, a.path
                   FROM audio_exports e JOIN artifacts a ON a.id=e.artifact_id
                   WHERE e.audio_run_id=? ORDER BY e.kind""",
                audio_run_id,
            )
        ]
        manifest = None
        if run["manifest_artifact_id"]:
            art = q("SELECT path FROM artifacts WHERE id=?", run["manifest_artifact_id"]).first()
            if art:
                p = (DATA / art["path"]).resolve()
                if p.is_relative_to(DATA) and p.is_file():
                    manifest = json.loads(p.read_text(encoding="utf-8"))

        voice_snap = json.loads(run["voice_snapshot_json"])
        voice_snap.pop("credential_ref", None)
        stale = _run_is_stale(run, story)

        return {
            "audio_run_id": run["id"],
            "story_id": run["story_id"],
            "story_title": story["title"],
            "mode": run["mode"],
            "simulation": run["mode"] == "MOCK",
            "status": run["status"],
            "progress": run["progress"],
            "stale": stale,
            "duration_ms": run["duration_ms"],
            "cost_microusd": run["cost_microusd"],
            "budget_microusd": run["budget_microusd"],
            "error": run["error"],
            "script_binding": {
                "story_id": run["story_id"],
                "script_version": run["script_version"],
                "approved_script_id": run["approved_script_id"],
                "script_sha256": run["script_sha256"],
            },
            "voice_profile": voice_snap,
            "chunks": chunks,
            "exports": [e["kind"] for e in exports],
            "manifest": manifest,
            "created_at": run["created_at"],
            "updated_at": run["updated_at"],
        }


def list_story_audio(story_id: str) -> dict[str, Any]:
    with transaction() as q:
        story_row = q(
            "SELECT id, script_version, approved_script_id, stale_from FROM stories WHERE id=?",
            story_id,
        ).first()
        if not story_row:
            raise Fault("not_found", "Không tìm thấy truyện.", 404)
        story = dict(story_row)
        job_row = q(
            "SELECT status, stage FROM jobs WHERE story_id=? ORDER BY created_at DESC LIMIT 1",
            story_id,
        ).first()
        qrun_row = q("SELECT stage FROM quality_runs WHERE story_id=?", story_id).first()
        run_rows = [
            dict(r)
            for r in q(
                "SELECT * FROM audio_runs WHERE story_id=? ORDER BY created_at DESC",
                story_id,
            )
        ]

        latest_valid = next(
            (r["id"] for r in run_rows if r["status"] == "COMPLETED" and not _run_is_stale(r, story)),
            None,
        )
        has_stale_completed = any(
            r["status"] == "COMPLETED" and _run_is_stale(r, story) for r in run_rows
        )
        audio_stale = has_stale_completed and latest_valid is None

        job_status = job_row["status"] if job_row else "COMPLETED"
        job_stage = job_row["stage"] if job_row else "EXPORT"
        quality_stage = qrun_row["stage"] if qrun_row else "UNCHECKED"

        prod_status = resolve_production_status(
            job_status=job_status,
            quality_stage=quality_stage,
            stale_from=story["stale_from"],
            approved_script_id=story["approved_script_id"],
            audio_run=run_rows[0] if run_rows else None,
        )
        action_meta = resolve_production_action(
            production_status=prod_status,
            job_status=job_status,
            job_stage=job_stage,
            quality_stage=quality_stage,
            stale_from=story["stale_from"],
            approved_script_id=story["approved_script_id"],
            audio_run=run_rows[0] if run_rows else None,
        )

        summaries = []
        for r in run_rows:
            exports = [
                x["kind"]
                for x in q("SELECT kind FROM audio_exports WHERE audio_run_id=? ORDER BY kind", r["id"])
            ]
            vsnap = json.loads(r["voice_snapshot_json"])
            vsnap.pop("credential_ref", None)
            summaries.append(
                {
                    "audio_run_id": r["id"],
                    "script_version": r["script_version"],
                    "approved_script_id": r["approved_script_id"],
                    "mode": r["mode"],
                    "simulation": r["mode"] == "MOCK",
                    "status": r["status"],
                    "progress": r["progress"],
                    "stale": _run_is_stale(r, story),
                    "duration_ms": r["duration_ms"],
                    "cost_microusd": r["cost_microusd"],
                    "error": r["error"],
                    "voice_profile": vsnap,
                    "exports": exports,
                    "created_at": r["created_at"],
                    "updated_at": r["updated_at"],
                }
            )

        return {
            "story_id": story_id,
            "current_script_version": story["script_version"],
            "approved_script_id": story["approved_script_id"],
            "latest_valid_run_id": latest_valid,
            "audio_stale": audio_stale,
            "production_status": prod_status,
            "production_stage": action_meta["production_stage"],
            "waiting_reason": action_meta["waiting_reason"],
            "next_action": action_meta["next_action"],
            "action_label": action_meta["action_label"],
            "runs": summaries,
        }


def control_audio_run(audio_run_id: str, action: str) -> dict[str, Any]:
    now = time.time()
    with transaction(write=True) as q:
        row = q("SELECT * FROM audio_runs WHERE id=?", audio_run_id).first()
        if not row:
            raise Fault("not_found", "Không tìm thấy phiên tạo audio.", 404)
        status = row["status"]

        if action == "pause":
            if status not in ("QUEUED", "NORMALIZING", "SYNTHESIZING", "MERGING", "ALIGNING", "WAITING_RETRY"):
                raise Fault("conflict", f"Không thể tạm dừng từ trạng thái {status}.", 409)
            q(
                "UPDATE audio_runs SET status='PAUSED', lease_until=NULL, fencing_token=fencing_token+1, updated_at=? WHERE id=?",
                now,
                audio_run_id,
            )
        elif action == "resume":
            if status != "PAUSED":
                raise Fault("conflict", f"Không thể tiếp tục từ trạng thái {status}.", 409)
            q(
                "UPDATE audio_runs SET status='QUEUED', next_retry_at=0, fencing_token=fencing_token+1, updated_at=? WHERE id=?",
                now,
                audio_run_id,
            )
        elif action == "retry":
            if status != "FAILED":
                raise Fault("conflict", f"Chỉ thử lại được từ trạng thái FAILED (hiện tại {status}).", 409)
            q(
                "UPDATE audio_chunks SET status='QUEUED', error=NULL, updated_at=? WHERE audio_run_id=? AND status='FAILED'",
                now,
                audio_run_id,
            )
            q(
                "UPDATE audio_runs SET status='QUEUED', error=NULL, next_retry_at=0, fencing_token=fencing_token+1, updated_at=? WHERE id=?",
                now,
                audio_run_id,
            )
        elif action == "cancel":
            if status in ("COMPLETED", "CANCELLED"):
                raise Fault("conflict", f"Không thể hủy từ trạng thái {status}.", 409)
            q(
                "UPDATE audio_runs SET status='CANCELLED', lease_until=NULL, fencing_token=fencing_token+1, updated_at=? WHERE id=?",
                now,
                audio_run_id,
            )
        else:
            raise Fault("validation", f"Hành động không hợp lệ: {action}", 422)
    return get_audio_run(audio_run_id)


def get_export_file(audio_run_id: str, filename: str) -> tuple[Path, str]:
    if filename not in VALID_EXPORT_FILES or "/" in filename or "\\" in filename or ".." in filename:
        raise Fault("not_found", "Tên tệp xuất không hợp lệ.", 404)
    with transaction() as q:
        row = q(
            """SELECT a.path, a.sha256
               FROM audio_exports e JOIN artifacts a ON a.id=e.artifact_id
               WHERE e.audio_run_id=? AND e.kind=?""",
            audio_run_id,
            filename,
        ).first()
        if not row:
            raise Fault("not_found", "Chưa có tệp xuất này.", 404)
        p = (DATA / row["path"]).resolve()
        if not p.is_relative_to(DATA) or not p.is_file():
            raise Fault("conflict", "Tệp xuất không tồn tại trên đĩa.", 409)
        if sha256_file(p) != row["sha256"]:
            raise Fault("checksum_mismatch", "Checksum tệp xuất bị sai lệch.", 409)
        return p, row["sha256"]


def list_tts_usage(story_id: str | None = None) -> dict[str, Any]:
    with transaction() as q:
        if story_id:
            rows = [dict(r) for r in q("SELECT * FROM tts_usage WHERE story_id=? ORDER BY created_at DESC", story_id)]
        else:
            rows = [dict(r) for r in q("SELECT * FROM tts_usage ORDER BY created_at DESC LIMIT 200")]
    committed_live = sum(r["cost_microusd"] for r in rows if r["mode"] == "LIVE" and r["status"] == "committed")
    unknown_live = sum(r["cost_microusd"] for r in rows if r["mode"] == "LIVE" and r["status"] == "unknown")
    saved = sum(r["saved_microusd"] for r in rows if r["cache_hit"])
    return {
        "committed_live_microusd": committed_live,
        "unknown_live_microusd": unknown_live,
        "mock_cost_microusd": 0,
        "saved_by_cache_microusd": saved,
        "records": rows,
    }


def preview_voice(voice_id: str, text: str) -> bytes:
    """Generate a short offline WAV preview for MOCK or local Piper voices. Blocks paid providers."""
    with transaction(write=True) as q:
        ensure_default_voices(q)
        row = q("SELECT * FROM voice_profiles WHERE id=?", voice_id).first()
    if not row:
        raise Fault("not_found", "Không tìm thấy hồ sơ giọng đọc.", 404)
    voice = _row_to_voice_dict(row)
    if voice["provider"] == "local":
        provider = _build_provider(voice)
        return provider.synthesize(TTSRequest(
            provider="local", model=voice["model"], voice_id=voice["voice_id"],
            speaking_rate=voice["speaking_rate"], sample_rate_hz=voice["sample_rate"],
            language=voice["language"], execution_mode="LIVE", text=text,
        )).audio_bytes
    if voice["provider"] not in ("mock", "mock_tts"):
        raise Fault("live_not_approved", "Nghe thử trực tiếp chỉ hỗ trợ giọng MOCK ngoại tuyến.", 403)
    provider = MockTTSProvider(duration_scale=0.04)
    req = TTSRequest(
        text=text,
        provider="mock",
        model=voice["model"],
        voice_id=voice["voice_id"],
        language=voice["language"],
        speaking_rate=voice["speaking_rate"],
        pitch=voice["pitch"],
        sample_rate_hz=voice["sample_rate"],
        output_format="wav",
        execution_mode="MOCK",
        live_approved=False,
        segment_index=0,
    )
    return provider.synthesize(req).audio_bytes


def estimate_story_audio(story_id: str, voice_profile_id: str, mode: str = "MOCK") -> dict[str, Any]:
    """Estimate segment count, characters, and TTS cost for a story (FE-GAP-006)."""
    eff_mode: Literal["MOCK", "LIVE"] = "LIVE" if mode == "LIVE" else "MOCK"
    with transaction(write=True) as q:
        ensure_default_voices(q)
        voice_row = q("SELECT * FROM voice_profiles WHERE id=?", voice_profile_id).first()
        if not voice_row:
            raise Fault("not_found", "Không tìm thấy hồ sơ giọng đọc.", 404)
        chapters = [
            dict(r)
            for r in q("SELECT ordinal, text FROM chapters WHERE story_id=? ORDER BY ordinal", story_id)
        ]
        if not chapters:
            raise Fault("not_found", "Không tìm thấy chương kịch bản cho truyện này.", 404)
    voice = _row_to_voice_dict(voice_row)
    provider_kind = _normalize_provider_kind(voice["provider"])
    provider = _build_provider(voice)
    seg_result = AudioSegmenter(max_chars=min(1200, provider.capabilities.max_chars_per_request)).segment_chapters(
        [ScriptChapter(ordinal=int(c["ordinal"]), title="", text=c["text"]) for c in chapters]
    )
    total_chars = sum(len(s.text) for s in seg_result.segments)
    est = provider.estimate_cost("".join(s.text for s in seg_result.segments), voice["model"], eff_mode)
    return {
        "story_id": story_id,
        "voice_profile_id": voice_profile_id,
        "provider": voice["provider"],
        "model": voice["model"],
        "mode": eff_mode,
        "simulation": eff_mode == "MOCK" or provider_kind == "mock",
        "segments": len(seg_result.segments),
        "characters": total_chars,
        "estimated_cost_microusd": 0 if eff_mode == "MOCK" else est.cost_microusd,
    }


# ---------------------------------------------------------------------------
# Worker Claim, Lease, Fencing & Step-by-step Execution (No DB lock during IO)
# ---------------------------------------------------------------------------


def _build_provider(voice_snapshot: dict[str, Any]) -> BaseTTSProvider:
    vault = WindowsVault()
    if _PROVIDER_FACTORY is not None:
        return _PROVIDER_FACTORY(voice_snapshot, vault)
    kind = _normalize_provider_kind(voice_snapshot["provider"])
    if kind == "mock":
        return MockTTSProvider(duration_scale=_MOCK_DURATION_SCALE)
    if voice_snapshot["provider"] == "local":
        if voice_snapshot["model"] != voice_snapshot["voice_id"] + ".onnx":
            raise Fault("piper_model", "Tên model phải khớp mã giọng Piper và đuôi .onnx.", 422)
        if "settings_sha256" in voice_snapshot and _voice_settings_sha256(voice_snapshot) != voice_snapshot["settings_sha256"]:
            raise Fault("piper_changed", "Tệp Piper đã thay đổi. Hãy tạo lượt xuất mới.", 409)
        return project_piper(ROOT, voice_snapshot["voice_id"])
    cred_ref = voice_snapshot.get("credential_ref")
    loader = (lambda: SecretStr(vault.get(cred_ref))) if cred_ref else None
    if kind == "openai":
        return OpenAITTSProvider(credential_loader=loader)
    if kind == "google_cloud":
        return GoogleCloudTTSProvider(credential_loader=loader)
    raise Fault("provider_unsupported", f"TTS provider '{voice_snapshot['provider']}' chưa gắn runtime.", 501)


def _claim_audio_run(worker_id: str) -> dict[str, Any] | None:
    now = time.time()
    with transaction(write=True) as q:
        row = q(
            """SELECT * FROM audio_runs
               WHERE (status IN ('QUEUED','WAITING_RETRY') AND next_retry_at <= ?)
                  OR (status IN ('NORMALIZING','SYNTHESIZING','MERGING','ALIGNING')
                      AND (lease_until IS NULL OR lease_until < ?))
               ORDER BY created_at ASC LIMIT 1""",
            now,
            now,
        ).first()
        if not row:
            return None

        run = dict(row)
        expected_binding = {
            "story_id": run["story_id"],
            "script_version": run["script_version"],
            "approved_script_id": run["approved_script_id"],
            "script_sha256": run["script_sha256"],
        }
        try:
            binding, script_doc = verify_approval_gate(
                q, run["story_id"], run["script_version"], run["mode"]
            )
            if (
                binding["approved_script_id"] != expected_binding["approved_script_id"]
                or binding["script_sha256"] != expected_binding["script_sha256"]
            ):
                raise Fault("binding_invalidated", "Script approval invalidated before claim.", 409)
        except Fault as exc:
            q(
                "UPDATE audio_runs SET status='CANCELLED', error=?, lease_until=NULL, updated_at=? WHERE id=?",
                f"Script approval invalidated during synthesis: {exc}",
                now,
                run["id"],
            )
            return None

        new_token = run["fencing_token"] + 1
        q(
            """UPDATE audio_runs
               SET worker_id=?, lease_until=?, heartbeat=?, fencing_token=?,
                   attempts=attempts+1, updated_at=?
               WHERE id=? AND fencing_token=?""",
            worker_id,
            now + LEASE_SECONDS,
            now,
            new_token,
            now,
            run["id"],
            run["fencing_token"],
        )
        run["fencing_token"] = new_token
        run["worker_id"] = worker_id
        run["script_doc"] = script_doc
        run["full_script_json_sha256"] = binding["full_script_json_sha256"]
        return run


def _still_owns(q, run_id: str, fencing_token: int) -> bool:
    row = q("SELECT status, fencing_token FROM audio_runs WHERE id=?", run_id).first()
    if not row:
        return False
    return (
        row["fencing_token"] == fencing_token
        and row["status"] not in ("PAUSED", "CANCELLED", "COMPLETED", "FAILED")
    )


def _renew_lease(run_id: str, fencing_token: int, status: str | None = None, progress: int | None = None) -> bool:
    now = time.time()
    with transaction(write=True) as q:
        if not _still_owns(q, run_id, fencing_token):
            return False
        if status is not None and progress is not None:
            q(
                "UPDATE audio_runs SET status=?, progress=?, lease_until=?, heartbeat=?, updated_at=? WHERE id=? AND fencing_token=?",
                status,
                progress,
                now + LEASE_SECONDS,
                now,
                now,
                run_id,
                fencing_token,
            )
        else:
            q(
                "UPDATE audio_runs SET lease_until=?, heartbeat=?, updated_at=? WHERE id=? AND fencing_token=?",
                now + LEASE_SECONDS,
                now,
                now,
                run_id,
                fencing_token,
            )
        return True


def _reserve_tts_cost(
    *,
    run_id: str,
    story_id: str,
    chunk_ordinal: int,
    provider: str,
    model: str,
    mode: Literal["MOCK", "LIVE"],
    characters: int,
    billable_units: int,
    cost_microusd: int,
    budget_microusd: int | None,
) -> str:
    eff_cost = 0 if mode == "MOCK" else cost_microusd
    uid = uuid4().hex
    now = time.time()
    with transaction(write=True) as q:
        if budget_microusd is not None and eff_cost > 0:
            spent = q(
                """SELECT COALESCE(SUM(cost_microusd), 0) AS s FROM tts_usage
                   WHERE audio_run_id=? AND status IN ('reserved','committed','unknown')""",
                run_id,
            ).first()["s"]
            if spent + eff_cost > budget_microusd:
                raise TTSFault(
                    "BUDGET_EXCEEDED",
                    f"Chi phí TTS ({spent + eff_cost} microUSD) vượt ngân sách ({budget_microusd} microUSD).",
                    retryable=False,
                    status=402,
                    provider=provider,
                )
        q(
            """INSERT INTO tts_usage(
                id, audio_run_id, story_id, chunk_ordinal, provider, model, mode,
                characters, billable_units, cost_microusd, saved_microusd, cache_hit, status, created_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            uid,
            run_id,
            story_id,
            chunk_ordinal,
            provider,
            model,
            mode,
            characters,
            0 if mode == "MOCK" else billable_units,
            eff_cost,
            0,
            0,
            "reserved",
            now,
        )
    return uid


def _finalize_tts_cost(
    usage_id: str,
    run_id: str,
    *,
    status: Literal["committed", "unknown", "refunded"],
    actual_cost_microusd: int | None = None,
) -> None:
    with transaction(write=True) as q:
        if status == "refunded":
            q("UPDATE tts_usage SET status='refunded', cost_microusd=0 WHERE id=?", usage_id)
        elif actual_cost_microusd is not None:
            q("UPDATE tts_usage SET status=?, cost_microusd=? WHERE id=?", status, actual_cost_microusd, usage_id)
        else:
            q("UPDATE tts_usage SET status=? WHERE id=?", status, usage_id)
        total = q(
            "SELECT COALESCE(SUM(cost_microusd), 0) AS s FROM tts_usage WHERE audio_run_id=? AND status IN ('committed','unknown')",
            run_id,
        ).first()["s"]
        q("UPDATE audio_runs SET cost_microusd=? WHERE id=?", total, run_id)


def _record_cache_hit_usage(
    *,
    run_id: str,
    story_id: str,
    chunk_ordinal: int,
    provider: str,
    model: str,
    mode: Literal["MOCK", "LIVE"],
    characters: int,
    saved_microusd: int,
) -> None:
    with transaction(write=True) as q:
        q(
            """INSERT INTO tts_usage(
                id, audio_run_id, story_id, chunk_ordinal, provider, model, mode,
                characters, billable_units, cost_microusd, saved_microusd, cache_hit, status, created_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            uuid4().hex,
            run_id,
            story_id,
            chunk_ordinal,
            provider,
            model,
            mode,
            characters,
            0,
            0,
            0 if mode == "MOCK" else max(0, saved_microusd),
            1,
            "committed",
            time.time(),
        )


def resume(worker_id: str) -> bool:
    """
    Worker tick entry point for Phase 5 Audio Engine.
    Processes one audio_run without holding SQLite locks during TTS/FFmpeg I/O.
    """
    run = _claim_audio_run(worker_id)
    if run is None:
        return False

    run_id = run["id"]
    story_id = run["story_id"]
    token = run["fencing_token"]
    mode: Literal["MOCK", "LIVE"] = run["mode"]
    voice_snap = json.loads(run["voice_snapshot_json"])
    script_doc = run["script_doc"]

    run_dir = DATA / "workspace" / story_id / "audio" / run_id
    chunks_dir = run_dir / "chunks"
    assembly_dir = run_dir / "assembly"
    cache_dir = DATA / "audio_cache"
    chunks_dir.mkdir(parents=True, exist_ok=True)
    assembly_dir.mkdir(parents=True, exist_ok=True)

    ffmpeg = FFmpegAudioProcessor(allowed_root=DATA)
    cache = AudioCache(cache_dir)
    try:
        provider = _build_provider(voice_snap)
        provider_kind = _normalize_provider_kind(voice_snap["provider"])
        # Stage 1: NORMALIZING (idempotent if chunks already populated in DB)
        if not _renew_lease(run_id, token, status="NORMALIZING", progress=5):
            return True

        with transaction() as q:
            existing_chunks = [
                dict(r)
                for r in q("SELECT * FROM audio_chunks WHERE audio_run_id=? ORDER BY ordinal", run_id)
            ]

        normalizer = VietnameseTextNormalizer(
            pronunciation_dict=voice_snap.get("options", {}).get("pronunciation_dict", {})
        )
        raw_chapters = script_doc.get("chapters") or []
        norm_chapters: list[ScriptChapter] = []
        mapping_count = 0
        uncertain: set[str] = set()
        for idx, ch in enumerate(raw_chapters, start=1):
            ordinal = int(ch.get("ordinal") or idx)
            res = normalizer.normalize(ch["text"])
            mapping_count += len(res.changes)
            uncertain.update(res.uncertain_pronunciations)
            norm_chapters.append(
                ScriptChapter(ordinal=ordinal, title=ch.get("title") or "", text=res.normalized_text)
            )
        normalized_full = "\n\n".join(c.text for c in norm_chapters)
        normalized_sha = _sha256_str(normalized_full)

        # Write normalized_script.json (idempotent atomic write)
        norm_path = run_dir / "normalized_script.json"
        norm_payload = {
            "story_id": story_id,
            "script_version": run["script_version"],
            "task": "P12",
            "prompt_version": 1,
            "normalized_sha256": normalized_sha,
            "mapping_count": mapping_count,
            "uncertain_pronunciations": sorted(uncertain),
            "chapters": [c.model_dump() for c in norm_chapters],
        }
        _atomic_write_bytes(norm_path, json.dumps(norm_payload, ensure_ascii=False, indent=2).encode("utf-8"))

        max_chars = min(1200, provider.capabilities.max_chars_per_request)
        segmenter = AudioSegmenter(max_chars=max_chars)
        seg_result = segmenter.segment_chapters(norm_chapters)

        if not existing_chunks:
            now = time.time()
            with transaction(write=True) as q:
                if not _still_owns(q, run_id, token):
                    return True
                for seg in seg_result.segments:
                    ckey = _chunk_cache_key(seg.text_sha256, voice_snap)
                    q(
                        """INSERT OR IGNORE INTO audio_chunks(
                            id, audio_run_id, ordinal, chapter_ordinal, text, text_sha256,
                            cache_key, cache_hit, status, attempts, updated_at
                        ) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                        uuid4().hex,
                        run_id,
                        seg.segment_index + 1,
                        seg.chapter_ordinal,
                        seg.text,
                        seg.text_sha256,
                        ckey,
                        0,
                        "QUEUED",
                        0,
                        now,
                    )
            with transaction() as q:
                existing_chunks = [
                    dict(r)
                    for r in q("SELECT * FROM audio_chunks WHERE audio_run_id=? ORDER BY ordinal", run_id)
                ]

        # Stage 2: SYNTHESIZING chunks (never regenerate valid completed chunks)
        if not _renew_lease(run_id, token, status="SYNTHESIZING", progress=10):
            return True

        seg_by_ordinal = {s.segment_index + 1: s for s in seg_result.segments}
        processed_segments: list[ProcessedSegment] = []
        total_chunks = len(existing_chunks)

        for idx_pos, ch_row in enumerate(existing_chunks):
            ordinal = ch_row["ordinal"]
            seg_spec = seg_by_ordinal[ordinal]
            chunk_rel = Path("workspace") / story_id / "audio" / run_id / "chunks" / f"{ordinal:04d}.wav"
            chunk_abs = (DATA / chunk_rel).resolve()

            # Check cooperative pause/cancel & renew lease before each chunk
            prog = 10 + int(65 * (idx_pos / max(1, total_chunks)))
            if not _renew_lease(run_id, token, status="SYNTHESIZING", progress=prog):
                return True

            # Skip already completed chunk if file exists and SHA-256 + FFprobe match
            if ch_row["status"] == "COMPLETED" and ch_row["path"] and ch_row["sha256"]:
                saved_abs = (DATA / ch_row["path"]).resolve()
                if saved_abs.is_relative_to(DATA) and saved_abs.is_file() and sha256_file(saved_abs) == ch_row["sha256"]:
                    try:
                        probe = ffmpeg.probe_audio(saved_abs)
                        processed_segments.append(
                            ProcessedSegment(
                                segment=seg_spec,
                                audio_path=saved_abs,
                                audio_sha256=probe.sha256,
                                duration_ms=probe.duration_ms,
                                sample_rate_hz=probe.sample_rate_hz,
                                channels=probe.channels,
                                cache_key=ch_row["cache_key"],
                                cache_hit=bool(ch_row["cache_hit"]),
                                resumed_from_checkpoint=True,
                                attempts=ch_row["attempts"],
                                word_timings=[],
                            )
                        )
                        continue
                    except CorruptedAudioError:
                        pass

            tts_req = TTSRequest(
                text=ch_row["text"],
                provider=provider_kind,
                model=voice_snap.get("model") or "mock-vi-v1",
                voice_id=voice_snap["voice_id"],
                language=voice_snap.get("language", "vi-VN"),
                speaking_rate=float(voice_snap.get("speaking_rate", 1.0)),
                pitch=float(voice_snap.get("pitch", 0.0)),
                sample_rate_hz=int(voice_snap.get("sample_rate", 24000)),
                output_format="wav",
                execution_mode=mode,
                live_approved=(mode == "LIVE"),
                segment_index=ordinal - 1,
                extra_options=voice_snap.get("options") or {},
            )

            # Disk cache check
            cached = cache.get(tts_req)
            if cached is not None:
                try:
                    probe = ffmpeg.probe_audio(cached.audio_path)
                    shutil.copyfile(cached.audio_path, chunk_abs)
                    if provider_kind == 'local':
                        inspect_pcm(chunk_abs)
                    c_sha = sha256_file(chunk_abs)
                    est = provider.estimate_cost(ch_row["text"], tts_req.model, mode)
                    _record_cache_hit_usage(
                        run_id=run_id,
                        story_id=story_id,
                        chunk_ordinal=ordinal,
                        provider=voice_snap["provider"],
                        model=tts_req.model,
                        mode=mode,
                        characters=len(ch_row["text"]),
                        saved_microusd=est.cost_microusd,
                    )
                    with transaction(write=True) as q:
                        if not _still_owns(q, run_id, token):
                            return True
                        q(
                            """UPDATE audio_chunks
                               SET status='COMPLETED', cache_hit=1, path=?, sha256=?,
                                   duration_ms=?, error=NULL, updated_at=?
                               WHERE audio_run_id=? AND ordinal=?""",
                            chunk_rel.as_posix(),
                            c_sha,
                            probe.duration_ms,
                            time.time(),
                            run_id,
                            ordinal,
                        )
                    processed_segments.append(
                        ProcessedSegment(
                            segment=seg_spec,
                            audio_path=chunk_abs,
                            audio_sha256=c_sha,
                            duration_ms=probe.duration_ms,
                            sample_rate_hz=probe.sample_rate_hz,
                            channels=probe.channels,
                            cache_key=ch_row["cache_key"],
                            cache_hit=True,
                            resumed_from_checkpoint=False,
                            attempts=0,
                            word_timings=[],
                        )
                    )
                    continue
                except CorruptedAudioError:
                    cache.invalidate(tts_req)

            # Synthesize with bounded retry (no DB lock held during synthesis/FFprobe)
            attempt = int(ch_row["attempts"])
            while True:
                attempt += 1
                est = provider.estimate_cost(ch_row["text"], tts_req.model, mode)
                usage_id = _reserve_tts_cost(
                    run_id=run_id,
                    story_id=story_id,
                    chunk_ordinal=ordinal,
                    provider=voice_snap["provider"],
                    model=tts_req.model,
                    mode=mode,
                    characters=est.characters,
                    billable_units=est.billable_units,
                    cost_microusd=est.cost_microusd,
                    budget_microusd=run.get("budget_microusd"),
                )
                try:
                    tts_res = provider.synthesize(tts_req)
                    _atomic_write_bytes(chunk_abs, tts_res.audio_bytes)
                    probe = ffmpeg.probe_audio(chunk_abs)
                    if (
                        probe.codec_name != "pcm_s16le"
                        or probe.sample_rate_hz != tts_req.sample_rate_hz
                        or probe.channels != 1
                    ):
                        norm_tmp = chunk_abs.with_suffix(".norm.wav")
                        probe = ffmpeg.convert_to_pcm_wav(
                            chunk_abs,
                            norm_tmp,
                            sample_rate_hz=tts_req.sample_rate_hz,
                            channels=1,
                        )
                        os.replace(norm_tmp, chunk_abs)
                    if provider_kind == 'local':
                        inspect_pcm(chunk_abs)
                    c_sha = sha256_file(chunk_abs)
                    _finalize_tts_cost(
                        usage_id,
                        run_id,
                        status="committed",
                        actual_cost_microusd=0 if mode == "MOCK" else tts_res.usage.cost_microusd,
                    )
                    cache.put(
                        tts_req,
                        audio_bytes=chunk_abs.read_bytes(),
                        duration_ms=probe.duration_ms,
                        channels=probe.channels,
                        metadata=tts_res.metadata,
                    )
                    with transaction(write=True) as q:
                        if not _still_owns(q, run_id, token):
                            return True
                        q(
                            """UPDATE audio_chunks
                               SET status='COMPLETED', cache_hit=0, attempts=?, path=?, sha256=?,
                                   duration_ms=?, error=NULL, updated_at=?
                               WHERE audio_run_id=? AND ordinal=?""",
                            attempt,
                            chunk_rel.as_posix(),
                            c_sha,
                            probe.duration_ms,
                            time.time(),
                            run_id,
                            ordinal,
                        )
                    processed_segments.append(
                        ProcessedSegment(
                            segment=seg_spec,
                            audio_path=chunk_abs,
                            audio_sha256=c_sha,
                            duration_ms=probe.duration_ms,
                            sample_rate_hz=probe.sample_rate_hz,
                            channels=probe.channels,
                            cache_key=ch_row["cache_key"],
                            cache_hit=False,
                            resumed_from_checkpoint=False,
                            attempts=attempt,
                            word_timings=tts_res.word_timings,
                        )
                    )
                    break
                except (TTSFault, CorruptedAudioError) as exc:
                    is_unknown = isinstance(exc, TTSFault) and exc.code in ("TIMEOUT", "SERVER_ERROR")
                    _finalize_tts_cost(
                        usage_id,
                        run_id,
                        status="unknown" if is_unknown else "refunded",
                    )
                    if exc.retryable and attempt < MAX_CHUNK_ATTEMPTS:
                        continue
                    with transaction(write=True) as q:
                        q(
                            "UPDATE audio_chunks SET status='FAILED', attempts=?, error=?, updated_at=? WHERE audio_run_id=? AND ordinal=?",
                            attempt,
                            str(exc)[:400],
                            time.time(),
                            run_id,
                            ordinal,
                        )
                    raise

        # Stage 3: MERGING & Loudness Normalization (no DB lock)
        if not _renew_lease(run_id, token, status="MERGING", progress=80):
            return True

        eng_profile = EngineVoiceProfile(
            profile_id=voice_snap["id"],
            name=voice_snap["name"],
            provider=provider_kind,
            model=voice_snap.get("model") or "mock-vi-v1",
            voice_id=voice_snap["voice_id"],
            language=voice_snap.get("language", "vi-VN"),
            speaking_rate=float(voice_snap.get("speaking_rate", 1.0)),
            pitch=float(voice_snap.get("pitch", 0.0)),
            sample_rate_hz=int(voice_snap.get("sample_rate", 24000)),
        )
        assembler = AudioAssembler(ffmpeg)
        assembly = assembler.assemble(
            processed_segments,
            work_dir=assembly_dir,
            voice_profile=eng_profile,
            apply_loudness_normalization=True,
        )

        # Stage 4: ALIGNING & Exporting (WAV, MP3, SRT, ASS, Manifest V1.1)
        if not _renew_lease(run_id, token, status="ALIGNING", progress=90):
            return True

        master_wav_path = run_dir / "master.wav"
        master_mp3_path = run_dir / "master.mp3"
        srt_path = run_dir / "subtitles.srt"
        ass_path = run_dir / "subtitles.ass"
        manifest_path = run_dir / "audio_manifest.json"

        wav_probe = ffmpeg.export_wav(
            assembly.master_wav_path,
            master_wav_path,
            sample_rate_hz=eng_profile.sample_rate_hz,
            channels=1,
        )
        mp3_probe = ffmpeg.export_mp3(
            assembly.master_wav_path,
            master_mp3_path,
            bitrate="192k",
            sample_rate_hz=eng_profile.sample_rate_hz,
            channels=1,
            metadata={"title": script_doc.get("title") or story_id, "comment": f"mode={mode}"},
        )

        # Subtitle alignment strictly bounded by min(wav, mp3) duration
        effective_duration_ms = min(wav_probe.duration_ms, mp3_probe.duration_ms)
        cues = SubtitleEngine().generate(
            assembly.timeline, total_audio_duration_ms=effective_duration_ms
        )
        srt_res = export_srt(cues, srt_path)
        ass_res = export_ass(cues, ass_path, style=ASSStyleConfig(title=script_doc.get("title") or story_id))

        # Build AudioManifestV11 matching docs/API_CONTRACT.md §5 exactly
        timeline_by_idx = {t.segment_index: t for t in assembly.timeline}
        manifest_chunks = []
        for ps in processed_segments:
            tl = timeline_by_idx[ps.segment.segment_index]
            ordinal = ps.segment.segment_index + 1
            rel_path = (Path("workspace") / story_id / "audio" / run_id / "chunks" / f"{ordinal:04d}.wav").as_posix()
            s_ms = min(tl.start_ms, max(0, mp3_probe.duration_ms - 1))
            e_ms = min(tl.end_ms, mp3_probe.duration_ms)
            if e_ms <= s_ms:
                e_ms = min(mp3_probe.duration_ms, s_ms + 1)
            manifest_chunks.append(
                {
                    "ordinal": ordinal,
                    "chapter_ordinal": ps.segment.chapter_ordinal,
                    "text_sha256": ps.segment.text_sha256,
                    "cache_key": ps.cache_key,
                    "cache_hit": ps.cache_hit,
                    "start_ms": s_ms,
                    "end_ms": e_ms,
                    "duration_ms": e_ms - s_ms,
                    "sample_rate": ps.sample_rate_hz,
                    "channels": ps.channels,
                    "sha256": ps.audio_sha256,
                    "path": rel_path,
                    "status": "COMPLETED",
                }
            )

        with transaction() as q:
            usage_rows = [
                dict(r)
                for r in q(
                    "SELECT chunk_ordinal, provider, model, mode, characters, cost_microusd, cache_hit, status FROM tts_usage WHERE audio_run_id=? ORDER BY chunk_ordinal",
                    run_id,
                )
            ]
            total_cost = q("SELECT cost_microusd FROM audio_runs WHERE id=?", run_id).first()["cost_microusd"]

        now = time.time()
        manifest_doc = {
            "schema_version": "1.1",
            "simulation": mode == "MOCK",
            "mode": mode,
            "audio_run_id": run_id,
            "story_id": story_id,
            "script_binding": {
                "story_id": story_id,
                "script_version": run["script_version"],
                "approved_script_id": run["approved_script_id"],
                "script_sha256": run["script_sha256"],
                "full_script_json_sha256": run["full_script_json_sha256"],
            },
            "voice_profile": {
                "id": voice_snap["id"],
                "name": voice_snap["name"],
                "provider": voice_snap["provider"],
                "voice_id": voice_snap["voice_id"],
                "speaking_rate": float(voice_snap["speaking_rate"]),
                "pitch": float(voice_snap["pitch"]),
                "sample_rate": int(voice_snap["sample_rate"]),
                "settings_sha256": voice_snap["settings_sha256"],
            },
            "normalization": {
                "task": "P12",
                "prompt_version": 1,
                "normalized_sha256": normalized_sha,
                "mapping_count": mapping_count,
                "uncertain_pronunciations": sorted(uncertain),
            },
            "chunks": manifest_chunks,
            "audio": {
                "format": "mp3",
                "codec": mp3_probe.codec_name or "mp3",
                "bitrate_kbps": max(32, min(512, (mp3_probe.bit_rate // 1000) if mp3_probe.bit_rate else 192)),
                "sample_rate": mp3_probe.sample_rate_hz,
                "channels": mp3_probe.channels,
                "duration_ms": mp3_probe.duration_ms,
                "size_bytes": mp3_probe.file_size_bytes,
                "sha256": mp3_probe.sha256,
                "ffprobe_verified": True,
            },
            "subtitles": {
                "alignment_source": "mock_timing" if mode == "MOCK" else "tts_timing",
                "srt_sha256": srt_res.sha256,
                "ass_sha256": ass_res.sha256,
                "cue_count": len(cues),
                "max_end_ms": cues[-1].end_ms,
                "within_duration": cues[-1].end_ms <= mp3_probe.duration_ms,
            },
            "files": [
                "normalized_script.json",
                "master.mp3",
                "master.wav",
                "subtitles.srt",
                "subtitles.ass",
                "audio_manifest.json",
            ],
            "usage": usage_rows,
            "cost_microusd": int(total_cost),
            "created_at": now,
        }
        _atomic_write_bytes(
            manifest_path,
            json.dumps(manifest_doc, ensure_ascii=False, indent=2).encode("utf-8"),
        )

        # Stage 5: PRE-PUBLISH GATE inside BEGIN IMMEDIATE (prevents stale artifact publish)
        export_map = {
            "normalized_script.json": norm_path,
            "master.mp3": master_mp3_path,
            "master.wav": master_wav_path,
            "subtitles.srt": srt_path,
            "subtitles.ass": ass_path,
            "audio_manifest.json": manifest_path,
        }
        expected_binding = {
            "story_id": story_id,
            "script_version": run["script_version"],
            "approved_script_id": run["approved_script_id"],
            "script_sha256": run["script_sha256"],
            "full_script_json_sha256": run["full_script_json_sha256"],
        }

        with transaction(write=True) as q:
            if not _still_owns(q, run_id, token):
                return True
            try:
                verify_approval_gate(
                    q,
                    story_id,
                    run["script_version"],
                    mode,
                    expected_binding=expected_binding,
                )
            except Fault as exc:
                q(
                    "UPDATE audio_runs SET status='CANCELLED', error=?, lease_until=NULL, updated_at=? WHERE id=? AND fencing_token=?",
                    f"Script approval invalidated during synthesis: {exc}",
                    time.time(),
                    run_id,
                    token,
                )
                return True

            # Update chunk timings in DB
            for mc in manifest_chunks:
                q(
                    "UPDATE audio_chunks SET start_ms=?, end_ms=?, duration_ms=?, updated_at=? WHERE audio_run_id=? AND ordinal=?",
                    mc["start_ms"],
                    mc["end_ms"],
                    mc["duration_ms"],
                    now,
                    run_id,
                    mc["ordinal"],
                )

            # Determine unique artifact version per story for audio artifacts
            seq = (
                q(
                    "SELECT COALESCE(MAX(version), 0) AS m FROM artifacts WHERE story_id=? AND kind='audio_manifest.json'",
                    story_id,
                ).first()["m"]
                + 1
            )
            manifest_art_id = None
            for kind, fpath in export_map.items():
                art_id = uuid4().hex
                rel = fpath.resolve().relative_to(DATA).as_posix()
                fsha = sha256_file(fpath)
                q(
                    """INSERT INTO artifacts(id, story_id, kind, version, path, sha256, parent_ids_json, created_at)
                       VALUES(?,?,?,?,?,?,?,?)""",
                    art_id,
                    story_id,
                    kind,
                    seq,
                    rel,
                    fsha,
                    json.dumps([run["approved_script_id"]]),
                    now,
                )
                q(
                    "INSERT INTO audio_exports(id, audio_run_id, kind, artifact_id, created_at) VALUES(?,?,?,?,?)",
                    uuid4().hex,
                    run_id,
                    kind,
                    art_id,
                    now,
                )
                if kind == "audio_manifest.json":
                    manifest_art_id = art_id

            q(
                """UPDATE audio_runs
                   SET status='COMPLETED', progress=100, manifest_artifact_id=?,
                       duration_ms=?, lease_until=NULL, error=NULL, updated_at=?
                   WHERE id=? AND fencing_token=?""",
                manifest_art_id,
                mp3_probe.duration_ms,
                now,
                run_id,
                token,
            )
        return True
    except Exception as exc:
        with transaction(write=True) as q:
            if _still_owns(q, run_id, token):
                q(
                    "UPDATE audio_runs SET status='FAILED', error=?, lease_until=NULL, updated_at=? WHERE id=? AND fencing_token=?",
                    str(exc)[:500],
                    time.time(),
                    run_id,
                    token,
                )
        return True
