"""Free tier only. The legacy paid Gemini route is never a fallback here."""
import json
import math
import random
import re
import sqlite3
import time
from contextlib import closing, contextmanager
from dataclasses import dataclass
from uuid import uuid4

import httpx
from jsonschema import Draft202012Validator

from ..story.live_execution import instructions, unpack, verify, wire
from ..story.local_execution import check_quality
from ..story.schemas import OUTPUT
from .contracts import Fault, Request
from .providers import BAD_DATA, GeminiProvider, discover, retry_delay


def valid_gemini_key(key):
    """Accept standard keys and AI Studio auth keys without allowing header delimiters."""
    return isinstance(key, str) and 12 <= len(key) <= 512 and bool(
        re.fullmatch(r"(?:AQ\.)?[A-Za-z0-9_-]+", key)
    )


@dataclass(frozen=True)
class FreeVerification:
    """Backend attestation. Replace the vault reference on every key change."""
    project: str
    model: str
    evidence: str
    expires_at: float
    credential_ref: str
    billing_disabled: bool = False
    free_confirmed: bool = False
    owner_approved: bool = False

    def check(self, ref, model):
        if self.billing_disabled is not True:
            raise Fault("billing_risk_blocked", "Chưa xác nhận project đã tắt billing.", 403)
        if not (
            self.free_confirmed is True
            and self.evidence in ("AI_STUDIO", "CLOUD_CONSOLE")
            and self.project.strip() and self.credential_ref and ref == self.credential_ref
            and model == self.model and re.fullmatch(r"gemini-[A-Za-z0-9_.-]{1,100}", model)
            and 0 < self.expires_at - time.time() <= 86400
        ):
            raise Fault("free_tier_unverified", "Cần xác minh lại project, khóa và giá model.", 403)
        if self.owner_approved is not True:
            raise Fault("approval", "Chưa cho phép sử dụng quota.", 403)


