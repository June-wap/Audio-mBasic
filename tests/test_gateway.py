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

    def delete(self, ref):
        self.keys.pop(ref, None)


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
    from backend.app.ai.vault import WindowsVault

    target = "AIStoryFactory/test/" + uuid4().hex
    dummy = secrets.token_hex(16)
    vault = WindowsVault()
    vault.put(target, dummy)
    try:
        assert vault.get(target) == dummy
    finally:
        vault.delete(target)
    vault.delete(target)
    with pytest.raises(Fault):
        vault.get(target)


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


def test_bill_above_reservation_and_limit(ai):
    mid = ai.setup(budget="0.003")
    ai.route(mid)
    response = openai()
    response["usage"] = {"input_tokens": 2100, "output_tokens": 600}
    ai.responses.append(response)
    data = ai.run([mid]).json()
    assert data["cost_microusd"] == 6000
    assert data["billing"]["budget_excess"] == 3000
    row = ai.get("usage").json()[0]
    assert row["reservation_excess"] == 6000 - row["initial_hold"] > 0
    assert (row["input_tokens"], row["output_tokens"], row["reserved"]) == (
        2100,
        600,
        0,
    )
    assert ai.run([mid]).json()["code"] == "budget_overrun"
    assert len(ai.calls) == 1
    ai.setup(budget="0.01")
    ai.responses.append(openai())
    assert ai.run([mid]).status_code == 200


def test_concurrent_overrun_no_lost_cost(ai, monkeypatch):
    from threading import Barrier

    mid = ai.setup(budget="0.005")
    ai.route(mid)
    barrier = Barrier(2)

    def respond(request):
        barrier.wait(timeout=5)
        response = openai()
        response["usage"] = {"input_tokens": 2000, "output_tokens": 0}
        return httpx.Response(200, json=response)

    monkeypatch.setattr(api.registry, "transport", httpx.MockTransport(respond))
    request = Request(task="P01", prompt="test", approved_models=[mid])
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(api.gateway.generate, [request, request]))
    assert sorted(x["billing"]["budget_excess"] for x in results) == [0, 3000]
    totals = ai.get("providers").json()["providers"][0]
    assert totals["spent"] == 8000 and totals["held"] == 0
    assert ai.run([mid]).json()["code"] == "budget_overrun"


def test_partial_overrun_and_unreconciled(ai):
    mid = ai.setup(budget="0.01")
    ai.route(mid)
    data = openai("[]")
    data["usage"] = {"input_tokens": 1500, "output_tokens": 200}
    ai.responses.extend([data, httpx.ReadTimeout("offline")])
    assert ai.run([mid], output_schema={"type": "object"}).json()["code"] == "schema"
    assert ai.get("usage").json()[0]["reservation_excess"] > 0
    assert ai.run([mid]).status_code == 504
    before = ai.get("providers").json()["providers"][0]
    assert (
        before["unresolved"] == 1
        and before["uncertain"] > 0
        and before["charged"] == 3600
    )
    attempt = ai.get("usage").json()[0]["attempt_id"]
    result = ai.post("usage/reconcile", attempt_id=attempt, cost_usd="0.008").json()
    assert result["billing"]["budget_excess"] == 1600
    assert result["billing"]["balance"]["unresolved"] == 0
    assert ai.run([mid]).json()["code"] == "budget_overrun"


def page(names, token=None):
    return {
        "models": [
            {"name": "models/" + n, "supportedGenerationMethods": ["generateContent"]}
            for n in names
        ],
        "nextPageToken": token,
    }


def test_pagination(ai):
    ai.setup("gemini")
    first = page(["a", "b"], "p +/=")
    first["models"].append(
        {"name": "models/other", "supportedGenerationMethods": ["embedContent"]}
    )
    ai.responses.extend([first, page(["a", "c"], "second"), page(["b", "d"])])
    result = ai.post("providers/test", provider="gemini", approved=True)
    assert result.json()["models"] == ["a", "b", "c", "d"]
    assert [r.url.params.get("pageToken") for r in ai.calls] == [
        None,
        "p +/=",
        "second",
    ]


