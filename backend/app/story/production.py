"""Owner input for script-only creation and manual ChatGPT handoff."""
import json
from typing import Literal

from pydantic import Field

from ..ai import free_profile
from ..ai.contracts import Input, Fault
from ..db import transaction
from . import live_execution, route, storage
from .schemas import Ideas, Ranking, Bible, Outline, Hooks, GlobalCheck


class Selection(Input):
    duration: Literal[30, 45, 60] = 30
    genres: list[str] = Field(default_factory=list, max_length=9)
    tropes: list[str] = Field(default_factory=list, max_length=8)
    disabled: list[str] = Field(default_factory=list)

    def contract(self):
        from .genre_rules import build_contract
        try:
            return build_contract(self.genres, self.tropes, self.duration, self.disabled)
        except ValueError as exc:
            raise Fault("combination", str(exc), 422) from None


class ManualPlan(Input):
    P01: Ideas
    P02: Ranking
    P03: Bible
    P04: Outline
    P05: Hooks

    def check(self, duration):
        from .gates import preflight
        for stage, args in (("P01", ()), ("P02", (self.P01,)), ("P03", ()),
                            ("P04", (self.P03, None, duration))):
            if not live_execution.verify(stage, getattr(self, stage), args):
                raise Fault("plan", f"{stage} không khớp hồ sơ hoặc dàn ý.", 422)
        preflight(dict(self), duration)
        return self.model_dump()


class ImportPlan(Input):
    plan: ManualPlan
    duration: Literal[30, 45, 60] = 30


class Start(Selection):
    preset: Literal["GPT_GEMINI_FREE", "GPT_MANUAL_GEMINI_FREE", "GEMINI_FREE_ONLY"] | None = None
    production_mode: Literal["SMART_HYBRID", "QUALITY_FIRST", "CONTINUOUS_PRODUCTION"] = "SMART_HYBRID"
    manual_plan: ManualPlan | None = None

    def settings(self):
        if not self.preset:
            if self.manual_plan or self.tropes and not self.genres or self.disabled and not self.genres:
                raise Fault("config", "Thiếu cấu hình hợp đồng sáng tác.")
            return {"writing_contract": self.contract()} if self.genres else {}
        if self.mode != "HYBRID" or self.duration != 30 or self.account_tasks:
            raise Fault("config", "Chỉ mở thử nghiệm Hybrid một truyện 30 phút.", 409)
        if self.preset == "GPT_GEMINI_FREE" and not route.account_ready():
            raise Fault("BLOCKED_ACCOUNT_AUTHORIZATION", "Chưa xác minh quyền GPT. Có thể chọn nhập thủ công.", 403)
        if (self.preset == "GPT_MANUAL_GEMINI_FREE") != (self.manual_plan is not None):
            raise Fault("plan", "Chỉ cấu hình GPT thủ công yêu cầu nhập kế hoạch.", 422)
        contract = self.contract()
        plan = self.manual_plan.check(self.duration) if self.manual_plan else None
        with free_profile.lock:
            p = free_profile.read()
            free_profile.provider(p)
        return dict(hybrid=dict(preset=self.preset, production_mode=self.production_mode,
                                profile_id=p["id"], gemini_model=p["model"],
                                manual_plan=plan, writing_contract=contract))


def report(sid):
    with transaction() as q:
        story = storage.get_story(q, sid)
        cfg = json.loads(q("SELECT config_snapshot FROM jobs WHERE story_id=?", sid).first()["config_snapshot"])
        if story["mode"] not in ("LOCAL", "HYBRID", "ACCOUNT"):
            raise Fault("mode", "Chỉ hỗ trợ SCRIPT ONLY.", 409)
        records = [json.loads(r["report"]) for r in q(
            "SELECT report FROM quality_reports WHERE story_id=? ORDER BY version", sid)]
        return dict(contract=cfg.get("writing_contract"), reports=records, chapters=story["chapters"],
                    bible=story["bible"], review_schema=GlobalCheck.model_json_schema())

