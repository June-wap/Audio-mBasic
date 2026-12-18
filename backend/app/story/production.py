"""Owner input for script-only creation and manual ChatGPT handoff."""
import json
from typing import Literal

from pydantic import Field

from ..ai import free_profile
from ..ai.contracts import Input, Fault
from ..db import transaction
from . import live_execution, route, storage, quality
from .schemas import Ideas, Ranking, Bible, Outline, Hooks, GlobalCheck


class Selection(Input):
    duration: Literal[30, 45, 60] = 30
    genres: list[str] = Field(default_factory=list, max_length=9)
    tropes: list[str] = Field(default_factory=list, max_length=8)
    disabled: list[str] = Field(default_factory=list)

    def contract(self):
        from .genre_rules import build_extended_contract
        try:
            return build_extended_contract(self.genres, self.tropes, self.duration, self.disabled)
        except ValueError as exc:
            raise Fault("combination", str(exc), 422) from None


class ManualPlan(Input):
    P01: Ideas
    P02: Ranking
    P03: Bible
    P04: Outline
    P05: Hooks

    def check(self, duration, contract=None):
        from .gates import preflight
        for stage, args in (("P01", ()), ("P02", (self.P01,)), ("P03", ()),
                            ("P04", (self.P03, None, duration))):
            if not live_execution.verify(stage, getattr(self, stage), args):
                raise Fault("plan", f"{stage} không khớp hồ sơ hoặc dàn ý.", 422)
        preflight(dict(self), duration, quality_ext_inputs=contract or {"genres": []})
        return self.model_dump()


class ImportPlan(Input):
    plan: ManualPlan
    duration: Literal[30, 45, 60] = 30


class Start(Selection):
    preset: Literal["GPT_GEMINI_FREE", "GPT_MANUAL_GEMINI_FREE", "GEMINI_FREE_ONLY"] | None = None
    production_mode: Literal["SMART_HYBRID", "QUALITY_FIRST", "CONTINUOUS_PRODUCTION"] = "SMART_HYBRID"
    manual_plan: ManualPlan | None = None
    approved_profile_expiry: float | None = None
    local_review_model: Literal["qwen2.5:7b-instruct-q4_K_M"] | None = None

    def settings(self):
        if self.local_review_model and (self.mode != "LOCAL" or self.preset or not self.manual_plan):
            raise Fault("route", "Model kiểm duyệt phụ chỉ dùng với kế hoạch nhập Local.", 409)
        if not self.preset:
            if self.manual_plan:
                if self.mode != "LOCAL":
                    raise Fault("plan", "Chọn Local Offline để nhập kế hoạch tại máy.", 409)
                contract = self.contract()
                return dict(manual_plan=self.manual_plan.model_dump(), writing_contract=contract,
                            local_review_model=self.local_review_model)
            if not self.genres and (self.tropes or self.disabled):
                raise Fault("config", "Thiếu cấu hình hợp đồng sáng tác.")
            if self.genres:
                return {"writing_contract": self.contract()}
            return {}
        if self.mode != "HYBRID" or self.duration != 30 or self.account_tasks:
            raise Fault("config", "Chỉ mở thử nghiệm Hybrid một truyện 30 phút.", 409)
        if self.preset == "GPT_GEMINI_FREE" and not route.account_ready():
            raise Fault("BLOCKED_ACCOUNT_AUTHORIZATION", "Chưa xác minh quyền GPT. Có thể chọn nhập thủ công.", 403)
        if (self.preset == "GPT_MANUAL_GEMINI_FREE") != (self.manual_plan is not None):
            raise Fault("plan", "Chỉ cấu hình GPT thủ công yêu cầu nhập kế hoạch.", 422)
        contract = self.contract()
        plan = self.manual_plan.check(self.duration, contract) if self.manual_plan else None
        with free_profile.lock:
            p = free_profile.read()
            free_profile.provider(p)
            if self.approved_profile_expiry != p["expires_at"]:
                raise Fault("approval", "Cần duyệt riêng hồ sơ Gemini hiện tại cho truyện này.", 409)
        return dict(hybrid=dict(preset=self.preset, production_mode=self.production_mode,
                                profile_id=p["id"], gemini_model=p["model"],
                                gemini_request_cap=p["request_cap"],
                                manual_plan=plan, writing_contract=contract))


def report(sid):
    with transaction() as q:
        story = storage.get_story(q, sid)
        cfg = json.loads(q("SELECT config_snapshot FROM jobs WHERE story_id=?", sid).first()["config_snapshot"])
        if story["mode"] not in ("LOCAL", "HYBRID", "ACCOUNT"):
            raise Fault("mode", "Chỉ hỗ trợ SCRIPT ONLY.", 409)
        records = [json.loads(r["report"]) for r in q(
            "SELECT report FROM quality_reports WHERE story_id=? ORDER BY version", sid)]
        stages = [dict(r) for r in q("""SELECT substr(task,1,3) stage,provider,model,
            count(*) attempts, count(input_tokens) measured,
            sum(input_tokens) input_tokens,sum(output_tokens) output_tokens,
            sum(elapsed_ms) elapsed_ms,sum(cost_microusd) cost_microusd,
            sum(CASE WHEN retry_index>0 THEN 1 ELSE 0 END) retries
            FROM usage WHERE story_id=? GROUP BY 1,2,3 ORDER BY 1,2,3""", sid)]
        current = quality.view(q, sid, story["version"])
        latest = current["report"] or {}
        units = sum(len(c["text"].split()) for c in story["chapters"])
        eligible = False
        if story["approved"]:
            try:
                quality.gate(q, sid, story["version"])
                eligible = story["status"] == "COMPLETED"
            except Fault:
                pass
        metrics = dict(
            stage_usage=stages, units=units, estimated_minutes=round(units / 230, 2),
            strategy="SEMI_AUTO" if cfg.get("manual_plan") else cfg.get("strategy"),
            chapters=len(story["chapters"]), total=latest.get("total"),
            blocking=sum(i["severity"] in ("high", "critical") for i in latest.get("issues", [])),
            rewrites=len(current["history"]), approved=story["approved"], export_eligible=eligible,
            provider_invoice="UNKNOWN", actual_quota="UNKNOWN", **story["cost"])
        return dict(contract=cfg.get("writing_contract"), reports=records, chapters=story["chapters"],
                    metrics=metrics, rewrites=current["history"],
                    bible=story["bible"], review_schema=GlobalCheck.model_json_schema())
