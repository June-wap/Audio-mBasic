import json
import secrets
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from backend.app.ai import api
from backend.app.ai.contracts import Fault, Request
from backend.app.ai.gateway import reserve, recover_pending
from backend.app.api import app
from backend.app.db import DATA


class MemoryVault:
    def __init__(self):
        self.keys = {}

    def get(self, ref):
        return self.keys[ref]

    def put(self, ref, key):
        self.keys[ref] = key


def openai(text="hello"):
    return {
        "status": "completed",
        "output": [
            {"type": "message", "content": [{"type": "output_text", "text": text}]}
        ],
        "usage": {"input_tokens": 12, "output_tokens": 7},
    }


def gemini(text="hello"):
    return {
        "candidates": [
            {"finishReason": "STOP", "content": {"parts": [{"text": text}]}}
        ],
        "usageMetadata": {"promptTokenCount": 10, "totalTokenCount": 26},
    }


@pytest.fixture
def ai(monkeypatch):
    state = SimpleNamespace(
        calls=[],
        responses=[],
        delays=[],
        vault=MemoryVault(),
        secret=secrets.token_hex(20),
    )

    def send(request):
        state.calls.append(request)
        item = state.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        if isinstance(item, int):
            return httpx.Response(item, text=state.secret)
        if isinstance(item, httpx.Response):
            return item
        return httpx.Response(200, json=item)

    monkeypatch.setattr(api.registry, "vault", state.vault)
    monkeypatch.setattr(api.registry, "transport", httpx.MockTransport(send))
    monkeypatch.setattr(api.gateway, "sleep", state.delays.append)
    origin = "http://127.0.0.1:8765"
    with TestClient(app, base_url=origin) as client:
        token = client.get("/api/v1/session").json()["csrf"]
        client.headers.update({"origin": origin, "x-csrf": token})
        state.get = lambda path: client.get("/api/v1/" + path)
        state.post = lambda path, **data: client.post("/api/v1/" + path, json=data)

        def setup(kind="openai", budget=1, rpm=20, enabled=True):
            key = state.secret if kind != "mock" else None
            res = state.post(
                "providers",
                kind=kind,
                api_key=key,
                enabled=enabled,
                budget=budget,
                rpm=rpm,
                timeout=9,
            )
            assert res.status_code == 200 and state.secret not in res.text
            return state.post(
                "models",
                provider=kind,
                name="fixture-" + kind,
                input_price=2,
                output_price=3,
            ).json()["id"]

        state.setup = setup
        state.route = lambda mid, **k: state.post(
            "routes", task="P01", primary_model=mid, **k
        )
        state.run = lambda ids, **k: state.post(
            "generate", task="P01", prompt="xin chào", approved_models=ids, **k
        )
        yield state


def test_no_secret_leak_or_unapproved_call(ai, caplog):
    mid = ai.setup()
    ai.route(mid)
    assert ai.run([]).status_code == 403
    assert ai.post("providers/test", provider="openai").status_code == 403
    assert not ai.calls
    for res in (
        ai.post("providers", kind="openai", timeout=0, api_key=ai.secret),
        ai.get("providers"),
        ai.get("usage"),
    ):
        assert ai.secret not in res.text
    ai.responses.extend([401, openai(ai.secret)])
    assert ai.run([mid]).json()["code"] == "http_401"
    assert ai.run([mid]).json()["code"] == "invalid_response"
    new = secrets.token_hex(20)
    assert (
        ai.post("providers", kind="openai", api_key=new, enabled=False).status_code
        == 200
    )
    assert list(ai.vault.keys.values()) == [new]
    assert ai.run([mid]).json()["code"] == "disabled"
    for secret in (ai.secret, new):
        assert secret not in caplog.text
        assert secret not in ai.get("providers").text + ai.get("usage").text
        for file in (DATA / "database").glob("asf.sqlite*"):
            assert secret.encode() not in file.read_bytes()


@pytest.mark.parametrize("status", [401, 403, 400, 302])
def test_no_retry_or_fallback_on_permanent_error(ai, status):
    a, b = ai.setup(), ai.setup("gemini")
    ai.route(a, fallback_model=b, allow_fallback=True)
    ai.responses.append(status)
    assert ai.run([a, b]).json()["code"] == f"http_{status}"
    assert len(ai.calls) == 1 and not ai.delays


@pytest.mark.parametrize("status", [429, 500, 503])
def test_backoff_usage(ai, status):
    mid = ai.setup()
    ai.route(mid)
    ai.responses.extend(
        [httpx.Response(status, headers={"retry-after": "2"}), status, status, openai()]
    )
    res = ai.run([mid]).json()
    assert (
        res["provider"] == "openai"
        and res["data"] == "hello"
        and res["cost_microusd"] == 45
    )
    assert 2 <= ai.delays[0] and 2 <= ai.delays[1] < 3 and 4 <= ai.delays[2] < 5
    rows = ai.get("usage").json()
    assert (
        len(rows) == 4
        and rows[0]["input_tokens"] == 12
        and rows[0]["output_tokens"] == 7
    )
    assert rows[0]["reserved"] == 0
    assert (rows[1]["reserved"] > 0) == (status >= 500)


def test_timeout_unknown(ai):
    mid = ai.setup()
    ai.route(mid)
    ai.responses.append(httpx.ReadTimeout(ai.secret))
    res = ai.run([mid])
    assert res.status_code == 504 and ai.secret not in res.text
    row = ai.get("usage").json()[0]
    assert (
        row["status"] == "unknown:timeout"
        and row["reserved"] > 0
        and row["cost_microusd"] is None
    )
    assert not ai.delays


