"""Deterministic Batch Benchmarks (ASF-048, ASF-050).

Provides two cleanly separated benchmark harnesses:
1. `run_batch_benchmark`: Fast offline fixture benchmark for unit/integration tests.
2. `run_ffmpeg_audio_benchmark`: Real FFmpeg + FFprobe + MockTTSProvider runtime benchmark
   measuring wall-clock time, CPU time, RAM (RSS & Python alloc), disk bytes, chunk cache
   hit rate, and error count for batch 5 / 10 / 20.

Policy (ASF-050): NEVER extrapolates MOCK benchmark throughput into LIVE API throughput.
"""

from __future__ import annotations

import ctypes
import json
import math
import shutil
import struct
import subprocess
import sys
import tracemalloc
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from threading import Lock
from time import perf_counter, process_time, time
from uuid import uuid4

from backend.app.db import DATA, transaction

from .batch import AudioSynthesizerFn, BatchOrchestrator, BatchProductionSpec
from .db_utils import retry_sqlite_locked
from .exporter import assemble_production_package
from .pool import ConcurrencyLimits, WorkerPool
from .state_machine import ScriptBinding, verify_audio_entry_gate


def _get_process_rss_mb() -> float:
    """Measure current process RSS in MB on Windows without third-party dependencies."""
    if sys.platform == "win32":
        class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("cb", ctypes.c_ulong),
                ("PageFaultCount", ctypes.c_ulong),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        counters = PROCESS_MEMORY_COUNTERS()
        counters.cb = ctypes.sizeof(counters)
        handle = ctypes.windll.kernel32.GetCurrentProcess
        handle.restype = ctypes.c_void_p
        psapi = ctypes.windll.psapi.GetProcessMemoryInfo
        psapi.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
        psapi.restype = ctypes.c_int
        if psapi(handle(), ctypes.byref(counters), counters.cb):
            return round(counters.WorkingSetSize / (1024 * 1024), 2)
    return 0.0


def _generate_pcm_wav(duration_ms: int = 250, sample_rate: int = 24000, freq_hz: float = 440.0) -> bytes:
    """Synthesize a genuine mono 16-bit PCM WAV tone for real FFmpeg encoding."""
    num_samples = max(240, int(sample_rate * duration_ms / 1000))
    pcm = bytearray()
    amp = 8000
    for i in range(num_samples):
        sample = int(amp * math.sin(2.0 * math.pi * freq_hz * (i / sample_rate)))
        pcm.extend(struct.pack("<h", sample))
    data_size = len(pcm)
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + data_size,
        b"WAVE",
        b"fmt ",
        16,
        1,
        1,
        sample_rate,
        sample_rate * 2,
        2,
        16,
        b"data",
        data_size,
    )
    return header + bytes(pcm)


def _format_srt_ts(ms: int) -> str:
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, millis = divmod(rem, 1_000)
    return f"{h:02d}:{m:02d}:{s:02d},{millis:03d}"


def _format_ass_ts(ms: int) -> str:
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, millis = divmod(rem, 1_000)
    return f"{h}:{m:02d}:{s:02d}.{millis // 10:02d}"


# ---------------------------------------------------------------------------
# 1. Fixture Benchmark (kept for fast unit/integration tests)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class BenchmarkResult:
    quantity: int
    seed: int
    elapsed_seconds: float
    story_batch_seconds: float
    audio_export_seconds: float
    completed_count: int
    failed_count: int
    dedup_flagged_count: int
    total_export_bytes: int
    avg_export_bytes: int
    peak_concurrency: int
    simulation: bool
    mode: str
    live_extrapolation_prohibited: bool = True

    def to_dict(self) -> dict:
        return {
            "quantity": self.quantity,
            "seed": self.seed,
            "elapsed_seconds": round(self.elapsed_seconds, 4),
            "story_batch_seconds": round(self.story_batch_seconds, 4),
            "audio_export_seconds": round(self.audio_export_seconds, 4),
            "completed_count": self.completed_count,
            "failed_count": self.failed_count,
            "dedup_flagged_count": self.dedup_flagged_count,
            "total_export_bytes": self.total_export_bytes,
            "avg_export_bytes": self.avg_export_bytes,
            "peak_concurrency": self.peak_concurrency,
            "simulation": self.simulation,
            "mode": self.mode,
            "live_extrapolation_prohibited": self.live_extrapolation_prohibited,
        }


