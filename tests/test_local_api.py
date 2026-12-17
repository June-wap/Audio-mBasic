"""Exercise V1.2 via the main ASGI application, offline."""

import json
import subprocess

import httpx
import pytest

from backend.app import local_api as api
from backend.app.ai.contracts import Fault
from backend.app.ai.oauth_openai import OpenAIOAuthManager, verify_oidc_id_token
from backend.app.api import app
from asgi_client import TestClient

ORIGIN = "http://127.0.0.1:8000"
BASE = "/api/v1/"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "DATA", tmp_path)
    monkeypatch.setattr(api, "ROOT", tmp_path)
    c = TestClient(app, base_url=ORIGIN)
    assert c.get(BASE + "routes/stages").status_code == 401
    token = c.get(BASE + "session").json()["csrf"]
    assert c.post(BASE + "local-ai/config", json={}).status_code == 403
    c.headers.update({"origin": ORIGIN, "x-csrf": token})
    return c


def test_routes_persist_with_zero_billing(client):
    path = BASE + "routes/stages"
    settings = client.get(path).json()
    assert len(settings["stages"]) == 14
    row = settings["stages"][0]
    row.update(execution_mode="LOCAL_MODE", provider_hint="openai")
    assert client.put(path, json=settings).status_code == 200
    saved = client.get(path).json()
    assert saved["stages"][0]["provider_hint"] == "local_ollama"
    for change in (
        {"allow_paid_fallback": True},
        {"execution_mode": "API_MODE"},
        {"stage": "P02"},
    ):
        row.update(change)
        assert client.put(path, json=settings).status_code == 422
        row.update(saved["stages"][0])
    assert client.get(path).json() == saved


def test_offline_config_and_model_guards(client, monkeypatch):
    calls = []

    def mock_health(self, **kwargs):
        calls.append(self.base_url)
        return dict(
            ok=False, models=[], loaded_models=[], error="MOCK offline", latency_ms=1
        )

    monkeypatch.setattr(api.LocalOpenAIProvider, "health", mock_health)
    for body in (
        {"base_url": "https://example.org"},
        {"active_model": "demo-cloud"},
        {"active_model": "cloud/demo"},
        {"active_model": "unknown"},
    ):
        assert client.post(BASE + "local-ai/config", json=body).status_code in (
            400,
            403,
        )
    assert not calls
    assert (
        client.post(BASE + "local-ai/config", json={"timeout": 37}).status_code == 200
    )
    assert client.get(BASE + "local-ai/status").json()["timeout"] == 37
    assert not client.post(BASE + "local-ai/test", json={}).json()["reachable"]
    for path in ("local-ai/models/pull", "local-tts/models/install"):
        assert client.post(BASE + path, json={}).status_code == 403
    assert not client.get(BASE + "local-models/downloads").json()["enabled"]


def test_piper_missing_and_path_guard(client):
    path = BASE + "local-tts/"
    assert not client.get(path + "status").json()["piper"]["installed"]
    assert (
        client.post(
            path + "config", json={"piper": {"binary_path": "../other.exe"}}
        ).status_code
        == 422
    )
    assert (
        client.post(path + "config", json={"piper": {"speaking_rate": 1.2}}).status_code
        == 200
    )
    assert client.get(path + "status").json()["piper"]["speaking_rate"] == 1.2
    data = dict(engine="piper", voice_id="vi_VN-test", text="MOCK")
    assert client.post(path + "preview", json=data).status_code == 503
    assert (
        client.post(path + "preview", json=data | {"voice_id": "../x"}).status_code
        == 422
    )


