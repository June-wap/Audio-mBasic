from __future__ import annotations

import base64
import io
import wave
from pathlib import Path

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from backend.app.tts import (
    AzureSpeechTTSProvider,
    FptAiTTSProvider,
    GoogleCloudTTSProvider,
    LocalTTSProvider,
    MockTTSProvider,
    OpenAITTSProvider,
    TTSCostTracker,
    TTSFault,
    TTSProviderRegistry,
    TTSRequest,
    ViettelAiTTSProvider,
    VoiceProfile,
    VoiceProfileManager,
)


def _make_valid_wav_bytes(duration_ms: int = 200, sample_rate_hz: int = 24000) -> bytes:
    buf = io.BytesIO()
    frames = int(sample_rate_hz * duration_ms / 1000)
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate_hz)
        wf.writeframes(b"\x00\x10" * frames)
    return buf.getvalue()


def test_tts_request_validation_rejects_invalid_inputs() -> None:
    with pytest.raises(ValidationError):
        TTSRequest(text="   ")

    with pytest.raises(ValidationError):
        TTSRequest(text="Xin chào", sample_rate_hz=12345)

    with pytest.raises(ValidationError):
        TTSRequest(text="Xin chào", speaking_rate=5.0)

    provider = MockTTSProvider()
    req = TTSRequest(text="a" * 5000, provider="mock", execution_mode="MOCK")
    with pytest.raises(TTSFault) as exc:
        provider.validate_request(req)
    assert exc.value.code == "TEXT_TOO_LONG"
    assert exc.value.retryable is False


def test_mock_provider_generates_deterministic_wav_and_blocks_live_mode() -> None:
    provider = MockTTSProvider(duration_scale=0.1)
    req = TTSRequest(
        text="Đêm xuống, gió lạnh thổi qua hành lang cổ kính.",
        provider="mock",
        model="mock-vi-v1",
        voice_id="vi-mock-narrator-north",
        execution_mode="MOCK",
    )
    res1 = provider.synthesize(req)
    res2 = provider.synthesize(req)

    assert res1.is_mock is True
    assert res1.execution_mode == "MOCK"
    assert res1.usage.cost_microusd == 0
    assert res1.duration_ms > 0
    assert res1.sha256 == res2.sha256
    assert len(res1.word_timings) > 0
    assert "MOCK" in res1.metadata["mock_notice"]

    live_req = req.model_copy(update={"execution_mode": "LIVE", "live_approved": True})
    with pytest.raises(TTSFault) as exc:
        provider.synthesize(live_req)
    assert exc.value.code == "MOCK_LIVE_MODE_MISMATCH"


