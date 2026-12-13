"""Standalone FastAPI APIRouter for Automation (ready for Agent C integration).

Not mounted in `backend/app/api.py` during parallel development to respect MODULE_OWNERSHIP.md.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from .scheduler import ProductionScheduler, ScheduleSpec

router = APIRouter(prefix="/automation", tags=["automation"])


def _scheduler() -> ProductionScheduler:
    return ProductionScheduler()


@router.get("/schedules")
def list_schedules():
    sched = _scheduler()
    return {"simulation": True, "mode": "MOCK", "schedules": sched.list_schedules()}


@router.post("/schedules", status_code=201)
def create_schedule(spec: ScheduleSpec):
    if spec.mode == "LIVE":
        raise HTTPException(
            status_code=409,
            detail="LIVE scheduled production is disabled in offline/MOCK automation phase",
        )
    sched = _scheduler()
    return sched.create_schedule(spec)


@router.post("/schedules/{schedule_id}/{action}")
def control_schedule(schedule_id: str, action: str):
    mapping = {"pause": "PAUSED", "resume": "ACTIVE", "cancel": "CANCELLED"}
    if action not in mapping:
        raise HTTPException(status_code=422, detail="Unsupported schedule action")
    sched = _scheduler()
    try:
        return sched.set_status(schedule_id, mapping[action])
    except KeyError:
        raise HTTPException(status_code=404, detail="Schedule not found")
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.get("/schedules/{schedule_id}/triggers")
def list_schedule_triggers(schedule_id: str):
    sched = _scheduler()
    return {"schedule_id": schedule_id, "triggers": sched.list_triggers(schedule_id)}