def test_auth_state_cookie_and_replay(client, monkeypatch):
    class Vault:
        values = {}

        def get(self, key):
            return self.values.get(key)

        def put(self, key, value):
            self.values[key] = value

        def delete(self, key):
            self.values.pop(key, None)

    def reject(request):
        pytest.fail("unexpected network request")

    mgr = OpenAIOAuthManager(vault=Vault(), transport=httpx.MockTransport(reject))
    monkeypatch.setattr(api, "oauth", mgr)
    path = BASE + "auth/openai/"
    assert client.get(path + "status").json()["state"] == "disconnected"
    assert (
        client.post(
            path + "start", json={"redirect_origin": "http://localhost:2"}
        ).status_code
        == 403
    )
    login = client.post(path + "start", json={"redirect_origin": ORIGIN}).json()
    assert login["redirect_uri"] == ORIGIN + api.CALLBACK
    client.headers.clear()
    client.cookies.delete("asf")
    assert client.get(api.CALLBACK, params={"state": "wrong"}).status_code == 403
    params = {"state": login["state"], "error": "denied"}
    assert client.get(api.CALLBACK, params=params).json()["code"] == "oauth_denied"
    assert client.get(api.CALLBACK, params=params).json()["code"] == "oauth_state"


def test_real_rs256_signature_with_ephemeral_offline_key():
    # Only the public JWK and a synthetic signed token leave this process.
    script = """
    const crypto = require("node:crypto")
    const pair = crypto.generateKeyPairSync("rsa", {modulusLength:2048})
    const enc = x => Buffer.from(JSON.stringify(x)).toString("base64url")
    const body = enc({alg:"RS256",kid:"mock"})+"."+enc({
      iss:"mock",aud:"app",nonce:"nonce",sub:"mock",iat:900,exp:1200
    })
    const sig = crypto.sign("sha256",Buffer.from(body),pair.privateKey)
    console.log(JSON.stringify([pair.publicKey.export({format:"jwk"}), body+"."+sig.toString("base64url")]))
    """
    jwk, token = json.loads(subprocess.check_output(["node", "-e", script], timeout=20))
    opts = dict(
        jwks_keys=[dict(jwk, kid="mock")],
        expected_issuer="mock",
        expected_audiences={"app"},
        expected_nonce="nonce",
        now=1000,
    )
    assert verify_oidc_id_token(token, **opts)["sub"] == "mock"
    with pytest.raises(Fault):
        verify_oidc_id_token(token[:-6] + "AAAAAA", **opts)


def test_project_piper_preview_and_cache_binding(client, tmp_path, monkeypatch):
    import io
    import wave
    from pathlib import Path
    from backend.app.audio import service

    monkeypatch.setattr(service, "ROOT", tmp_path)
    exe = tmp_path / "data/tools/piper/piper.exe"
    model = tmp_path / "data/models/piper/vi-test.onnx"
    for path in (exe, model, model.with_suffix(".onnx.json")):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"MOCK")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setparams((1, 2, 22050, 0, "NONE", ""))
        wav.writeframes(bytes(4410))

    def mock_piper(cmd, **kwargs):
        assert not kwargs["shell"] and cmd[0] == str(exe)
        assert cmd[cmd.index("--model") + 1] == str(model)
        Path(cmd[cmd.index("--output_file") + 1]).write_bytes(buf.getvalue())
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(subprocess, "run", mock_piper)
    state = client.get(BASE + "local-tts/status").json()
    assert state["piper"]["installed"]
    data = {"engine": "piper", "voice_id": "vi-test", "text": "MOCK"}
    for _ in range(2):
        assert (
            client.post(BASE + "local-tts/preview", json=data).content == buf.getvalue()
        )
    profile = dict(
        name="MOCK Piper", voice_id="vi-test", provider="local", model=model.name
    )
    voice = client.post(BASE + "voices", json=profile).json()
    result = client.post(
        BASE + "voices/" + voice["id"] + "/preview", json={"text": "MOCK"}
    )
    assert result.content == buf.getvalue()
    profile["settings_sha256"] = service._voice_settings_sha256(profile)
    assert isinstance(
        service._build_provider(profile),
        api.project_piper(tmp_path, "vi-test").__class__,
    )
    model.write_bytes(b"MOCK changed")
    with pytest.raises(Fault, match="Piper"):
        service._build_provider(profile)
