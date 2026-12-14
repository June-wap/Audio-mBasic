"""Unit and contract tests for LocalOpenAIProvider (V1.2 Agent D / V12-006).

Covers loopback enforcement, JSON Schema structured outputs, timeout/OOM/model-unavailable/busy
fault classification, unload verification, recovery, and GPUCoordinator lease handoff with Agent C.
100% offline/deterministic (no network, no paid API, no model download required).
"""

from __future__ import annotations

import json
import threading
import sqlite3

import httpx
import pytest

from backend.app.ai.contracts import Fault, Request
from backend.app.ai.local_llm import LOCAL_DIGESTS, LocalOpenAIProvider, validate_loopback_url
from backend.app.core.gpu_coordinator import GPUBusyError, GPUCoordinator, GPUUnloadError
from backend.app.story.schemas import OUTPUT as STORY_OUTPUT_SCHEMAS


def verified_transport(handler):
    def wrapped(req):
        if req.url.path == "/api/status":
            return httpx.Response(200, json={"cloud": {"disabled": True}})
        if req.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [
                {"name": name, "digest": digest} for name, digest in LOCAL_DIGESTS.items()
            ]})
        return handler(req)
    return httpx.MockTransport(wrapped)


def test_loopback_enforcement_rejects_non_local_endpoints():
    assert validate_loopback_url("http://127.0.0.1:11434/v1/") == "http://127.0.0.1:11434/v1"
    assert validate_loopback_url("http://localhost:8080/v1") == "http://localhost:8080/v1"

    for bad_url in (
        "https://127.0.0.1:11434/v1",
        "https://api.openai.com/v1",
        "http://0.0.0.0:11434/v1",
        "http://192.168.1.10:11434/v1",
        "http://example.com:11434/v1",
    ):
        with pytest.raises(Fault) as exc:
            validate_loopback_url(bad_url)
        assert exc.value.code == "local_endpoint"
        assert exc.value.status == 400


def test_fault_classification_timeout_unavailable_oom_missing_and_busy():
    # 1. Timeout
    def timeout_handler(_req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    prov = LocalOpenAIProvider(transport=verified_transport(timeout_handler), timeout=2.0)
    with pytest.raises(Fault) as exc:
        prov.generate("qwen2.5:7b-instruct-q4_K_M", Request(task="P01", prompt="Hi", max_tokens=64))
    assert exc.value.code == "timeout"
    assert exc.value.status == 504

    # 2. Connection refused / runtime unavailable
    def connect_handler(_req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    prov_down = LocalOpenAIProvider(transport=httpx.MockTransport(connect_handler))
    with pytest.raises(Fault) as exc:
        prov_down.generate("qwen2.5:7b-instruct-q4_K_M", Request(task="P01", prompt="Hi", max_tokens=64))
    assert exc.value.code == "local_unavailable"
    assert exc.value.status == 503
    health = prov_down.health()
    assert health["ok"] is False
    assert health["error_code"] == "local_unavailable"

    # 3. Model unavailable (404)
    def missing_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": {"message": "model 'gemma3:4b' not found"}})

    prov_missing = LocalOpenAIProvider(transport=verified_transport(missing_handler))
    with pytest.raises(Fault) as exc:
        prov_missing.generate("gemma3:4b", Request(task="P01", prompt="Hi", max_tokens=64))
    assert exc.value.code == "model_unavailable"
    assert exc.value.status == 404

    # 4. OOM (500 with CUDA/memory message)
    def oom_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            500,
            json={"error": "model requires more system memory (9.4 GiB) than is available (3.1 GiB)"},
        )

    prov_oom = LocalOpenAIProvider(transport=verified_transport(oom_handler))
    with pytest.raises(Fault) as exc:
        prov_oom.generate("gemma3:4b", Request(task="P06", prompt="Hi", max_tokens=64))
    assert exc.value.code == "local_oom"
    assert exc.value.status == 507

    # 5. Server busy (503)
    def busy_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": "server busy loading model"})

    prov_busy = LocalOpenAIProvider(transport=verified_transport(busy_handler))
    with pytest.raises(Fault) as exc:
        prov_busy.generate("qwen2.5:7b-instruct-q4_K_M", Request(task="P06", prompt="Hi", max_tokens=64))
    assert exc.value.code == "local_busy"
    assert exc.value.status == 503
    assert exc.value.delay == 5

    # 6. Invalid JSON response
    def bad_json_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"not-json")

    prov_bad = LocalOpenAIProvider(transport=verified_transport(bad_json_handler))
    with pytest.raises(Fault) as exc:
        prov_bad.generate("qwen2.5:7b-instruct-q4_K_M", Request(task="P01", prompt="Hi", max_tokens=64))
    assert exc.value.code == "invalid_response"
    assert exc.value.status == 502


