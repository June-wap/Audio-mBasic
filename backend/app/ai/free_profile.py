"""One owner authorization for one script. Credentials never enter story snapshots."""
import hmac
import re
import json
from threading import RLock
from time import time
from typing import Literal
from uuid import uuid4

from pydantic import Field, SecretStr, StrictBool

from ..db import DATA
from .contracts import Fault, Input
from .gemini_free import FreeVerification, GeminiFreeExecution, GeminiFreeProvider, GeminiQuota
from .vault import WindowsVault

vault = WindowsVault()
lock = RLock()
path = DATA / "database" / "gemini-profile.json"
_cached = None


class Settings(Input):
    api_key: SecretStr | None = None
    project: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{2,62}$")
    model: str = Field(pattern=r"^gemini-[a-zA-Z0-9_.-]{1,100}$")
    evidence: Literal["AI_STUDIO", "CLOUD_CONSOLE"]
    billing_disabled: StrictBool
    free_confirmed: StrictBool
    owner_approved: StrictBool
    rpm: int = Field(gt=0, strict=True)
    tpm: int = Field(gt=0, strict=True)
    rpd: int = Field(gt=0, strict=True)
    request_cap: int = Field(gt=0, le=500, strict=True)


def signature(profile, key):
    raw = json.dumps(profile, sort_keys=True).encode()
    return hmac.digest(key.encode(), raw, "sha256").hex()


def read():
    if not path.exists():
        raise Fault("not_configured", "Chưa cấu hình Gemini.", 409)
    try:
        data = json.loads(path.read_text(encoding="utf8"))
        if not isinstance(data, dict) or not re.fullmatch("[a-f0-9]{32}", data["id"]):
            raise ValueError
        if data["credential_ref"] != "AIStoryFactory/gemini-free/" + data["id"]:
            raise ValueError
        proof = data.pop("signature")
        if not hmac.compare_digest(proof, signature(data, vault.get(data["credential_ref"]))):
            raise ValueError
        Settings.model_validate({k:v for k,v in data.items() if k not in
                                {"id","credential_ref","verified_at","expires_at"}}, strict=True)
        if data["expires_at"] != data["verified_at"] + 86400:
            raise ValueError
        return data
    except (OSError, ValueError, KeyError, TypeError):
        raise Fault("free_tier_unverified", "Không đọc được xác minh Gemini.", 409) from None


def verification(p):
    return FreeVerification(**{k: p[k] for k in FreeVerification.__annotations__})


def save(settings):
    global _cached
    with lock:
        old = read() if path.exists() else {}
        key = settings.api_key.get_secret_value() if settings.api_key else ""
        if not key and not old:
            raise Fault("invalid_key", "Cần nhập khóa trong giao diện bảo mật.")
        profile = settings.model_dump(exclude={"api_key"})
        if not key and any(old[k] != profile[k] for k in ("project", "model")):
            raise Fault("free_tier_unverified", "Thay đổi project hoặc model cần xác minh lại khóa.", 409)
        ident = uuid4().hex if key else old["id"]
        ref = "AIStoryFactory/gemini-free/" + ident
        now = time()
        profile.update(id=ident, credential_ref=ref, verified_at=now, expires_at=now + 86400)
        verification(profile).check(ref, settings.model)
        if key:
            if not key.isascii() or not 12 <= len(key) <= 512 or not key.replace("_","").replace("-","").isalnum():
                raise Fault("invalid_key", "Định dạng khóa không hợp lệ.")
            vault.put(ref, key)
        try:
            profile["signature"] = signature(profile, key or vault.get(ref))
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(profile), encoding="utf8")
            tmp.replace(path)
        except OSError:
            if key:
                vault.delete(ref)
            raise Fault("vault", "Không lưu được xác minh.", 503) from None
        _cached = None
        if key and old:
            vault.delete(old["credential_ref"])
        return status()


def revoke():
    global _cached
    with lock:
        if path.exists():
            profile = read()
            path.unlink()
            _cached = None
            vault.delete(profile["credential_ref"])
    return status()


def provider(p):
    global _cached
    v = verification(p)
    v.check(p["credential_ref"], p["model"])
    if _cached is None or _cached.verification != v:
        quota = GeminiQuota(DATA / "database" / "gemini-quota.sqlite", p["project"], p["model"],
                            p["rpm"], p["tpm"], p["rpd"])
        _cached = GeminiFreeProvider(vault=vault, ref=p["credential_ref"], verification=v, quota=quota,
                                     cancelled=lambda: not path.exists() or read()["verified_at"] != p["verified_at"])
    return _cached


def status():
    with lock:
        try:
            p = read()
            client = provider(p)
            quota = client.quota.snapshot()
            state = "FREE_TIER_VERIFIED"
            if client._discovered == client.verification:
                state = "READY"
            if quota["cooldown_until"] or not quota["remaining_rpd"]:
                state = "WAITING_QUOTA"
            return dict(status=state, model=p["model"], project=p["project"], evidence=p["evidence"],
                        expires_at=p["expires_at"], request_cap=p["request_cap"], quota=quota,
                        limits={k: p[k] for k in ("rpm", "tpm", "rpd")},
                        billing="OWNER_ATTESTED_DISABLED")
        except Fault as exc:
            return dict(status=exc.code.upper(), quota={"actual":"UNKNOWN"})


def executor(sid, cfg):
    with lock:
        p = read()
        if p["id"] != cfg["profile_id"] or p["model"] != cfg["gemini_model"]:
            raise Fault("free_tier_unverified", "Ủy quyền không khớp checkpoint.", 409)
        if not cfg.get("gemini_request_cap"):
            raise Fault("approval", "Checkpoint chưa có mức trần được duyệt. Cần tạo lượt mới.", 409)
        return GeminiFreeExecution(provider=provider(p), model=p["model"], story_id=sid,
                                   duration=cfg["duration"],
                                   request_cap=min(p["request_cap"], cfg["gemini_request_cap"]))
