"""MOCK only, never starts an Ollama workload."""
from types import SimpleNamespace

import httpx
import pytest

import benchmark_local_story as bench


@pytest.mark.parametrize("disabled,extra,count,loaded,ready", [
    (False, {}, 1, [], False),
    (1, {}, 1, [], False),
    (True, {"remote_host": "remote"}, 1, [], False),
    (True, {"digest": "wrong"}, 1, [], False),
    (True, {}, 2, [], False),
    (True, {}, 1, [{}], False),
    (True, {}, 1, [], True),
])
def test_mock_preflight(disabled, extra, count, loaded, ready):
    def handler(req):
        assert req.method == "GET" and req.url.host == "127.0.0.1"
        tag = {"name": bench.MODEL, "digest": bench.LOCAL_DIGESTS[bench.MODEL], **extra}
        return httpx.Response(200, json={
            "/api/status": {"cloud": {"disabled": disabled}},
            "/api/tags": {"models": [tag] * count},
            "/api/ps": {"models": loaded},
        }[req.url.path])

    with httpx.Client(base_url=bench.SERVER, transport=httpx.MockTransport(handler)) as client:
        report = bench.preflight(client)
    assert (report["status"] == "PREFLIGHT_OK") == ready


def test_mock_no_auto_approval():
    state = dict(story_id="one", mode="LOCAL", simulation=False, model=bench.MODEL, cursor="cursor", stage="P12")
    calls = []

    def advance(sid, cursor):
        calls.append((sid, cursor))
        return dict(state, stage="WAITING_APPROVAL")

    assert bench.drive(SimpleNamespace(advance=advance), state)["stage"] == "WAITING_APPROVAL"
    assert calls == [("one", "cursor")]


def test_mock_unknown_tokens_not_zero():
    attempt = dict(task="P10-01", status="length", elapsed_ms=500, retry_index=0, input_tokens=5, output_tokens=10)
    rows = [attempt, dict(attempt, retry_index=1, status="ok")]
    result = bench.metrics(rows)
    assert result["output_tokens_per_attempt_second"] == 20
    assert result["retries"] == result["rewrites"] == 1
    assert bench.metrics([dict(attempt, output_tokens=None)])["output_tokens"] is None
