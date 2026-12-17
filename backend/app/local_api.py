"""Account & Local control plane. No implicit downloads, inference or paid fallback."""

from __future__ import annotations

import os
import secrets
import tempfile
from typing import Literal

from fastapi import APIRouter, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .ai.contracts import Fault
from .ai.local_llm import DEFAULT_LOCAL_MODEL, LOCAL_DIGESTS, LocalOpenAIProvider
from .ai.oauth_openai import OpenAIOAuthManager
from .db import DATA, ROOT
from .local_resources import snapshot
from .tts.contracts import TTSRequest
from .tts.local_piper import piper_files, project_piper

router = APIRouter()
oauth = OpenAIOAuthManager()
CALLBACK = "/api/v1/auth/openai/callback"


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)

    @classmethod
    def load(cls):
        path = DATA / "v12" / (cls.__name__ + ".json")
        try:
            return cls.model_validate_json(path.read_bytes())
        except FileNotFoundError:
            return cls()
        except ValidationError:
            raise Fault("config", "Cấu hình local không hợp lệ.", 409) from None

    def save(self):
        root = DATA / "v12"
        root.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=root, delete=False) as tmp:
            tmp.write(self.model_dump_json().encode())
        os.replace(tmp.name, root / (type(self).__name__ + ".json"))


@router.get("/auth/openai/status")
def status():
    raw = oauth.status()
    state = {
        "CONNECTED": "connected",
        "DISCONNECTED": "disconnected",
        "SESSION_EXPIRED": "expired",
        "SCOPE_MISSING": "expired",
    }.get(raw["state"], "unavailable")
    return {
        "state": state,
        "connected": state == "connected",
        "mode": "ACCOUNT_MODE",
        "account_id": None,
        "email": None,
        "scope": raw["scope"],
        "expires_at": raw["expires_at"],
        "message": (
            "Tài khoản chưa cấp quyền sử dụng. Cần đăng nhập lại."
            if raw["state"] == "SCOPE_MISSING"
            else "Chỉ xác minh đăng nhập. Suy luận LIVE đang khóa."
        ),
        "inference_enabled": False,
    }


class Login(BaseModel):
    redirect_origin: str


@router.post("/auth/openai/start")
def start(body: Login, request: Request, response: Response):
    origin = "http://" + request.url.netloc
    if body.redirect_origin != origin:
        raise Fault("oauth_origin", "Nguồn đăng nhập không hợp lệ.", 403)
    uri = origin + CALLBACK
    login = oauth.start_login(uri)
    response.set_cookie(
        "asf_login",
        login["state"],
        max_age=600,
        httponly=True,
        samesite="lax",
        path=CALLBACK,
    )
    return {"auth_url": login["auth_url"], "state": login["state"], "redirect_uri": uri}


@router.get("/auth/openai/callback")
def callback(
    request: Request,
    state: str,
    code: str = "",
    client_id: str | None = None,
    error: str | None = None,
):
    cookie = request.cookies.get("asf_login", "")
    if (
        not cookie
        or not cookie.isascii()
        or not state.isascii()
        or not secrets.compare_digest(cookie, state)
    ):
        raise Fault("oauth_state", "Phiên đăng nhập không khớp.", 403)
    oauth.handle_callback(code=code, state=state, client_id=client_id, error=error)
    result = RedirectResponse(
        "/", status_code=303, headers={"Referrer-Policy": "no-referrer"}
    )
    result.delete_cookie("asf_login", path=CALLBACK)
    return result


class Logout(BaseModel):
    revoke: Literal[True]


@router.post("/auth/openai/logout")
def logout(body: Logout):
    return oauth.logout_and_revoke()


class Connection(Settings):
    engine: Literal["ollama"] = "ollama"
    base_url: str = "http://127.0.0.1:11434/v1"