def test_json_schema_forwarding_and_unload_verify_and_recover():
    state = {"resident": True, "unloaded_calls": 0}
    captured_bodies: list[dict] = []

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": "qwen2.5:7b-instruct-q4_K_M"}]})
        if req.url.path == "/api/ps":
            models = (
                [{"name": "qwen2.5:7b-instruct-q4_K_M", "size_vram": 5100000000}]
                if state["resident"]
                else []
            )
            return httpx.Response(200, json={"models": models})
        if req.url.path == "/api/generate":
            body = json.loads(req.content)
            assert body["keep_alive"] == 0
            state["unloaded_calls"] += 1
            state["resident"] = False
            return httpx.Response(200, json={"done": True})
        if req.url.path == "/v1/chat/completions":
            body = json.loads(req.content)
            captured_bodies.append(body)
            sample = {
                "ordinal": 1,
                "text": "Đêm mưa trên bến cũ, Minh bật đèn pin soi dọc lối đi.",
                "summary": "Minh đến bến cũ trong đêm mưa.",
                "proposed_state_delta": {"minh": "đã đến bến cũ"},
                "thread_updates": ["mở đầu cuộc tìm kiếm"],
            }
            return httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": json.dumps(sample, ensure_ascii=False)}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 120, "completion_tokens": 85},
                },
            )
        return httpx.Response(404)

    prov = LocalOpenAIProvider(transport=verified_transport(handler), num_ctx=4096)
    schema = STORY_OUTPUT_SCHEMAS["P06"].model_json_schema()
    reply = prov.generate(
        "qwen2.5:7b-instruct-q4_K_M",
        Request(task="P06", prompt="Viết chương 1", max_tokens=512, output_schema=schema),
    )
    assert reply.complete is True
    assert captured_bodies[0]["options"] == {"num_ctx": 4096}
    assert captured_bodies[0]["response_format"]["type"] == "json_schema"
    validated = STORY_OUTPUT_SCHEMAS["P06"].model_validate_json(reply.text)
    assert validated.ordinal == 1

    rec = prov.recover()
    assert rec["recovered"] is True
    assert rec["unloaded"] is True
    assert state["unloaded_calls"] == 1
    assert rec["health"]["loaded_models"] == []


def test_gpu_coordinator_lease_and_automatic_unload_handoff():
    coord = GPUCoordinator()
    events: list[str] = []
    entered = threading.Event()
    release = threading.Event()

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/api/ps":
            models = [] if events else [{"name": "qwen2.5:7b-instruct-q4_K_M"}]
            return httpx.Response(200, json={"models": models})
        if req.url.path == "/v1/chat/completions":
            entered.set()
            release.wait(timeout=5.0)
            return httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 5, "completion_tokens": 2},
                },
            )
        if req.url.path == "/api/generate":
            payload = json.loads(req.content)
            events.append(f"unload:{payload['model']}:{payload['keep_alive']}")
            return httpx.Response(200, json={"done": True})
        return httpx.Response(404)

    prov = LocalOpenAIProvider(
        transport=verified_transport(handler),
        gpu_coordinator=coord,
    )

    result_box: list[str] = []

    def run_llm() -> None:
        rep = prov.generate("qwen2.5:7b-instruct-q4_K_M", Request(task="P01", prompt="Hi", max_tokens=32))
        result_box.append(rep.text)

    t = threading.Thread(target=run_llm)
    t.start()
    assert entered.wait(timeout=3.0)
    assert coord.active_slot == "llm_local"

    # While LLM holds the GPU lease, F5-TTS non-blocking acquire must be rejected.
    with pytest.raises(GPUBusyError):
        with coord.acquire("llm_local", blocking=False):
            pass

    release.set()
    t.join(timeout=5.0)
    assert result_box == ["ok"]
    assert coord.active_slot is None

    with sqlite3.connect(coord.db_path) as conn:
        conn.execute("UPDATE gpu_leases SET unload_verified=0")
    with coord.acquire("llm_local"):
        assert events == ["unload:qwen2.5:7b-instruct-q4_K_M:0"]
        assert coord.active_slot == "llm_local"


