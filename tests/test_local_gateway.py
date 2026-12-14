"""Offline gateway acceptance with an explicit MOCK Ollama transport."""
import json
import httpx
import pytest

from backend.app.ai.contracts import Fault, Model, Provider, Route, Request
from backend.app.ai.gateway import Gateway
from backend.app.ai.providers import discover
from backend.app.ai.registry import Registry
from backend.app.db import transaction
from test_local_llm import verified_transport


def test_registry_local_no_secret_no_fallback():
    calls = []

    def handler(req):
        assert req.url.host == "127.0.0.1"
        calls.append(req.url.path)
        assert json.loads(req.content)["model"] == "gemma3:4b"
        return httpx.Response(200, json={
            "choices": [{"message": {"content": "MOCK"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 7, "completion_tokens": 3}})

    registry = Registry(transport=verified_transport(handler))
    registry.configure(Provider(kind="local_llm", enabled=True))
    with registry.adapter("local_llm") as adapter:
        assert "gemma3:4b" in discover(adapter)
    mid = registry.add_model(Model(provider="local_llm", name="gemma3:4b", input_price=0, output_price=0))
    registry.route(Route(task="P01", primary_model=mid, execution_mode="LOCAL"))
    gateway = Gateway(registry)
    req = Request(task="P01", prompt="MOCK")
    result = gateway.generate(req)
    assert result["connection_mode"] == "LOCAL" and result["data_mode"] == "LIVE"
    assert not result["simulation"] and result["cost_microusd"] == 0
    registry.configure(Provider(kind="openai"))
    paid = registry.add_model(Model(provider="openai", name="fixture", input_price=1, output_price=1))
    with pytest.raises(Fault, match="fallback"):
        registry.route(Route(task="P01", primary_model=mid, fallback_model=paid,
                             allow_fallback=True, allow_paid_fallback=True))
    with transaction(True) as q:
        q("UPDATE routes SET fallback_model=? WHERE task='P01'", paid)
    with pytest.raises(Fault) as failure:
        gateway.generate(req)
    assert failure.value.code == "paid_fallback_forbidden"
    assert calls == ["/v1/chat/completions"]


def test_cloud_blocked_in_story_preserves_checkpoint(monkeypatch):
    from backend.app.story import local
    from backend.app.ai.local_llm import LocalOpenAIProvider

    paths = []

    def handler(request):
        paths.append(request.url.path)
        return httpx.Response(200, json={"cloud": {"disabled": False}})

    monkeypatch.setattr(local, "provider", lambda: LocalOpenAIProvider(transport=httpx.MockTransport(handler)))
    state = local.create("mock-cloud-block")
    sid = state["story_id"]
    state = local.advance(sid, state["cursor"])
    with pytest.raises(Fault) as failure:
        local.advance(sid, state["cursor"])
    assert failure.value.code == "local_cloud" and paths == ["/api/status"]
    with transaction() as q:
        current = local.status(q, sid)
        assert current["stage"] == "P01" and current["version"] == 0
        assert current["cost"]["cost_microusd"] == 0
        assert q("SELECT elapsed_ms FROM usage WHERE story_id=?", sid).first()["elapsed_ms"] >= 0


def test_account_registry_oauth_and_quota_no_key_no_fallback(monkeypatch):
    from backend.app.ai.oauth_openai import OpenAIOAuthManager
    from test_gateway import MemoryVault, openai

    vault = MemoryVault()
    calls = []

    def handler(req):
        calls.append(req.url.path)
        if len(calls) == 1:
            return httpx.Response(200, json=openai("MOCK"))
        return httpx.Response(429)

    monkeypatch.setattr(OpenAIOAuthManager, "get_valid_access_token", lambda self, **kwargs: "MOCK")
    registry = Registry(vault=vault, transport=httpx.MockTransport(handler))
    registry.configure(Provider(kind="openai_account", enabled=True))
    mid = registry.add_model(Model(provider="openai_account", name="fixture", input_price=0, output_price=0))
    registry.route(Route(task="P01", primary_model=mid, execution_mode="ACCOUNT"))
    gateway = Gateway(registry)
    req = Request(task="P01", prompt="MOCK", approved_models=[mid])
    result = gateway.generate(req)
    assert result["connection_mode"] == "ACCOUNT" and not result["simulation"]
    assert result["cost_microusd"] == 0 and result["output_tokens"] == 7
    with pytest.raises(Fault) as exhausted:
        gateway.generate(req)
    assert exhausted.value.code == "account_quota_exhausted"
    registry.configure(Provider(kind="openai"))
    paid = registry.add_model(Model(provider="openai", name="fixture", input_price=1, output_price=1))
    with pytest.raises(Fault) as blocked:
        registry.route(Route(task="P01", primary_model=mid, fallback_model=paid,
                             allow_fallback=True, allow_paid_fallback=True))
    assert blocked.value.code == "paid_fallback_forbidden"
    with transaction(True) as q:
        q("UPDATE routes SET fallback_model=? WHERE task='P01'", paid)
    with pytest.raises(Fault) as blocked:
        gateway.generate(req)
    assert blocked.value.code == "paid_fallback_forbidden"
    assert calls == ["/v1/responses", "/v1/responses"]
    assert not vault.keys



def test_default_lease_survives_process_loss(tmp_path, monkeypatch):
    import os
    import subprocess
    import sys
    import time
    from backend.app.ai.local_llm import LocalOpenAIProvider
    from backend.app.core.gpu_coordinator import GPUUnloadError

    path = (tmp_path / "lease.sqlite").resolve()
    monkeypatch.setenv("ASF_GPU_LEASE_DB", str(path))
    child = """
import os
from backend.app.core.gpu_coordinator import get_gpu_coordinator
with get_gpu_coordinator().acquire("llm_local", lease_ttl_s=0.3):
    os._exit(17)
"""
    assert subprocess.run([sys.executable, "-c", child], env=os.environ, timeout=20).returncode == 17
    provider = LocalOpenAIProvider(transport=httpx.MockTransport(lambda req: httpx.Response(503)))
    coord = provider.gpu_coordinator
    assert coord.db_path == path
    time.sleep(.4)
    with pytest.raises(GPUUnloadError):
        with coord.acquire("llm_local"):
            pytest.fail()
    assert coord.status()["unload_verified"] is False
    coord.register_unload_hook("llm_local", lambda: True)
    with pytest.raises(GPUUnloadError):
        with coord.acquire("llm_local"):
            pytest.fail()
    coord.register_unload_hook("llm_local", lambda: True, verify_hook=lambda: True)
    with coord.acquire("llm_local") as lease:
        assert lease.verify() and coord.status()["recovered_count"] == 1
