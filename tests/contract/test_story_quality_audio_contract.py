"""Contract test suite for AI Story Factory V1.1 (Story <-> Quality <-> Audio).

Owned by Agent C (Architect). Validates:
1. Live Story & Quality API contract (script versioning, SHA-256 checksums,
   stale_from invalidation, Approval Gate Tier 1 & standard error envelope).
2. Approve -> Audio Entry Gate (Tier 2) invariant checks.
3. Audio Manifest V1.1 schema & invariants (timing, chunks, cache_key, relative paths).
4. Unified Production Job State Machine mapping.
5. Proposed 006_audio migration DDL integrity on an isolated in-memory SQLite DB.
"""

from hashlib import sha256
from pathlib import Path
import sqlite3
from typing import Literal

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from backend.app import worker
from backend.app.api import app
from backend.app.db import DATA, transaction


# ---------------------------------------------------------------------------
# Reference Contract Models (Source of truth: docs/API_CONTRACT.md)
# ---------------------------------------------------------------------------

HEX64 = r"^[0-9a-f]{64}$"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ScriptBinding(StrictModel):
    story_id: str = Field(min_length=1)
    script_version: int = Field(ge=1)
    approved_script_id: str = Field(min_length=1)
    script_sha256: str = Field(pattern=HEX64)
    full_script_json_sha256: str = Field(pattern=HEX64)


