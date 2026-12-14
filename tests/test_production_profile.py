"""MOCK vault and transport. No cloud account, provider or user database."""
import json
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app import script_api
from backend.app.ai import free_profile as profile
from backend.app.ai.contracts import Fault
from backend.app.story import local
from backend.app.db import transaction
from test_story_live import fixtures, wire_value
from backend.app.story.schemas import OUTPUT

KEY = "synthetic-mock-only"
MODEL = "gemini-mock"
BASE = "http://127.0.0.1"


class Vault:
    def __init__(self):
        self.items = {}

    def put(self, ref, value):
        self.items[ref] = value

    def get(self, ref):
        return self.items[ref]

    def delete(self, ref):
        self.items.pop(ref)


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(profile, "vault", Vault())
    monkeypatch.setattr(profile, "path", tmp_path / "profile.json")
    monkeypatch.setattr(profile, "DATA", tmp_path)
    (tmp_path / "database").mkdir()
    monkeypatch.setattr(profile, "_cached", None)
    api = TestClient(script_api.app, base_url=BASE + "/api/v1/")
    csrf = api.get("session").json()["csrf"]
    api.headers.update({"Origin": BASE, "X-CSRF": csrf, "Idempotency-Key": uuid4().hex})
    return api


def config(**kw):
    return dict(dict(api_key=KEY, project="mock-project", model=MODEL, evidence="AI_STUDIO",
                     free_confirmed=True, owner_approved=True, billing_disabled=True,
                     rpm=100, rpd=100, tpm=1000000, request_cap=45), **kw)


def test_profile_protection(client):
    assert client.get("system/gemini").json()["status"] == "NOT_CONFIGURED"
    for bad in ({"free_confirmed":False}, {"billing_disabled":False}, {"owner_approved":False},
                {"project":""}, {"rpm":0}, {"unexpected":KEY}):
        response = client.post("system/gemini", json=config(**bad))
        assert response.status_code in (403,422) and KEY not in response.text
        assert not profile.vault.items
    ok = client.post("system/gemini", json=config())
    assert ok.json()["status"] == "FREE_TIER_VERIFIED"
    assert KEY not in ok.text and KEY not in profile.path.read_text()
    old = profile.read()
    assert client.post("system/gemini", json=config(api_key=None)).is_success
    assert old["id"] == profile.read()["id"]
    assert client.post("system/gemini", json=config(api_key=KEY+"2")).is_success
    with pytest.raises(Fault):
        profile.executor("s", dict(profile_id=old["id"], gemini_model=MODEL, duration=30))
    assert client.delete("system/gemini").json()["status"] == "NOT_CONFIGURED"
    assert not profile.vault.items


def test_account_blocked_before_any_network(client):
    result = client.post("scripts", json=dict(mode="HYBRID", genre="Trọng sinh",
                         genres=["Trọng sinh"], preset="GPT_GEMINI_FREE"))
    assert result.status_code == 403 and result.json()["code"] == "BLOCKED_ACCOUNT_AUTHORIZATION"


def test_manual_plan_and_mock_gemini(client):
    seed = local.create(uuid4().hex)
    data = fixtures(seed["story_id"])
    plan = {k:data[k] for k in ("P01","P02","P03","P04","P05")}
    assert client.post("system/plan", json={"plan":plan}).is_success
    assert client.post("system/plan", json={"plan":plan,"duration":60}).status_code == 422
    assert client.post("system/gemini", json=config()).is_success
    remote = profile.provider(profile.read())
    calls = []

    def handle(req):
        if req.method == "GET":
            return httpx.Response(200, json={"models":[dict(name="models/"+MODEL,
                                     supportedGenerationMethods=["generateContent"])]})
        stage = state["stage"]
        calls.append(stage)
        spec = OUTPUT[stage[:3]].model_json_schema()
        value = wire_value(data[stage], spec, spec.get("$defs", {}))
        return httpx.Response(200, json=dict(usageMetadata=dict(promptTokenCount=23,totalTokenCount=56),
            candidates=[dict(finishReason="STOP",content=dict(parts=[dict(text=json.dumps(value))]))]))

    remote.transport = httpx.MockTransport(handle)
    remote.simulation = True
    payload = dict(mode="HYBRID", genre="Trọng sinh", genres=["Trọng sinh"],
                   preset="GPT_MANUAL_GEMINI_FREE", manual_plan=plan)
    result = client.post("scripts", json=payload)
    assert result.is_success, result.text
    state = result.json()
    sid = state["story_id"]
    assert client.post("scripts", json=payload, headers={"Idempotency-Key":uuid4().hex}).status_code == 409
    for _ in range(60):
        if state["stage"] == "P09":
            break
        state = local.advance(sid, state["cursor"])
    assert len(calls) == 21 and calls[0] == "P06-01"
    assert state["stage"] == "P09"
    wait = local.advance(sid, state["cursor"])
    assert wait["queue_state"] == "WAITING_REVIEW"
    reviewed = client.post(f"scripts/{sid}/review", json=dict(cursor=wait["cursor"],review=data["P09"]))
    assert reviewed.json()["stage"] == "P11"
    state = local.advance(sid, reviewed.json()["cursor"])
    assert state["stage"] == "P12"
    assert local.advance(sid, state["cursor"])["stage"] == "WAITING_APPROVAL"
    assert client.get(f"scripts/{sid}/export").status_code == 409
    assert client.get(f"scripts/{sid}/report").json()["contract"]["genres"] == ["Trọng sinh"]
    assert client.get("scripts").json()[0]["qc_passed"]
    with transaction() as q:
        assert KEY not in q("SELECT config_snapshot FROM jobs WHERE story_id=?", sid).first()["config_snapshot"]

