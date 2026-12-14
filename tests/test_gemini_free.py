"""Offline only. Every request is handled by a synthetic httpx.MockTransport."""
import json
import sqlite3
import time
from dataclasses import replace

import httpx
import pytest

from backend.app.ai.contracts import Fault
from backend.app.ai.gemini_free import (
    FreeVerification, GeminiFreeExecution, GeminiFreeProvider, GeminiQuota,
)
from backend.app.story.schemas import Hooks


MODEL = "gemini-mock"
KEY = "AQ.synthetic-mock-header"


class FakeVault:
    def get(self, ref):
        assert ref == "test-ref"
        return KEY


@pytest.fixture
def setup(tmp_path):
    calls = []
    response = dict(
        usageMetadata=dict(promptTokenCount=23, totalTokenCount=56, thoughtsTokenCount=10),
        candidates=[dict(finishReason="STOP", content=dict(parts=[dict(text=json.dumps(
            dict(hooks=[dict(text="thử", question="?", outline_reference=1)] * 3)
        ))]))],
    )

    def handler(req):
        assert req.url.host == "generativelanguage.googleapis.com"
        assert req.headers["x-goog-api-key"] == KEY
        assert KEY not in str(req.url) and KEY.encode() not in req.content
        calls.append(req.method)
        if req.method == "GET":
            return httpx.Response(200, json=dict(models=[
                dict(name="models/"+name, supportedGenerationMethods=["generateContent"])
                for name in [MODEL, "gemini-unverified"]
            ]))
        assert json.loads(req.content)["generationConfig"]["responseJsonSchema"]["type"] == "object"
        return httpx.Response(response.get("status", 200), json=response, headers={"Retry-After":"500"})

    ver = FreeVerification("test", MODEL, "AI_STUDIO", time.time()+1000, "test-ref", True, True, True)
    quota = GeminiQuota(tmp_path/"quota.db", "test", MODEL, 10, 100000, 15)
    provider = GeminiFreeProvider(vault=FakeVault(), ref="test-ref", verification=ver,
                                  quota=quota, transport=httpx.MockTransport(handler))
    execution = GeminiFreeExecution(provider=provider, story_id="story", model=MODEL,
                                    duration=30, request_cap=2)
    return execution, calls, response


@pytest.mark.parametrize("changes", [
    dict(project=""), dict(project="wrong"), dict(model="gemini-unverified"),
    dict(evidence=""), dict(expires_at=0), dict(expires_at=float("inf")),
    dict(credential_ref="other"), dict(free_confirmed=False),
    dict(billing_disabled=False), dict(owner_approved=False),
])
def test_fail_closed_before_discovery(setup, changes):
    ex, calls, _ = setup
    ex.provider.verification = replace(ex.provider.verification, **changes)
    with pytest.raises(Fault):
        ex.run("P05", "MOCK", Hooks)
    assert not calls


def test_mock_free_and_cap(setup):
    ex, calls, _ = setup
    ex.request_cap = 1
    assert ex.provider.models() == [MODEL]
    value, meta = ex.run("P05", "MOCK", Hooks)
    assert len(value.hooks) == 3 and meta["mode"] == "MOCK" and meta["simulation"]
    assert meta["input_tokens"] == 23 and meta["output_tokens"] == 33
    with pytest.raises(Fault) as err:
        ex.run("P05", "MOCK", Hooks)
    assert err.value.code == "request_cap" and calls == ["GET", "POST"]
    with sqlite3.connect(ex.provider.quota.path) as db:
        assert db.execute("SELECT thinking FROM gemini_free_usage WHERE stage='P05'").fetchone() == (10,)
    assert KEY.encode() not in ex.provider.quota.path.read_bytes()


@pytest.mark.parametrize("status,code", [
    (401,"invalid_key"), (404,"model_unavailable"), (403,"request_denied"),
    (429,"http_429"), (503,"http_503"),
])
def test_mock_errors(setup, status, code):
    ex, calls, response = setup
    response.update(status=status)
    with pytest.raises(Fault) as err:
        ex.run("P05", "MOCK", Hooks)
    assert err.value.code == code
    if status == 429:
        assert err.value.delay >= 500
        with pytest.raises(Fault) as wait:
            ex.provider.models()
        assert wait.value.code == "quota" and wait.value.delay >= 499
    assert calls == ["GET", "POST"]


@pytest.mark.parametrize("reason,code", [
    ("MAX_TOKENS","incomplete"), ("SAFETY","safety"), ("STOP","schema"),
])
def test_bad_reply(setup, reason, code):
    ex, calls, response = setup
    response["candidates"][0].update(finishReason=reason, content=dict(parts=[dict(text="{")]))
    with pytest.raises(Fault) as err:
        ex.run("P05", "MOCK", Hooks)
    assert err.value.code == code and calls == ["GET", "POST"]


def test_quota_across_restart_and_models(tmp_path):
    def quota(model=MODEL):
        return GeminiQuota(tmp_path/"test.db","project",model,2,2000,2)
    quota().reserve(1999)
    assert quota().snapshot()["reserved_requests"] == 1
    assert quota().snapshot()["remaining_tpm"] == 1
    with pytest.raises(Fault) as exc:
        quota().reserve(2)
    assert exc.value.code == "quota" and exc.value.delay == 60
    quota().reserve(1)
    with pytest.raises(Fault) as exc:
        quota().reserve(1)
    assert exc.value.delay >= 86399 and quota("another").snapshot()["remaining_rpd"] == 2


def test_cancel_and_unlisted_model(setup):
    ex, calls, _ = setup
    ex.provider.cancelled = lambda: True
    with pytest.raises(Fault) as err:
        ex.run("P05", "MOCK", Hooks)
    assert err.value.code == "cancelled" and not calls
    ex.provider.cancelled = lambda: False
    ex.model = "gemini-missing"
    ex.provider.verification = replace(ex.provider.verification, model=ex.model)
    ex.provider.quota.model = ex.model
    with pytest.raises(Fault) as err:
        ex.run("P05", "MOCK", Hooks)
    assert err.value.code == "model_unavailable" and calls == ["GET"]


def test_daily_exhaustion(setup):
    ex, calls, response = setup
    response.update(status=429, error=dict(details=[dict(violations=[dict(quotaId="MockPerDay")])]))
    with pytest.raises(Fault) as err:
        ex.run("P05", "MOCK", Hooks)
    assert err.value.code == "quota" and err.value.delay >= 3600
    assert ex.provider.quota.snapshot()["cooldown_until"] > time.time()
    assert calls == ["GET", "POST"]


def test_discovery_and_drafting_share_story_cap(setup):
    ex, calls, _ = setup
    ex.request_cap = 1
    with pytest.raises(Fault) as err:
        ex.run("P05", "MOCK", Hooks)
    assert err.value.code == "request_cap" and calls == ["GET"]
