import json
import random
import time
from uuid import uuid4

from jsonschema import Draft202012Validator
from ..core.execution_contract import (
    ExecutionContractError,
    infer_connection_mode,
    validate_zero_surprise_billing,
)
from ..db import transaction
from .contracts import Fault, Request
from .providers import BAD_DATA, MockProvider
from .fixtures import Fixtures
from .registry import NO_API_KEY, model, require
from httpx import HTTPError
from .zero_billing_policy import assert_no_paid_fallback
from ..core.gpu_coordinator import GPUBusyError, GPUFencingError, GPUUnloadError
from .accounting import balance, audit


def recover_pending():
    """Called by the launcher under its exclusive lock, before the API starts."""
    with transaction(True) as q:
        q("UPDATE usage SET status='unknown:interrupted' WHERE status='pending'")


def cost(m, inputs, outputs):
    return (inputs * m["input_price"] + outputs * m["output_price"] + 999999) // 1000000


def reserve(req, mid, scope=None):
    with transaction(True) as q:
        m = model(q, mid)
        kind = m["provider"]
        if not m["enabled"]:
            raise Fault("disabled", "Nhà cung cấp đang tắt.", 409)
        if kind in NO_API_KEY and (m["input_price"] or m["output_price"]):
            raise Fault("price", "Đơn giá LOCAL/ACCOUNT phải bằng 0.", 403)
        if kind not in ("mock", "local_llm") and mid not in req.approved_models:
            raise Fault("consent", "Chưa xác nhận model LIVE cho yêu cầu này.", 403)
        totals = balance(q, kind)
        if totals["overrun"]:
            raise Fault(
                "budget_overrun", "Đã vượt ngân sách. Đã chặn lượt gửi mới.", 409
            )
        now = time.time()
        count = q(
            "SELECT COUNT(*) AS n FROM usage WHERE provider=? AND created_at>? AND (story_id IS NULL OR provider<>'mock')",
            kind,
            now - 60,
        ).first()["n"]
        if count >= m["rpm"]:
            raise Fault("rate_limit", "Đã đạt giới hạn yêu cầu mỗi phút.", 429)
        # Conservative UTF-8 estimate plus framing, schema and output allowance.
        size = (
            len(req.prompt.encode()) + len(json.dumps(req.output_schema).encode()) + 256
        )
        hold = cost(m, size, req.max_tokens)
        if hold > totals["available"]:
            raise Fault("budget", "Không đủ ngân sách dự trù.", 409)
        if scope:
            scope.check(q, m, size, hold)
        attempt = uuid4().hex
        q(
            """INSERT INTO usage(attempt_id,provider,model,status,task,created_at,reserved,initial_hold,story_id)
             VALUES(?,?,?,'pending',?,?,?,?,?)""",
            attempt,
            kind,
            m["name"],
            req.task,
            now,
            hold,
            hold,
            scope.sid if scope else None,
        )
        return attempt, m


def settle(attempt, state, reply=None, amount=0, unknown=False):
    with transaction(True) as q:
        changed = q(
            """UPDATE usage SET status=?,input_tokens=?,output_tokens=?,cost_microusd=?,
             elapsed_ms=MAX(0,CAST((? - created_at) * 1000 AS INTEGER)),
             reserved=CASE WHEN ? THEN reserved ELSE 0 END WHERE attempt_id=? AND status='pending'
             RETURNING id""",
            state,
            reply.inputs if reply else None,
            reply.outputs if reply else None,
            None if unknown else amount,
            time.time(),
            unknown,
            attempt,
        ).all()
        if not changed:
            raise Fault("conflict", "Lượt sử dụng đã được ghi nhận.", 409)
        return audit(q, attempt)


def validate(reply, schema):
    if not reply.complete or not reply.text.strip():
        raise Fault("incomplete", "Phản hồi bị chặn hoặc chưa hoàn tất.", 502)
    if schema is None:
        return reply.text
    try:
        data = json.loads(reply.text)
        json.dumps(data, allow_nan=False)
    except (ValueError, RecursionError):
        raise Fault("invalid_json", "Đầu ra không phải JSON hợp lệ.", 502) from None
    if not Draft202012Validator(schema).is_valid(data):
        raise Fault("schema", "Đầu ra sai JSON Schema.", 502)
    return data


def transient(code):
    return code == "http_429" or code.startswith("http_5")