def run_batch_benchmark(
    quantity: int,
    *,
    audio_synthesizer: AudioSynthesizerFn,
    seed: int = 1000,
    duration: int = 45,
    max_concurrency: int = 4,
    data_root: Path | None = None,
) -> BenchmarkResult:
    """Deterministic offline fixture benchmark for unit/integration suites (duration 30–60)."""
    root = (data_root or DATA).resolve()
    orch = BatchOrchestrator(audio_synthesizer=audio_synthesizer, data_root=root)

    t_total = perf_counter()

    ref_spec = BatchProductionSpec(
        quantity=1,
        duration=duration,
        seed=seed,
        mode="MOCK",
        max_concurrency=max_concurrency,
        auto_approve_mock=True,
    )
    ref_report = orch.run_batch(
        ref_spec,
        idempotency_key=f"bench-ref-q{quantity}-s{seed}",
        run_audio=False,
        export_packages=False,
    )
    ref_outcome = ref_report.outcomes[0]
    assert ref_outcome.approved_script_id is not None

    with transaction() as q:
        ref_binding = verify_audio_entry_gate(
            q,
            ref_outcome.story_id,
            ref_outcome.script_version,
            requested_mode="MOCK",
            data_root=root,
        )
        story_row = q(
            "SELECT title, genre_json FROM stories WHERE id=?", ref_outcome.story_id
        ).first()
        chap_rows = [
            {"ordinal": r["ordinal"], "title": f"Chương {r['ordinal']}"}
            for r in q(
                "SELECT ordinal FROM chapters WHERE story_id=? ORDER BY ordinal",
                ref_outcome.story_id,
            ).all()
        ]
        art_rows = [
            dict(r)
            for r in q(
                """SELECT kind, path FROM artifacts
                WHERE story_id=? AND version=? AND kind IN ('full_script.txt','full_script.json','manifest.json')""",
                ref_outcome.story_id,
                ref_outcome.script_version,
            ).all()
        ]
    genre_info = json.loads(story_row["genre_json"]) if story_row["genre_json"] else {}
    script_files = {r["kind"]: (root / r["path"]).resolve() for r in art_rows}

    t_story = perf_counter()
    batch_spec = BatchProductionSpec(
        quantity=quantity,
        duration=duration,
        seed=seed + 100,
        mode="MOCK",
        max_concurrency=max_concurrency,
        auto_approve_mock=True,
    )
    story_report = orch.run_batch(
        batch_spec,
        idempotency_key=f"bench-q{quantity}-s{seed}",
        run_audio=False,
        export_packages=False,
    )
    story_batch_seconds = max(0.0001, perf_counter() - t_story)
    dedup_flagged = sum(
        1 for o in story_report.outcomes if o.production_status == "NEEDS_REVIEW"
    )

    t_audio = perf_counter()
    limits = ConcurrencyLimits(
        max_total_workers=max_concurrency,
        max_audio_workers=max_concurrency,
        max_export_workers=max_concurrency,
    )
    packages: list[dict] = []
    errors: list[str] = []

    def _run_audio_export_unit(idx: int) -> dict:
        audio_res = audio_synthesizer(ref_binding, f"mock-voice-{idx:02d}", "MOCK")
        return assemble_production_package(
            story_id=ref_binding.story_id,
            script_version=ref_binding.script_version,
            approved_script_id=ref_binding.approved_script_id,
            script_files=script_files,
            audio_files=audio_res["files"],
            audio_manifest=audio_res["manifest"],
            story_title=story_row["title"],
            genre=genre_info.get("genre", "Tự động") if isinstance(genre_info, dict) else str(genre_info),
            trope=genre_info.get("trope", "Tự động") if isinstance(genre_info, dict) else "Tự động",
            chapters=chap_rows,
            data_root=root,
            export_id=f"bench-q{quantity}-job{idx:02d}-s{seed}",
        )

    with WorkerPool(limits) as pool:
        futs = [pool.submit("audio", (lambda i=i: _run_audio_export_unit(i))) for i in range(1, quantity + 1)]
        for fut in futs:
            try:
                packages.append(fut.result())
            except Exception as exc:
                errors.append(f"{type(exc).__name__}: {exc}")
        pool_metrics = pool.snapshot()
    failed = len(errors)
    if errors:
        raise RuntimeError(f"Benchmark audio/export errors ({failed}): {errors[:3]}")

    audio_export_seconds = max(0.0001, perf_counter() - t_audio)
    elapsed = max(0.0001, perf_counter() - t_total)
    completed = len(packages)
    total_bytes = sum(pkg["total_size_bytes"] for pkg in packages)

    return BenchmarkResult(
        quantity=quantity,
        seed=seed,
        elapsed_seconds=elapsed,
        story_batch_seconds=story_batch_seconds,
        audio_export_seconds=audio_export_seconds,
        completed_count=completed,
        failed_count=failed,
        dedup_flagged_count=dedup_flagged,
        total_export_bytes=total_bytes,
        avg_export_bytes=total_bytes // max(1, completed),
        peak_concurrency=int(pool_metrics.get("peak_total", 0)),
        simulation=True,
        mode="MOCK",
        live_extrapolation_prohibited=True,
    )