@pytest.mark.parametrize(
    "tokens,code", [(["x", "y", "x"], "pagination"), (list("abcdefghij"), "page_limit")]
)
def test_bound_pagination(ai, tokens, code):
    ai.setup("gemini")
    ai.responses.extend(page([], x) for x in tokens)
    assert (
        ai.post("providers/test", provider="gemini", approved=True).json()["code"]
        == code
    )
    assert len(ai.calls) == len(tokens)


def test_mock_fixtures(ai):
    from backend.app.ai.fixtures import Fixtures
    from backend.app.ai.providers import MockProvider

    fixtures = Fixtures()
    mock = MockProvider(fixtures)
    schema = {
        "type": "object",
        "properties": {"ideas": {"type": "array", "items": {"type": "object"}}},
        "required": ["ideas"],
        "additionalProperties": False,
    }
    primary = Request(task="P01", prompt="mock", output_schema=schema)
    assert len(json.loads(mock.generate("test", primary).text)["ideas"]) == 3
    fixtures.register("P02", schema, {"ideas": []})
    assert json.loads(
        mock.generate("test", primary.model_copy(update={"task": "P02"})).text
    ) == {"ideas": []}
    assert json.loads(
        mock.generate(
            "test", primary.model_copy(update={"output_schema": {"type": "object"}})
        ).text
    ) == {"simulation": True}
    mid = ai.setup("mock")
    ai.route(mid)
    assert len(ai.run([], output_schema=schema).json()["data"]["ideas"]) == 3
    assert not ai.calls


@pytest.mark.parametrize(
    "scenario,error",
    [
        ("schema_error", "schema"),
        ("timeout", "timeout"),
        ("rate_limit", "http_429"),
        ("incomplete", "incomplete"),
    ],
)
def test_mock_scenarios(ai, scenario, error):
    mid = ai.setup("mock")
    ai.route(mid)
    assert (
        ai.run([], mock_scenario=scenario, single_attempt=True).json()["code"] == error
    )
    assert not ai.calls and not ai.delays
    assert ai.get("providers").json()["providers"][0]["unresolved"] == 0
    assert ai.get("usage").json()[0]["cost_microusd"] == 0


def test_single_smoke_no_fallback(ai):
    a, b = ai.setup(), ai.setup("gemini")
    ai.route(a, allow_fallback=True, fallback_model=b)
    ai.responses.append(429)
    assert (
        ai.run([a, b], single_attempt=True, max_tokens=64).json()["code"] == "http_429"
    )
    assert len(ai.calls) == 1 and not ai.delays
    assert json.loads(ai.calls[0].content)["max_output_tokens"] == 64
    assert ai.run([a], mock_scenario="timeout").status_code == 409


def test_replace_disable_delete(ai, caplog):
    mid = ai.setup()
    ai.route(mid)
    replacement = secrets.token_hex(24)
    assert ai.post(
        "providers", kind="openai", api_key=replacement, budget=1, enabled=True
    ).is_success
    ai.responses.append(openai())
    assert ai.run([mid]).is_success
    assert ai.calls[-1].headers["Authorization"] == "Bearer " + replacement
    assert ai.post("providers", kind="openai", enabled=False).is_success
    assert ai.run([mid]).json()["code"] == "disabled"
    assert ai.post("providers/delete-key", provider="openai").status_code == 403
    assert ai.post("providers/delete-key", provider="openai", approved=True).is_success
    assert not ai.vault.keys
    snapshot = ai.get("providers")
    assert not snapshot.json()["providers"][0]["has_key"]
    assert ai.post("providers", kind="openai", enabled=True).status_code == 400
    assert (
        ai.post("providers/test", provider="openai", approved=True).status_code == 409
    )
    assert ai.run([mid]).json()["code"] == "disabled" and len(ai.calls) == 1
    assert replacement not in caplog.text + snapshot.text + ai.get("usage").text


def test_delete_busy_and_vault_failure(ai, monkeypatch):
    ai.setup()

    def remove():
        return ai.post("providers/delete-key", provider="openai", approved=True)

    with api.registry.adapter("openai"):
        assert remove().json()["code"] == "busy"

    def fail(ref):
        raise Fault("vault", "Không thể xóa.", 503)

    monkeypatch.setattr(ai.vault, "delete", fail)
    assert remove().status_code == 503
    assert not ai.get("providers").json()["providers"][0]["enabled"]
