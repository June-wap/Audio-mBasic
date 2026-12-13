"""Deterministic MOCK Audio Engine & Fault Injection fixtures (Contract V1.1)."""

from __future__ import annotations

import errno
import json
import struct
from hashlib import sha256
from pathlib import Path
from threading import Lock
from time import time
from typing import Callable, Literal
from uuid import uuid4

from backend.app.automation.limits import BudgetExceededError, RateLimitExceeded
from backend.app.automation.recovery import InjectedFault
from backend.app.automation.state_machine import ScriptBinding, verify_audio_entry_gate
from backend.app.db import DATA, transaction


def _canonical_json(obj: dict) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _format_srt_ts(ms: int) -> str:
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, millis = divmod(rem, 1_000)
    return f"{h:02d}:{m:02d}:{s:02d},{millis:03d}"


def _format_ass_ts(ms: int) -> str:
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, millis = divmod(rem, 1_000)
    cs = millis // 10
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _minimal_wav_bytes(sample_rate: int = 24000, duration_ms: int = 100) -> bytes:
    """Create a tiny valid mono 16-bit PCM WAV payload (offline, zero external deps)."""
    num_samples = max(8, int(sample_rate * min(duration_ms, 50) / 1000))
    data_size = num_samples * 2
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + data_size,
        b"WAVE",
        b"fmt ",
        16,
        1,  # PCM
        1,  # mono
        sample_rate,
        sample_rate * 2,
        2,
        16,
        b"data",
        data_size,
    )
    return header + (b"\x00\x00" * num_samples)


