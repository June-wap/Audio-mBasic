"""Offline readiness report and optional fixed Vietnamese voice sample."""

import json
import shutil
import sqlite3
import time
from pathlib import Path
from uuid import uuid4

from . import local_api
from .audio import listening
from .db import ROOT, DATA
from .local_capacity import measure

SAMPLE = "Một chiều tháng mười hai, trời se lạnh. Minh khẽ hỏi, chuyến tàu cuối cùng đã rời ga chưa?"


def check(folder: Path):
    folder.mkdir(parents=True)
    llm = local_api.llm_status()
    piper = local_api.tts_status()["piper"]
    voice = piper["default_voice"]
    result = dict(
        llm_ready=not llm["error"],
        verified_models=len(llm["models"]),
        voice_count=len(piper["available_voices"]),
        default_voice_ready=piper["installed"]
        and any(v["id"] == voice for v in piper["available_voices"]),
        whisper=listening.whisper_ready(),
        ffmpeg=bool(shutil.which("ffmpeg")),
        ffprobe=bool(shutil.which("ffprobe")),
        sample="MISSING_DEFAULT_VOICE",
        listening_review="REQUIRED",
    )
    try:
        result["capacity"] = measure(DATA, time.time())
    except (sqlite3.Error, ValueError):
        result["capacity"] = None
    if result["default_voice_ready"]:
        wav = folder / "sample.wav"
        start = time.perf_counter()
        try:
            response = local_api.preview(
                local_api.Preview(engine="piper", voice_id=voice, text=SAMPLE)
            )
            elapsed = time.perf_counter() - start
            wav.write_bytes(response.body)
            signal = listening.inspect_pcm(wav)
            result.update(
                sample="CHECK_FLAGS" if signal["flags"] else "WAV_OK",
                elapsed_seconds=round(elapsed, 2),
                db=signal["db"],
                flags=signal["flags"],
            )
        except Exception:
            result["sample"] = "PIPER_OR_PCM_ERROR"
        if (
            result["sample"] in ("WAV_OK", "CHECK_FLAGS")
            and result["whisper"]
            and result["ffmpeg"]
        ):
            try:
                heard = listening.recognize(wav)
                result["word_similarity_percent"] = listening.differences(
                    SAMPLE, heard
                )["similarity"]
            except Exception:
                result["asr_error"] = True
    (folder / "report.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding="utf8"
    )
    return result


if __name__ == "__main__":
    folder = ROOT / "outputs" / ("voice-check-" + uuid4().hex[:10])
    if folder.resolve() != folder:
        raise SystemExit("Invalid output folder")
    report = check(folder)
    print(folder.relative_to(ROOT))
    print(json.dumps(report, indent=2))
    if report["sample"] != "WAV_OK" or report.get("asr_error"):
        raise SystemExit(1)
