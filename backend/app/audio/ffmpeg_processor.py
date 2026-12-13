from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from backend.app.audio.contracts import AudioPipelineError, CorruptedAudioError

_LOUDNORM_JSON_RE = re.compile(r"\{[^{}]*\"input_i\"[^{}]*\}", re.DOTALL)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


@dataclass(frozen=True)
class AudioProbeResult:
    path: Path
    format_name: str
    codec_name: str
    sample_rate_hz: int
    channels: int
    bit_rate: int
    duration_ms: int
    file_size_bytes: int
    sha256: str
    has_audio_stream: bool
    valid: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": str(self.path),
            "format_name": self.format_name,
            "codec_name": self.codec_name,
            "sample_rate_hz": self.sample_rate_hz,
            "channels": self.channels,
            "bit_rate": self.bit_rate,
            "duration_ms": self.duration_ms,
            "file_size_bytes": self.file_size_bytes,
            "sha256": self.sha256,
            "has_audio_stream": self.has_audio_stream,
            "valid": self.valid,
        }


@dataclass(frozen=True)
class LoudnessMetrics:
    integrated_lufs: float
    true_peak_dbtp: float
    lra_lu: float
    threshold_lufs: float
    target_lufs: float
    target_true_peak_dbtp: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "integrated_lufs": round(self.integrated_lufs, 2),
            "true_peak_dbtp": round(self.true_peak_dbtp, 2),
            "lra_lu": round(self.lra_lu, 2),
            "threshold_lufs": round(self.threshold_lufs, 2),
            "target_lufs": round(self.target_lufs, 2),
            "target_true_peak_dbtp": round(self.target_true_peak_dbtp, 2),
        }


