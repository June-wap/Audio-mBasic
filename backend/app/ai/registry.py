import json
from uuid import uuid4
from ..db import transaction
from .contracts import Fault, Model, Provider, Route
from .providers import PROVIDERS
from .vault import WindowsVault


def micro(amount):
    return int(amount * 1000000)


def require(row):
    if not row:
        raise Fault("missing", "Chưa cấu hình nhà cung cấp, model hoặc tuyến.", 404)
    return dict(row)


def model(q, mid):
    return require(
        q(
            """SELECT m.*,p.enabled,p.timeout,p.credential_ref,p.budget,p.rpm
        FROM models m JOIN providers p ON p.id=m.provider WHERE m.id=?""",
            mid,
        ).first()
    )


def spent(q, kind):
    return q(
        """SELECT COALESCE(SUM(COALESCE(cost_microusd,0)+reserved),0) AS total
                FROM usage WHERE provider=?""",
        kind,
    ).first()["total"]


class Registry:
    def __init__(self, vault=None, transport=None):
        self.vault = vault or WindowsVault()
        self.transport = transport

    def configure(self, settings: Provider):
        kind = settings.kind
        with transaction(True) as q:
            prev = q("SELECT credential_ref FROM providers WHERE id=?", kind).first()
            ref = prev["credential_ref"] if prev else None
            if settings.api_key:
                key = settings.api_key.get_secret_value()
                if (
                    kind == "mock"
                    or not key.isascii()
                    or not key.isprintable()
                    or " " in key
                    or not 8 <= len(key) <= 1000
                ):
                    raise Fault("key", "Định dạng khóa không hợp lệ.")
                ref = ref or "AIStoryFactory/" + kind + "/" + uuid4().hex
                self.vault.put(ref, key)
            if settings.enabled and kind != "mock" and not ref:
                raise Fault("key", "Cần lưu khóa trước khi bật LIVE.")
            q(
                """INSERT INTO providers(id,kind,credential_ref,enabled,timeout,budget,rpm)
                 VALUES(?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
                 credential_ref=excluded.credential_ref,enabled=excluded.enabled,
                 timeout=excluded.timeout,budget=excluded.budget,rpm=excluded.rpm""",
                kind,
                kind,
                ref,
                settings.enabled,
                settings.timeout,
                micro(settings.budget),
                settings.rpm,
            )

    def adapter(self, kind):
        with transaction() as q:
            p = require(q("SELECT * FROM providers WHERE id=?", kind).first())
        if not p["enabled"]:
            raise Fault("disabled", "Nhà cung cấp đang tắt.", 409)
        cls = PROVIDERS[kind]
        if kind == "mock":
            return cls()
        return cls(self.vault.get(p["credential_ref"]), p["timeout"], self.transport)

    def add_model(self, m: Model):
        mock = m.provider == "mock"
        if not mock and (m.input_price <= 0 or m.output_price <= 0):
            raise Fault("price", "Cần đơn giá LIVE lớn hơn 0.")
        with transaction(True) as q:
            require(q("SELECT id FROM providers WHERE id=?", m.provider).first())
            q(
                """INSERT INTO models VALUES(?,?,?,?,?) ON CONFLICT(provider,name)
                 DO UPDATE SET input_price=excluded.input_price,output_price=excluded.output_price""",
                uuid4().hex,
                m.provider,
                m.name,
                0 if mock else micro(m.input_price),
                0 if mock else micro(m.output_price),
            )
            return q(
                "SELECT id FROM models WHERE provider=? AND name=?", m.provider, m.name
            ).first()["id"]

    def route(self, r: Route):
        with transaction(True) as q:
            primary = model(q, r.primary_model)
            if r.fallback_model:
                second = model(q, r.fallback_model)
                if (
                    not r.allow_fallback
                    or primary["id"] == second["id"]
                    or "mock" in (primary["provider"], second["provider"])
                ):
                    raise Fault(
                        "fallback",
                        "Chọn hai model LIVE khác nhau và cho phép dự phòng.",
                    )
            q(
                """INSERT INTO routes VALUES(?,?,?,?) ON CONFLICT(task) DO UPDATE SET
                 primary_model=excluded.primary_model,fallback_model=excluded.fallback_model,
                 options_json=excluded.options_json""",
                r.task,
                r.primary_model,
                r.fallback_model,
                json.dumps({"allow_fallback": r.allow_fallback}),
            )

    def snapshot(self):
        with transaction() as q:
            rows = q(
                """SELECT id,enabled,timeout,budget,rpm,credential_ref IS NOT NULL AS has_key FROM providers"""
            ).all()
            return {
                "providers": [dict(p, spent=spent(q, p["id"])) for p in rows],
                "models": [dict(m) for m in q("SELECT * FROM models")],
                "routes": [
                    dict(r)
                    for r in q("SELECT task,primary_model,fallback_model FROM routes")
                ],
            }
