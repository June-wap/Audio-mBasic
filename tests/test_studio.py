import math
import wave
from array import array
from uuid import uuid4

import pytest

from backend.app import script_api as api, script_queue
from backend.app.ai.contracts import Fault
from backend.app.audio.contracts import CorruptedAudioError
from backend.app.audio.listening import inspect_pcm, differences
from backend.app.story import local


def test_pcm_review_and_asr_differences(tmp_path):
    path = tmp_path / "sample.wav"
    for volume in (0, 10000):
        with wave.open(str(path), "wb") as wav:
            wav.setparams((1, 2, 16000, 0, "NONE", ""))
            wav.writeframes(
                array(
                    "h", (int(volume * math.sin(n / 20)) for n in range(16000))
                ).tobytes()
            )
        if not volume:
            with pytest.raises(CorruptedAudioError):
                inspect_pcm(path)
        else:
            assert len(inspect_pcm(path)["peaks"]) == 10
    assert differences("Xin chào, Việt Nam.", "xin chào việt nam")["similarity"] == 100
    assert differences("một hai ba", "một ba")["differences"][0]["expected"] == "hai"


def test_studio_pinned_and_scheduled(monkeypatch):
    monkeypatch.setattr(api, "describe_llm", lambda cfg: {"error": None})
    monkeypatch.setattr(api.Routing, "load", lambda: api.Routing())
    body = api.Order(
        topic="Chuyến tàu lúc nửa đêm",
        genre="Trọng sinh",
        voice="vi-test",
        run_at=4102444800,
    )
    key = uuid4().hex
    with pytest.raises(Fault, match="MOCK"):
        api.order(body.model_copy(update={"preset": "saved"}), key)
    job = api.order(body, key)[0]
    sid = job["story_id"]
    assert api.order(body, key)[0]["story_id"] == sid
    assert api.detail(sid)["voice"] == "vi-test"
    assert api.orders()[0]["topic"] == body.topic
    assert not script_queue.run_once("test")
    assert api.control(sid, "pause")["state"] == "PAUSED"
    api.control(sid, "resume")
    assert script_queue.run_once("test")["state"] == "QUEUED"
    assert api.detail(sid)["stage"] == "P01"
    with pytest.raises(Fault):
        api.approve(sid, api.Cursor(cursor=job["cursor"]))
    with pytest.raises(Fault):
        api.render(sid, api.Cursor(cursor=job["cursor"]))
    api.control(sid, "cancel")
    with pytest.raises(Fault):
        local.advance(sid, api.detail(sid)["cursor"])


def test_dashboard_health_is_honest(monkeypatch):
    monkeypatch.setattr(
        api,
        "describe_llm",
        lambda cfg: {"error": "MOCK offline", "active_model": "MOCK"},
    )
    data = api.health()
    assert data["db"] == "009"
    assert not data["capacity"]["observed_20"]
    assert data["llm_error"] == "MOCK offline"


def test_mock_studio_through_piper(monkeypatch, tmp_path):
    """MOCK both model interfaces, use the actual worker, audio assembly and checksums."""
    import json
    import subprocess
    import httpx
    from backend.app.ai.local_llm import LocalOpenAIProvider
    from backend.app.story.schemas import OUTPUT
    from backend.app.tts.local_piper import PiperTTSProvider
    from test_story_live import fixtures, wire_value
    from test_local_llm import verified_transport

    studio = dict(
        topic="MOCK",
        stages={r.stage: "LOCAL_MODE" for r in api.Routing().stages},
        voice="vi-test",
        rate=1.0,
        llm=api.LLM().model_dump(),
        preset="local",
    )
    sid = local.create(uuid4().hex, studio=studio, strategy="semi")["story_id"]
    data = fixtures(sid)

    def handler(req):
        stage = state["stage"]
        spec = OUTPUT[stage[:3]].model_json_schema()
        value = wire_value(data[stage], spec, spec.get("$defs", {}))
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {"content": json.dumps(value, ensure_ascii=False)},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 24, "completion_tokens": 11},
            },
        )

    monkeypatch.setattr(
        local,
        "LocalOpenAIProvider",
        lambda **kw: LocalOpenAIProvider(transport=verified_transport(handler), **kw),
    )
    for _ in range(70):
        state = api.detail(sid)
        if state["stage"] == "COMPLETED":
            break
        if state["stage"] == "WAITING_APPROVAL":
            api.approve(sid, api.Cursor(cursor=state["cursor"]))
        else:
            assert script_queue.run_once("test") is not None, state["stage"]
    assert state["stage"] == "COMPLETED"
    for name in [
        "tools/piper/piper.exe",
        "models/piper/vi-test.onnx",
        "models/piper/vi-test.onnx.json",
    ]:
        path = tmp_path / "data" / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.touch()
    for module in (api, api.service):
        monkeypatch.setattr(module, "ROOT", tmp_path)

    def runner(cmd, **kwargs):
        with wave.open(str(cmd[cmd.index("--output_file") + 1]), "wb") as wav:
            wav.setparams((1, 2, 22050, 0, "NONE", ""))
            wav.writeframes(
                array(
                    "h", (int(9000 * math.sin(n / 15)) for n in range(11025))
                ).tobytes()
            )
        return subprocess.CompletedProcess(cmd, 0, b"", b"")

    init = PiperTTSProvider.__init__
    monkeypatch.setattr(
        PiperTTSProvider, "__init__", lambda self, **kw: init(self, runner=runner, **kw)
    )
    run = api.render(sid, api.Cursor(cursor=state["cursor"]))["audio_run_id"]
    assert api.service.resume("test")
    audio = api.service.get_audio_run(run)
    assert audio["status"] == "COMPLETED", audio.get("error")
    assert api.review_segment(run, 1)["peaks"]