class FFmpegAudioProcessor:
    """
    FFmpeg / FFprobe wrapper for audio validation, PCM normalization,
    EBU R128 two-pass loudness normalization, concatenation, and WAV/MP3 export.

    Security invariants:
    - Never invokes a shell (`shell=False` always).
    - Enforces workspace path boundaries when `allowed_root` is configured.
    - Audio-only: explicitly strips any video stream (`-vn`).
    """

    def __init__(
        self,
        *,
        ffmpeg_bin: str | None = None,
        ffprobe_bin: str | None = None,
        allowed_root: Path | None = None,
        timeout_seconds: float = 120.0,
    ) -> None:
        self.ffmpeg_bin = ffmpeg_bin or shutil.which("ffmpeg") or "ffmpeg"
        self.ffprobe_bin = ffprobe_bin or shutil.which("ffprobe") or "ffprobe"
        self.allowed_root = Path(allowed_root).resolve() if allowed_root is not None else None
        self.timeout_seconds = timeout_seconds

    def _assert_path_allowed(self, path: Path) -> Path:
        resolved = Path(path).resolve()
        if self.allowed_root is not None:
            try:
                resolved.relative_to(self.allowed_root)
            except ValueError as exc:
                raise AudioPipelineError(
                    "PATH_OUTSIDE_WORKSPACE",
                    f"Path '{resolved}' is outside allowed workspace '{self.allowed_root}'.",
                    status=403,
                ) from exc
        return resolved

    def _run(self, cmd: list[str], *, timeout: float | None = None) -> subprocess.CompletedProcess[str]:
        try:
            return subprocess.run(
                cmd,
                shell=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout or self.timeout_seconds,
                check=False,
            )
        except FileNotFoundError as exc:
            raise AudioPipelineError(
                "FFMPEG_NOT_FOUND",
                f"Required binary not found: {cmd[0]}",
                status=500,
                retryable=False,
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise AudioPipelineError(
                "FFMPEG_TIMEOUT",
                f"Audio subprocess timed out after {timeout or self.timeout_seconds}s.",
                status=504,
                retryable=True,
            ) from exc

    def probe_audio(self, path: Path) -> AudioProbeResult:
        """Validate and inspect audio file via FFprobe. Raises CorruptedAudioError if invalid."""
        resolved = self._assert_path_allowed(path)
        if not resolved.exists():
            raise CorruptedAudioError(f"Audio file does not exist: {resolved}", retryable=False)
        size = resolved.stat().st_size
        if size == 0:
            raise CorruptedAudioError(f"Audio file is empty (0 bytes): {resolved}", retryable=True)

        cmd = [
            self.ffprobe_bin,
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(resolved),
        ]
        proc = self._run(cmd, timeout=30.0)
        if proc.returncode != 0:
            raise CorruptedAudioError(
                f"FFprobe rejected audio file '{resolved.name}': {proc.stderr.strip()[:300]}",
                retryable=True,
            )

        try:
            payload = json.loads(proc.stdout)
        except ValueError as exc:
            raise CorruptedAudioError(
                f"FFprobe returned invalid JSON for '{resolved.name}'.",
                retryable=True,
            ) from exc

        streams = payload.get("streams") or []
        audio_streams = [s for s in streams if s.get("codec_type") == "audio"]
        if not audio_streams:
            raise CorruptedAudioError(
                f"Audio file '{resolved.name}' contains no audio stream.",
                retryable=True,
            )

        stream = audio_streams[0]
        fmt = payload.get("format") or {}
        duration_raw = stream.get("duration") or fmt.get("duration")
        try:
            duration_s = float(duration_raw)
        except (TypeError, ValueError):
            duration_s = 0.0

        sample_rate = int(stream.get("sample_rate") or 0)
        channels = int(stream.get("channels") or 0)
        bit_rate = int(stream.get("bit_rate") or fmt.get("bit_rate") or 0)
        duration_ms = int(round(duration_s * 1000.0))

        if duration_ms <= 0 or sample_rate <= 0 or channels <= 0:
            raise CorruptedAudioError(
                (
                    f"Audio file '{resolved.name}' has invalid audio parameters "
                    f"(duration_ms={duration_ms}, sample_rate={sample_rate}, channels={channels})."
                ),
                retryable=True,
            )

        return AudioProbeResult(
            path=resolved,
            format_name=str(fmt.get("format_name") or ""),
            codec_name=str(stream.get("codec_name") or ""),
            sample_rate_hz=sample_rate,
            channels=channels,
            bit_rate=bit_rate,
            duration_ms=duration_ms,
            file_size_bytes=size,
            sha256=sha256_file(resolved),
            has_audio_stream=True,
            valid=True,
        )

    def convert_to_pcm_wav(
        self,
        src_path: Path,
        dst_path: Path,
        *,
        sample_rate_hz: int = 24000,
        channels: int = 1,
    ) -> AudioProbeResult:
        src = self._assert_path_allowed(src_path)
        dst = self._assert_path_allowed(dst_path)
        dst.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=dst.parent, suffix=".wav")
        os.close(fd)
        tmp_path = Path(tmp_name)
        try:
            cmd = [
                self.ffmpeg_bin,
                "-y",
                "-v",
                "error",
                "-i",
                str(src),
                "-vn",
                "-acodec",
                "pcm_s16le",
                "-ar",
                str(sample_rate_hz),
                "-ac",
                str(channels),
                str(tmp_path),
            ]
            proc = self._run(cmd)
            if proc.returncode != 0:
                raise AudioPipelineError(
                    "FFMPEG_CONVERT_FAILED",
                    f"FFmpeg WAV conversion failed: {proc.stderr.strip()[:300]}",
                    status=500,
                )
            os.replace(tmp_path, dst)
            return self.probe_audio(dst)
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise

    def generate_silence_wav(
        self,
        dst_path: Path,
        *,
        duration_ms: int,
        sample_rate_hz: int = 24000,
        channels: int = 1,
    ) -> Path:
        dst = self._assert_path_allowed(dst_path)
        dst.parent.mkdir(parents=True, exist_ok=True)
        num_frames = max(0, int(round(sample_rate_hz * duration_ms / 1000.0)))
        fd, tmp_name = tempfile.mkstemp(dir=dst.parent, suffix=".wav")
        os.close(fd)
        tmp_path = Path(tmp_name)
        try:
            with wave.open(str(tmp_path), "wb") as wf:
                wf.setnchannels(channels)
                wf.setsampwidth(2)
                wf.setframerate(sample_rate_hz)
                if num_frames > 0:
                    wf.writeframes(b"\x00\x00" * (num_frames * channels))
            os.replace(tmp_path, dst)
            return dst
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise

    def concat_pcm_wavs(
        self,
        input_paths: list[Path],
        output_wav_path: Path,
        *,
        sample_rate_hz: int = 24000,
        channels: int = 1,
    ) -> AudioProbeResult:
        """Concatenate standardized PCM 16-bit WAV files losslessly with atomic commit + FFprobe verification."""
        if not input_paths:
            raise AudioPipelineError("EMPTY_CONCAT_INPUT", "No input audio files to concatenate.", status=400)
        dst = self._assert_path_allowed(output_wav_path)
        dst.parent.mkdir(parents=True, exist_ok=True)
        resolved_inputs = [self._assert_path_allowed(p) for p in input_paths]

        fd, tmp_name = tempfile.mkstemp(dir=dst.parent, suffix=".wav")
        os.close(fd)
        tmp_path = Path(tmp_name)
        try:
            with wave.open(str(tmp_path), "wb") as out_wf:
                out_wf.setnchannels(channels)
                out_wf.setsampwidth(2)
                out_wf.setframerate(sample_rate_hz)
                for src in resolved_inputs:
                    with wave.open(str(src), "rb") as in_wf:
                        if (
                            in_wf.getnchannels() != channels
                            or in_wf.getsampwidth() != 2
                            or in_wf.getframerate() != sample_rate_hz
                        ):
                            raise AudioPipelineError(
                                "PCM_FORMAT_MISMATCH",
                                f"Segment '{src.name}' does not match target PCM ({sample_rate_hz}Hz/{channels}ch/16-bit).",
                                status=422,
                            )
                        while True:
                            chunk = in_wf.readframes(16384)
                            if not chunk:
                                break
                            out_wf.writeframes(chunk)
            os.replace(tmp_path, dst)
            return self.probe_audio(dst)
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise

    def measure_loudness(
        self,
        src_path: Path,
        *,
        target_lufs: float = -16.0,
        true_peak_dbtp: float = -1.5,
        lra_lu: float = 11.0,
    ) -> tuple[LoudnessMetrics, dict[str, Any]]:
        src = self._assert_path_allowed(src_path)
        self.probe_audio(src)

        flt = f"loudnorm=I={target_lufs}:TP={true_peak_dbtp}:LRA={lra_lu}:print_format=json"
        cmd = [
            self.ffmpeg_bin,
            "-hide_banner",
            "-nostats",
            "-i",
            str(src),
            "-vn",
            "-af",
            flt,
            "-f",
            "null",
            "-",
        ]
        proc = self._run(cmd)
        if proc.returncode != 0:
            raise AudioPipelineError(
                "LOUDNESS_MEASURE_FAILED",
                f"FFmpeg loudnorm analysis failed: {proc.stderr.strip()[:300]}",
                status=500,
            )

        match = _LOUDNORM_JSON_RE.search(proc.stderr)
        if not match:
            raise AudioPipelineError(
                "LOUDNESS_PARSE_FAILED",
                "Could not parse FFmpeg loudnorm JSON output.",
                status=500,
            )
        stats = json.loads(match.group(0))

        def _parse_float(val: Any, default: float) -> float:
            try:
                f = float(val)
                if f != f or f in (float("inf"), float("-inf")):
                    return default
                return f
            except (TypeError, ValueError):
                return default

        metrics = LoudnessMetrics(
            integrated_lufs=_parse_float(stats.get("input_i"), target_lufs),
            true_peak_dbtp=_parse_float(stats.get("input_tp"), true_peak_dbtp),
            lra_lu=_parse_float(stats.get("input_lra"), lra_lu),
            threshold_lufs=_parse_float(stats.get("input_thresh"), -26.0),
            target_lufs=target_lufs,
            target_true_peak_dbtp=true_peak_dbtp,
        )
        return metrics, stats

    def normalize_loudness(
        self,
        src_path: Path,
        dst_path: Path,
        *,
        target_lufs: float = -16.0,
        true_peak_dbtp: float = -1.5,
        lra_lu: float = 11.0,
        sample_rate_hz: int = 24000,
        channels: int = 1,
    ) -> tuple[AudioProbeResult, LoudnessMetrics]:
        """Two-pass EBU R128 loudness normalization via FFmpeg loudnorm filter."""
        src = self._assert_path_allowed(src_path)
        dst = self._assert_path_allowed(dst_path)
        dst.parent.mkdir(parents=True, exist_ok=True)

        measured, raw_stats = self.measure_loudness(
            src,
            target_lufs=target_lufs,
            true_peak_dbtp=true_peak_dbtp,
            lra_lu=lra_lu,
        )

        # Fallback to single-pass if input is pure silence (-inf LUFS)
        use_linear = measured.integrated_lufs > -65.0
        if use_linear:
            offset = raw_stats.get("target_offset", "0.0")
            flt = (
                f"loudnorm=I={target_lufs}:TP={true_peak_dbtp}:LRA={lra_lu}:"
                f"measured_I={measured.integrated_lufs:.2f}:"
                f"measured_TP={measured.true_peak_dbtp:.2f}:"
                f"measured_LRA={measured.lra_lu:.2f}:"
                f"measured_thresh={measured.threshold_lufs:.2f}:"
                f"offset={offset}:linear=true:print_format=summary"
            )
        else:
            flt = f"loudnorm=I={target_lufs}:TP={true_peak_dbtp}:LRA={lra_lu}"

        fd, tmp_name = tempfile.mkstemp(dir=dst.parent, suffix=".wav")
        os.close(fd)
        tmp_path = Path(tmp_name)
        try:
            cmd = [
                self.ffmpeg_bin,
                "-y",
                "-v",
                "error",
                "-i",
                str(src),
                "-vn",
                "-af",
                flt,
                "-acodec",
                "pcm_s16le",
                "-ar",
                str(sample_rate_hz),
                "-ac",
                str(channels),
                str(tmp_path),
            ]
            proc = self._run(cmd)
            if proc.returncode != 0:
                raise AudioPipelineError(
                    "LOUDNESS_NORMALIZE_FAILED",
                    f"FFmpeg loudnorm pass 2 failed: {proc.stderr.strip()[:300]}",
                    status=500,
                )
            os.replace(tmp_path, dst)
            probe = self.probe_audio(dst)
            post_metrics, _ = self.measure_loudness(
                dst,
                target_lufs=target_lufs,
                true_peak_dbtp=true_peak_dbtp,
                lra_lu=lra_lu,
            )
            return probe, post_metrics
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise

    def export_wav(
        self,
        src_wav: Path,
        dst_wav: Path,
        *,
        sample_rate_hz: int = 24000,
        channels: int = 1,
    ) -> AudioProbeResult:
        return self.convert_to_pcm_wav(
            src_wav, dst_wav, sample_rate_hz=sample_rate_hz, channels=channels
        )

    def export_mp3(
        self,
        src_wav: Path,
        dst_mp3: Path,
        *,
        bitrate: str = "192k",
        sample_rate_hz: int = 44100,
        channels: int = 1,
        metadata: dict[str, str] | None = None,
    ) -> AudioProbeResult:
        src = self._assert_path_allowed(src_wav)
        dst = self._assert_path_allowed(dst_mp3)
        dst.parent.mkdir(parents=True, exist_ok=True)

        fd, tmp_name = tempfile.mkstemp(dir=dst.parent, suffix=".mp3")
        os.close(fd)
        tmp_path = Path(tmp_name)
        try:
            cmd = [
                self.ffmpeg_bin,
                "-y",
                "-v",
                "error",
                "-i",
                str(src),
                "-vn",
                "-c:a",
                "libmp3lame",
                "-b:a",
                bitrate,
                "-ar",
                str(sample_rate_hz),
                "-ac",
                str(channels),
            ]
            if metadata:
                for key, val in sorted(metadata.items()):
                    cmd.extend(["-metadata", f"{key}={val}"])
            cmd.append(str(tmp_path))

            proc = self._run(cmd)
            if proc.returncode != 0:
                raise AudioPipelineError(
                    "MP3_EXPORT_FAILED",
                    f"FFmpeg MP3 export failed: {proc.stderr.strip()[:300]}",
                    status=500,
                )
            os.replace(tmp_path, dst)
            return self.probe_audio(dst)
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise
