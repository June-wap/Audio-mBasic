from __future__ import annotations

import hashlib
import json
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.app.tts.contracts import AudioFormat, TTSRequest


@dataclass(frozen=True)
class CachedAudioEntry:
    cache_key: str
    audio_path: Path
    audio_format: AudioFormat
    sha256: str
    duration_ms: int
    sample_rate_hz: int
    channels: int
    provider: str
    model: str
    voice_id: str
    execution_mode: str
    metadata: dict[str, Any]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _atomic_write_bytes(target: Path, data: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=target.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, target)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


class AudioCache:
    """
    Content-addressed disk cache for TTS audio segments.
    Key incorporates text, provider, model, voice_id, speaking_rate, pitch,
    sample_rate_hz, output_format, execution_mode, and extra_options.
    """

    def __init__(self, cache_dir: Path) -> None:
        self.cache_dir = Path(cache_dir).resolve()
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.hits = 0
        self.misses = 0
        self.corrupted_evictions = 0

    def _entry_paths(self, cache_key: str, audio_format: AudioFormat) -> tuple[Path, Path]:
        shard = self.cache_dir / cache_key[:2]
        audio_path = shard / f"{cache_key}.{audio_format}"
        meta_path = shard / f"{cache_key}.meta.json"
        return audio_path, meta_path

    def compute_key(self, request: TTSRequest) -> str:
        return request.cache_fingerprint()

    def get(self, request: TTSRequest) -> CachedAudioEntry | None:
        key = self.compute_key(request)
        audio_path, meta_path = self._entry_paths(key, request.output_format)
        if not audio_path.exists() or not meta_path.exists():
            self.misses += 1
            return None

        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self._evict(audio_path, meta_path)
            self.corrupted_evictions += 1
            self.misses += 1
            return None

        expected_sha = meta.get("sha256")
        if not expected_sha or audio_path.stat().st_size == 0:
            self._evict(audio_path, meta_path)
            self.corrupted_evictions += 1
            self.misses += 1
            return None

        actual_sha = _sha256_file(audio_path)
        if actual_sha != expected_sha:
            self._evict(audio_path, meta_path)
            self.corrupted_evictions += 1
            self.misses += 1
            return None

        self.hits += 1
        return CachedAudioEntry(
            cache_key=key,
            audio_path=audio_path,
            audio_format=meta["audio_format"],
            sha256=actual_sha,
            duration_ms=int(meta["duration_ms"]),
            sample_rate_hz=int(meta["sample_rate_hz"]),
            channels=int(meta.get("channels", 1)),
            provider=meta["provider"],
            model=meta["model"],
            voice_id=meta["voice_id"],
            execution_mode=meta["execution_mode"],
            metadata=meta.get("metadata", {}),
        )

    def put(
        self,
        request: TTSRequest,
        *,
        audio_bytes: bytes,
        duration_ms: int,
        channels: int = 1,
        metadata: dict[str, Any] | None = None,
    ) -> CachedAudioEntry:
        key = self.compute_key(request)
        audio_path, meta_path = self._entry_paths(key, request.output_format)
        sha256 = hashlib.sha256(audio_bytes).hexdigest()

        _atomic_write_bytes(audio_path, audio_bytes)
        meta_payload = {
            "cache_key": key,
            "audio_format": request.output_format,
            "sha256": sha256,
            "duration_ms": duration_ms,
            "sample_rate_hz": request.sample_rate_hz,
            "channels": channels,
            "provider": request.provider,
            "model": request.model,
            "voice_id": request.voice_id,
            "execution_mode": request.execution_mode,
            "metadata": metadata or {},
            "cached_at": datetime.now(timezone.utc).isoformat(),
        }
        _atomic_write_bytes(
            meta_path,
            json.dumps(meta_payload, ensure_ascii=False, indent=2).encode("utf-8"),
        )
        return CachedAudioEntry(
            cache_key=key,
            audio_path=audio_path,
            audio_format=request.output_format,
            sha256=sha256,
            duration_ms=duration_ms,
            sample_rate_hz=request.sample_rate_hz,
            channels=channels,
            provider=request.provider,
            model=request.model,
            voice_id=request.voice_id,
            execution_mode=request.execution_mode,
            metadata=metadata or {},
        )

    def invalidate(self, request: TTSRequest) -> bool:
        key = self.compute_key(request)
        audio_path, meta_path = self._entry_paths(key, request.output_format)
        existed = audio_path.exists() or meta_path.exists()
        self._evict(audio_path, meta_path)
        return existed

    def invalidate_by_voice(self, voice_id: str) -> int:
        removed = 0
        for meta_path in self.cache_dir.glob("*/*.meta.json"):
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if meta.get("voice_id") == voice_id:
                fmt = meta.get("audio_format", "wav")
                key = meta.get("cache_key", meta_path.stem.replace(".meta", ""))
                audio_path = meta_path.parent / f"{key}.{fmt}"
                self._evict(audio_path, meta_path)
                removed += 1
        return removed

    @staticmethod
    def _evict(audio_path: Path, meta_path: Path) -> None:
        for p in (audio_path, meta_path):
            try:
                if p.exists():
                    p.unlink()
            except OSError:
                pass

    def stats(self) -> dict[str, int]:
        return {
            "hits": self.hits,
            "misses": self.misses,
            "corrupted_evictions": self.corrupted_evictions,
        }