class Gateway:
    @staticmethod
    def story_mock(task, prompt, contract, fixture):
        """Internal offline-only path. No route lookup, vault access or HTTP."""
        schema = contract.model_json_schema()
        fixtures = Fixtures()
        fixtures.register(task, schema, fixture.model_dump(mode="json"))
        # Only trusted local Pydantic contracts may contain $defs and local references.
        request = Request(task=task, prompt=prompt, single_attempt=True).model_copy(
            update={"output_schema": schema}
        )
        reply = MockProvider(fixtures).generate(task, request)
        result = contract.model_validate(validate(reply, schema))
        return result, dict(
            input_tokens=reply.inputs, output_tokens=reply.outputs, cost_microusd=0
        )

    def __init__(self, registry, sleep=time.sleep):
        self.registry, self.sleep = registry, sleep

    def generate(self, req: Request):
        with transaction() as q:
            route = require(q("SELECT * FROM routes WHERE task=?", req.task).first())
            primary = model(q, route["primary_model"])
        fallback = route["fallback_model"]
        primary_mode = infer_connection_mode(primary["provider"])
        if route.get("execution_mode") and route["execution_mode"] != primary_mode:
            raise Fault("mode_mismatch", "Tuyến không khớp nguồn model.", 409)
        if primary_mode == "ACCOUNT" and fallback:
            with transaction() as q:
                if infer_connection_mode(model(q, fallback)["provider"]) == "API":
                    raise Fault("paid_fallback_forbidden", "ACCOUNT không chuyển sang API.", 403)
        if primary_mode == "LOCAL" and fallback:
            raise Fault("paid_fallback_forbidden", "LOCAL không dùng tuyến dự phòng.", 403)
        if primary["provider"] != "mock" and req.mock_scenario != "success":
            raise Fault("mode", "Kịch bản MOCK chỉ áp dụng cho tuyến MOCK.", 409)
        if primary["provider"] == "mock" and req.approved_models:
            raise Fault("mode", "Tuyến đã chuyển sang MOCK.", 409)
        try:
            return self.run(req, primary["id"])
        except Fault as exc:
            opts = json.loads(route["options_json"] or "{}")
            if not (
                not req.single_attempt
                and transient(exc.code)
                and fallback
                and fallback in req.approved_models
                and opts.get("allow_fallback") is True
            ):
                raise
            with transaction() as q:
                fb_model = model(q, fallback)
            assert_no_paid_fallback(primary["provider"], fb_model["provider"])
            fallback_mode = infer_connection_mode(fb_model["provider"])
            try:
                validate_zero_surprise_billing(
                    primary_mode,
                    fallback_mode,
                    allow_fallback=True,
                    allow_paid_fallback=bool(opts.get("allow_paid_fallback", False)),
                    paid_approved=fallback in req.approved_models,
                    fallback_unit_price_microusd=fb_model["input_price"] + fb_model["output_price"],
                )
            except ExecutionContractError as policy_exc:
                raise Fault(policy_exc.code, str(policy_exc), policy_exc.status) from None
        return self.run(req, fallback)

    def run(self, req, mid, *, scope=None):
        for index in range(4):
            attempt, m = reserve(req, mid, scope)
            try:
                with self.registry.adapter(m["provider"]) as adapter:
                    reply = adapter.generate(m["name"], req)
                if any(
                    type(n) is not int or not 0 <= n <= 1000000000
                    for n in (reply.inputs, reply.outputs)
                ):
                    raise ValueError
            except HTTPError:
                settle(attempt, "network", unknown=m["provider"] not in NO_API_KEY)
                raise Fault("network", "Không kết nối được nhà cung cấp.", 503) from None
            except (GPUBusyError, GPUFencingError, GPUUnloadError):
                settle(attempt, "gpu")
                raise Fault("gpu", "Không xác minh được GPU lease.", 503) from None
            except BAD_DATA:
                settle(attempt, "invalid_response" if m["provider"] in NO_API_KEY else "unknown",
                       unknown=m["provider"] not in NO_API_KEY)
                raise Fault(
                    "invalid_response", "Thiếu dữ liệu phản hồi hoặc số token.", 502
                ) from None
            except Fault as exc:
                unknown = m["provider"] != "mock" and m["provider"] not in NO_API_KEY and (
                    exc.code
                    in (
                        "network",
                        "timeout",
                        "invalid_response",
                    )
                    or exc.code.startswith("http_5")
                )
                settle(
                    attempt,
                    "unknown:" + exc.code if unknown else exc.code,
                    unknown=unknown,
                )
                if (
                    req.single_attempt
                    or m["provider"] in NO_API_KEY
                    or not transient(exc.code)
                    or index == 3
                    or exc.delay > 60
                ):
                    raise
                self.sleep(max(exc.delay, 2**index + random.uniform(0, 0.5)))
                continue
            amount = cost(m, reply.inputs, reply.outputs)
            try:
                data = validate(reply, req.output_schema)
            except Fault as exc:
                settle(attempt, exc.code, reply, amount)
                raise
            billing = settle(attempt, "ok", reply, amount)
            conn_mode = infer_connection_mode(m["provider"])
            is_sim = conn_mode == "MOCK"
            return dict(
                data=data,
                model=m["name"],
                provider=m["provider"],
                request_id=attempt,
                input_tokens=reply.inputs,
                output_tokens=reply.outputs,
                cost_microusd=amount,
                simulation=is_sim,
                connection_mode=conn_mode,
                data_mode="MOCK" if is_sim else "LIVE",
                billing=billing,
            )
