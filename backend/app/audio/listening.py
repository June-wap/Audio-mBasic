"""Local review of decoded, mono PCM. Recognition disagreements require a human."""

from array import array
from difflib import SequenceMatcher
import math
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import unicodedata
import wave

from ..ai.contracts import Fault
from ..db import ROOT
from .contracts import CorruptedAudioError


def tools():
    folder = ROOT / "data/tools/whisper"
    return folder / "whisper-cli.exe", ROOT / "data/models/whisper/ggml-base.bin"


def whisper_ready():
    return all(p.resolve().is_relative_to(ROOT) and p.is_file() for p in tools())


def inspect_pcm(file: Path):
    with wave.open(str(file), "rb") as src:
        if src.getsampwidth() != 2 or src.getnchannels() != 1:
            raise CorruptedAudioError("Cần WAV PCM mono 16 bit.")
        rate = src.getframerate()
        frames = clipped = quiet = longest = power = 0
        peaks = []
        while raw := src.readframes(rate // 10):
            block = array("h", raw)
            frames += len(block)
            peak = max(map(abs, block), default=0)
            peaks.append(round(peak / 32768, 3))
            quiet = quiet + len(block) if peak < 100 else 0
            longest = max(longest, quiet)
            clipped += sum(abs(x) >= 32760 for x in block)
            power += sum(x * x for x in block)
    if not frames or max(peaks, default=0) < 0.003:
        raise CorruptedAudioError("Đoạn âm thanh im lặng.")
    flags = []
    if longest > rate * 2:
        flags.append("Khoảng lặng trên 2 giây")
    if clipped / frames > 0.005:
        flags.append("Có nguy cơ vỡ tiếng")
    db = round(10 * math.log10(power / frames / 32768**2), 1)
    if db < -35:
        flags.append("Âm lượng thấp")
    return dict(
        peaks=peaks, db=db, silence_ms=round(longest * 1000 / rate), flags=flags
    )


def differences(expected, heard):
    def words(text):
        return re.findall(r"\w+", unicodedata.normalize("NFC", text).casefold())

    a, b = words(expected), words(heard)
    matcher = SequenceMatcher(None, a, b, autojunk=False)
    edits = [
        dict(kind=kind, expected=" ".join(a[i:j]), heard=" ".join(b[k:end]))
        for kind, i, j, k, end in matcher.get_opcodes()
        if kind != "equal"
    ]
    return dict(similarity=round(matcher.ratio() * 100, 1), differences=edits)


def recognize(file):
    if not whisper_ready():
        raise Fault(
            "whisper", "Thiếu whisper-cli.exe hoặc ggml-base.bin trong dự án.", 503
        )
    binary, model = tools()
    with TemporaryDirectory() as folder:
        wav = Path(folder) / "sample.wav"
        try:
            subprocess.run(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-loglevel",
                    "error",
                    "-i",
                    str(file),
                    "-ar",
                    "16000",
                    "-ac",
                    "1",
                    str(wav),
                ],
                capture_output=True,
                check=True,
                timeout=60,
            )
            subprocess.run(
                [
                    str(binary),
                    "-m",
                    str(model),
                    "-l",
                    "vi",
                    "-ng",
                    "-t",
                    "4",
                    "-otxt",
                    "-f",
                    str(wav),
                ],
                capture_output=True,
                check=True,
                timeout=300,
            )
            return Path(str(wav) + ".txt").read_text("utf-8-sig").strip()
        except (OSError, ValueError, subprocess.SubprocessError):
            raise Fault(
                "asr", "Không nhận dạng được đoạn audio bằng Whisper cục bộ.", 503
            ) from None
