from fastapi import APIRouter
from ..db import transaction
from .contracts import Input, Name, Model, Provider, Request, Route, Fault, Money
from .gateway import Gateway
from .providers import discover
from .registry import Registry, micro
from .accounting import audit

router = APIRouter()
registry = Registry()
gateway = Gateway(registry)


@router.get("/providers")
def config():
    return registry.snapshot()


@router.post("/providers")
def configure(data: Provider):
    registry.configure(data)
    return {"saved": True}


class Probe(Input):
    provider: Name
    approved: bool = False


@router.post("/providers/delete-key")
def remove(data: Probe):
    if not data.approved:
        raise Fault("consent", "Cần xác nhận xóa khóa.", 403)
    registry.remove_key(data.provider)
    return {"deleted": True}


@router.post("/providers/test")
def probe(data: Probe):
    if data.provider != "mock" and not data.approved:
        raise Fault("consent", "Cần cho phép kiểm tra kết nối LIVE.", 403)
    with registry.adapter(data.provider) as adapter:
        return {"models": discover(adapter), "simulation": data.provider == "mock"}


@router.post("/models")
def save_model(data: Model):
    return {"id": registry.add_model(data)}


@router.post("/routes")
def save_route(data: Route):
    registry.route(data)
    return {"saved": True}


@router.post("/generate")
def generate(data: Request):
    return gateway.generate(data)


@router.get("/usage")
def usage(before: int | None = None,story_id:str|None=None):
    with transaction() as q:
        return [
            dict(row)
            for row in q(
                """SELECT id,attempt_id,provider,model,task,created_at,status,story_id,
            input_tokens,output_tokens,cost_microusd,reserved,initial_hold,budget_excess,
            MAX(0,cost_microusd-initial_hold) AS reservation_excess FROM usage
            WHERE (? IS NULL OR id<?) AND (? IS NULL OR story_id=?) ORDER BY id DESC LIMIT 100""",
                before,
                before,
                story_id,
                story_id,
            )
        ]


class Settlement(Input):
    attempt_id: Name
    cost_usd: Money


@router.post("/usage/reconcile")
def reconcile(data: Settlement):
    with transaction(True) as q:
        changed = q(
            """UPDATE usage SET reserved=0,cost_microusd=?,status='reconciled:'||status
          WHERE attempt_id=? AND status LIKE 'unknown%' RETURNING id""",
            micro(data.cost_usd),
            data.attempt_id,
        ).all()
        if not changed:
            raise Fault("conflict", "Lượt này không còn chờ đối soát.", 409)
        return {"saved": True, "billing": audit(q, data.attempt_id)}
