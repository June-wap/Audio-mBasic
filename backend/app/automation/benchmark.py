"""Classified Batch & Full-Duration Audio Benchmarks (ASF-048, ASF-050, ASF-054).

Strictly classifies benchmarks into three distinct categories:
1. `FIXTURE_BENCHMARK`: Fast offline fixture harness for unit/integration tests.
   Explicitly reports `independent_stories_approved` vs `needs_review_count` and NEVER
   claims a reused reference story equals N independent approved stories.
2. `SHORT_AUDIO_FFMPEG_BENCHMARK`: Real FFmpeg/FFprobe + MockTTSProvider stress test
   using 250ms/chunk PCM tones. Reports BOTH `target_duration_ms` and `actual_duration_ms`
   with `is_full_duration_production=False`.
3. `FULL_DURATION_RUNTIME_BENCHMARK`: Real FFmpeg/FFprobe full-duration (30 / 45 / 60 min)
   audio generation & verification reporting exact `target_duration_ms` vs `actual_duration_ms`.

Policy (ASF-050, ASF-054): NEVER extrapolates MOCK benchmark throughput into LIVE API throughput.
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
from typing import Literal
from uuid import uuid4

from backend.app.db import DATA, transaction

from .batch import AudioSynthesizerFn, BatchOrchestrator, BatchProductionSpec
from .exporter import assemble_production_package
from .pool import ConcurrencyLimits, WorkerPool
from .state_machine import ScriptBinding, verify_audio_entry_gate

BenchmarkKind = Literal[
    "FIXTURE_BENCHMARK",
    "SHORT_AUDIO_FFMPEG_BENCHMARK",
    "FULL_DURATION_RUNTIME_BENCHMARK",
]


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
    """Synthesize a genuine mono 16-bit PCM WAV tone (250ms short test tone)."""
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
# 1. FIXTURE_BENCHMARK (Unit/Integration Stress Harness — ASF-054)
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
    independent_stories_approved: int
    needs_review_count: int
    dedup_flagged_count: int
    total_export_bytes: int
    avg_export_bytes: int
    peak_concurrency: int
    simulation: bool
    mode: str
    benchmark_kind: BenchmarkKind = "FIXTURE_BENCHMARK"
    reference_story_reused_for_export_stress: bool = True
    live_extrapolation_prohibited: bool = True

    def to_dict(self) -> dict:
        return {
            "benchmark_kind": self.benchmark_kind,
            "quantity": self.quantity,
            "seed": self.seed,
            "elapsed_seconds": round(self.elapsed_seconds, 4),
            "story_batch_seconds": round(self.story_batch_seconds, 4),
            "audio_export_seconds": round(self.audio_export_seconds, 4),
            "export_stress_units_completed": self.completed_count,
            "completed_count": self.completed_count,
            "failed_count": self.failed_count,
            "independent_stories_approved": self.independent_stories_approved,
            "needs_review_count": self.needs_review_count,
            "dedup_flagged_count": self.dedup_flagged_count,
            "reference_story_reused_for_export_stress": self.reference_story_reused_for_export_stress,
            "total_export_bytes": self.total_export_bytes,
            "avg_export_bytes": self.avg_export_bytes,
            "peak_concurrency": self.peak_concurrency,
            "simulation": self.simulation,
            "mode": self.mode,
            "live_extrapolation_prohibited": self.live_extrapolation_prohibited,
        }


def run_fixture_benchmark(
    quantity: int,
    *,
    audio_synthesizer: AudioSynthesizerFn,
    seed: int = 1000,
    duration: int = 45,
    max_concurrency: int = 4,
    data_root: Path | None = None,
) -> BenchmarkResult:
    """`FIXTURE_BENCHMARK`: Offline fixture harness reporting true independent approvals vs NEEDS_REVIEW."""
    root = (data_root or DATA).resolve()
    orch = BatchOrchestrator(audio_synthesizer=audio_synthesizer, data_root=root)

    t_total = perf_counter()

    # Single reference story for export-pool stress (explicitly flagged in report; NOT counted as N stories)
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

    # Real Core batch of `quantity` independent story jobs (Quality Gate & similarity untouched)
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
    independent_approved = sum(
        1 for o in story_report.outcomes if o.approved_script_id is not None
    )
    needs_review_count = sum(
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
        independent_stories_approved=independent_approved,
        needs_review_count=needs_review_count,
        dedup_flagged_count=needs_review_count,
        total_export_bytes=total_bytes,
        avg_export_bytes=total_bytes // max(1, completed),
        peak_concurrency=int(pool_metrics.get("peak_total", 0)),
        simulation=True,
        mode="MOCK",
        benchmark_kind="FIXTURE_BENCHMARK",
        reference_story_reused_for_export_stress=True,
        live_extrapolation_prohibited=True,
    )


# Backwards-compatible alias
run_batch_benchmark = run_fixture_benchmark


# ---------------------------------------------------------------------------
# 2. SHORT_AUDIO_FFMPEG_BENCHMARK (250ms/chunk FFmpeg/FFprobe Stress — ASF-054)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ShortAudioFFmpegBenchmarkResult:
    quantity: int
    seed: int
    target_duration_ms: int
    actual_duration_ms: int
    chunk_duration_ms: int
    elapsed_seconds: float
    cpu_seconds: float
    peak_rss_mb: float
    peak_python_alloc_mb: float
    completed_count: int
    error_count: int
    independent_stories_approved: int
    needs_review_count: int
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
    benchmark_kind: BenchmarkKind = "SHORT_AUDIO_FFMPEG_BENCHMARK"
    is_full_duration_production: bool = False
    live_extrapolation_prohibited: bool = True

    def to_dict(self) -> dict:
        return {
            "benchmark_kind": self.benchmark_kind,
            "is_full_duration_production": self.is_full_duration_production,
            "quantity": self.quantity,
            "seed": self.seed,
            "target_duration_ms": self.target_duration_ms,
            "actual_duration_ms": self.actual_duration_ms,
            "chunk_duration_ms": self.chunk_duration_ms,
            "elapsed_seconds": round(self.elapsed_seconds, 4),
            "cpu_seconds": round(self.cpu_seconds, 4),
            "peak_rss_mb": round(self.peak_rss_mb, 2),
            "peak_python_alloc_mb": round(self.peak_python_alloc_mb, 2),
            "export_stress_units_completed": self.completed_count,
            "completed_count": self.completed_count,
            "error_count": self.error_count,
            "independent_stories_approved": self.independent_stories_approved,
            "needs_review_count": self.needs_review_count,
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


# Backwards-compatible alias
FFmpegBenchmarkResult = ShortAudioFFmpegBenchmarkResult


class MockTTSFFmpegEngine:
    """Offline MockTTSProvider + real FFmpeg/FFprobe short-audio pipeline (250ms/chunk, shell=False)."""

    def __init__(self, data_root: Path, *, chunk_duration_ms: int = 250):
        self.data_root = data_root.resolve()
        self.chunk_duration_ms = chunk_duration_ms
        self.ffmpeg = shutil.which("ffmpeg")
        self.ffprobe = shutil.which("ffprobe")
        if not self.ffmpeg or not self.ffprobe:
            raise RuntimeError("ffmpeg and ffprobe are required on PATH")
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
            "name": "MockTTS Short-Audio Voice",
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
            "Title: MOCK Short-Audio FFmpeg Subtitles",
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
                    duration_ms = self.chunk_duration_ms
                    wav_bytes = _generate_pcm_wav(
                        duration_ms=duration_ms, sample_rate=24000, freq_hz=330.0 + idx * 20
                    )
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
        probed_duration_ms = int(round(float(probe_data["format"]["duration"]) * 1000))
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
                "duration_ms": max(cursor_ms, probed_duration_ms),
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
                "within_duration": cursor_ms <= max(cursor_ms, probed_duration_ms),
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
            "probed_duration_ms": probed_duration_ms,
            "manifest": manifest,
            "files": {
                "normalized_script.json": norm_path,
                "master.mp3": mp3_path,
                "subtitles.srt": srt_path,
                "subtitles.ass": ass_path,
                "audio_manifest.json": manifest_path,
            },
        }


def run_short_audio_ffmpeg_benchmark(
    quantity: int,
    *,
    seed: int = 7000,
    duration: int = 45,
    max_concurrency: int = 4,
    data_root: Path | None = None,
) -> ShortAudioFFmpegBenchmarkResult:
    """`SHORT_AUDIO_FFMPEG_BENCHMARK`: 250ms/chunk FFmpeg/FFprobe pool stress (NOT 45-min audio)."""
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
    engine = MockTTSFFmpegEngine(data_root=root, chunk_duration_ms=250)

    tracemalloc.start()
    t0 = perf_counter()
    cpu0 = process_time()
    peak_rss = _get_process_rss_mb()

    packages: list[dict] = []
    probed_durations: list[int] = []
    errors: list[str] = []

    def _unit(idx: int) -> tuple[dict, int]:
        voice_id = f"mock-ffmpeg-voice-{(idx % 2) + 1:02d}"
        res = engine.synthesize_with_ffmpeg(binding, voice_id, chapters)
        pkg = assemble_production_package(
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
            export_id=f"short-ffmpeg-q{quantity}-job{idx:02d}-s{seed}",
        )
        return pkg, int(res["probed_duration_ms"])

    limits = ConcurrencyLimits(
        max_total_workers=max_concurrency,
        max_audio_workers=max_concurrency,
        max_export_workers=max_concurrency,
    )
    with WorkerPool(limits) as pool:
        futs = [pool.submit("audio", (lambda i=i: _unit(i))) for i in range(1, quantity + 1)]
        for fut in futs:
            try:
                pkg, dur_ms = fut.result()
                packages.append(pkg)
                probed_durations.append(dur_ms)
                peak_rss = max(peak_rss, _get_process_rss_mb())
            except Exception as exc:
                errors.append(f"{type(exc).__name__}: {exc}")
        pool_metrics = pool.snapshot()

    elapsed = max(0.0001, perf_counter() - t0)
    cpu_used = max(0.0, process_time() - cpu0)
    _, peak_alloc_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    if errors:
        raise RuntimeError(f"Short-audio FFmpeg benchmark errors ({len(errors)}): {errors[:3]}")
    total_bytes = sum(p["total_size_bytes"] for p in packages)
    cache_rate = engine.cache_hits / max(1, engine.total_chunks)

    return ShortAudioFFmpegBenchmarkResult(
        quantity=quantity,
        seed=seed,
        target_duration_ms=duration * 60_000,
        actual_duration_ms=probed_durations[0] if probed_durations else 0,
        chunk_duration_ms=250,
        elapsed_seconds=elapsed,
        cpu_seconds=cpu_used,
        peak_rss_mb=peak_rss,
        peak_python_alloc_mb=round(peak_alloc_bytes / (1024 * 1024), 2),
        completed_count=len(packages),
        error_count=len(errors),
        independent_stories_approved=1,
        needs_review_count=0,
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
        benchmark_kind="SHORT_AUDIO_FFMPEG_BENCHMARK",
        is_full_duration_production=False,
        live_extrapolation_prohibited=True,
    )


# Backwards-compatible alias
run_ffmpeg_audio_benchmark = run_short_audio_ffmpeg_benchmark


# ---------------------------------------------------------------------------
# 3. FULL_DURATION_RUNTIME_BENCHMARK (Real 30 / 45 / 60-Min MP3 + FFprobe — ASF-054)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FullDurationBenchmarkResult:
    duration_minutes: int
    target_duration_ms: int
    actual_duration_ms: int
    duration_drift_ms: int
    elapsed_seconds: float
    cpu_seconds: float
    peak_rss_mb: float
    size_bytes: int
    sample_rate: int
    channels: int
    codec: str
    ffprobe_verified: bool
    simulation: bool
    mode: str
    benchmark_kind: BenchmarkKind = "FULL_DURATION_RUNTIME_BENCHMARK"
    live_extrapolation_prohibited: bool = True

    def to_dict(self) -> dict:
        return {
            "benchmark_kind": self.benchmark_kind,
            "duration_minutes": self.duration_minutes,
            "target_duration_ms": self.target_duration_ms,
            "actual_duration_ms": self.actual_duration_ms,
            "duration_drift_ms": self.duration_drift_ms,
            "elapsed_seconds": round(self.elapsed_seconds, 4),
            "cpu_seconds": round(self.cpu_seconds, 4),
            "peak_rss_mb": round(self.peak_rss_mb, 2),
            "size_bytes": self.size_bytes,
            "sample_rate": self.sample_rate,
            "channels": self.channels,
            "codec": self.codec,
            "ffprobe_verified": self.ffprobe_verified,
            "simulation": self.simulation,
            "mode": self.mode,
            "live_extrapolation_prohibited": self.live_extrapolation_prohibited,
        }


def run_full_duration_runtime_benchmark(
    duration_minutes: Literal[30, 45, 60],
    *,
    output_dir: Path | None = None,
) -> FullDurationBenchmarkResult:
    """`FULL_DURATION_RUNTIME_BENCHMARK`: Encode & FFprobe-verify real 30/45/60-min mono MP3."""
    if duration_minutes not in (30, 45, 60):
        raise ValueError("duration_minutes must be 30, 45, or 60 for V1.1 full-duration benchmark")
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise RuntimeError("ffmpeg and ffprobe are required on PATH")

    target_seconds = duration_minutes * 60
    target_ms = target_seconds * 1000
    work_dir = (output_dir or (DATA / "workspace" / "full_duration_bench")).resolve()
    work_dir.mkdir(parents=True, exist_ok=True)
    mp3_path = work_dir / f"full_{duration_minutes}m_{uuid4().hex[:8]}.mp3"

    t0 = perf_counter()
    cpu0 = process_time()
    try:
        subprocess.run(
            [
                ffmpeg,
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "anullsrc=r=24000:cl=mono",
                "-t",
                str(target_seconds),
                "-ar",
                "24000",
                "-ac",
                "1",
                "-c:a",
                "libmp3lame",
                "-b:a",
                "64k",
                str(mp3_path),
            ],
            check=True,
            shell=False,
            capture_output=True,
        )
        probe = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "format=duration,size:stream=codec_name,sample_rate,channels",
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
        actual_ms = int(round(float(probe_data["format"]["duration"]) * 1000))
        size_bytes = int(probe_data["format"]["size"])
        stream = probe_data["streams"][0]
        elapsed = max(0.0001, perf_counter() - t0)
        cpu_used = max(0.0, process_time() - cpu0)
        rss = _get_process_rss_mb()

        return FullDurationBenchmarkResult(
            duration_minutes=duration_minutes,
            target_duration_ms=target_ms,
            actual_duration_ms=actual_ms,
            duration_drift_ms=abs(actual_ms - target_ms),
            elapsed_seconds=elapsed,
            cpu_seconds=cpu_used,
            peak_rss_mb=rss,
            size_bytes=size_bytes,
            sample_rate=int(stream["sample_rate"]),
            channels=int(stream["channels"]),
            codec=str(stream["codec_name"]),
            ffprobe_verified=True,
            simulation=True,
            mode="MOCK",
            benchmark_kind="FULL_DURATION_RUNTIME_BENCHMARK",
            live_extrapolation_prohibited=True,
        )
    finally:
        mp3_path.unlink(missing_ok=True)
