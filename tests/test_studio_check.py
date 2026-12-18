"""Offline readiness checks. MOCK all external model boundaries."""

from types import SimpleNamespace
from io import BytesIO
import json
import wave

from backend.app import studio_check as check


def test_missing_default_does_not_pick_another_voice(tmp_path, monkeypatch):
    monkeypatch.setattr(
        check.local_api, "llm_status", lambda: dict(error="MOCK", models=[])
    )
    monkeypatch.setattr(
        check.local_api,
        "tts_status",
        lambda: dict(
            piper=dict(
                default_voice="A", installed=True, available_voices=[dict(id="B")]
            )
        ),
    )
    monkeypatch.setattr(
        check.local_api, "preview", lambda body: (_ for _ in ()).throw(AssertionError())
    )
    folder = tmp_path / "check"
    report = check.check(folder)
    assert report["sample"] == "MISSING_DEFAULT_VOICE"
    assert not (folder / "sample.wav").exists()
    assert json.loads((folder / "report.json").read_text("utf8")) == report


def test_mock_voice_readiness_and_transcription(tmp_path, monkeypatch):
    monkeypatch.setattr(
        check.local_api, "llm_status", lambda: dict(error=None, models=[{}])
    )
    monkeypatch.setattr(
        check.local_api,
        "tts_status",
        lambda: dict(
            piper=dict(
                default_voice="MOCK", installed=True, available_voices=[dict(id="MOCK")]
            )
        ),
    )
    monkeypatch.setattr(check.listening, "whisper_ready", lambda: True)
    monkeypatch.setattr(check.listening, "recognize", lambda path: check.SAMPLE)
    monkeypatch.setattr(check.shutil, "which", lambda program: program)
    data = BytesIO()
    with wave.open(data, "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", ""))
        wav.writeframes(bytes([0, 16, 0, 240]) * 8000)
    monkeypatch.setattr(
        check.local_api,
        "preview",
        lambda body: SimpleNamespace(audio=data.getvalue(), body=data.getvalue()),
    )
    folder = tmp_path / "check"
    result = check.check(folder)
    assert result["sample"] == "WAV_OK"
    assert result["word_similarity_percent"] == 100
    assert result["listening_review"] == "REQUIRED"
    assert check.SAMPLE not in (folder / "report.json").read_text("utf8")
