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
    """ASF-072 / ASF-081: Enforce distinct business mode behaviors during pipeline execution.
    - manual: pauses automatically after P04 (Story Bible & Outline) so the user explicitly
              reviews and resumes chapter writing; after EXPORT stops at NEEDS_QUALITY_CHECK.
    - semi: runs continuously through P01..P08..EXPORT and stops at human quality/approval gate
            (no auto-approve, no auto-audio; preserves exact Phase 3/4 usage & state contracts).
    - auto (MOCK-only): runs P01..EXPORT -> Quality Gate (<=2 rewrites, full 11-point gate())
            -> Approval -> MOCK audio only (never bypasses Quality Gate, never calls LIVE).
    """
    try:
        cfg = json.loads(task.get("config_snapshot") or "{}")
    except ValueError:
        return
    if cfg.get("engine") != "story_mock":
        return
    mode = cfg.get("mode", "semi")
    stage = task.get("stage")

    # Manual mode: pause after P04 (Outline) so user actively drives the next production phase
    if mode == "manual" and stage == "P04":
        try:
            queue.control(task["job_id"], "pause")
        except Exception:
            pass
        return

    if stage != "EXPORT" or mode != "auto":
        return

    sid = task.get("story_id")
    if not sid:
        return
    with transaction() as q:
        srow = q("SELECT script_version FROM stories WHERE id=?", sid).first()
    if not srow or not srow["script_version"]:
        return
    version = int(srow["script_version"])

    # Auto mode (MOCK-only):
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
        if audio_service.resume(WORKER):
            return True
        from . import script_queue
        return script_queue.run_once(WORKER) is not None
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
