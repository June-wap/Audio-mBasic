"""Tests for AccountUsageLedger and AccountExecution (StoryExecution-compatible ACCOUNT_MODE)."""

from __future__ import annotations

import json
import time

import httpx
import pytest

from backend.app.ai.account_execution import AccountExecution, AccountUsageLedger
from backend.app.ai.contracts import Fault
from backend.app.ai.oauth_openai import (
    OPENAI_API_RESOURCE,
    OPENAI_SIWC_SCOPE,
    ChatGPTOAuthProvider,
    OpenAIOAuthManager,
    QuotaExhaustedError,
)
from backend.app.story.live_execution import wire
from backend.app.story.schemas import Ideas


class _MemVault:
    def __init__(self) -> None:
        self.store: dict[str, str] = {}

    def put(self, key: str, value: str) -> None:
        self.store[key] = value

    def get(self, key: str) -> str:
        if key not in self.store:
            raise KeyError(key)
        return self.store[key]

    def delete(self, key: str) -> None:
        self.store.pop(key, None)


def _valid_p01_payload() -> dict:
    return {
        "ideas": [
            {
                "id": f"idea-{i}",
                "title": f"Ý tưởng {i}",
                "hook": "Trang cuối cùng bị xé mất.",
                "premise": "Một thủ thư phát hiện cuốn sách viết về chính ngày mai của mình.",
                "protagonist_goal": "Tìm lại trang sách bị mất.",
                "antagonist_motive": "Che giấu bí mật quá khứ.",
                "central_conflict": "Thời gian đếm ngược trước nửa đêm.",
                "stakes": "Ký ức của cả thành phố sẽ biến mất.",
                "twist": "Người giữ thư viện chính là tác giả.",
                "ending": "Mở ra hành trình mới",
                "distinctive_element": "Thư viện đảo ngược thời gian",
            }
            for i in range(1, 4)
        ]
    }


def _make_oauth_provider(handler, *, scope: str = OPENAI_SIWC_SCOPE, expired: bool = False) -> ChatGPTOAuthProvider:
    vault = _MemVault()
    transport = httpx.MockTransport(handler)
    oauth = OpenAIOAuthManager(vault=vault, transport=transport)
    oauth._save_record(
        {
            "id_token": "MOCK",
            "access_token": "mock-access-token",
            "refresh_token": "" if expired else "mock-refresh-token",
            "expires_at": time.time() - 10 if expired else time.time() + 3600,
            "scope": scope,
            "id_token_verified": True,
        }
    )
    return ChatGPTOAuthProvider(oauth, transport=transport)


def _sse_completed(payload_obj: dict, *, in_tok: int = 120, out_tok: int = 80) -> str:
    text = json.dumps(payload_obj, ensure_ascii=False)
    return (
        f'event: response.output_text.delta\ndata: {json.dumps({"type": "response.output_text.delta", "delta": text})}\n\n'
        f'event: response.completed\ndata: {json.dumps({"type": "response.completed", "response": {"status": "completed", "output": [{"type": "message", "status": "completed", "content": [{"type": "output_text", "text": text}]}], "usage": {"input_tokens": in_tok, "output_tokens": out_tok}}})}\n\n'
    )