class GeminiQuota:
    """Project/model estimates. Rolling 24h is conservative even if reset is unknown."""

    def __init__(self, path, project, model, rpm, tpm, rpd):
        if not all(type(n) is int and n > 0 for n in (rpm, tpm, rpd)):
            raise Fault("quota_config", "Cần đặt giới hạn RPM, TPM và RPD.", 409)
        self.path, self.project, self.model = path, project, model
        self.rpm, self.tpm, self.rpd = rpm, tpm, rpd
        with self._db() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS gemini_free_usage (
                id TEXT PRIMARY KEY, project TEXT, model TEXT, stamp REAL,
                hold INTEGER, status TEXT, inputs INTEGER, outputs INTEGER,
                thinking INTEGER, until REAL DEFAULT 0, story TEXT, stage TEXT)""")
            db.execute("""CREATE INDEX IF NOT EXISTS gemini_free_window
                        ON gemini_free_usage(project,model,stamp)""")

    @contextmanager
    def _db(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    def _snapshot(self, db, now):
        rows = db.execute("""SELECT stamp,hold,status,inputs,outputs,until
            FROM gemini_free_usage WHERE project=? AND model=? AND (stamp>? OR until>?)
            ORDER BY stamp""", (self.project, self.model, now-86400, now)).fetchall()
        minute = [r for r in rows if r[0] > now-60]
        day = [r for r in rows if r[0] > now-86400]
        pending = [r for r in minute if r[2] == "pending"]
        return dict(
            actual="UNKNOWN",
            remaining_rpm=max(0, self.rpm-len(minute)),
            remaining_tpm=max(0, self.tpm-sum(
                r[1] if r[3] is None else r[3]+r[4] for r in minute)),
            remaining_rpd=max(0, self.rpd-len(day)),
            reserved_requests=len(pending),
            reserved_tokens=sum(r[1] for r in pending),
            cooldown_until=max((r[5] for r in rows if r[5] > now), default=0),
            day_retry_at=day[0][0]+86400 if day else 0,
        )

    def snapshot(self):
        with self._db() as db:
            return self._snapshot(db, time.time())

    def reserve(self, hold, story="", stage="", cap=None):
        with self._db() as db:
            now = time.time()
            snap = self._snapshot(db, now)
            if hold > self.tpm:
                raise Fault("context", "Dự trù vượt TPM đã đặt.", 409)
            if cap is not None:
                used = db.execute("""SELECT COUNT(*) FROM gemini_free_usage
                    WHERE project=? AND story=?""",
                                  (self.project, story)).fetchone()[0]
                if used >= cap:
                    raise Fault("request_cap", "Hết lượt đã duyệt cho truyện.", 409)
            until = snap["cooldown_until"]
            if not snap["remaining_rpd"]:
                until = max(until, snap["day_retry_at"])
            if not snap["remaining_rpm"] or hold > snap["remaining_tpm"]:
                until = max(until, now+60)
            if until > now:
                raise Fault("quota", "Chờ hạn mức Gemini.", 409, math.ceil(until-now))
            uid = uuid4().hex
            db.execute("""INSERT INTO gemini_free_usage
                (id,project,model,stamp,hold,status,story,stage)
                VALUES (?,?,?,?,?,'pending',?,?)""",
                       (uid, self.project, self.model, now, hold, story, stage))
            return uid

    def finish(self, uid, status, usage=(None, None, None), error=None):
        with self._db() as db:
            until = 0
            if status in ("quota", "http_429"):
                failures = db.execute("""SELECT COUNT(*) FROM gemini_free_usage
                    WHERE project=? AND model=? AND status IN ('quota','http_429')
                    AND stamp>?""", (self.project, self.model, time.time()-86400)).fetchone()[0]
                wait = 3600 if status == "quota" else 60 * 2 ** min(6, failures)
                error.delay = max(error.delay, wait + random.randint(1, 30))
                until = time.time()+error.delay
            db.execute("""UPDATE gemini_free_usage
                SET status=?, inputs=?, outputs=?, thinking=?, until=? WHERE id=?""",
                       (status, *usage, until, uid))


class _GeminiErrors(httpx.BaseTransport):
    """Preserve Retry-After for quota faults and never forward provider text."""

    def __init__(self, transport):
        self.transport = transport if transport is not None else httpx.HTTPTransport(trust_env=False)

    def close(self):
        self.transport.close()

    def handle_request(self, request):
        response = self.transport.handle_request(request)
        if response.status_code in (400, 403, 429):
            response.read()
            try:
                error = response.json()["error"]
                details = error.get("details", [])
                if any(d.get("reason") == "API_KEY_INVALID" for d in details):
                    raise Fault("invalid_key", "Khóa không hợp lệ.", 403)
                if response.status_code == 429 and (
                    error.get("code") == "insufficient_quota"
                    or error.get("type") == "insufficient_quota"
                    or any("perday" in v.get("quotaId", "").lower()
                           for d in details for v in d.get("violations", []))
                ):
                    delay = retry_delay(response.headers.get("retry-after", ""))
                    raise Fault("quota", "Chờ hạn mức Gemini.", 409, delay)
            except BAD_DATA:
                pass
        return response


class _CheckedGemini(GeminiProvider):
    """Delegate pagination, header, network, generation and parsing to V1.1."""

    def __init__(self, parent, key, story, cap, stage, hold):
        super().__init__(key, parent.timeout)
        self.parent, self.story, self.cap = parent, story, cap
        self.stage, self.hold = stage, hold
        self.usage = (None, None, None)

    def send(self, path, body=None, params=None):
        p = self.parent
        p.check(p.verification.model)
        uid = p.quota.reserve(self.hold, self.story, self.stage, self.cap)
        status, error = "unknown", None
        try:
            self.transport = _GeminiErrors(p.transport)
            data = super().send(path, body, params)
            if body:
                if data.get("promptFeedback", {}).get("blockReason"):
                    raise Fault("safety", "Gemini đã chặn yêu cầu.", 409)
                u = data["usageMetadata"]
                inputs, total = u["promptTokenCount"], u["totalTokenCount"]
                thinking = u.get("thoughtsTokenCount")
                if not (type(inputs) is int and type(total) is int and 0 <= inputs <= total
                        and (thinking is None or type(thinking) is int and 0 <= thinking <= total-inputs)):
                    raise ValueError
                self.usage = inputs, total-inputs, thinking
                reason = data["candidates"][0]["finishReason"]
                if reason == "MAX_TOKENS":
                    raise Fault("incomplete", "Gemini cắt ngắn phản hồi.", 502)
                if reason != "STOP":
                    raise Fault("safety", "Gemini không hoàn tất an toàn.", 409)
            if p.cancelled():
                raise Fault("cancelled", "Đã hủy yêu cầu.", 409)
            status = "stop"
            return data
        except Fault as exc:
            status, error = exc.code, exc
            if status in ("http_400", "http_401", "http_403"):
                code = "invalid_key" if status == "http_401" else "request_denied"
                raise Fault(code, "Gemini từ chối yêu cầu. Kiểm tra khóa và quyền.", 403) from None
            if status == "http_404":
                raise Fault("model_unavailable", "Model không khả dụng.", 409) from None
            raise
        finally:
            p.quota.finish(uid, status, self.usage, error)


class GeminiFreeProvider:
    kind = "gemini_free"

    def __init__(self, *, vault, ref, verification, quota, transport=None,
                 timeout=90, cancelled=lambda: False):
        self.vault, self.ref = vault, ref
        self.verification, self.quota = verification, quota
        self.transport, self.timeout, self.cancelled = transport, timeout, cancelled
        self.simulation = isinstance(transport, httpx.MockTransport)
        self._discovered = None

    def check(self, model):
        if self.cancelled():
            raise Fault("cancelled", "Đã hủy yêu cầu.", 409)
        self.verification.check(self.ref, model)
        if (self.quota.project, self.quota.model) != (self.verification.project, model):
            raise Fault("free_tier_unverified", "Hạn mức không khớp project và model.", 403)

    def _remote(self, story, cap, stage, hold):
        key = self.vault.get(self.ref)
        if not valid_gemini_key(key):
            raise Fault("invalid_key", "Khóa không hợp lệ.", 403)
        return _CheckedGemini(self, key, story, cap, stage, hold)

    def models(self, *, story='', cap=None):
        model = self.verification.model
        self.check(model)
        self._discovered = None
        if model in discover(self._remote(story, cap, "models", 0)):
            self._discovered = self.verification
            return [model]
        return []

    def generate(self, name, request, *, story="", cap=None):
        self.check(name)
        if self._discovered != self.verification and not self.models(story=story, cap=cap):
            raise Fault("model_unavailable", "Model không được cấp cho project.", 409)
        hold = len(request.prompt.encode()) + len(json.dumps(request.output_schema)) + request.max_tokens
        remote = self._remote(story, cap, request.task, hold)
        try:
            return remote.generate(name, request)
        except BAD_DATA:
            raise Fault("invalid_response", "Phản hồi Gemini không hợp lệ.", 502) from None


class GeminiFreeExecution:
    mode = "LIVE"

    def __init__(self, *, provider, model, story_id, duration, request_cap=None):
        if type(provider) is not GeminiFreeProvider:
            raise Fault("paid_fallback_forbidden", "Chỉ dùng Gemini Free.", 403)
        self.provider, self.model, self.story_id = provider, model, story_id
        self.duration, self.request_cap = duration, request_cap
        self.attempts = []
        if provider.simulation:
            self.mode = "MOCK"

    def run(self, task, prompt, contract, args=()):
        is_adjudication = task == "P08" and contract.__name__ == "SemanticAdjudication"
        if task not in {f"P{i:02}" for i in range(1, 11)} or (
            OUTPUT.get(task) is not contract and not is_adjudication
        ):
            raise Fault("schema", "Tác vụ không hỗ trợ.", 409)
        spec = contract.model_json_schema()
        defs = spec.get("$defs", {})
        schema = wire(spec, defs)
        full = prompt if is_adjudication else prompt + instructions(task, self.duration)
        if len(full.encode()) > 500000:
            raise Fault("context", "Ngữ cảnh vượt giới hạn.", 409)
        limit = 1024 if is_adjudication else {"P02": 2048, "P05": 2048, "P06": 8192, "P10": 8192}.get(task, 4096)
        req = Request(task=task, prompt=full[:50000], max_tokens=limit,
                      output_schema=schema, single_attempt=True).model_copy(update={"prompt": full})
        start = time.monotonic()
        inputs = outputs = None
        reason = "error"
        try:
            reply = self.provider.generate(self.model, req, story=self.story_id, cap=self.request_cap)
            inputs, outputs = reply.inputs, reply.outputs
            try:
                data = json.loads(reply.text)
                if not Draft202012Validator(schema).is_valid(data):
                    raise ValueError
                value = contract.model_validate(unpack(data, spec, defs), strict=True)
            except BAD_DATA:
                raise Fault("schema", "JSON không khớp hợp đồng truyện.", 502) from None
            if is_adjudication:
                pass
            elif task == "P09":
                if not verify(task, value, args):
                    raise Fault("schema", "Điểm không đúng thang.", 502)
            else:
                check_quality(task, value, args, self.duration)
            reason = "stop"
            return value, dict(provider="gemini_free", model=self.model,
                               request_id=uuid4().hex, input_tokens=inputs,
                               output_tokens=outputs, cost_microusd=0,
                               mode=self.mode, simulation=self.provider.simulation)
        except Fault as exc:
            reason = exc.code
            raise
        finally:
            self.attempts.append((task, 0, inputs, outputs, time.monotonic()-start, reason))
