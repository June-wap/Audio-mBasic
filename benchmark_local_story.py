"""Local-only benchmark. No generation unless --run-one is passed explicitly."""
import argparse
import json
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

from backend.app.ai.local_llm import DEFAULT_LOCAL_MODEL as MODEL, LOCAL_DIGESTS

ROOT = Path(__file__).resolve().parent
SERVER = "http://127.0.0.1:11434"
DATA = ROOT / ".runtime" / "local-story-30"
BLOCKED = "BLOCKED_NEEDS_OWNER_ACTION"


def preflight(client):
    result = dict(status=BLOCKED, server=SERVER, model=MODEL, live_generation_started=False,
                  checked_at=datetime.now(timezone.utc).isoformat(), target_minutes=30)

    def read(path):
        value = client.get(path).raise_for_status().json()
        if not isinstance(value, dict):
            raise ValueError
        return value

    try:
        cloud = read("/api/status").get("cloud")
        disabled = cloud.get("disabled") if isinstance(cloud, dict) else None
        result["cloud_disabled"] = disabled if isinstance(disabled, bool) else None
        tags = read("/api/tags")["models"]
        loaded = read("/api/ps")["models"]
        if not isinstance(tags, list) or not isinstance(loaded, list):
            raise ValueError
        result["loaded_count"] = len(loaded)
        matches = [tag for tag in tags if isinstance(tag, dict) and tag.get("name") == MODEL]
        tag = matches[0] if len(matches) == 1 else {}
        verified = (tag.get("digest") == LOCAL_DIGESTS[MODEL] and tag.get("model", MODEL) == MODEL
                    and not tag.get("remote_host") and not tag.get("remote_model"))
        result["verified_digest"] = LOCAL_DIGESTS[MODEL] if verified else None
        if disabled is not True:
            result["reason"] = "local_cloud"
        elif not verified:
            result["reason"] = "unverified_model"
        elif loaded:
            result["reason"] = "model_in_use"
        else:
            result["status"] = "PREFLIGHT_OK"
    except (httpx.HTTPError, KeyError, ValueError):
        result["reason"] = "unverified_server"
    return result


def sample(stop, peaks):
    import win32api

    with httpx.Client(base_url=SERVER, trust_env=False, timeout=2) as client:
        while not stop.is_set():
            mem = win32api.GlobalMemoryStatusEx()
            peaks["system_ram_bytes"] = max(peaks.get("system_ram_bytes", 0), mem["TotalPhys"] - mem["AvailPhys"])
            try:
                for item in client.get("/api/ps").raise_for_status().json()["models"]:
                    if item["digest"] == LOCAL_DIGESTS[MODEL]:
                        peaks["model_vram_bytes"] = max(peaks.get("model_vram_bytes", 0), int(item["size_vram"]))
            except (httpx.HTTPError, KeyError, TypeError, ValueError):
                pass
            stop.wait(1)


def metrics(rows):
    def total(field):
        return sum(row[field] for row in rows) if all(row[field] is not None for row in rows) else None

    ms = total("elapsed_ms")
    tokens = total("output_tokens")
    return dict(input_tokens=total("input_tokens"), output_tokens=tokens, attempts=len(rows),
                retries=sum(row["retry_index"] > 0 for row in rows),
                rewrites=sum(row["task"].startswith("P10") and row["status"] == "ok" for row in rows),
                output_tokens_per_attempt_second=tokens * 1000 / ms if ms and tokens is not None else None,
                ttft_ms=None, ttft_reason="non_streaming_provider")


def drive(local, state):
    for _ in range(64):
        if state["mode"] != "LOCAL" or state["simulation"] is not False or state["model"] != MODEL:
            raise ValueError("unexpected route")
        if state["stage"] in {"BLOCKED", "WAITING_APPROVAL", "COMPLETED"}:
            break
        state = local.advance(state["story_id"], state["cursor"])
    return state


def run_one(report):
    from alembic import command
    from alembic.config import Config
    from backend.app.db import DATA as active, transaction
    from backend.app.story import local

    if active != DATA or not active.is_relative_to(ROOT):
        raise ValueError("unexpected database")
    command.upgrade(Config("alembic.ini"), "head")
    state = local.create("benchmark-local-single-30")
    sid = state["story_id"]
    report.update(status="INTERRUPTED", story_id=sid)
    stop = threading.Event()
    peaks = {}
    observer = threading.Thread(target=sample, args=(stop, peaks), daemon=True)
    start = time.monotonic()
    observer.start()
    try:
        state = drive(local, state)
        report["status"] = state["stage"] if state["stage"] in {"BLOCKED", "WAITING_APPROVAL", "COMPLETED"} else "STEP_LIMIT"
    except Exception as exc:
        report["reason"] = getattr(exc, "code", type(exc).__name__)
    finally:
        report["invocation_seconds"] = time.monotonic() - start
        stop.set()
        observer.join(timeout=3)
        report["sampled_peaks"] = peaks
        with transaction() as q:
            state = local.status(q, sid)
            rows = q("SELECT * FROM usage WHERE story_id=? ORDER BY id", sid).all()
            report.update(metrics(rows), live_generation_started=bool(rows), score=state["score"],
                          chapters=state["chapters"], stage=state["stage"], export_verified=False)
            if state["version"]:
                text = local.quality.verified(q, local.storage.get_story(q, sid))
                report.update(units=len(text.split()), characters=len(text), estimated_minutes=len(text.split()) / 230)
            if state["stage"] == "COMPLETED":
                local.require_approval(q, sid, state["version"])
                local.checked_file(q, sid, state["version"], "script.zip")
                report["export_verified"] = True
        (DATA / "benchmark.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-one", action="store_true", help="Create or resume one LOCAL story, stop for Owner approval")
    args = parser.parse_args()
    with httpx.Client(base_url=SERVER, trust_env=False, timeout=5) as client:
        report = preflight(client)
    if args.run_one and report["status"] == "PREFLIGHT_OK":
        os.chdir(ROOT)
        os.environ["ASF_DATA"] = str(DATA)
        os.environ.setdefault("ASF_GPU_LEASE_DB", str(ROOT / "data/automation/gpu_lease.sqlite"))
        run_one(report)
    print(json.dumps(report, indent=2))
    return 0 if report["status"] in {"PREFLIGHT_OK", "WAITING_APPROVAL", "COMPLETED"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