def test_account_execution_structured_json_sse_and_ledger(tmp_path):
    db_path = tmp_path / "account_ledger.db"
    ledger = AccountUsageLedger(db_path)

    def handler(req: httpx.Request) -> httpx.Response:
        assert str(req.url) == f"{OPENAI_API_RESOURCE}/responses"
        body = json.loads(req.content)
        assert body["stream"] is True
        assert body["store"] is False
        assert body["text"]["format"]["type"] == "json_schema"
        assert body["text"]["format"]["strict"] is True
        spec = Ideas.model_json_schema()
        assert body["text"]["format"]["schema"] == wire(spec, spec.get("$defs", {}))
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, text=_sse_completed(_valid_p01_payload()))

    provider = _make_oauth_provider(handler)
    exe = AccountExecution(provider, model="gpt-5.3", story_id="story-1", duration=30, request_cap=5, ledger=ledger)
    value, usage = exe.run("P01", "Tạo 3 ý tưởng truyện.", Ideas, ())

    assert len(value.ideas) == 3
    assert usage["provider"] == "openai_account"
    assert usage["model"] == "gpt-5.3"
    assert usage["mode"] == "ACCOUNT"
    assert usage["simulation"] is False
    assert usage["cost_microusd"] == 0
    assert usage["input_tokens"] == 120
    assert usage["output_tokens"] == 80
    assert len(exe.attempts) == 1
    assert exe.attempts[0][5] == "stop"
    assert exe.state == "CONNECTED"

    summary = ledger.summary("story-1")
    assert summary["total_requests"] == 1
    assert summary["ok_requests"] == 1
    assert summary["cost_microusd"] == 0
    assert summary["state"] == "CONNECTED"
    ledger.close()


def test_account_execution_truncation_detection_and_retry(tmp_path):
    ledger = AccountUsageLedger(tmp_path / "trunc.db")
    calls = {"n": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        body = json.loads(req.content)
        if calls["n"] == 1:
            assert body["max_output_tokens"] == 4096
            sse_incomplete = (
                'event: response.output_text.delta\n'
                'data: {"type":"response.output_text.delta","delta":"{\\"ideas\\":[{\\"id\\":\\"1\\""}\n\n'
                'event: response.incomplete\n'
                'data: {"type":"response.incomplete","response":{"status":"incomplete","output":[],"usage":{"input_tokens":50,"output_tokens":4096}}}\n\n'
            )
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, text=sse_incomplete)
        assert body["max_output_tokens"] == 8192
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, text=_sse_completed(_valid_p01_payload()))

    provider = _make_oauth_provider(handler)
    exe = AccountExecution(provider, story_id="story-trunc", duration=30, request_cap=5, ledger=ledger)
    value, usage = exe.run("P01", "Tạo 3 ý tưởng.", Ideas, ())
    assert len(value.ideas) == 3
    assert calls["n"] == 2
    assert len(exe.attempts) == 2
    assert exe.attempts[0][5] == "length"
    assert exe.attempts[1][5] == "stop"
    assert usage["cost_microusd"] == 0
    ledger.close()


def test_account_execution_schema_validation_rejects_invalid_json(tmp_path):
    ledger = AccountUsageLedger(tmp_path / "schema.db")

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            text=_sse_completed({"ideas": [{"id": "only-one"}]}),
        )

    provider = _make_oauth_provider(handler)
    exe = AccountExecution(provider, story_id="story-schema", duration=30, ledger=ledger)
    with pytest.raises(Fault) as exc:
        exe.run("P01", "Tạo 3 ý tưởng.", Ideas, ())
    assert exc.value.code == "schema"
    assert ledger.summary("story-schema")["ok_requests"] == 0
    ledger.close()


