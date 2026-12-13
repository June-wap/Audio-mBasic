from __future__ import annotations

from fastapi import APIRouter, Header
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from backend.app.audio import service
from backend.app.audio.service import AudioRunRequest, VoiceProfileInput

router = APIRouter()


class VoicePreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(default="Xin chào, đây là mẫu kiểm tra giọng đọc truyện audio.", min_length=1, max_length=400)


class AudioEstimateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    story_id: str = Field(min_length=1, max_length=120)
    voice_profile_id: str = Field(min_length=1, max_length=120)
    mode: str = Field(default="MOCK")

_MEDIA_TYPES = {
    "master.mp3": "audio/mpeg",
    "master.wav": "audio/wav",
    "subtitles.srt": "application/x-subrip; charset=utf-8",
    "subtitles.ass": "text/plain; charset=utf-8",
    "audio_manifest.json": "application/json; charset=utf-8",
    "normalized_script.json": "application/json; charset=utf-8",
}


@router.get("/voices")
def list_voices():
    return service.list_voices()


@router.post("/voices", status_code=201)
def create_voice(payload: VoiceProfileInput):
    return service.create_voice(payload)


@router.put("/voices/{voice_id}")
def update_voice(voice_id: str, payload: VoiceProfileInput):
    return service.update_voice(voice_id, payload)


@router.delete("/voices/{voice_id}")
def delete_voice(voice_id: str):
    return service.delete_voice(voice_id)


@router.post("/stories/{story_id}/audio", status_code=202)
def enqueue_story_audio(
    story_id: str,
    payload: AudioRunRequest,
    idempotency_key: str = Header(min_length=1, max_length=128),
):
    return service.enqueue_audio_run(story_id, payload, idempotency_key)


@router.get("/stories/{story_id}/audio")
def list_story_audio(story_id: str):
    return service.list_story_audio(story_id)


@router.get("/audio/{audio_run_id}")
def get_audio_run(audio_run_id: str):
    return service.get_audio_run(audio_run_id)


@router.post("/audio/{audio_run_id}/{action}")
def control_audio_run(audio_run_id: str, action: str):
    return service.control_audio_run(audio_run_id, action)


@router.get("/audio/{audio_run_id}/export/{filename}")
def export_audio_file(audio_run_id: str, filename: str):
    path, _ = service.get_export_file(audio_run_id, filename)
    return FileResponse(
        path,
        media_type=_MEDIA_TYPES.get(filename, "application/octet-stream"),
        filename=filename,
    )


@router.get("/tts-usage")
def get_tts_usage(story_id: str | None = None):
    return service.list_tts_usage(story_id)


@router.post("/voices/{voice_id}/preview")
def preview_voice(voice_id: str, payload: VoicePreviewRequest):
    wav_bytes = service.preview_voice(voice_id, payload.text)
    return Response(
        content=wav_bytes,
        media_type="audio/wav",
        headers={"Content-Disposition": f'inline; filename="preview-{voice_id}.wav"'},
    )


@router.post("/audio/estimate")
def estimate_audio_cost(payload: AudioEstimateRequest):
    return service.estimate_story_audio(payload.story_id, payload.voice_profile_id, payload.mode)