# ---------------------------------------------------------------------------
# 2. ASF-050: Real FFmpeg + FFprobe + MockTTSProvider Runtime Benchmark
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FFmpegBenchmarkResult:
    quantity: int
    seed: int
    elapsed_seconds: float
    cpu_seconds: float
    peak_rss_mb: float
    peak_python_alloc_mb: float
    completed_count: int
    error_count: int
    total_chunks: int
    cache_hits: int
    cache_misses: int
    cache_hit_rate: float
    total_export_bytes: int
    avg_export_bytes: int
    peak_concurrency: int
    ffmpeg_verified: bool
    ffprobe_verified: bool
    simulation: bool
    mode: str
    live_extrapolation_prohibited: bool = True

    def to_dict(self) -> dict:
        return {
            "quantity": self.quantity,
            "seed": self.seed,
            "elapsed_seconds": round(self.elapsed_seconds, 4),
            "cpu_seconds": round(self.cpu_seconds, 4),
            "peak_rss_mb": round(self.peak_rss_mb, 2),
            "peak_python_alloc_mb": round(self.peak_python_alloc_mb, 2),
            "completed_count": self.completed_count,
            "error_count": self.error_count,
            "total_chunks": self.total_chunks,
            "cache_hits": self.cache_hits,
            "cache_misses": self.cache_misses,
            "cache_hit_rate": round(self.cache_hit_rate, 4),
            "total_export_bytes": self.total_export_bytes,
            "avg_export_bytes": self.avg_export_bytes,
            "peak_concurrency": self.peak_concurrency,
            "ffmpeg_verified": self.ffmpeg_verified,
            "ffprobe_verified": self.ffprobe_verified,
            "simulation": self.simulation,
            "mode": self.mode,
            "live_extrapolation_prohibited": self.live_extrapolation_prohibited,
        }


