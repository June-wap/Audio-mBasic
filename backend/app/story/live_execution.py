"""Explicit, one-shot execution. No routing fallback, implicit retries or fixture path."""

import json
from typing import Literal, Callable
from dataclasses import dataclass
from pydantic import Field, field_validator
from ..ai.contracts import Fault, Input, Name, Request
from .context import count
from . import validators


class Consent(Input):
    approved: Literal[True]

    @field_validator("approved", mode="before")
    @classmethod
    def explicit(cls, v):
        if v is not True:
            raise ValueError("Cần xác nhận")
        return v

    model_id: Name
    context_tokens: int = Field(ge=512, le=2000000)
    max_tokens: int = Field(ge=16, le=32768)
    max_microusd: int = Field(gt=0, le=10**12)


@dataclass
class Scope:
    sid: str
    consent: Consent
    guard: Callable

    def check(self, q, model, size, hold):
        self.guard(q)
        if (
            model["provider"] not in ("openai", "gemini")
            or model["id"] != self.consent.model_id
        ):
            raise Fault("mode", "Cần chọn đúng model LIVE.", 409)
        if size + self.consent.max_tokens > self.consent.context_tokens:
            raise Fault("context", "Vượt cửa sổ ngữ cảnh dự trù.", 409)
        row = q(
            """SELECT b.budget_microusd cap FROM jobs j JOIN batches b ON b.id=j.batch_id
           WHERE j.story_id=? AND json_extract(j.config_snapshot,'$.engine')='story_live'""",
            self.sid,
        ).first()
        used = q(
            """SELECT COALESCE(SUM(COALESCE(cost_microusd,0)+reserved),0) spent,
            SUM(status='pending' OR status LIKE 'unknown%') pending FROM usage WHERE story_id=?""",
            self.sid,
        ).first()
        if used["pending"]:
            raise Fault("pending", "Cần đợi hoàn tất hoặc đối soát lượt trước.", 409)
        if (
            not row
            or hold > self.consent.max_microusd
            or used["spent"] + hold > row["cap"]
        ):
            raise Fault("budget", "Vượt dự trù lượt hoặc ngân sách truyện.", 409)


def wire(node, defs):
    """Inline trusted local refs and encode dynamic maps as arrays of pairs."""
    if "$ref" in node:
        return wire(defs[node["$ref"].split("/")[-1]], defs)
    if isinstance(node.get("additionalProperties"), dict):
        return {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "key": {"type": "string"},
                    "value": wire(node["additionalProperties"], defs),
                },
                "required": ["key", "value"],
                "additionalProperties": False,
            },
        }
    result = {k: v for k, v in node.items() if k in ("type", "enum")}
    if "items" in node:
        result["items"] = wire(node["items"], defs)
    if "properties" in node:
        result.update(
            properties={k: wire(v, defs) for k, v in node["properties"].items()},
            required=list(node["properties"]),
            additionalProperties=False,
        )
    return result


def unpack(value, node, defs):
    if "$ref" in node:
        return unpack(value, defs[node["$ref"].split("/")[-1]], defs)
    if isinstance(node.get("additionalProperties"), dict):
        result = {x["key"]: x["value"] for x in value}
        if len(result) != len(value):
            raise ValueError
        return result
    if "items" in node:
        return [unpack(v, node["items"], defs) for v in value]
    if "properties" in node:
        return {k: unpack(v, node["properties"][k], defs) for k, v in value.items()}
    return value


def instructions(task, duration, *, script=True):
    from .writing_contract import DIRECTIONS

    return (
        "\n"
        + {
            "P03": "Dùng ID nhân vật ngắn (vd: c1, c2) làm khóa character_states. initial_state.world_rules phải sao chép giống hệt từng chữ fixed.world_rules. timeline và revealed ban đầu phải là mảng rỗng []. Viết súc tích.",
            "P04": f"Trả đúng {count(duration)} chương, ordinal từ 1 đến {count(duration)}. Mỗi chương target_units từ 800 đến 1200, characters chỉ dùng ID nhân vật trong bible. required_facts chỉ trích nguyên văn câu từ bible.initial_state.known_facts hoặc để mảng rỗng [].",
            "P06": "BẮT BUỘC ghi trường ordinal là số nguyên khớp chính xác chapter_outline.ordinal (Chương 1 ghi 1, Chương 2 ghi 2, ...). Trường text BẮT BUỘC dài khoảng 950-1050 từ tiếng Việt (tối thiểu 850 từ, không vượt 1200 từ), chia rõ 6-8 đoạn văn ngăn cách bằng hai dấu xuống dòng (\\n\\n) với nhiều lời thoại và miêu tả cảnh/tâm lý, KHÔNG gộp toàn bộ thành một đoạn duy nhất.",
            "P07": "Trả state đầy đủ: giữ nguyên world_rules, ID nhân vật và timeline cũ, thêm ĐÚNG 1 mốc mới vào timeline. Chỉ ghi 1–3 mục changes quan trọng nhất, viết súc tích. Mỗi evidence chỉ trích 1 cụm ngắn 4–8 từ LIỀN NHAU có mặt y hệt từng ký tự trong accepted_chapter.text (không dùng dấu ngoặc kép).",
            "P09": "Dùng đúng các khóa và điểm tối đa "
            + json.dumps(validators.LIMITS)
            + ". chapter_id là số chương hoặc 0 cho toàn truyện.",
            "P10": "Giữ nguyên ordinal chương cần sửa. Trường text BẮT BUỘC dài khoảng 950-1050 từ tiếng Việt (tối thiểu 850 từ, không vượt 1200 từ), giữ cấu trúc nhiều đoạn văn ngăn cách bằng hai dấu xuống dòng (\\n\\n), sửa triệt để các lỗi đã nêu, KHÔNG viết ngắn dưới 800 từ.",
        }.get(task, "")
        + (DIRECTIONS.get(task, "") if script else "")
        + "\nƯu tiên schema đính kèm. Biểu diễn từ điển động bằng danh sách key/value duy nhất."
    )