class VoiceProfileSnapshot(StrictModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    provider: str = Field(min_length=1)
    voice_id: str = Field(min_length=1)
    speaking_rate: float = Field(ge=0.5, le=2.0)
    pitch: float = Field(ge=-12.0, le=12.0)
    sample_rate: int = Field(ge=8000, le=48000)
    settings_sha256: str = Field(pattern=HEX64)


class NormalizationMeta(StrictModel):
    task: Literal["P12"] = "P12"
    prompt_version: int = Field(ge=1)
    normalized_sha256: str = Field(pattern=HEX64)
    mapping_count: int = Field(ge=0)
    uncertain_pronunciations: list[str] = Field(default_factory=list)


class AudioChunkMeta(StrictModel):
    ordinal: int = Field(ge=1)
    chapter_ordinal: int = Field(ge=1)
    text_sha256: str = Field(pattern=HEX64)
    cache_key: str = Field(pattern=HEX64)
    cache_hit: bool
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    duration_ms: int = Field(gt=0)
    sample_rate: int = Field(ge=8000, le=48000)
    channels: int = Field(ge=1, le=2)
    sha256: str = Field(pattern=HEX64)
    path: str = Field(min_length=1)
    status: Literal["COMPLETED"]

    @model_validator(mode="after")
    def validate_chunk(self):
        if self.end_ms - self.start_ms != self.duration_ms:
            raise ValueError("Chunk duration_ms must equal end_ms - start_ms")
        if Path(self.path).is_absolute() or ".." in Path(self.path).parts:
            raise ValueError("Chunk path must be relative inside DATA")
        return self


class AudioFileMeta(StrictModel):
    format: Literal["mp3", "wav"]
    codec: str = Field(min_length=1)
    bitrate_kbps: int = Field(ge=32, le=512)
    sample_rate: int = Field(ge=8000, le=48000)
    channels: int = Field(ge=1, le=2)
    duration_ms: int = Field(gt=0)
    size_bytes: int = Field(gt=0)
    sha256: str = Field(pattern=HEX64)
    ffprobe_verified: bool


class SubtitleMeta(StrictModel):
    alignment_source: Literal["tts_timing", "forced_alignment", "mock_timing"]
    srt_sha256: str = Field(pattern=HEX64)
    ass_sha256: str = Field(pattern=HEX64)
    cue_count: int = Field(ge=1)
    max_end_ms: int = Field(ge=0)
    within_duration: bool


class AudioManifestV11(StrictModel):
    schema_version: Literal["1.1"] = "1.1"
    simulation: bool
    mode: Literal["MOCK", "LIVE"]
    audio_run_id: str = Field(min_length=1)
    story_id: str = Field(min_length=1)
    script_binding: ScriptBinding
    voice_profile: VoiceProfileSnapshot
    normalization: NormalizationMeta
    chunks: list[AudioChunkMeta] = Field(min_length=1)
    audio: AudioFileMeta
    subtitles: SubtitleMeta
    files: list[str] = Field(min_length=1)
    usage: list[dict] = Field(default_factory=list)
    cost_microusd: int = Field(ge=0)
    created_at: float = Field(gt=0)

    @model_validator(mode="after")
    def validate_invariants(self):
        for fname in self.files:
            if "/" in fname or "\\" in fname or ".." in fname:
                raise ValueError("Manifest files entries must be single-segment filenames")
        if self.simulation != (self.mode == "MOCK"):
            raise ValueError("simulation flag must match mode == 'MOCK'")
        if self.subtitles.max_end_ms > self.audio.duration_ms or not self.subtitles.within_duration:
            raise ValueError("Subtitles exceed audio duration")
        prev_end = 0
        for idx, chunk in enumerate(self.chunks, start=1):
            if chunk.ordinal != idx:
                raise ValueError("Chunk ordinals must be contiguous 1..N")
            if chunk.start_ms < prev_end:
                raise ValueError("Chunks must not overlap in time")
            if chunk.end_ms > self.audio.duration_ms:
                raise ValueError("Chunk end_ms exceeds master audio duration")
            expected_cache = sha256(
                f"{chunk.text_sha256}:{self.voice_profile.provider}:{self.voice_profile.voice_id}:{self.voice_profile.settings_sha256}".encode()
            ).hexdigest()
            if chunk.cache_key != expected_cache:
                raise ValueError("Chunk cache_key does not match contract formula")
            prev_end = chunk.end_ms
        return self


def resolve_production_status(
    *,
    job_status: str,
    quality_stage: str,
    stale_from: int | None,
    approved_script_id: str | None,
    audio_run: dict | None = None,
) -> str:
    """Reference mapper from docs/API_CONTRACT.md §6.2."""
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

    # job_status == "COMPLETED"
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


def check_audio_entry_gate(
    q,
    story_id: str,
    script_version: int,
    requested_mode: Literal["MOCK", "LIVE"] = "MOCK",
    expected_binding: dict | None = None,
) -> dict:
    """Reference Tier-2 Approval Gate validator (Enqueue / Worker Claim / Pre-Publish)."""
    import json

    story = q(
        "SELECT id, script_version, approved_script_id, stale_from FROM stories WHERE id=?",
        story_id,
    ).first()
    if not story:
        raise ValueError("missing_story")
    if not story["approved_script_id"]:
        raise ValueError("not_approved")
    if story["stale_from"] is not None:
        raise ValueError("stale_script")
    if story["script_version"] != script_version:
        raise ValueError("version_mismatch")

    run = q("SELECT stage, version FROM quality_runs WHERE story_id=?", story_id).first()
    if not run or run["stage"] != "READY" or run["version"] != script_version:
        raise ValueError("quality_not_ready")

    approved = q(
        "SELECT id, story_id, kind, version, path, sha256 FROM artifacts WHERE id=?",
        story["approved_script_id"],
    ).first()
    if (
        not approved
        or approved["story_id"] != story_id
        or approved["kind"] != "full_script.json"
        or approved["version"] != script_version
    ):
        raise ValueError("approved_artifact_mismatch")

    txt = q(
        "SELECT id, path, sha256 FROM artifacts WHERE story_id=? AND kind='full_script.txt' AND version=?",
        story_id,
        script_version,
    ).first()
    if not txt:
        raise ValueError("missing_script_txt")

    raw_by_kind = {}
    for art in (approved, txt):
        p = (DATA / art["path"]).resolve()
        if not p.is_relative_to(DATA) or not p.is_file():
            raise ValueError("artifact_missing_on_disk")
        raw = p.read_bytes()
        if sha256(raw).hexdigest() != art["sha256"]:
            raise ValueError("checksum_mismatch")
        raw_by_kind[art["id"]] = raw

    script_doc = json.loads(raw_by_kind[approved["id"]])
    if requested_mode == "LIVE" and (script_doc.get("simulation") is True or script_doc.get("mode") == "MOCK"):
        raise ValueError("mode_mismatch")

    binding = {
        "story_id": story_id,
        "script_version": script_version,
        "approved_script_id": approved["id"],
        "script_sha256": txt["sha256"],
        "full_script_json_sha256": approved["sha256"],
    }
    if expected_binding is not None and binding != expected_binding:
        raise ValueError("binding_invalidated")
    return binding


# ---------------------------------------------------------------------------
# Helpers for live FastAPI tests
# ---------------------------------------------------------------------------


def make_client():
    client = TestClient(app, base_url="http://127.0.0.1:8000")
    csrf = client.get("/api/v1/session").json()["csrf"]
    headers = {"Origin": "http://127.0.0.1:8000", "X-CSRF": csrf}
    return client, headers


def run_worker_to_idle(max_ticks: int = 200):
    for _ in range(max_ticks):
        if not worker.tick(delay=0):
            return
    raise AssertionError("Worker did not reach idle state within max_ticks")


# ---------------------------------------------------------------------------
# 1. [RUNTIME CONTRACT] Live Story <-> Quality <-> Approval Gate Tests
#    Exercises actual FastAPI routes, SQLite WAL, worker.tick, and disk artifacts.
# ---------------------------------------------------------------------------


def test_runtime_story_quality_approval_gate_and_audio_entry_binding():
    client, headers = make_client()

    # Submit a story batch (MOCK)
    res = client.post(
        "/api/v1/story-batches",
        headers={**headers, "Idempotency-Key": "contract-story-001"},
        json={"quantity": 1, "duration": 30, "seed": 42},
    )
    assert res.status_code == 202
    body = res.json()
    assert body["simulation"] is True
    sid = body["story_ids"][0]

    run_worker_to_idle()

    # Verify v1 export & SHA-256 contract
    detail = client.get(f"/api/v1/stories/{sid}").json()
    assert detail["status"] == "COMPLETED"
    assert detail["version"] == 1
    assert detail["approved"] is False
    assert detail["simulation"] is True

    txt_res = client.get(f"/api/v1/stories/{sid}/export/full_script.txt?version=1")
    assert txt_res.status_code == 200
    assembled = "\n\n".join(c["text"] for c in detail["chapters"]).encode("utf-8")
    assert txt_res.content == assembled

    # Tier 2 Audio Entry Gate MUST fail before approval
    with transaction() as q:
        with pytest.raises(ValueError, match="not_approved"):
            check_audio_entry_gate(q, sid, 1, requested_mode="MOCK")

    # Run Quality Check on v1
    q_res = client.post(
        f"/api/v1/stories/{sid}/quality",
        headers=headers,
        json={"script_version": 1, "rewrite": False},
    )
    assert q_res.status_code == 200
    q_body = q_res.json()
    assert q_body["stage"] == "READY"
    assert q_body["report"]["fingerprint"]["sha256"] == sha256(assembled).hexdigest()
    assert q_body["report"]["total"] >= 85

    # Approve v1
    app_res = client.post(
        f"/api/v1/stories/{sid}/approve",
        headers=headers,
        json={"script_version": 1},
    )
    assert app_res.status_code == 200
    assert app_res.json() == {"approved": True}

    # MOCK approval MUST NOT trigger LIVE audio
    with transaction() as q:
        with pytest.raises(ValueError, match="mode_mismatch"):
            check_audio_entry_gate(q, sid, 1, requested_mode="LIVE")

    # Tier 2 Audio Entry Gate MUST pass for MOCK and yield exact script_binding
    with transaction() as q:
        binding = check_audio_entry_gate(q, sid, 1, requested_mode="MOCK")
    assert binding["script_version"] == 1
    assert binding["script_sha256"] == sha256(assembled).hexdigest()

    # Pre-publish binding verification succeeds while script is unchanged
    with transaction() as q:
        assert check_audio_entry_gate(q, sid, 1, requested_mode="MOCK", expected_binding=binding) == binding

    # Edit chapter 1 while TTS is in-flight -> v2, stale_from=1, approval cleared
    ch1 = detail["chapters"][0]
    edit_res = client.put(
        f"/api/v1/chapters/{ch1['id']}",
        headers=headers,
        json={"text": ch1["text"] + " Chi tiết bổ sung hợp lệ.", "expected_version": ch1["version"]},
    )
    assert edit_res.status_code == 200
    assert edit_res.json() == {"version": 2}

    # Approving v2 without re-checking quality MUST return 409 standard error envelope
    blocked = client.post(
        f"/api/v1/stories/{sid}/approve",
        headers=headers,
        json={"script_version": 2},
    )
    assert blocked.status_code == 409
    err = blocked.json()
    assert set(err.keys()) == {"code", "message", "retryable", "correlation_id"}
    assert err["retryable"] is False

    # Pre-publish / claim check for in-flight audio run MUST reject stale binding
    with transaction() as q:
        with pytest.raises(ValueError, match="not_approved"):
            check_audio_entry_gate(q, sid, 1, requested_mode="MOCK", expected_binding=binding)
        with pytest.raises(ValueError, match="not_approved"):
            check_audio_entry_gate(q, sid, 2, requested_mode="MOCK")


# ---------------------------------------------------------------------------
# 2. [SPEC CONTRACT] Audio Manifest V1.1 Schema & Invariant Tests
#    Validates frozen V1.1 specification before Phase 5 runtime implementation.
# ---------------------------------------------------------------------------


def _sample_manifest() -> dict:
    h = "a" * 64
    text_hash = "b" * 64
    settings_hash = "c" * 64
    cache_key = sha256(f"{text_hash}:mock_tts:vi-VN-mock-01:{settings_hash}".encode()).hexdigest()
    return {
        "schema_version": "1.1",
        "simulation": True,
        "mode": "MOCK",
        "audio_run_id": "run001",
        "story_id": "story001",
        "script_binding": {
            "story_id": "story001",
            "script_version": 1,
            "approved_script_id": "art001",
            "script_sha256": h,
            "full_script_json_sha256": h,
        },
        "voice_profile": {
            "id": "vp01",
            "name": "Giọng mẫu",
            "provider": "mock_tts",
            "voice_id": "vi-VN-mock-01",
            "speaking_rate": 1.0,
            "pitch": 0.0,
            "sample_rate": 24000,
            "settings_sha256": settings_hash,
        },
        "normalization": {
            "task": "P12",
            "prompt_version": 1,
            "normalized_sha256": h,
            "mapping_count": 5,
            "uncertain_pronunciations": [],
        },
        "chunks": [
            {
                "ordinal": 1,
                "chapter_ordinal": 1,
                "text_sha256": text_hash,
                "cache_key": cache_key,
                "cache_hit": False,
                "start_ms": 0,
                "end_ms": 5000,
                "duration_ms": 5000,
                "sample_rate": 24000,
                "channels": 1,
                "sha256": h,
                "path": "workspace/story001/audio/run001/chunks/0001.wav",
                "status": "COMPLETED",
            }
        ],
        "audio": {
            "format": "mp3",
            "codec": "mp3",
            "bitrate_kbps": 192,
            "sample_rate": 24000,
            "channels": 1,
            "duration_ms": 5000,
            "size_bytes": 120000,
            "sha256": h,
            "ffprobe_verified": True,
        },
        "subtitles": {
            "alignment_source": "mock_timing",
            "srt_sha256": h,
            "ass_sha256": h,
            "cue_count": 3,
            "max_end_ms": 4950,
            "within_duration": True,
        },
        "files": [
            "normalized_script.json",
            "master.mp3",
            "subtitles.srt",
            "subtitles.ass",
            "audio_manifest.json",
        ],
        "usage": [],
        "cost_microusd": 0,
        "created_at": 1797163406.0,
    }


def test_spec_audio_manifest_v11_valid():
    manifest = AudioManifestV11.model_validate(_sample_manifest())
    assert manifest.schema_version == "1.1"
    assert manifest.simulation is True


def test_spec_audio_manifest_rejects_subtitle_overflow():
    data = _sample_manifest()
    data["subtitles"]["max_end_ms"] = 5100
    with pytest.raises(ValidationError):
        AudioManifestV11.model_validate(data)


def test_spec_audio_manifest_rejects_absolute_chunk_path():
    data = _sample_manifest()
    data["chunks"][0]["path"] = "C:/Windows/System32/bad.wav"
    with pytest.raises(ValidationError):
        AudioManifestV11.model_validate(data)


def test_spec_audio_manifest_rejects_manifest_files_traversal():
    data = _sample_manifest()
    data["files"].append("../escape.mp3")
    with pytest.raises(ValidationError):
        AudioManifestV11.model_validate(data)


def test_spec_audio_manifest_rejects_simulation_mode_mismatch():
    data = _sample_manifest()
    data["mode"] = "LIVE"
    data["simulation"] = True
    with pytest.raises(ValidationError):
        AudioManifestV11.model_validate(data)


# ---------------------------------------------------------------------------
# 3. Unified Production Job State Machine Contract Tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "kwargs,expected",
    [
        (dict(job_status="QUEUED", quality_stage="UNCHECKED", stale_from=None, approved_script_id=None), "QUEUED"),
        (dict(job_status="RUNNING", quality_stage="UNCHECKED", stale_from=None, approved_script_id=None), "WRITING"),
        (dict(job_status="WAITING_APPROVAL", quality_stage="UNCHECKED", stale_from=None, approved_script_id=None), "WAITING_APPROVAL"),
        (dict(job_status="PAUSED", quality_stage="UNCHECKED", stale_from=None, approved_script_id=None), "PAUSED"),
        (dict(job_status="WAITING_RETRY", quality_stage="UNCHECKED", stale_from=None, approved_script_id=None), "WAITING_RETRY"),
        (dict(job_status="CANCELLED", quality_stage="UNCHECKED", stale_from=None, approved_script_id=None), "CANCELLED"),
        (dict(job_status="FAILED", quality_stage="UNCHECKED", stale_from=None, approved_script_id=None), "FAILED"),
        (dict(job_status="COMPLETED", quality_stage="UNCHECKED", stale_from=None, approved_script_id=None), "NEEDS_QUALITY_CHECK"),
        (dict(job_status="COMPLETED", quality_stage="CHECK", stale_from=None, approved_script_id=None), "QUALITY_CHECKING"),
        (dict(job_status="COMPLETED", quality_stage="REWRITE", stale_from=None, approved_script_id=None), "REWRITING"),
        (dict(job_status="COMPLETED", quality_stage="NEEDS_REVIEW", stale_from=None, approved_script_id=None), "NEEDS_REVIEW"),
        (dict(job_status="COMPLETED", quality_stage="READY", stale_from=None, approved_script_id=None), "WAITING_APPROVAL"),
        (dict(job_status="COMPLETED", quality_stage="READY", stale_from=None, approved_script_id="a1"), "APPROVED"),
        (dict(job_status="COMPLETED", quality_stage="READY", stale_from=None, approved_script_id="a1", audio_run={"status": "QUEUED", "approved_script_id": "a1"}), "AUDIO_QUEUED"),
        (dict(job_status="COMPLETED", quality_stage="READY", stale_from=None, approved_script_id="a1", audio_run={"status": "SYNTHESIZING", "approved_script_id": "a1"}), "AUDIO_RUNNING"),
        (dict(job_status="COMPLETED", quality_stage="READY", stale_from=None, approved_script_id="a1", audio_run={"status": "COMPLETED", "approved_script_id": "a1"}), "COMPLETED"),
        (dict(job_status="COMPLETED", quality_stage="UNCHECKED", stale_from=1, approved_script_id=None, audio_run={"status": "COMPLETED", "approved_script_id": "a1"}), "AUDIO_STALE"),
    ],
)
def test_unified_production_status_machine(kwargs, expected):
    assert resolve_production_status(**kwargs) == expected