def test_local_mode_blocks_ollama_cloud_models():
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/v1/models":
            return httpx.Response(
                200,
                json={"data": [{"id": "gemma3:4b"}, {"id": "glm-5.3-flash:cloud"}]},
            )
        return httpx.Response(404)

    prov = LocalOpenAIProvider(transport=verified_transport(handler))
    assert prov.models() == list(LOCAL_DIGESTS)
    with pytest.raises(Fault) as exc:
        prov.generate("glm-5.3-flash:cloud", Request(task="P01", prompt="Hi", max_tokens=32))
    assert exc.value.code == "cloud_model_forbidden"
    assert exc.value.status == 403


@pytest.mark.parametrize("disabled", [False, None, 1, "true"])
def test_cloud_proof_required_before_prompt_or_unload(disabled):
    def handler(req):
        assert req.url.path == "/api/status"
        return httpx.Response(200, json={"cloud": {"disabled": disabled}})

    provider = LocalOpenAIProvider(transport=httpx.MockTransport(handler))
    with pytest.raises(Fault, match="Cloud"):
        provider.generate("gemma3:4b", Request(task="P01", prompt="MOCK"))
    with pytest.raises(Fault, match="Cloud"):
        provider.unload_model("gemma3:4b")


def test_digest_remote_metadata_and_recheck():
    tag = {"name": "gemma3:4b", "digest": LOCAL_DIGESTS["gemma3:4b"]}

    def handler(req):
        assert req.method == "GET"
        if req.url.path == "/api/status":
            return httpx.Response(200, json={"cloud": {"disabled": True}})
        return httpx.Response(200, json={"models": [tag]})

    provider = LocalOpenAIProvider(transport=httpx.MockTransport(handler))
    assert provider.models() == ["gemma3:4b"]
    tag["remote_host"] = "remote"
    assert not provider.models()
    del tag["remote_host"]
    tag["digest"] = "0" * 64
    for name in ("gemma3:4b", "alias", "gemma3:4b-cloud"):
        with pytest.raises(Fault):
            provider.generate(name, Request(task="P01", prompt="MOCK"))
    with pytest.raises(Fault):
        LocalOpenAIProvider(base_url="http://127.0.0.1:1234/v1")

def mock_execution(responses, bodies):
    from backend.app.story.local_execution import LocalExecution

    def handler(req):
        bodies.append(json.loads(req.content))
        text, reason = responses.pop(0)
        return httpx.Response(200, json={
            "choices": [{"message": {"content": text}, "finish_reason": reason}],
            "usage": {"prompt_tokens": 12, "completion_tokens": 20},
        })

    return LocalExecution(LocalOpenAIProvider(transport=verified_transport(handler)), 30)


@pytest.mark.parametrize("text", ['{"a":', '{"a":1,"a":2}', '[]', '{"a":NaN}'])
def test_invalid_structured_output_rejected(text):
    provider = mock_execution([(text, "stop")], []).provider
    with pytest.raises(Fault) as exc:
        provider.generate("gemma3:4b", Request(task="P01", prompt="MOCK", output_schema={"type":"object"}))
    assert exc.value.code == "schema"


