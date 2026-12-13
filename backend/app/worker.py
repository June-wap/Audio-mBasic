import json
import logging
from threading import Event, Thread
from time import sleep
from uuid import uuid4

from . import queue
from .audio import service as audio_service
from .db import transaction
from .mock import MockGateway
from .story.pipeline import execute
from .story import quality
from .mock import STAGES

WORKER = uuid4().hex


def _post_export_mode_hook(task):
    """ASF-072: Enforce business mode behavior after EXPORT completes.
    - manual: stop after EXPORT (user triggers QC, approval, audio explicitly).
    - semi: stop at human approval gate (default backwards-compatible behavior).
    - auto (MOCK-only): run Quality Gate (<=2 rewrites), require full 11-point gate()
      before setting approved_script_id, then enqueue MOCK audio only (never LIVE).
    """
    if task.get("stage") != "EXPORT":
        return
    try:
        cfg = json.loads(task.get("config_snapshot") or "{}")
    except ValueError:
        return
    if cfg.get("engine") != "story_mock" or cfg.get("mode") != "auto":
        return
    sid = task.get("story_id")
    if not sid:
        return
    with transaction() as q:
        srow = q("SELECT script_version FROM stories WHERE id=?", sid).first()
    if not srow or not srow["script_version"]:
        return
    version = int(srow["script_version"])
    # 1. Run Quality Engine with bounded rewrite policy (never lowers threshold)
    quality.run(sid, version, True)
    with transaction() as q:
        srow2 = q("SELECT script_version FROM stories WHERE id=?", sid).first()
        version = int(srow2["script_version"])
    # 2. Enforce full 11-condition Quality Gate before approval (never bypass)
    try:
        with transaction(True) as q:
            quality.gate(q, sid, version)
            q(
                """UPDATE stories SET approved_script_id=(SELECT id FROM artifacts
                WHERE story_id=? AND version=? AND kind='full_script.json')
                WHERE id=? AND script_version=?""",
                sid,
                version,
                sid,
                version,
            )
    except Exception:
        logging.info("Auto-mode story %s did not pass Quality Gate; stopped at NEEDS_REVIEW.", sid)
        return
    # 3. Enqueue MOCK audio only (strictly never LIVE in auto mode)
    voices = audio_service.list_voices()
    preferred = cfg.get("voice_profile_id")
    voice = next(
        (v for v in voices if v["id"] == preferred and v.get("simulation")),
        next((v for v in voices if v.get("simulation")), None),
    )
    if not voice:
        return
    req = audio_service.AudioRunRequest(
        script_version=version,
        voice_profile_id=voice["id"],
        mode="MOCK",
        format="mp3",
        subtitles=["srt", "ass"],
        live_approved=False,
    )
    audio_service.enqueue_audio_run(sid, req, f"auto-{sid}-v{version}")


def renew(task, stop):
    while not stop.wait(queue.LEASE / 3):
        if not queue.heartbeat(task):
            return


def tick(delay=0):
    task = queue.claim(WORKER)
    if task is None:
        if quality.resume():
            return True
        return audio_service.resume(WORKER)
    stop = Event()
    pulse = Thread(target=renew, args=(task, stop), daemon=True)
    pulse.start()
    try:
        writing = task["stage"] not in STAGES
        previous, parents = queue.checkpoint(task["job_id"], all_steps=writing)
        result = (
            execute(task, previous)
            if writing
            else MockGateway().run(task["stage"], task["config_snapshot"], previous)
        )
        sleep(delay if delay is not None else (0 if writing else 1))
        queue.finish(task, result, parents)
        _post_export_mode_hook(task)
    except OSError as exc:
        queue.fail(task, f"Lỗi đọc/ghi đĩa ({exc.errno})", transient=True)
    except ValueError as exc:
        queue.fail(task, str(exc))
    except Exception as exc:
        logging.exception("Worker step failed")
        queue.fail(task, f"Lỗi xử lý {type(exc).__name__}")
    finally:
        stop.set()
        pulse.join()
    return True


if __name__ == "__main__":
    while True:
        if not tick(None):
            sleep(0.5)