class LLM(Connection):
    ollama_root_url: str = "http://127.0.0.1:11434"
    active_model: str = DEFAULT_LOCAL_MODEL
    timeout: int = Field(default=180, ge=1, le=1800)
    auto_unload_vram: bool = True

    def provider(self):
        if self.active_model not in LOCAL_DIGESTS:
            raise Fault("local_model", "Model chưa có digest được duyệt.", 403)
        return LocalOpenAIProvider(
            base_url=self.base_url,
            ollama_root_url=self.ollama_root_url,
            timeout=self.timeout,
        )


def describe_llm(config: LLM):
    state = config.provider().health(timeout=1)
    loaded = {row.get("name") for row in state["loaded_models"]}
    return {
        **config.model_dump(),
        "reachable": state["ok"],
        "installed": state["ok"],
        "loaded_in_vram": config.active_model in loaded,
        "error": (
            state.get("error")
            or (
                None
                if config.active_model in state["models"]
                else "Model đã chọn chưa cài hoặc chưa xác minh được digest."
            )
        ),
        "models": [
            {
                "id": name,
                "name": name,
                "engine": "ollama",
                "install_status": "installed",
            }
            for name in state["models"]
        ],
    }


@router.get("/local-ai/status")
def llm_status():
    return describe_llm(LLM.load())


@router.post("/local-ai/config")
def save_llm(body: LLM):
    result = describe_llm(body)
    body.save()
    return result


@router.post("/local-ai/test")
def test_connection(body: Connection):
    root = body.base_url.rstrip("/").removesuffix("/v1")
    info = LocalOpenAIProvider(base_url=body.base_url, ollama_root_url=root).health(
        timeout=3
    )
    return {
        "reachable": info["ok"],
        "models": info["models"],
        "latency_ms": info["latency_ms"],
        "error": info.get("error"),
    }


class Unload(BaseModel):
    model: str


@router.post("/local-ai/unload")
def unload(body: Unload):
    ok = LLM.load().provider().unload_model(body.model, verify_evicted=True)
    return {"model": body.model, "unloaded": ok}


class Piper(Settings):
    binary_path: Literal["data/tools/piper/piper.exe"] = "data/tools/piper/piper.exe"
    models_dir: Literal["data/models/piper"] = "data/models/piper"
    default_voice: str = Field(
        default="vi_VN-vais1000-medium", pattern=r"^[\w-]{1,100}$"
    )
    speaking_rate: float = Field(default=1, ge=0.5, le=2)


class F5(Settings):
    endpoint_url: Literal["http://127.0.0.1:8188"] = "http://127.0.0.1:8188"
    checkpoint_dir: Literal["data/models/f5tts"] = "data/models/f5tts"
    default_voice: str = Field(
        default="f5_vi_vivoice_narrator", pattern=r"^[\w-]{1,100}$"
    )
    reference_audio_path: Literal[""] = ""
    gpu_handoff_enabled: bool = True


class TTS(Settings):
    piper: Piper = Field(default_factory=Piper)
    f5tts: F5 = Field(default_factory=F5)


@router.get("/local-tts/status")
def tts_status():
    config = TTS.load()
    binary, _, names = piper_files(ROOT)
    voices = [
        {
            "id": name,
            "name": name,
            "language": name.split("-")[0],
            "engine": "piper",
            "install_status": "installed",
        }
        for name in names
    ]
    ready = binary.is_file() and bool(voices)
    return {
        "piper": {
            **config.piper.model_dump(),
            "installed": ready,
            "uses_gpu": False,
            "available_voices": voices,
            "error": None if ready else "Thiếu Piper hoặc cặp .onnx và .onnx.json.",
        },
        "f5tts": {
            **config.f5tts.model_dump(),
            "installed": False,
            "uses_gpu": True,
            "device": "cuda",
            "vram_required_mb": 0,
            "available_voices": [],
            "error": "Chưa hỗ trợ F5-TTS trong phiên bản offline.",
        },
    }


@router.post("/local-tts/config")
def save_tts(body: TTS):
    body.save()
    return tts_status()


