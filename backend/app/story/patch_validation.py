"""Bind a Local P10 patch to one verified finding and a frozen paragraph."""
import re
from dataclasses import dataclass
from typing import Callable, Iterable

from ..ai.contracts import Fault
from . import evidence, validators
from .similarity import canonical, digest


@dataclass(frozen=True)
class PatchTarget:
    finding_id: str
    paragraph_index: int
    start: int
    end: int
    original_span_hash: str
    original_chapter_hash: str
    expected_correction: str
    preservation_constraints: str

    def metadata(self, replacement: str) -> dict:
        return {
            "finding_id": self.finding_id,
            "target_span": dict(paragraph_index=self.paragraph_index, start=self.start, end=self.end),
            "original_span_hash": self.original_span_hash,
            "original_chapter_hash": self.original_chapter_hash,
            "replacement_text": replacement,
            "expected_correction": self.expected_correction,
            "preservation_constraints": self.preservation_constraints,
        }


def paragraph_spans(text: str) -> list[tuple[int, int]]:
    """Return zero-based code-point offsets without including surrounding whitespace."""
    blocks = []
    start = 0
    for separator in [*re.finditer(r"\r?\n[ \t]*\r?\n", text), None]:
        end = separator.start() if separator else len(text)
        block = text[start:end]
        if block.strip():
            blocks.append((start + len(block) - len(block.lstrip()), start + len(block.rstrip())))
        if separator:
            start = separator.end()
    return blocks


def choose_target(text: str, issues: list[dict], ordinal: int, *, verified_only: bool) -> tuple[PatchTarget, dict]:
    spans = paragraph_spans(text)
    words = canonical(text).split()
    candidates = sorted(enumerate(issues), key=lambda entry: -evidence.PRIORITY[entry[1]["severity"]])
    for pos, item in candidates:
        if item["severity"] not in validators.BLOCK or item.get("unverified"):
            continue
        status = item.get("verification_status")
        if (verified_only or status is not None) and status != "VERIFIED":
            continue
        if item.get("chapter_id", ordinal) != ordinal:
            continue
        quote = canonical(item["evidence"]).split()
        if not quote or sum(words[i:i + len(quote)] == quote for i in range(len(words))) != 1:
            continue
        matches = [(index, start, end) for index, (start, end) in enumerate(spans, 1)
                   if evidence.anchored(item["evidence"], text[start:end])]
        correction = (item.get("expected") or item["required_action"]).strip()
        if len(matches) != 1 or not correction:
            continue
        index, start, end = matches[0]
        if len(text[start:end].split()) > 250:
            continue
        return PatchTarget(
            item.get("id") or f"{ordinal}-{pos}", index, start, end, digest(text[start:end]),
            digest(text), correction,
            item.get("preserve") or "Giữ nguyên văn bản ngoài đoạn sửa, hồ sơ, dàn ý và giọng kể.",
        ), item
    raise Fault("rewrite_anchor", "Không có lỗi đã xác minh với bằng chứng nằm trong một đoạn duy nhất.", 409)


def verify_target(text: str, target: PatchTarget) -> None:
    spans = paragraph_spans(text)
    if (target.paragraph_index < 1 or target.paragraph_index > len(spans)
            or spans[target.paragraph_index - 1] != (target.start, target.end)
            or digest(text) != target.original_chapter_hash
            or digest(text[target.start:target.end]) != target.original_span_hash):
        raise Fault("rewrite_patch", "Đoạn đích không còn khớp bản nháp đã xác minh.", 409)


def apply_patch(text: str, target: PatchTarget, index: int, replacement: str) -> str:
    verify_target(text, target)
    if (index != target.paragraph_index or not replacement.strip()
            or len(replacement.split()) > 250 or len(paragraph_spans(replacement)) != 1):
        raise Fault("rewrite_patch", "Sai chỉ số, độ dài hoặc ranh giới của đoạn sửa.", 502)
    return text[:target.start] + replacement + text[target.end:]


def revalidate_patch(
    before: str, after: str, item: dict, inspect: Callable[[str], Iterable[dict]],
) -> None:
    """Reject known new violations and a deterministic target that was not fixed."""
    def key(finding):
        return finding["type"], canonical(finding["evidence"])

    previous = {key(f) for f in inspect(before) if f["severity"] in validators.BLOCK}
    current = {key(f) for f in inspect(after) if f["severity"] in validators.BLOCK}
    if key(item) in previous & current:
        raise Fault("rewrite_patch", "Lỗi mục tiêu vẫn còn sau khi vá đoạn.", 409)
    if current - previous:
        raise Fault("rewrite_patch", "Đoạn sửa tạo vi phạm mới về dàn ý hoặc hồ sơ.", 409)