class MockTTSFFmpegEngine:
    """Offline MockTTSProvider + real FFmpeg/FFprobe audio pipeline (shell=False, ASF-050)."""

    def __init__(self, data_root: Path):
        self.data_root = data_root.resolve()
        self.ffmpeg = shutil.which("ffmpeg")
        self.ffprobe = shutil.which("ffprobe")
        if not self.ffmpeg or not self.ffprobe:
            raise RuntimeError("ffmpeg and ffprobe are required on PATH for ASF-050 runtime benchmark")
        self._cache: dict[str, tuple[bytes, int]] = {}
        self._lock = Lock()
        self.cache_hits = 0
        self.cache_misses = 0
        self.total_chunks = 0

    def synthesize_with_ffmpeg(
        self,
        binding: ScriptBinding,
        voice_profile_id: str,
        chapters: list[dict],
    ) -> dict:
        run_id = uuid4().hex
        run_dir = self.data_root / "workspace" / binding.story_id / "audio" / run_id
        chunks_dir = run_dir / "chunks"
        chunks_dir.mkdir(parents=True, exist_ok=True)

        voice_settings = {
            "language": "vi-VN",
            "speaking_rate": 1.0,
            "pitch": 0.0,
            "sample_rate": 24000,
            "format": "mp3",
            "options": {},
            "normalizer_version": "p12-mock-ffmpeg-1",
        }
        settings_sha = sha256(
            json.dumps(voice_settings, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        voice_profile = {
            "id": voice_profile_id,
            "name": "MockTTS FFmpeg Voice",
            "provider": "mock_tts",
            "voice_id": f"vi-VN-{voice_profile_id}",
            "speaking_rate": 1.0,
            "pitch": 0.0,
            "sample_rate": 24000,
            "settings_sha256": settings_sha,
        }

        norm_doc = {
            "task": "P12",
            "simulation": True,
            "mode": "MOCK",
            "story_id": binding.story_id,
            "script_version": binding.script_version,
            "chapters": [{"ordinal": c["ordinal"], "text": c["text"]} for c in chapters],
        }
        norm_bytes = json.dumps(norm_doc, ensure_ascii=False, indent=2).encode("utf-8")
        norm_path = run_dir / "normalized_script.json"
        norm_path.write_bytes(norm_bytes)

        chunks_meta: list[dict] = []
        concat_lines: list[str] = []
        srt_lines: list[str] = []
        ass_lines: list[str] = [
            "[Script Info]",
            "Title: MOCK FFmpeg Subtitles",
            "ScriptType: v4.00+",
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        ]
        cursor_ms = 0

        for idx, ch in enumerate(chapters, start=1):
            text = ch["text"]
            text_sha = sha256(text.encode("utf-8")).hexdigest()
            cache_key = sha256(
                f"{text_sha}:{voice_profile['provider']}:{voice_profile['voice_id']}:{settings_sha}".encode("utf-8")
            ).hexdigest()
            with self._lock:
                self.total_chunks += 1
                cached = self._cache.get(cache_key)
                if cached is not None:
                    wav_bytes, duration_ms = cached
                    self.cache_hits += 1
                    cache_hit = True
                else:
                    duration_ms = 250
                    wav_bytes = _generate_pcm_wav(duration_ms=duration_ms, sample_rate=24000, freq_hz=330.0 + idx * 20)
                    self._cache[cache_key] = (wav_bytes, duration_ms)
                    self.cache_misses += 1
                    cache_hit = False

            chunk_file = chunks_dir / f"{idx:04d}.wav"
            chunk_file.write_bytes(wav_bytes)
            concat_lines.append(f"file '{chunk_file.as_posix()}'")

            start_ms = cursor_ms
            end_ms = start_ms + duration_ms
            cursor_ms = end_ms

            chunks_meta.append(
                {
                    "ordinal": idx,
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
                    "path": str(chunk_file.relative_to(self.data_root)).replace("\\", "/"),
                    "status": "COMPLETED",
                }
            )
            snippet = text[:80].replace("\n", " ")
            srt_lines.append(f"{idx}\n{_format_srt_ts(start_ms)} --> {_format_srt_ts(end_ms)}\n{snippet}\n")
            ass_lines.append(
                f"Dialogue: 0,{_format_ass_ts(start_ms)},{_format_ass_ts(end_ms)},Default,,0,0,0,,{snippet}"
            )

        # Real FFmpeg concat + MP3 encode (shell=False, array args)
        concat_file = run_dir / "concat.txt"
        concat_file.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")
        mp3_path = run_dir / "master.mp3"
        subprocess.run(
            [
                self.ffmpeg,
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_file),
                "-ar",
                "24000",
                "-ac",
                "1",
                "-c:a",
                "libmp3lame",
                "-b:a",
                "192k",
                str(mp3_path),
            ],
            check=True,
            shell=False,
            capture_output=True,
        )

        # Real FFprobe verification (shell=False, array args)
        probe = subprocess.run(
            [
                self.ffprobe,
                "-v",
                "error",
                "-show_entries",
                "format=duration,size,bit_rate:stream=codec_name,sample_rate,channels",
                "-of",
                "json",
                str(mp3_path),
            ],
            check=True,
            shell=False,
            capture_output=True,
            text=True,
        )
        probe_data = json.loads(probe.stdout)
        probed_duration_ms = max(cursor_ms, int(float(probe_data["format"]["duration"]) * 1000))
        mp3_bytes = mp3_path.read_bytes()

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
            "script_binding": binding.to_dict(),
            "voice_profile": voice_profile,
            "normalization": {
                "task": "P12",
                "prompt_version": 1,
                "normalized_sha256": sha256(norm_bytes).hexdigest(),
                "mapping_count": len(chapters),
                "uncertain_pronunciations": [],
            },
            "chunks": chunks_meta,
            "audio": {
                "format": "mp3",
                "codec": "mp3",
                "bitrate_kbps": 192,
                "sample_rate": 24000,
                "channels": 1,
                "duration_ms": probed_duration_ms,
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
                "within_duration": cursor_ms <= probed_duration_ms,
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

        return {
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


def run_ffmpeg_audio_benchmark(
    quantity: int,
    *,
    seed: int = 7000,
    duration: int = 45,
    max_concurrency: int = 4,
    data_root: Path | None = None,
) -> FFmpegBenchmarkResult:
    """Run real FFmpeg + FFprobe + MockTTSProvider benchmark for batch 5/10/20 (ASF-050)."""
    root = (data_root or DATA).resolve()
    orch = BatchOrchestrator(data_root=root)

    ref_spec = BatchProductionSpec(
        quantity=1,
        duration=duration,
        seed=seed,
        mode="MOCK",
        max_concurrency=max_concurrency,
        auto_approve_mock=True,
    )
    ref_report = orch.run_batch(
        ref_spec,
        idempotency_key=f"ffmpeg-ref-q{quantity}-s{seed}",
        run_audio=False,
        export_packages=False,
    )
    ref_outcome = ref_report.outcomes[0]
    assert ref_outcome.approved_script_id is not None

    with transaction() as q:
        binding = verify_audio_entry_gate(
            q,
            ref_outcome.story_id,
            ref_outcome.script_version,
            requested_mode="MOCK",
            data_root=root,
        )
        story_row = q(
            "SELECT title, genre_json FROM stories WHERE id=?", ref_outcome.story_id
        ).first()
        chapters = [
            {"ordinal": r["ordinal"], "title": f"Chương {r['ordinal']}", "text": r["text"]}
            for r in q(
                "SELECT ordinal, text FROM chapters WHERE story_id=? ORDER BY ordinal",
                ref_outcome.story_id,
            ).all()
        ]
        art_rows = [
            dict(r)
            for r in q(
                """SELECT kind, path FROM artifacts
                WHERE story_id=? AND version=? AND kind IN ('full_script.txt','full_script.json','manifest.json')""",
                ref_outcome.story_id,
                ref_outcome.script_version,
            ).all()
        ]

    genre_info = json.loads(story_row["genre_json"]) if story_row["genre_json"] else {}
    script_files = {r["kind"]: (root / r["path"]).resolve() for r in art_rows}
    engine = MockTTSFFmpegEngine(data_root=root)

    tracemalloc.start()
    t0 = perf_counter()
    cpu0 = process_time()
    peak_rss = _get_process_rss_mb()

    packages: list[dict] = []
    errors: list[str] = []

    # Alternate between 2 shared voice profiles to measure real chunk cache hit behavior
    def _unit(idx: int) -> dict:
        voice_id = f"mock-ffmpeg-voice-{(idx % 2) + 1:02d}"
        res = engine.synthesize_with_ffmpeg(binding, voice_id, chapters)
        return assemble_production_package(
            story_id=binding.story_id,
            script_version=binding.script_version,
            approved_script_id=binding.approved_script_id,
            script_files=script_files,
            audio_files=res["files"],
            audio_manifest=res["manifest"],
            story_title=story_row["title"],
            genre=genre_info.get("genre", "Tự động") if isinstance(genre_info, dict) else str(genre_info),
            trope=genre_info.get("trope", "Tự động") if isinstance(genre_info, dict) else "Tự động",
            chapters=[{"ordinal": c["ordinal"], "title": c["title"]} for c in chapters],
            data_root=root,
            export_id=f"ffmpeg-q{quantity}-job{idx:02d}-s{seed}",
        )

    limits = ConcurrencyLimits(
        max_total_workers=max_concurrency,
        max_audio_workers=max_concurrency,
        max_export_workers=max_concurrency,
    )
    with WorkerPool(limits) as pool:
        futs = [pool.submit("audio", (lambda i=i: _unit(i))) for i in range(1, quantity + 1)]
        for fut in futs:
            try:
                packages.append(fut.result())
                peak_rss = max(peak_rss, _get_process_rss_mb())
            except Exception as exc:
                errors.append(f"{type(exc).__name__}: {exc}")
        pool_metrics = pool.snapshot()

    elapsed = max(0.0001, perf_counter() - t0)
    cpu_used = max(0.0, process_time() - cpu0)
    _, peak_alloc_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    if errors:
        raise RuntimeError(f"FFmpeg benchmark errors ({len(errors)}): {errors[:3]}")
    total_bytes = sum(p["total_size_bytes"] for p in packages)
    cache_rate = engine.cache_hits / max(1, engine.total_chunks)

    return FFmpegBenchmarkResult(
        quantity=quantity,
        seed=seed,
        elapsed_seconds=elapsed,
        cpu_seconds=cpu_used,
        peak_rss_mb=peak_rss,
        peak_python_alloc_mb=round(peak_alloc_bytes / (1024 * 1024), 2),
        completed_count=len(packages),
        error_count=len(errors),
        total_chunks=engine.total_chunks,
        cache_hits=engine.cache_hits,
        cache_misses=engine.cache_misses,
        cache_hit_rate=cache_rate,
        total_export_bytes=total_bytes,
        avg_export_bytes=total_bytes // max(1, len(packages)),
        peak_concurrency=int(pool_metrics.get("peak_total", 0)),
        ffmpeg_verified=True,
        ffprobe_verified=True,
        simulation=True,
        mode="MOCK",
        live_extrapolation_prohibited=True,
    )
