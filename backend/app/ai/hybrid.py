"""SCRIPT ONLY routing. A completed provider failure is the only switch boundary."""
from time import time

from .contracts import Fault
from .local_llm import DEFAULT_LOCAL_MODEL, LOCAL_DIGESTS

PRESETS = {"GPT_GEMINI_FREE", "GPT_MANUAL_GEMINI_FREE", "GEMINI_FREE_ONLY"}
MODES = {"SMART_HYBRID", "CONTINUOUS_PRODUCTION", "QUALITY_FIRST"}
QUOTA = {"quota", "http_429", "account_quota_exhausted"}
WAIT = {"WAITING_QUOTA", "WAITING_GEMINI_REWRITE"}
PLANNING = {"P01", "P02", "P03", "P04", "P05", "P09"}
DRAFT = {"P06", "P07", "P08"}


def primary(cfg, task):
    if cfg["preset"] not in PRESETS or cfg["production_mode"] not in MODES:
        raise Fault("route", "Cấu hình Hybrid không hợp lệ.", 409)
    if task in PLANNING:
        if cfg["preset"] == "GPT_GEMINI_FREE":
            return "openai_account", cfg["account_model"]
        if cfg["preset"] == "GPT_MANUAL_GEMINI_FREE":
            return "manual", "import"
    if task in PLANNING | DRAFT | {"P10"}:
        return "gemini_free", cfg["gemini_model"]
    return "algorithm", "deterministic"


def run(router, task, prompt, contract, args):
    from ..story import route
    cfg = router.config
    router.attributed = []
    router.source, router.model = primary(cfg, task)
    if router.source == "algorithm":
        raise Fault("route", "Bước này không sử dụng AI.", 409)

    def call(executor):
        try:
            return executor.run(task, prompt, contract, args)
        finally:
            router.attempts.extend(executor.attempts)
            router.attributed.extend((router.source, router.model, a) for a in executor.attempts)

    if router.source == "manual":
        if task == "P09" and route.manual_review.get() is None:
            raise Fault("waiting_review", "Chờ kiểm duyệt GPT cho phiên bản này.", 409)
        return call(route.manual_executor(router.sid, cfg))
    if router.source == "openai_account":
        return call(route.account_executor(router.sid, cfg))
    try:
        return call(route.gemini_executor(router.sid, cfg))
    except Fault as exc:
        if (exc.code not in {"quota", "http_429"} or task not in DRAFT
                or cfg["production_mode"] == "QUALITY_FIRST"):
            raise
        if cfg.get("model_digest") != LOCAL_DIGESTS[DEFAULT_LOCAL_MODEL]:
            raise Fault("checkpoint", "Digest đã thay đổi.", 409) from None
        router.source, router.model = "local_llm", DEFAULT_LOCAL_MODEL
        router.switch_reason = exc.code
    result, usage = call(route.LocalExecution(router.provider(), cfg["duration"]))
    return result, dict(usage, switch_reason=router.switch_reason, quota_status="WAITING_QUOTA",
                        timestamp=time(), stage=task)


def details(q, sid, cfg, stage, report):
    provider, model = primary(cfg, stage.split("-")[0])
    history = []
    pending = set()
    drafts = set()
    for row in q("""SELECT task stage,provider,model,input_tokens,output_tokens,created_at timestamp,
                     status,cost_microusd FROM usage WHERE story_id=? ORDER BY id""", sid):
        task, _, num = row["stage"].partition("-")
        reason = row["status"].partition(":")[2] if row["provider"] == "local_llm" else ""
        history.append(dict(row, switch_reason=reason or None))
        if task == "P06" and reason:
            drafts.add(int(num))
        if task == "P08" and row["status"].startswith("WAITING_GEMINI_REWRITE"):
            pending.add(int(num))
        if task == "P10" and row["status"] == "ok":
            pending.discard(int(num))
            drafts.discard(int(num))
    pending.update(f["chapter_id"] for f in report.get("issues", [])
                   if f["chapter_id"] in drafts and f["severity"] in ("high", "critical"))
    return dict(preset=cfg["preset"], production_mode=cfg["production_mode"],
                provider=provider, model=model, provenance=history,
                switch_reason=history[-1]["switch_reason"] if history else None,
                pending_rewrites=sorted(pending))