def verify(task, value, args):
    if task == "P01":
        return len({i.id for i in value.ideas}) == 3
    if task == "P02":
        return {i.id for i in value.reviews} == {i.id for i in args[0].ideas} and any(
            i.id == value.recommended_id and not i.blocking for i in value.reviews
        )
    if task == "P03":
        ids = {i.id for i in value.fixed.characters}
        state = value.initial_state
        return (
            len(ids) == len(value.fixed.characters)
            and ids == set(state.character_states)
            and not state.timeline
            and not state.revealed
            and state.world_rules == value.fixed.world_rules
        )
    if task == "P04":
        return len(value.chapters) == count(args[2]) and all(
            p.ordinal == i
            and p.events
            and set(p.characters) <= set(args[0].initial_state.character_states)
            for i, p in enumerate(value.chapters, 1)
        )
    if task == "P06":
        return (
            value.ordinal == args[0].chapter_outline.ordinal
            and 800 <= len(value.text.split()) <= 1200
        )
    if task == "P07":
        prior, ch, book, plan = args
        state = value.state
        return (
            not value.conflicts
            and state.world_rules == book.fixed.world_rules
            and set(state.character_states) == set(prior.character_states)
            and state.timeline[:-1] == prior.timeline
            and len(state.timeline) == plan.ordinal
            and set(prior.known_facts) <= set(state.known_facts)
            and set(prior.open_threads) - set(state.open_threads)
            == set(value.closed_threads)
            and value.open_threads == state.open_threads
            and set(prior.revealed) <= set(state.revealed) <= set(book.planned_reveals)
            and all(c.evidence.strip() and c.evidence in ch.text for c in value.changes)
        )
    if task == "P09":
        return set(value.scores) == set(validators.LIMITS) and all(
            0 <= v <= validators.LIMITS[k] for k, v in value.scores.items()
        )
    return True


class LiveExecution:
    mode = "LIVE"

    def __init__(self, gateway, scope):
        self.gateway = gateway
        self.scope = scope

    def run(self, task, prompt, contract, args):
        from .schemas import OUTPUT

        if OUTPUT.get(task) is not contract or task not in {
            f"P{i:02}" for i in range(1, 12)
        }:
            raise Fault("schema", "Không hỗ trợ tác vụ.", 409)
        spec = contract.model_json_schema()
        defs = spec.get("$defs", {})
        schema = wire(spec, defs)

        consent = self.scope.consent
        if len(prompt.encode()) > consent.context_tokens:
            raise Fault("context", "Vượt cửa sổ ngữ cảnh.", 409)
        # Only internal, bounded prompts may exceed the public request length.
        request = Request(
            task=task,
            prompt=prompt[:50000],
            max_tokens=consent.max_tokens,
            approved_models=[consent.model_id],
            single_attempt=True,
        ).model_copy(update=dict(prompt=prompt, output_schema=schema))
        response = self.gateway.run(request, consent.model_id, scope=self.scope)
        try:
            result = contract.model_validate(
                unpack(response.pop("data"), spec, defs), strict=True
            )
            if task == "P06":
                if result.ordinal != args[0].chapter_outline.ordinal:
                    raise Fault("schema", "Số thứ tự chương không khớp dàn ý.", 502)
                units = len(result.text.split())
                if not 800 <= units <= 1200:
                    raise Fault("incomplete", f"Chương có {units} đơn vị, yêu cầu 800–1.200.", 502)
                import re as _re
                if not _re.search(r'[.!?…][”’"]?\s*$', result.text):
                    raise Fault("incomplete", "Chương thiếu dấu câu kết.", 502)
            elif not verify(task, result, args):
                raise ValueError
        except Fault:
            raise
        except (KeyError, TypeError, ValueError, IndexError):
            raise Fault(
                "schema", "Kết quả LIVE không khớp hợp đồng hoặc trạng thái.", 502
            ) from None
        return result, {
            k: response[k]
            for k in (
                "provider",
                "model",
                "request_id",
                "input_tokens",
                "output_tokens",
                "cost_microusd",
            )
        }