# ---------------------------------------------------------------------------
# 4. Proposed 006_audio Migration DDL Verification (Isolated In-Memory DB)
# ---------------------------------------------------------------------------


PROPOSED_006_DDL = """
PRAGMA foreign_keys=ON;
CREATE TABLE stories(id TEXT PRIMARY KEY);
CREATE TABLE artifacts(id TEXT PRIMARY KEY);

CREATE TABLE voice_profiles (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    provider TEXT NOT NULL,
    voice_id TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'vi-VN',
    speaking_rate REAL NOT NULL DEFAULT 1.0 CHECK(speaking_rate BETWEEN 0.5 AND 2.0),
    pitch REAL NOT NULL DEFAULT 0.0 CHECK(pitch BETWEEN -12.0 AND 12.0),
    sample_rate INTEGER NOT NULL DEFAULT 24000,
    options_json TEXT NOT NULL DEFAULT '{}',
    credential_ref TEXT,
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE audio_runs (
    id TEXT PRIMARY KEY,
    request_key TEXT NOT NULL UNIQUE,
    story_id TEXT NOT NULL REFERENCES stories(id) ON DELETE CASCADE,
    script_version INTEGER NOT NULL CHECK(script_version >= 1),
    approved_script_id TEXT NOT NULL REFERENCES artifacts(id),
    script_sha256 TEXT NOT NULL,
    voice_profile_id TEXT NOT NULL REFERENCES voice_profiles(id),
    voice_snapshot_json TEXT NOT NULL,
    mode TEXT NOT NULL CHECK(mode IN ('MOCK', 'LIVE')),
    status TEXT NOT NULL CHECK(status IN (
        'QUEUED', 'NORMALIZING', 'SYNTHESIZING', 'MERGING', 'ALIGNING',
        'WAITING_RETRY', 'PAUSED', 'COMPLETED', 'FAILED', 'CANCELLED'
    )),
    progress INTEGER NOT NULL DEFAULT 0 CHECK(progress BETWEEN 0 AND 100),
    attempts INTEGER NOT NULL DEFAULT 0,
    lease_until REAL,
    heartbeat REAL,
    worker_id TEXT,
    fencing_token INTEGER NOT NULL DEFAULT 0,
    next_retry_at REAL NOT NULL DEFAULT 0,
    manifest_artifact_id TEXT REFERENCES artifacts(id),
    duration_ms INTEGER,
    cost_microusd INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE audio_chunks (
    id TEXT PRIMARY KEY,
    audio_run_id TEXT NOT NULL REFERENCES audio_runs(id) ON DELETE CASCADE,
    ordinal INTEGER NOT NULL CHECK(ordinal >= 1),
    chapter_ordinal INTEGER NOT NULL CHECK(chapter_ordinal >= 1),
    text TEXT NOT NULL,
    text_sha256 TEXT NOT NULL,
    cache_key TEXT NOT NULL,
    cache_hit INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('QUEUED', 'RUNNING', 'COMPLETED', 'FAILED')),
    attempts INTEGER NOT NULL DEFAULT 0,
    path TEXT,
    sha256 TEXT,
    start_ms INTEGER,
    end_ms INTEGER,
    duration_ms INTEGER,
    error TEXT,
    updated_at REAL NOT NULL,
    UNIQUE(audio_run_id, ordinal)
);

CREATE TABLE audio_exports (
    id TEXT PRIMARY KEY,
    audio_run_id TEXT NOT NULL REFERENCES audio_runs(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK(kind IN (
        'normalized_script.json', 'master.mp3', 'subtitles.srt', 'subtitles.ass', 'audio_manifest.json'
    )),
    artifact_id TEXT NOT NULL REFERENCES artifacts(id),
    created_at REAL NOT NULL,
    UNIQUE(audio_run_id, kind)
);
"""