class Preview(BaseModel):
    engine: Literal["piper"]
    voice_id: str = Field(pattern=r"^[\w-]{1,100}$")
    text: str = Field(min_length=1, max_length=500)
    speaking_rate: float | None = Field(default=None, ge=0.5, le=2)


@router.post("/local-tts/preview")
def preview(body: Preview):
    config = TTS.load().piper
    provider = project_piper(ROOT, body.voice_id)
    result = provider.synthesize(
        TTSRequest(
            provider="local",
            model=body.voice_id + ".onnx",
            voice_id=body.voice_id,
            text=body.text,
            sample_rate_hz=22050,
            execution_mode="LIVE",
            speaking_rate=body.speaking_rate or config.speaking_rate,
        )
    )
    return Response(result.audio_bytes, media_type="audio/wav")


@router.get("/local-models/downloads")
def downloads():
    return {"items": [], "enabled": False}


@router.post("/local-ai/models/pull")
@router.post("/local-tts/models/install")
def offline():
    raise Fault(
        "offline",
        "Đã khóa tải model từ Internet. Chỉ dùng tệp có sẵn trong dự án.",
        403,
    )


LABELS = [
    "Ý tưởng",
    "Duyệt ý tưởng",
    "Story Bible",
    "Dàn ý",
    "Mở đầu",
    "Viết chương",
    "Bộ nhớ",
    "Duyệt chương",
    "Duyệt toàn truyện",
    "Viết lại",
    "Tương đồng",
    "Biên tập audio",
    "Metadata",
    "Giọng đọc",
]


class Stage(Settings):
    stage: str
    label: str = Field(max_length=120)
    category: Literal["story", "quality", "metadata", "tts"]
    execution_mode: Literal["MOCK_MODE", "LOCAL_MODE", "ACCOUNT_MODE"] = "MOCK_MODE"
    provider_hint: str = "mock"
    model_hint: str = Field(default="mock-default", max_length=100)
    allow_paid_fallback: Literal[False] = False


def defaults():
    result = []
    for n, label in enumerate(LABELS, 1):
        key = f"P{n:02}" if n < 14 else "TTS"
        category = (
            "story"
            if n <= 7
            else "quality"
            if n <= 11
            else "metadata"
            if n <= 13
            else "tts"
        )
        result.append(
            Stage(
                stage=key,
                label=f"{key} · {label}",
                category=category,
                provider_hint="mock" if n < 14 else "mock_tts",
                model_hint="mock-default" if n < 14 else "mock-vi-v1",
            )
        )
    return result


class Routing(Settings):
    zero_api_cost_mode: Literal[True] = True
    allow_paid_fallback: Literal[False] = False
    stages: list[Stage] = Field(default_factory=defaults, min_length=14, max_length=14)

    @model_validator(mode="after")
    def validate_routes(self):
        for row, expected in zip(self.stages, defaults()):
            if row.stage != expected.stage or row.category != expected.category:
                raise ValueError("Invalid stage")
            row.label = expected.label
            if row.execution_mode == "MOCK_MODE":
                row.provider_hint, row.model_hint = (
                    expected.provider_hint,
                    expected.model_hint,
                )
            elif row.execution_mode == "ACCOUNT_MODE":
                if row.category == "tts":
                    raise ValueError("Account TTS unavailable")
                row.provider_hint, row.model_hint = "openai_account", "account"
            elif row.category == "tts":
                row.provider_hint, row.model_hint = (
                    "local_piper",
                    TTS.load().piper.default_voice,
                )
            else:
                row.provider_hint, row.model_hint = (
                    "local_ollama",
                    LLM.load().active_model,
                )
        return self


@router.get("/routes/stages")
def routing():
    return Routing.load()


@router.put("/routes/stages")
def save_routes(body: Routing):
    body.save()
    return body


router.add_api_route("/system/resources", snapshot, methods=["GET"])