def test_openai_provider_blocks_unapproved_live_and_handles_http_statuses() -> None:
    wav_bytes = _make_valid_wav_bytes()

    def _handler_ok(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.openai.com"
        assert request.headers["authorization"] == "Bearer sk-test-secret"
        return httpx.Response(200, content=wav_bytes, headers={"x-request-id": "req-oai-1"})

    provider = OpenAITTSProvider(
        api_key=SecretStr("sk-test-secret"),
        transport=httpx.MockTransport(_handler_ok),
        require_approval_token=True,
    )

    # Blocked when live_approved is False
    unapproved = TTSRequest(
        text="Xin chào Việt Nam.",
        provider="openai",
        model="tts-1",
        voice_id="onyx",
        execution_mode="LIVE",
        live_approved=False,
    )
    with pytest.raises(TTSFault) as exc:
        provider.synthesize(unapproved)
    assert exc.value.code == "LIVE_NOT_APPROVED"
    assert exc.value.status == 403

    # Blocked when approval_token missing
    missing_token = unapproved.model_copy(update={"live_approved": True})
    with pytest.raises(TTSFault) as exc:
        provider.synthesize(missing_token)
    assert exc.value.code == "APPROVAL_TOKEN_REQUIRED"

    # Succeeds when approved with token
    approved = missing_token.model_copy(update={"approval_token": "po-approved-123"})
    res = provider.synthesize(approved)
    assert res.execution_mode == "LIVE"
    assert res.is_mock is False
    assert res.usage.cost_microusd == len(approved.text) * 15
    assert res.request_id == "req-oai-1"

    # Error mapping: 401 non-retryable, 429 retryable
    p401 = OpenAITTSProvider(
        api_key=SecretStr("sk-bad"),
        transport=httpx.MockTransport(lambda _: httpx.Response(401)),
    )
    with pytest.raises(TTSFault) as exc401:
        p401.synthesize(approved)
    assert exc401.value.code == "AUTH_ERROR"
    assert exc401.value.retryable is False

    p429 = OpenAITTSProvider(
        api_key=SecretStr("sk-ok"),
        transport=httpx.MockTransport(lambda _: httpx.Response(429, headers={"retry-after": "2"})),
    )
    with pytest.raises(TTSFault) as exc429:
        p429.synthesize(approved)
    assert exc429.value.code == "RATE_LIMIT"
    assert exc429.value.retryable is True
    assert exc429.value.retry_after_seconds == 2.0

    # Disallowed host rejected
    with pytest.raises(TTSFault) as exc_host:
        OpenAITTSProvider(endpoint_url="https://evil.example.com/v1/audio/speech")
    assert exc_host.value.code == "DISALLOWED_ENDPOINT"


def test_google_cloud_provider_offline_transport_and_approval_gate() -> None:
    wav_bytes = _make_valid_wav_bytes()
    b64 = base64.b64encode(wav_bytes).decode("ascii")

    def _handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-goog-api-key"] == "gcp-key-test"
        return httpx.Response(200, json={"audioContent": b64})

    provider = GoogleCloudTTSProvider(
        api_key=SecretStr("gcp-key-test"),
        transport=httpx.MockTransport(_handler),
    )

    # Blocked if MOCK mode sent to paid LIVE provider
    mock_req = TTSRequest(
        text="Thử nghiệm Google Cloud TTS.",
        provider="google_cloud",
        model="neural2",
        voice_id="vi-VN-Neural2-A",
        execution_mode="MOCK",
    )
    with pytest.raises(TTSFault) as exc_mode:
        provider.synthesize(mock_req)
    assert exc_mode.value.code == "MODE_MISMATCH"

    # Succeeds when LIVE + live_approved=True
    live_req = mock_req.model_copy(update={"execution_mode": "LIVE", "live_approved": True})
    res = provider.synthesize(live_req)
    assert res.provider == "google_cloud"
    assert res.is_mock is False
    assert res.usage.cost_microusd > 0
    assert res.audio_bytes == wav_bytes


def test_extension_providers_and_registry() -> None:
    fpt = FptAiTTSProvider()
    viettel = ViettelAiTTSProvider()
    azure = AzureSpeechTTSProvider(region="southeastasia")
    local = LocalTTSProvider(endpoint_url="http://127.0.0.1:5050/synthesize")

    registry = TTSProviderRegistry()
    for p in (MockTTSProvider(), fpt, viettel, azure, local):
        registry.register(p)
    assert set(registry.list_kinds()) == {"azure", "fpt_ai", "local", "mock", "viettel_ai"}

    # Azure SSML builder
    az_req = TTSRequest(
        text="Xin chào <bạn> & mọi người.",
        provider="azure",
        model="neural",
        voice_id="vi-VN-HoaiMyNeural",
        execution_mode="LIVE",
        live_approved=True,
    )
    ssml = azure.build_ssml(az_req)
    assert "&lt;bạn&gt; &amp; mọi người." in ssml
    assert "vi-VN-HoaiMyNeural" in ssml

    # FPT payload builder validates Vietnamese voice
    fpt_req = TTSRequest(
        text="Xin chào",
        provider="fpt_ai",
        model="v5",
        voice_id="banmai",
        execution_mode="LIVE",
        live_approved=True,
    )
    payload = fpt.build_provider_payload(fpt_req)
    assert payload["headers"]["voice"] == "banmai"

    # Local provider rejects non-loopback endpoint
    with pytest.raises(TTSFault) as exc_local:
        LocalTTSProvider(endpoint_url="http://192.168.1.50:5050/synthesize")
    assert exc_local.value.code == "DISALLOWED_ENDPOINT"


def test_voice_profile_manager_enforces_story_consistency(tmp_path: Path) -> None:
    store = tmp_path / "voices.json"
    mgr = VoiceProfileManager(storage_path=store)

    custom = VoiceProfile(
        profile_id="vi-custom-detective",
        name="Giọng trinh thám",
        provider="mock",
        model="mock-vi-v1",
        voice_id="vi-mock-detective",
        speaking_rate=0.95,
        pronunciation_dict={"AI": "ây ai"},
    )
    mgr.register(custom)
    mgr.bind_story_profile("story-001", "vi-custom-detective")

    # Attempting to switch voice mid-story without override must fail
    with pytest.raises(TTSFault) as exc:
        mgr.bind_story_profile("story-001", "vi-mock-narrator-north")
    assert exc.value.code == "VOICE_CONSISTENCY_VIOLATION"

    # Reload from disk preserves binding and custom profile
    reloaded = VoiceProfileManager(storage_path=store, load_defaults=False)
    assert reloaded.get("vi-custom-detective").speaking_rate == 0.95
    assert reloaded.get_story_profile("story-001").profile_id == "vi-custom-detective"


def test_tts_cost_tracker_budget_and_mock_separation() -> None:
    tracker = TTSCostTracker(budget_limit_microusd=1000)
    mock_provider = MockTTSProvider()
    openai_provider = OpenAITTSProvider(api_key=SecretStr("sk-test"))

    # MOCK cost is always 0 and never consumes LIVE budget
    mock_est = mock_provider.estimate_cost("Xin chào", "mock-vi-v1", "MOCK")
    rid_mock = tracker.reserve(
        story_id="s1",
        job_id="j1",
        segment_index=0,
        provider="mock",
        model="mock-vi-v1",
        usage=mock_est,
    )
    tracker.commit(rid_mock)
    assert tracker.committed_microusd(execution_mode="MOCK") == 0
    assert tracker.committed_microusd(execution_mode="LIVE") == 0

    # LIVE cost reserves and enforces budget cap
    live_est = openai_provider.estimate_cost("a" * 50, "tts-1", "LIVE")  # 750 microUSD
    rid_live = tracker.reserve(
        story_id="s1",
        job_id="j1",
        segment_index=1,
        provider="openai",
        model="tts-1",
        usage=live_est,
    )
    tracker.commit(rid_live)
    assert tracker.committed_microusd(execution_mode="LIVE") == 750

    # Next LIVE call of 500 microUSD exceeds 1000 cap
    live_est_2 = openai_provider.estimate_cost("b" * 40, "tts-1", "LIVE")  # 600 microUSD
    with pytest.raises(TTSFault) as exc:
        tracker.reserve(
            story_id="s1",
            job_id="j1",
            segment_index=2,
            provider="openai",
            model="tts-1",
            usage=live_est_2,
        )
    assert exc.value.code == "BUDGET_EXCEEDED"
    assert exc.value.status == 402