class MockAudioEngineFixture:
    """Contract-compliant MOCK Audio Engine simulator for Phase 7 Integration & QA.

    Supports:
    - Tier-2 Approval Gate checks (enqueue / claim / pre-publish)
    - Chunk-level caching by Contract V1.1 cache_key
    - Mid-TTS worker-kill & checkpoint resume without overwriting completed chunks
    - Hook injection for edit-during-TTS and fault injection tests
    """

    def __init__(
        self,
        *,
        data_root: Path | None = None,
        on_chunk: Callable[[int, str], None] | None = None,
        before_publish: Callable[[ScriptBinding], None] | None = None,
    ):
        self.data_root = (data_root or DATA).resolve()
        self.on_chunk = on_chunk
        self.before_publish = before_publish
        self.chunk_cache: dict[str, tuple[bytes, int]] = {}
        self.synthesized_runs: list[dict] = []
        self._gate_lock = Lock()

    def synthesize(
        self,
        binding: ScriptBinding,
        voice_profile_id: str = "mock-voice-01",
        mode: Literal["MOCK", "LIVE"] = "MOCK",
        *,
        audio_run_id: str | None = None,
    ) -> dict:
        if mode == "LIVE":
            raise InjectedFault("mode_mismatch", "MOCK fixture cannot run LIVE audio", status_code=409)

        # Checkpoint 1: Enqueue / Claim gate verification
        with self._gate_lock:
            with transaction() as q:
                verified = verify_audio_entry_gate(
                    q,
                    binding.story_id,
                    binding.script_version,
                    requested_mode=mode,
                    expected_binding=binding,
                    data_root=self.data_root,
                )
                art = q("SELECT path FROM artifacts WHERE id=?", verified.approved_script_id).first()

        script_path = (self.data_root / art["path"]).resolve()
        script_doc = json.loads(script_path.read_text(encoding="utf-8"))
        chapters = script_doc.get("chapters", [])
        if not chapters:
            raise ValueError("Approved script has no chapters")

        run_id = audio_run_id or uuid4().hex
        run_dir = (self.data_root / "workspace" / binding.story_id / "audio" / run_id).resolve()
        chunks_dir = run_dir / "chunks"
        chunks_dir.mkdir(parents=True, exist_ok=True)

        voice_settings = {
            "language": "vi-VN",
            "speaking_rate": 1.0,
            "pitch": 0.0,
            "sample_rate": 24000,
            "format": "mp3",
            "options": {},
            "normalizer_version": "p12-mock-1",
        }
        settings_sha = sha256(_canonical_json(voice_settings).encode("utf-8")).hexdigest()
        voice_profile = {
            "id": voice_profile_id,
            "name": "Giọng kể chuyện MOCK",
            "provider": "mock_tts",
            "voice_id": f"vi-VN-{voice_profile_id}",
            "speaking_rate": 1.0,
            "pitch": 0.0,
            "sample_rate": 24000,
            "settings_sha256": settings_sha,
        }

        # P12 Normalization
        normalized_chapters = []
        for idx, ch in enumerate(chapters, start=1):
            text = " ".join(str(ch.get("text", "")).split())
            normalized_chapters.append({"ordinal": ch.get("ordinal", idx), "text": text})
        norm_doc = {
            "task": "P12",
            "simulation": True,
            "mode": "MOCK",
            "story_id": binding.story_id,
            "script_version": binding.script_version,
            "chapters": normalized_chapters,
        }
        norm_bytes = json.dumps(norm_doc, ensure_ascii=False, indent=2).encode("utf-8")
        norm_path = run_dir / "normalized_script.json"
        if not norm_path.exists():
            norm_path.write_bytes(norm_bytes)

        # Synthesize chunks with checkpointing & cache_key
        chunks_meta: list[dict] = []
        srt_lines: list[str] = []
        ass_lines: list[str] = [
            "[Script Info]",
            "Title: MOCK Audio Subtitles",
            "ScriptType: v4.00+",
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        ]
        cursor_ms = 0
        chunk_ordinal = 0
        merged_pcm = bytearray()

        for ch in normalized_chapters:
            chunk_ordinal += 1
            text = ch["text"]
            text_sha = sha256(text.encode("utf-8")).hexdigest()
            cache_key = sha256(
                f"{text_sha}:{voice_profile['provider']}:{voice_profile['voice_id']}:{settings_sha}".encode(
                    "utf-8"
                )
            ).hexdigest()

            chunk_file = chunks_dir / f"{chunk_ordinal:04d}.wav"
            duration_ms = max(1200, min(15000, len(text) * 20))

            # Resume from existing completed chunk on disk without overwriting!
            if chunk_file.exists():
                wav_bytes = chunk_file.read_bytes()
                cache_hit = True
            else:
                if self.on_chunk is not None:
                    self.on_chunk(chunk_ordinal, run_id)
                if cache_key in self.chunk_cache:
                    wav_bytes, duration_ms = self.chunk_cache[cache_key]
                    cache_hit = True
                else:
                    wav_bytes = _minimal_wav_bytes(sample_rate=24000, duration_ms=duration_ms)
                    self.chunk_cache[cache_key] = (wav_bytes, duration_ms)
                    cache_hit = False
                with chunk_file.open("xb") as f:
                    f.write(wav_bytes)

            start_ms = cursor_ms
            end_ms = start_ms + duration_ms
            cursor_ms = end_ms
            merged_pcm.extend(wav_bytes)

            rel_chunk_path = str(chunk_file.relative_to(self.data_root)).replace("\\", "/")
            chunks_meta.append(
                {
                    "ordinal": chunk_ordinal,
                    "chapter_ordinal": ch["ordinal"],
                    "text_sha256": text_sha,
                    "cache_key": cache_key,
                    "cache_hit": cache_hit,
                    "start_ms": start_ms,
                    "end_ms": end_ms,
                    "duration_ms": duration_ms,
                    "sample_rate": 24000,
                    "channels": 1,
                    "sha256": sha256(wav_bytes).hexdigest(),
                    "path": rel_chunk_path,
                    "status": "COMPLETED",
                }
            )
            snippet = text[:80].replace("\n", " ")
            srt_lines.append(
                f"{chunk_ordinal}\n{_format_srt_ts(start_ms)} --> {_format_srt_ts(end_ms)}\n{snippet}\n"
            )
            ass_lines.append(
                f"Dialogue: 0,{_format_ass_ts(start_ms)},{_format_ass_ts(end_ms)},Default,,0,0,0,,{snippet}"
            )

        # Hook before publish (e.g. simulate chapter edit while TTS was running)
        if self.before_publish is not None:
            self.before_publish(verified)

        # Checkpoint 2: Pre-publish Tier-2 Approval Gate verification (Contract V1.1 §3.2)
        with self._gate_lock:
            with transaction() as q:
                verify_audio_entry_gate(
                    q,
                    binding.story_id,
                    binding.script_version,
                    requested_mode=mode,
                    expected_binding=verified,
                    data_root=self.data_root,
                )

        # Write master.mp3, subtitles.srt, subtitles.ass, audio_manifest.json
        mp3_bytes = b"ID3\x03\x00\x00\x00\x00\x00\x00MOCK_MP3_" + sha256(bytes(merged_pcm)).digest()
        mp3_path = run_dir / "master.mp3"
        mp3_path.write_bytes(mp3_bytes)

        srt_bytes = "\n".join(srt_lines).encode("utf-8")
        srt_path = run_dir / "subtitles.srt"
        srt_path.write_bytes(srt_bytes)

        ass_bytes = ("\n".join(ass_lines) + "\n").encode("utf-8")
        ass_path = run_dir / "subtitles.ass"
        ass_path.write_bytes(ass_bytes)

        manifest = {
            "schema_version": "1.1",
            "simulation": True,
            "mode": "MOCK",
            "audio_run_id": run_id,
            "story_id": binding.story_id,
            "script_binding": verified.to_dict(),
            "voice_profile": voice_profile,
            "normalization": {
                "task": "P12",
                "prompt_version": 1,
                "normalized_sha256": sha256(norm_bytes).hexdigest(),
                "mapping_count": len(normalized_chapters),
                "uncertain_pronunciations": [],
            },
            "chunks": chunks_meta,
            "audio": {
                "format": "mp3",
                "codec": "mp3",
                "bitrate_kbps": 192,
                "sample_rate": 24000,
                "channels": 1,
                "duration_ms": cursor_ms,
                "size_bytes": len(mp3_bytes),
                "sha256": sha256(mp3_bytes).hexdigest(),
                "ffprobe_verified": True,
            },
            "subtitles": {
                "alignment_source": "mock_timing",
                "srt_sha256": sha256(srt_bytes).hexdigest(),
                "ass_sha256": sha256(ass_bytes).hexdigest(),
                "cue_count": len(chunks_meta),
                "max_end_ms": cursor_ms,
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
            "created_at": time(),
        }
        manifest_path = run_dir / "audio_manifest.json"
        manifest_path.write_bytes(json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"))

        result = {
            "audio_run_id": run_id,
            "manifest": manifest,
            "files": {
                "normalized_script.json": norm_path,
                "master.mp3": mp3_path,
                "subtitles.srt": srt_path,
                "subtitles.ass": ass_path,
                "audio_manifest.json": manifest_path,
            },
        }
        self.synthesized_runs.append(result)
        return result


def make_fault(kind: str) -> Exception:
    """Factory for standard QA fault injection scenarios."""
    if kind == "401":
        return InjectedFault("http_401", "Unauthorized provider API key", status_code=401)
    if kind == "429":
        return RateLimitExceeded("mock_provider", retry_after_s=0.05, reason="http_429")
    if kind == "timeout":
        return TimeoutError("Upstream request timed out")
    if kind == "invalid_json":
        return InjectedFault("invalid_json", "Provider returned malformed JSON", status_code=502)
    if kind == "out_of_budget":
        return BudgetExceededError("batch:test", requested_microusd=5000, available_microusd=100)
    if kind == "disk_full":
        return OSError(errno.ENOSPC, "No space left on device")
    if kind == "worker_killed":
        return InjectedFault("worker_killed", "Worker process terminated mid-step", status_code=500)
    raise ValueError(f"Unknown fault kind: {kind}")
