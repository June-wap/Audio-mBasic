import json
import re
from collections import Counter
from contextlib import contextmanager
from threading import RLock
from uuid import uuid4
from ..core.execution_contract import (
    CONNECTION_TO_AUTH_MODE,
    ExecutionContractError,
    infer_connection_mode,
    validate_zero_surprise_billing,
)
from ..db import transaction
from .contracts import Fault, Model, Provider, Route
from .zero_billing_policy import assert_no_paid_fallback
from .providers import PROVIDERS
from .vault import WindowsVault
from .accounting import balance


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


class Registry:
    def __init__(self, vault=None, transport=None):
        self.vault = vault or WindowsVault()
        self.transport = transport
        self.lock = RLock()
        self.active = Counter()

    def check_idle(self, kind):
        if self.active[kind]:
            raise Fault(
                "busy",
                "Đang gọi nhà cung cấp. Hãy thử lại sau khi lượt gọi kết thúc.",
                409,
            )

    def check_ref(self, kind, ref):
        if (
            kind not in ("openai", "gemini")
            or not ref
            or not re.fullmatch("AIStoryFactory/" + kind + "/[0-9a-f]{32}", ref)
        ):
            raise Fault("key", "Tham chiếu khóa không hợp lệ.", 409)

    def remove_key(self, kind):
        with self.lock:
            self.check_idle(kind)
            # Commit the disable first so a failed vault operation cannot leave LIVE on.
            with transaction(True) as q:
                p = require(
                    q("SELECT credential_ref FROM providers WHERE id=?", kind).first()
                )
                ref = p["credential_ref"]
                self.check_ref(kind, ref)
                q("UPDATE providers SET enabled=0 WHERE id=?", kind)
            self.vault.delete(ref)
            with transaction(True) as q:
                q(
                    "UPDATE providers SET credential_ref=NULL WHERE id=? AND credential_ref=?",
                    kind,
                    ref,
                )

    def configure(self, settings: Provider):
        kind = settings.kind
        with self.lock, transaction(True) as q:
            self.check_idle(kind)
            prev = q("SELECT credential_ref FROM providers WHERE id=?", kind).first()
            ref = prev["credential_ref"] if prev else None
            if ref:
                self.check_ref(kind, ref)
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
            if settings.enabled and kind != "mock":
                if not ref:
                    raise Fault("key", "Cần lưu khóa trước khi bật LIVE.")
                self.vault.get(ref)
            inferred_mode = infer_connection_mode(kind)
            auth_mode = settings.auth_mode or CONNECTION_TO_AUTH_MODE[inferred_mode]
            q(
                """INSERT INTO providers(id,kind,base_url,credential_ref,enabled,timeout,budget,rpm,auth_mode)
                 VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
                 base_url=excluded.base_url,credential_ref=excluded.credential_ref,enabled=excluded.enabled,
                 timeout=excluded.timeout,budget=excluded.budget,rpm=excluded.rpm,auth_mode=excluded.auth_mode""",
                kind,
                kind,
                settings.base_url,
                ref,
                settings.enabled,
                settings.timeout,
                micro(settings.budget),
                settings.rpm,
                auth_mode,
            )

    @contextmanager
    def adapter(self, kind):
        with self.lock:
            instance = self._create(kind)
            self.active[kind] += 1
        try:
            yield instance
        finally:
            with self.lock:
                self.active[kind] -= 1

    def _create(self, kind):
        with transaction() as q:
            p = require(q("SELECT * FROM providers WHERE id=?", kind).first())
        if not p["enabled"]:
            raise Fault("disabled", "Nhà cung cấp đang tắt.", 409)
        cls = PROVIDERS[kind]
        if kind == "mock":
            return cls()
        self.check_ref(kind, p["credential_ref"])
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
            primary_mode = r.execution_mode or infer_connection_mode(primary["provider"])
            fallback_mode = None
            if r.fallback_model:
                second = model(q, r.fallback_model)
                fallback_mode = infer_connection_mode(second["provider"])
                assert_no_paid_fallback(primary["provider"], second["provider"])
                if (
                    not r.allow_fallback
                    or primary["id"] == second["id"]
                    or "mock" in (primary["provider"], second["provider"])
                ):
                    raise Fault(
                        "fallback",
                        "Chọn hai model LIVE khác nhau và cho phép dự phòng.",
                    )
                try:
                    validate_zero_surprise_billing(
                        primary_mode,
                        fallback_mode,
                        allow_fallback=r.allow_fallback,
                        allow_paid_fallback=r.allow_paid_fallback,
                        paid_approved=r.allow_paid_fallback,
                        fallback_unit_price_microusd=second["input_price"] + second["output_price"],
                    )
                except ExecutionContractError as exc:
                    raise Fault(exc.code, str(exc), exc.status) from None
            q(
                """INSERT INTO routes(task,primary_model,fallback_model,options_json,execution_mode)
                 VALUES(?,?,?,?,?) ON CONFLICT(task) DO UPDATE SET
                 primary_model=excluded.primary_model,fallback_model=excluded.fallback_model,
                 options_json=excluded.options_json,execution_mode=excluded.execution_mode""",
                r.task,
                r.primary_model,
                r.fallback_model,
                json.dumps(
                    {
                        "allow_fallback": r.allow_fallback,
                        "allow_paid_fallback": r.allow_paid_fallback,
                    }
                ),
                primary_mode,
            )

    def snapshot(self):
        with transaction() as q:
            rows = q(
                """SELECT id,enabled,timeout,budget,rpm,credential_ref IS NOT NULL AS has_key FROM providers"""
            ).all()
            return {
                "providers": [dict(p, **balance(q, p["id"])) for p in rows],
                "models": [dict(m) for m in q("SELECT * FROM models")],
                "routes": [
                    dict(r)
                    for r in q("SELECT task,primary_model,fallback_model FROM routes")
                ],
            }