def test_proposed_006_audio_ddl_constraints():
    conn = sqlite3.connect(":memory:")
    conn.executescript(PROPOSED_006_DDL)
    conn.execute("INSERT INTO stories VALUES ('s1')")
    conn.execute("INSERT INTO artifacts VALUES ('a1')")
    conn.execute(
        "INSERT INTO voice_profiles(id,name,provider,voice_id,created_at,updated_at) VALUES('v1','Mock','mock_tts','vi-01',1.0,1.0)"
    )
    conn.execute(
        """INSERT INTO audio_runs(
            id,request_key,story_id,script_version,approved_script_id,script_sha256,
            voice_profile_id,voice_snapshot_json,mode,status,created_at,updated_at
        ) VALUES('r1','req1','s1',1,'a1','hash','v1','{}','MOCK','QUEUED',1.0,1.0)"""
    )
    # Invalid mode rejected
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            """INSERT INTO audio_runs(
                id,request_key,story_id,script_version,approved_script_id,script_sha256,
                voice_profile_id,voice_snapshot_json,mode,status,created_at,updated_at
            ) VALUES('r2','req2','s1',1,'a1','hash','v1','{}','HYBRID','QUEUED',1.0,1.0)"""
        )
    # Invalid export kind (video mp4) rejected in audio-only V1.1
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO audio_exports VALUES('e1','r1','video.mp4','a1',1.0)"
        )
    conn.close()


# ---------------------------------------------------------------------------
# 5. Scope V1.1 Deliverable Invariant
# ---------------------------------------------------------------------------


def test_scope_v11_marks_phase6_removed():
    root = Path(__file__).resolve().parents[2]
    scope = (root / "docs" / "SCOPE_V1_1.md").read_text(encoding="utf-8")
    assert "REMOVED_FROM_SCOPE" in scope
    assert "Phase 6" in scope
