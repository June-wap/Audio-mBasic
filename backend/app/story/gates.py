"""Offline structural checks before chapter generation and before memory updates."""
import re

from ..ai.contracts import Fault
from . import validators
from .context import count
from .live_execution import verify
from .similarity import canonical


def preflight(data, duration):
    def require(condition, code):
        if not condition:
            raise Fault("preflight", f"Chưa thể viết chương. Kiểm tra {code}.", 409)

    def filled(values):
        return bool(values) and all(v.strip() for v in values)

    ideas, rank, book, outline, hooks = (data[f"P{i:02}"] for i in range(1, 6))
    require(verify("P01", ideas, ()) and verify("P02", rank, (ideas,)), "P02 / lựa chọn ý tưởng")
    idea = next(i for i in ideas.ideas if i.id == rank.recommended_id)
    require(filled(list(idea.model_dump().values())), "P01 / động cơ, xung đột, bước ngoặt, kết")
    require(verify("P03", book, ()), "P03 / trạng thái ban đầu")
    require(filled([book.fixed.setting, book.fixed.timeline_constraints, *book.fixed.world_rules]),
            "P03 / thế giới và thời gian")
    require(all(filled(list(c.model_dump().values())) for c in book.fixed.characters),
            "P03 / định danh, mục tiêu và động cơ")
    require(filled(book.planned_reveals), "P03 / kế hoạch hé lộ")
    require(verify("P04", outline, (book, idea, duration)), "P04 / số chương, thứ tự, nhân vật")
    chapters = outline.chapters
    require(all(p.characters and filled([p.goal, p.transition, *p.events]) for p in chapters),
            "P04 / mục tiêu, sự kiện, chuyển cảnh")
    require(len({canonical(p.goal) for p in chapters}) > 1, "P04 / tiến triển xung đột")
    require(set(chapters[0].required_facts) <= set(book.initial_state.known_facts),
            "P04 / dữ kiện mở đầu")
    require(filled(outline.ending_payoffs) and (not book.initial_state.open_threads
            or any(filled(p.thread_updates) for p in chapters)), "P04 / kế hoạch khép nút thắt")
    require(abs(sum(p.target_units for p in chapters) - duration * 230) <= duration * 23,
            "P04 / độ dài lệch quá 10%")
    require(all(1 <= h.outline_reference <= count(duration) and filled([h.text, h.question])
                for h in hooks.hooks), "P05 / hook và chương tham chiếu")


def chapter(data, number, check):
    """Collect both anchored and unresolved findings. Neither may silently pass."""
    i = int(number)
    ch = data["P06-" + number]
    plan = data["P04"].chapters[i - 1]
    findings = [f.model_dump() for f in validators.validate(ch, plan, data["P03"], live=True, script=True)]
    if (not re.search(r"[ăâêôơưđàáảãạèéẻẽẹìíỉĩịòóỏõọùúủũụỳýỷỹỵạ-ỹ]", ch.text, re.I)
            or any(canonical(data[f"P06-{j:02}"].text) == canonical(ch.text) for j in range(1, i))):
        findings.append(validators.finding(i, "repeat", "medium",
                        "Cần xác minh tiếng Việt hoặc chương trùng.", ch.text[:90],
                        "Đối chiếu ngôn ngữ và các chương trước.").model_dump())
        check = dict(check, passed=False)
    for f in check["issues"]:
        findings.append(dict(f, chapter_id=i))
    if not check["passed"] and not any(f["severity"] in validators.BLOCK for f in findings):
        findings.append(dict(chapter_id=i, severity="medium", type="logic",
                             evidence=check["reason"], required_action="Xác minh lý do P08 chưa đạt."))
    for n, f in enumerate(findings):
        f.update(id=f"{i}-{n}", rule_id=f["type"], preserve="Hồ sơ, dàn ý và phần không có lỗi",
                 dependencies=[p.ordinal for p in data["P04"].chapters[i:]])
    blocked = not check["passed"] or any(f["severity"] in validators.BLOCK for f in findings)
    return findings, blocked


def revise(data, number, report, source, executor):
    from .catalog import render
    from .schemas import Revision
    i = int(number)
    plans = data["P04"].chapters
    ch = data["P06-" + number]
    if not report or report.get("chapter") != i or not report["issues"]:
        raise Fault("rewrite", "Thiếu bằng chứng sửa bản thảo.", 409)
    prompt = render(source["template"], dict(
        chapter=ch.model_dump(), issues=report["issues"], bible=data["P03"].model_dump(),
        previous_state=data["CONTEXT-" + number].story_state.model_dump(),
        next_chapter_constraints=plans[i].model_dump() if i < len(plans) else {}))
    revision, usage = executor.run("P10", prompt, Revision, ())
    return ch.model_copy(update=dict(text=revision.text, summary="", proposed_state_delta={},
                                     thread_updates=[])).model_dump(), usage