@pytest.mark.parametrize("ending", ["ok", "cut", "changed", "unfinished"])
def test_mock_chapter_continuation(ending):
    from types import SimpleNamespace

    start = "Mưa đã tạnh."
    partial = '{"ordinal":1,"text":"Mưa đã tạnh. Đường'
    final = dict(ordinal=1, text=("Khác." if ending == "changed" else start) + " Mưa rơi." * 410,
                 summary="Mưa", proposed_state_delta=[], thread_updates=[])
    if ending == "unfinished":
        final["text"] += " nhưng"
    bodies = []
    executor = mock_execution([(partial, "length"), (json.dumps(final), "length" if ending == "cut" else "stop")], bodies)
    ctx = SimpleNamespace(chapter_outline=SimpleNamespace(ordinal=1))
    args = ("P06", "MOCK", STORY_OUTPUT_SCHEMAS["P06"], (ctx,))
    if ending == "ok":
        chapter, usage = executor.run(*args)
        assert chapter.text == final["text"]
        assert usage["input_tokens"] == 24 and usage["output_tokens"] == 40
    else:
        with pytest.raises(Fault) as exc:
            executor.run(*args)
        assert exc.value.code == "incomplete"
    assert [b["max_tokens"] for b in bodies] == [4096, 8192]
    assert start in bodies[1]["messages"][0]["content"]


def test_mock_seven_chapters_and_global_threshold():
    from backend.app.story import simulation, validators
    from backend.app.story.context import context
    from backend.app.story.local_execution import check_quality
    from backend.app.story.schemas import Selection

    choice = Selection(genre="MOCK", trope="MOCK", setting="bến đò", pov="tôi",
                       ending="MOCK", seed=1, rule="MOCK")
    idea = simulation.ideas(choice).ideas[0]
    book = simulation.bible(choice, idea)
    plans = simulation.outline(book, idea, 30).chapters
    assert len(plans) == 7
    prior, previous = book.initial_state, None
    for plan in plans:
        ctx = context(book, plan, prior, previous, simulation.hooks(idea).hooks[0].text)
        chapter = simulation.write(ctx)
        check_quality("P06", chapter, (ctx,), 30)
        args = (chapter, plan, book)
        review = simulation.inspect_chapter(*args)
        executor = mock_execution([(review.model_dump_json(), "stop")], [])
        executor.run("P08", "MOCK", STORY_OUTPUT_SCHEMAS["P08"], args)
        memory_args = (prior, chapter, book, plan)
        memory = simulation.remember(*memory_args)
        check_quality("P07", memory, memory_args, 30)
        bad = memory.model_copy(deep=True)
        bad.state.timeline.clear()
        with pytest.raises(Fault):
            check_quality("P07", bad, memory_args, 30)
        prior, previous = memory.state, chapter
    for score in [85, 84]:
        scores = dict(validators.LIMITS, logic=score-80)
        result = dict(scores=[dict(key=k, value=v) for k,v in scores.items()],
                      issues=[], coverage="MOCK", passed=True)
        executor = mock_execution([(json.dumps(result), "stop")], [])
        args = ("P09", "MOCK", STORY_OUTPUT_SCHEMAS["P09"], ())
        if score == 85:
            executor.run(*args)
        else:
            with pytest.raises(Fault, match="P09"):
                executor.run(*args)


def _mock_gpu_worker(path, events):
    coord = GPUCoordinator(path)
    coord.register_unload_hook("llm_local", lambda: events.put("unload") is None, verify_hook=lambda: True)
    try:
        with coord.acquire("llm_local", blocking=False):
            events.put("tts")
    except GPUBusyError:
        events.put("busy")


def test_multiprocess_gpu_lease(tmp_path):
    import multiprocessing

    ctx = multiprocessing.get_context("spawn")
    path = tmp_path / "gpu.lock"
    coord = GPUCoordinator(path)
    events = ctx.Queue()

    def worker():
        proc = ctx.Process(target=_mock_gpu_worker, args=(path, events))
        proc.start()
        proc.join(30)
        assert proc.exitcode == 0

    with coord.acquire("llm_local"):
        worker()
        assert events.get(timeout=3) == "busy"
    other = GPUCoordinator(path)
    LocalOpenAIProvider(transport=verified_transport(lambda req: httpx.Response(503)), gpu_coordinator=other)
    with sqlite3.connect(path) as conn:
        conn.execute("UPDATE gpu_leases SET unload_verified=0")
    with pytest.raises(GPUUnloadError, match="VRAM"):
        with other.acquire("llm_local"):
            pytest.fail("Missing VRAM proof")
    worker()
    assert [events.get(timeout=3), events.get(timeout=3)] == ["unload", "tts"]