@pytest.mark.parametrize("provider", ["openai", "gemini"])
def test_wire_and_model_registry(ai, provider):
    mid = ai.setup(provider)
    assert ai.route(mid).status_code == 200
    is_google = provider == "gemini"
    ai.responses.append(
        {
            "models": [
                {
                    "name": "models/example",
                    "supportedGenerationMethods": ["generateContent"],
                }
            ]
        }
        if is_google
        else {"data": [{"id": "example"}]}
    )
    assert ai.post("providers/test", provider=provider, approved=True).json()[
        "models"
    ] == ["example"]
    schema = {
        "type": "object",
        "properties": {"ok": {"type": "boolean"}},
        "required": ["ok"],
        "additionalProperties": False,
    }
    ai.responses.append((gemini if is_google else openai)('{"ok":true}'))
    res = ai.run([mid], output_schema=schema).json()
    assert res["data"] == {"ok": True} and res["provider"] == provider
    req = ai.calls[-1]
    assert req.extensions["timeout"]["read"] == 9 and ai.secret not in str(req.url)
    body = json.loads(req.content)
    if is_google:
        assert req.headers["x-goog-api-key"] == ai.secret
        assert req.url.path == "/v1beta/models/fixture-gemini:generateContent"
        assert body["generationConfig"]["responseJsonSchema"] == schema
        assert res["output_tokens"] == 16 and res["cost_microusd"] == 68
    else:
        assert req.headers["authorization"] == "Bearer " + ai.secret
        assert req.url.path == "/v1/responses" and body["store"] is False
        assert body["text"]["format"]["schema"] == schema


@pytest.mark.parametrize(
    "text,code",
    [("invalid", "invalid_json"), ("[]", "schema"), ("NaN", "invalid_json")],
)
def test_invalid_output_still_accounted(ai, text, code):
    mid = ai.setup()
    ai.route(mid)
    ai.responses.append(openai(text))
    assert ai.run([mid], output_schema={"type": "object"}).json()["code"] == code
    assert ai.get("usage").json()[0]["cost_microusd"] == 45


def test_reject_external_schema_and_bad_envelope(ai):
    mid = ai.setup()
    ai.route(mid)
    assert (
        ai.run([mid], output_schema={"$ref": "https://example.org"}).status_code == 422
    )
    assert ai.run([mid], output_schema={"type": "wrong"}).status_code == 422
    assert not ai.calls
    ai.responses.append(httpx.Response(200, content=b"{"))
    assert ai.run([mid]).json()["code"] == "invalid_response"
    assert ai.get("usage").json()[0]["reserved"] > 0


def test_route_fallback_both_permissions(ai):
    a, b = ai.setup(), ai.setup("gemini")
    assert ai.route(a, fallback_model=b).status_code == 400
    assert ai.route(a, fallback_model=b, allow_fallback=True).status_code == 200
    ai.responses.extend([429] * 8 + [gemini()])
    assert ai.run([a]).json()["code"] == "http_429"
    assert all(r.url.host == "api.openai.com" for r in ai.calls)
    assert ai.run([a, b]).json()["provider"] == "gemini"
    assert ai.post("routes", task="P02", primary_model=b).status_code == 200
    ai.responses.append(gemini())
    assert (
        ai.post("generate", task="P02", prompt="hi", approved_models=[b]).json()[
            "provider"
        ]
        == "gemini"
    )


def test_limits(ai):
    a = ai.setup(budget=0)
    ai.route(a)
    assert ai.run([a]).json()["code"] == "budget"
    assert not ai.calls
    assert ai.setup(rpm=1) == a
    ai.responses.append(openai())
    assert ai.run([a]).status_code == 200
    assert ai.run([a]).status_code == 429
    assert len(ai.calls) == 1


def test_atomic_budget(ai):
    mid = ai.setup(budget="0.0021")
    req = Request(task="P01", prompt="hi", approved_models=[mid])

    def attempt(_):
        try:
            reserve(req, mid)
            return "ok"
        except Fault as e:
            return e.code

    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(attempt, range(4)))
    assert results.count("ok") == 1 and results.count("budget") == 3


def test_mock_isolated(ai):
    m = ai.setup("mock", budget=0)
    ai.route(m)
    assert ai.run([], output_schema={"type": "object"}).json()["data"] == {
        "simulation": True
    }
    assert ai.get("usage").json()[0]["cost_microusd"] == 0
    assert not ai.calls and not ai.vault.keys


def test_windows_vault_roundtrip():
    import win32cred
    from backend.app.ai.vault import WindowsVault

    target = "AIStoryFactory/test/" + uuid4().hex
    dummy = secrets.token_hex(16)
    vault = WindowsVault()
    vault.put(target, dummy)
    try:
        assert vault.get(target) == dummy
    finally:
        win32cred.CredDelete(target, win32cred.CRED_TYPE_GENERIC, 0)


def test_interrupt_reconciliation(ai):
    mid = ai.setup()
    attempt, _ = reserve(Request(task="P01", prompt="try", approved_models=[mid]), mid)

    def close():
        return ai.post("usage/reconcile", attempt_id=attempt, cost_usd="0.000023")

    assert close().status_code == 409
    recover_pending()
    assert ai.get("usage").json()[0]["reserved"] > 0
    assert close().status_code == 200
    assert close().status_code == 409
    assert ai.get("providers").json()["providers"][0]["spent"] == 23


def test_quota_no_retry(ai):
    a, b = ai.setup(), ai.setup("gemini")
    ai.route(a, fallback_model=b, allow_fallback=True)
    ai.responses.append(
        httpx.Response(429, json={"error": {"code": "insufficient_quota"}})
    )
    assert ai.run([a, b]).json()["code"] == "quota"
    assert len(ai.calls) == 1
