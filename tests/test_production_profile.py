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

KEY = "AQ.synthetic-mock-only"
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
    assert client.post("scripts", json=payload).status_code == 409
    expiry = profile.read()["expires_at"]
    assert client.post("scripts", json=dict(payload, approved_profile_expiry=expiry - 1)).status_code == 409
    payload["approved_profile_expiry"] = expiry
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


def test_tampered_profile_cannot_retarget_vault(client):
    assert client.post("system/gemini", json=config()).is_success
    original = profile.path.read_text()
    for change in ({"credential_ref":"unrelated"}, {"request_cap":499}, {"project":"other"}):
        profile.path.write_text(json.dumps(dict(json.loads(original), **change)))
        assert client.get("system/gemini").json()["status"] == "FREE_TIER_UNVERIFIED"
        assert client.delete("system/gemini").status_code == 409
        assert len(profile.vault.items) == 1


def test_duplicate_and_unanchored_evidence():
    from backend.app.story import evidence, gates, genre_rules
    contract = genre_rules.build_contract(["Linh dị/quy tắc"], [], 30)
    item = dict(chapter_id=1,type="logic",severity="high",evidence="cánh cửa biến mất",
                required_action="LD03 Đối chiếu quy luật")
    assert evidence.rule_id(item, contract) == "LD03"
    assert evidence.distinct([item, dict(item,severity="medium")], contract) == [item]
    assert len(evidence.distinct([item, dict(item,chapter_id=2)], contract)) == 2
    seed = local.create(uuid4().hex)
    data = {k:OUTPUT[k[:3]].model_validate(v) for k,v in fixtures(seed["story_id"]).items()}
    issues, blocked = gates.chapter(data, "01", dict(passed=True,issues=[item]), contract)
    assert blocked and any(f.get("unverified") for f in issues)


def test_same_story_inflight(monkeypatch):
    def entered(sid, cursor, owner):
        with pytest.raises(Fault) as busy:
            local.advance(sid, cursor)
        assert busy.value.code == "busy"
        return "MOCK"
    monkeypatch.setattr(local, "_advance", entered)
    assert local.advance("mock-id", "cursor") == "MOCK"
    assert local.advance("mock-id", "cursor") == "MOCK"


def test_legacy_cookie_does_not_replace_script_session(client):
    client.cookies.set("asf", "legacy-session")
    assert client.get("system/gemini").status_code == 200
    client.cookies.delete("asf_script_80")
    assert client.get("system/gemini").status_code == 401

def test_local_import_uses_plan_without_cloud_or_local_inference(client, monkeypatch):
    from pathlib import Path
    from backend.app.story import route
    def blocked(*args, **kwargs):
        pytest.fail("Imported planning must not call a provider")
    monkeypatch.setattr(local, "provider", blocked)
    monkeypatch.setattr(route, "gemini_executor", blocked)
    plan = json.loads(Path("docs/benchmarks/hybrid_manual_30m_plan.json").read_text(encoding="utf8"))
    result = client.post("scripts", json=dict(mode="LOCAL", genre="Linh dị/quy tắc",
                                              genres=["Linh dị/quy tắc"], manual_plan=plan))
    assert result.is_success, result.text
    state = result.json()
    sid = state["story_id"]
    for _ in range(7):
        step = client.post(f"scripts/{sid}/advance", json={"cursor": state["cursor"]})
        assert step.is_success, step.text
        state = step.json()
    assert state["title"] == "Biên bản chuông thứ ba"
    assert state["stage"] == "P06-01" and state["mode"] == "LOCAL"


def test_local_status_formats_issues_with_writing_contract(client):
    from pathlib import Path
    plan = json.loads(Path("docs/benchmarks/hybrid_manual_30m_plan.json").read_text(encoding="utf8"))
    created = client.post("scripts", json=dict(mode="LOCAL", genre="Linh dị/quy tắc",
                                               genres=["Linh dị/quy tắc"], manual_plan=plan))
    assert created.is_success, created.text
    sid = created.json()["story_id"]
    with transaction(True) as q:
        report = dict(chapter=1, issues=[dict(
            chapter_id=1, type="logic", severity="high",
            evidence="loa gọi tên", required_action="U04 Kiểm tra quy luật"
        )], nonce="n1")
        q("INSERT OR REPLACE INTO quality_reports VALUES(?,?,?,?)", sid, 0, json.dumps(report), 1.0)
        q("INSERT OR REPLACE INTO quality_runs VALUES(?,?,?,0,?)", sid, 0, "NEEDS_REVIEW", 0)
        view = local.status(q, sid)
    assert len(view["issues"]) == 1
    assert view["issues"][0]["rule_id"] == "U04"
    assert view["issues"][0]["dependencies"] == [2, 3, 4, 5, 6, 7]