def test_import_and_pin_reviewer(monkeypatch):
    from pathlib import Path
    import json

    model = "qwen2.5:7b-instruct-q4_K_M"
    plan = json.loads(
        Path("docs/benchmarks/hybrid_manual_30m_plan.json").read_text("utf8")
    )
    body = api.Order(
        topic="MOCK",
        genre="Linh dị/quy tắc",
        voice="vi-test",
        preset="manual_plan",
        plan=plan,
        review_model=model,
    )
    monkeypatch.setattr(api, "describe_llm", lambda cfg: {"error": None})
    with pytest.raises(Fault, match="phụ"):
        api.order(body, uuid4().hex)
    monkeypatch.setattr(
        api, "describe_llm", lambda cfg: {"error": None, "models": [{"id": model}]}
    )
    sid = api.order(body, uuid4().hex)[0]["story_id"]
    for _ in range(7):
        assert script_queue.run_once("test")
    assert api.detail(sid)["stage"].startswith("P06")


def test_manual_retry_cannot_start_background_worker(monkeypatch):
    from backend.app import queue

    monkeypatch.setattr(api, "describe_llm", lambda cfg: {"error": None})
    body = api.Order(topic="MOCK", genre="Đô thị", voice="vi-test", strategy="manual")
    sid = api.order(body, uuid4().hex)[0]["story_id"]
    with api.transaction() as q:
        job = q("SELECT id FROM jobs WHERE story_id=?", sid).first()["id"]
    with pytest.raises(queue.Conflict):
        queue.control(job, "cancel")
    api.control(sid, "cancel")
    assert api.control(sid, "retry")["state"] == "IDLE"
    assert script_queue.run_once("test") is None


def test_upgrade_preserves_006_before_migrating(tmp_path):
    import subprocess
    import os
    import sys
    from contextlib import closing
    import sqlite3

    env = dict(os.environ, ASF_DATA=str(tmp_path))
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "006"], check=True, env=env
    )
    original = tmp_path / "database" / "asf.sqlite"
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "sample.txt").write_bytes(b"MOCK")
    (tmp_path / "automation").mkdir()
    for name in ("limits", "scheduler"):
        with closing(
            sqlite3.connect(tmp_path / "automation" / (name + ".sqlite"))
        ) as db:
            db.execute("CREATE TABLE example(id INTEGER PRIMARY KEY)")
    for _ in range(2):
        subprocess.run(
            [sys.executable, "-c", "import manage;manage.upgrade()"],
            check=True,
            env=env,
        )
    (backup,) = (tmp_path / "backups").iterdir()
    assert (backup / "workspace/sample.txt").read_bytes() == b"MOCK"
    command = [sys.executable, "manage.py", "restore-copy", backup.name]
    subprocess.run(command, check=True, env=env)
    (copy,) = (tmp_path / "recovered").iterdir()
    assert (copy / "workspace/sample.txt").read_bytes() == b"MOCK"
    assert len(list((copy / "automation").glob("*.sqlite"))) == 2
    (backup / "workspace/sample.txt").write_bytes(b"MOCK changed")
    assert subprocess.run(command, env=env).returncode != 0
    assert (workspace / "sample.txt").read_bytes() == b"MOCK"
    assert list((tmp_path / "recovered").iterdir()) == [copy]
    for path, revision in [(backup / original.name, "006"), (original, "009")]:
        with closing(sqlite3.connect(path)) as db:
            assert db.execute("SELECT version_num FROM alembic_version").fetchall() == [
                (revision,)
            ]
            assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_event_redaction_on_backup_only(tmp_path):
    from backend.app.backup import copy_database
    from contextlib import closing
    import sqlite3

    target = tmp_path / "copy.db"
    dummy = "sk-" + "MOCK" * 6
    with (
        closing(sqlite3.connect(":memory:")) as src,
        closing(sqlite3.connect(target)) as dst,
    ):
        src.execute("CREATE TABLE events(message TEXT)")
        src.execute("INSERT INTO events VALUES(?)", (dummy,))
        src.commit()
        copy_database(src, dst)
        assert src.execute("SELECT message FROM events").fetchone() == (dummy,)
        assert dst.execute("SELECT message FROM events").fetchone() == ("[REDACTED]",)
    assert dummy.encode() not in target.read_bytes()