def test_account_execution_quota_states_and_recovery(tmp_path):
    ledger = AccountUsageLedger(tmp_path / "quota.db")
    calls = {"n": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"retry-after": "30"}, json={"error": {"code": "quota_exceeded"}})
        if calls["n"] == 2:
            return httpx.Response(429, headers={"retry-after": "15"}, json={"error": "rate_limit_exceeded"})
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, text=_sse_completed(_valid_p01_payload()))

    provider = _make_oauth_provider(handler)
    exe = AccountExecution(provider, story_id="story-q", duration=30, ledger=ledger)

    # 1. Hit WAITING_QUOTA
    with pytest.raises(QuotaExhaustedError) as exc1:
        exe.run("P01", "Prompt", Ideas, ())
    assert exc1.value.account_state == "WAITING_QUOTA"
    assert exe.state == "WAITING_QUOTA"
    assert ledger.get_state("story-q")["state"] == "WAITING_QUOTA"

    # Immediate retry blocked by ledger cooldown without hitting network
    with pytest.raises(QuotaExhaustedError) as exc_blocked:
        exe.run("P01", "Prompt", Ideas, ())
    assert exc_blocked.value.account_state == "WAITING_QUOTA"
    assert calls["n"] == 1

    # 2. Simulate cooldown expiry -> RATE_LIMITED on next call
    provider.clear_cooldown()
    ledger.set_state("story-q", "WAITING_QUOTA", retry_after=0)
    with pytest.raises(QuotaExhaustedError) as exc2:
        exe.run("P01", "Prompt", Ideas, ())
    assert exc2.value.account_state == "RATE_LIMITED"
    assert exe.state == "RATE_LIMITED"
    assert ledger.get_state("story-q")["state"] == "RATE_LIMITED"

    # 3. Cooldown expires -> enters RECOVERY during run -> succeeds -> CONNECTED
    provider.clear_cooldown()
    ledger.set_state("story-q", "RATE_LIMITED", retry_after=0)
    seen_states: list[str] = []
    orig_set_state = ledger.set_state

    def spy_set_state(story_id, state, **kwargs):
        seen_states.append(state)
        return orig_set_state(story_id, state, **kwargs)

    ledger.set_state = spy_set_state
    value, usage = exe.run("P01", "Prompt", Ideas, ())
    assert len(value.ideas) == 3
    assert seen_states == ["RECOVERY", "CONNECTED"]
    assert exe.state == "CONNECTED"
    assert usage["cost_microusd"] == 0
    ledger.close()


def test_account_execution_session_expired_and_revoked_states(tmp_path):
    ledger = AccountUsageLedger(tmp_path / "auth_states.db")

    # SESSION_EXPIRED (expired token without refresh_token)
    provider_exp = _make_oauth_provider(lambda req: httpx.Response(200), expired=True)
    exe_exp = AccountExecution(provider_exp, story_id="story-exp", duration=30, ledger=ledger)
    with pytest.raises(Fault) as exc_exp:
        exe_exp.run("P01", "Prompt", Ideas, ())
    assert exc_exp.value.code == "oauth_expired"
    assert exe_exp.state == "SESSION_EXPIRED"
    assert ledger.get_state("story-exp")["state"] == "SESSION_EXPIRED"

    # REVOKED (403 consent_revoked / missing scope)
    provider_rev = _make_oauth_provider(
        lambda req: httpx.Response(403, json={"error": "consent_revoked"}),
    )
    exe_rev = AccountExecution(provider_rev, story_id="story-rev", duration=30, ledger=ledger)
    with pytest.raises(Fault) as exc_rev:
        exe_rev.run("P01", "Prompt", Ideas, ())
    assert exc_rev.value.code == "oauth_consent_revoked"
    assert exe_rev.state == "REVOKED"
    assert ledger.get_state("story-rev")["state"] == "REVOKED"
    ledger.close()


def test_account_execution_request_cap_and_zero_surprise_billing(tmp_path):
    ledger = AccountUsageLedger(tmp_path / "cap.db")

    class _FakePaidProvider:
        kind = "openai"
        mode = "API_MODE"

    with pytest.raises(Fault) as exc_paid:
        AccountExecution(_FakePaidProvider(), story_id="story-paid", ledger=ledger)
    assert exc_paid.value.code == "paid_fallback_forbidden"

    provider = _make_oauth_provider(
        lambda req: httpx.Response(200, headers={"content-type": "text/event-stream"}, text=_sse_completed(_valid_p01_payload()))
    )
    exe = AccountExecution(provider, story_id="story-cap", duration=30, request_cap=1, ledger=ledger)
    exe.run("P01", "Prompt", Ideas, ())
    with pytest.raises(Fault) as exc_cap:
        exe.run("P01", "Prompt", Ideas, ())
    assert exc_cap.value.code == "account_request_cap"
    assert exc_cap.value.status == 429
    ledger.close()
