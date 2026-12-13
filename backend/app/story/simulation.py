"""Vietnamese synthetic fixtures to exercise length, structure and state transitions."""

import random
from .schemas import (
    Selection,
    Ideas,
    Ranking,
    Bible,
    Outline,
    Hooks,
    Context,
    Chapter,
    Memory,
)


def ideas(choice: Selection):
    objects = ["chiếc la bàn gỗ", "bức ảnh bạc màu", "lá thư không dấu"]
    locations = ["bến đò", "nhà lưu trữ", "trạm đèn"]
    return Ideas(
        ideas=[
            dict(
                id=str(i),
                title=f"{obj.capitalize()} ở {choice.setting} · {choice.seed}",
                hook=f"Ai đã để lại {obj} trước cửa {locations[i]}? Minh An nhận ra nét chữ của mẹ.",
                premise=f"{choice.genre} · {choice.trope}. Một dấu vết đưa Minh An trở về {choice.setting}.",
                protagonist_goal="Tìm người gửi",
                antagonist_motive="Bảo vệ danh tính người đưa tin",
                central_conflict=f"Phải tìm ra bí mật của {locations[i]} trước lúc triều lên",
                stakes="Hồ sơ có thể bị ngập",
                twist=[
                    "Người đưa tin là mẹ An",
                    "Ảnh được chụp ngày mai",
                    "Thư do em An viết",
                ][i],
                ending=choice.ending,
                distinctive_element=obj,
            )
            for i, obj in enumerate(objects)
        ]
    )


def rank(data: Ideas, seed):
    rng = random.Random(seed)
    reviews = []
    for idea in data.ideas:
        parts = [rng.randint(limit // 2, limit) for limit in (20, 25, 20, 25, 10)]
        reviews.append(
            dict(
                id=idea.id,
                score=sum(parts),
                blocking=False,
                issues=[],
                reason="MOCK · Điểm thử theo seed (mở, logic, tiềm năng, khác biệt, audio) "
                + str(parts),
            )
        )
    ordered = sorted(reviews, key=lambda r: -r["score"])
    for r in ordered[1:]:
        r["issues"] = ["Không chọn do thứ hạng thử thấp hơn hoặc đồng điểm."]
    return Ranking(reviews=ordered, recommended_id=ordered[0]["id"])


def bible(choice, idea):
    people = [
        dict(
            id="an",
            name="Minh An",
            goal=idea.protagonist_goal,
            motive="Tìm lại gia đình",
        ),
        dict(id="lam", name="Hải Lâm", goal="Giữ hồ sơ", motive=idea.antagonist_motive),
    ]
    rules = [choice.rule, "Cửa kho chỉ mở khi nước rút."]
    return Bible(
        fixed=dict(
            characters=people,
            setting=choice.setting,
            world_rules=rules,
            pov=choice.pov,
            timeline_constraints="Mỗi ngày một chặng theo thứ tự tăng dần",
        ),
        initial_state=dict(
            character_states={"an": "Vừa trở về", "lam": "Đang trực kho"},
            relationships={"an/lam": "Bạn cũ"},
            known_facts=[idea.premise],
            resources=[idea.distinctive_element],
            open_threads=[idea.central_conflict],
            timeline=[],
            revealed=[],
            summary="",
            world_rules=rules,
        ),
        planned_reveals=[idea.twist],
    )


def count(duration):
    return round(duration * 230 / 1000)


def outline(book, idea, duration):
    n = count(duration)
    base, extra = divmod(duration * 230, n)
    goals = [
        "Tìm dấu vết",
        "Đọc bản đồ",
        "Gặp người lái đò",
        "Đối chiếu nhật ký",
        "Kiểm tra chân cầu",
        "Tìm mốc nước",
        "Đọc sổ trực",
        "Tìm nhân chứng",
        "Xác định lối vào",
        "Kiểm tra con dấu",
        "Ghép lại tấm ảnh",
        "Tìm chìa khóa",
        "Chờ triều rút",
        "Mở cửa kho",
    ]
    plans = []
    for day in range(1, n + 1):
        goal = goals[day - 1] if day < n else "Mở cửa kho và tìm người gửi"
        event = f"Ngày {day}, Minh An và Hải Lâm cùng thực hiện kế hoạch “{goal}” tại {book.fixed.setting}."
        if day == n:
            event += f" {idea.twist}. Hai người ghi lại kết cục {idea.ending.lower()}."
        plans.append(
            dict(
                ordinal=day,
                target_units=base + int(day <= extra),
                goal=goal,
                events=[event],
                characters=[p.id for p in book.fixed.characters],
                required_facts=[plans[-1]["events"][0]] if plans else [],
                thread_updates=book.initial_state.open_threads if day == n else [],
                transition=f"Ngày {day + 1}" if day < n else "Kết thúc",
            )
        )
    return Outline(chapters=plans, ending_payoffs=book.initial_state.open_threads)


def hooks(idea):
    return Hooks(
        hooks=[
            dict(
                text=idea.hook + " " + question, question=question, outline_reference=1
            )
            for question in [
                "Vì sao bà im lặng?",
                "Ai đã nhận ra dấu hiệu ấy?",
                "Bí mật nằm ở đâu?",
            ]
        ]
    )


def context(book, plan, state, previous, opening):
    if len(state.timeline) + 1 != plan.ordinal or not set(plan.required_facts) <= set(
        state.known_facts
    ):
        raise ValueError("Sai thứ tự chương hoặc thiếu dữ kiện.")
    return Context(
        fixed_bible=book.fixed,
        story_state=state,
        chapter_outline=plan,
        previous_summary=state.summary,
        previous_tail=previous.text[-500:] if previous else "",
        target_units=plan.target_units,
        approved_hook_if_first=opening if not previous else "",
    )


def write(ctx):
    plan = ctx.chapter_outline
    event = plan.events[0]
    pieces = [ctx.approved_hook_if_first, event]
    # Deterministic scene variations exercise segmentation and export sizes.
    rng = random.Random(event)
    places = [
        "ven sông",
        "cuối ngõ",
        "bờ kè",
        "sân đình",
        "chân cầu",
        "trước cửa kho",
        "đường làng",
        "bến cá",
    ]
    traces = [
        "mảnh giấy",
        "tấm thẻ",
        "đường phấn",
        "dấu mực",
        "vết chân",
        "vết xước",
        "mẩu vải",
        "nét bút",
    ]
    actions = [
        "soi đèn",
        "lật sổ",
        "dừng bước",
        "nhìn kỹ",
        "ngồi xuống",
        "cúi đầu",
        "lùi lại",
    ]
    scenes = [
        f"Ở {p}, Minh An {a} để nhìn rõ {t}. Hải Lâm ghi lại dấu vết thứ {{}} vào sổ tay."
        for p in places
        for t in traces
        for a in actions
    ]
    rng.shuffle(scenes)
    end = "Cả hai ghi nhớ điều vừa biết và cùng rời bến khi chiều xuống."
    units = len((" ".join(pieces) + " " + end).split())
    for index, scene in enumerate(scenes, 1):
        if units + len(scene.split()) > ctx.target_units:
            break
        pieces.append(scene.format(index))
        units += len(scene.split())
    text = "\n\n".join(filter(None, pieces + [end]))
    return Chapter(
        ordinal=plan.ordinal,
        text=text,
        summary=event,
        proposed_state_delta={p: event for p in plan.characters},
        thread_updates=plan.thread_updates,
    )


def inspect_chapter(chapter, plan, book):
    from .schemas import ChapterCheck

    issues = []
    for person in book.fixed.characters:
        if person.id in plan.characters and person.name not in chapter.text:
            issues.append(
                dict(
                    severity="high",
                    type="character",
                    evidence=person.id,
                    required_action="Đối chiếu tên với hồ sơ.",
                )
            )
    if chapter.ordinal != plan.ordinal or any(
        event not in chapter.text for event in plan.events
    ):
        issues.append(
            dict(
                severity="high",
                type="timeline",
                evidence=plan.goal,
                required_action="Đối chiếu sự kiện với dàn ý.",
            )
        )
    if not 800 <= len(chapter.text.split()) <= 1200:
        issues.append(
            dict(
                severity="high",
                type="length",
                evidence=str(len(chapter.text.split())),
                required_action="Kiểm tra độ dài phân đoạn.",
            )
        )
    return ChapterCheck(
        issues=issues,
        passed=not issues,
        reason="MOCK · Chỉ kiểm tra cấu trúc, nhân vật và sự kiện.",
    )


def remember(previous, chapter, book, plan):
    if chapter.ordinal != len(previous.timeline) + 1 or chapter.ordinal != plan.ordinal:
        raise ValueError("Dòng thời gian không liên tục.")
    event = plan.events[0]
    changes = []
    state = previous.model_copy(deep=True)
    if (
        event not in chapter.text
        or chapter.summary != event
        or chapter.thread_updates != plan.thread_updates
        or set(chapter.proposed_state_delta) != set(previous.character_states)
        or previous.world_rules != book.fixed.world_rules
        or previous.relationships != book.initial_state.relationships
    ):
        raise ValueError("Trạng thái thiếu bằng chứng hoặc mâu thuẫn với hồ sơ.")
    for person, value in chapter.proposed_state_delta.items():
        if value != event:
            raise ValueError("Thay đổi nhân vật không có bằng chứng.")
        changes.append(
            dict(
                entity_id=person,
                field="character_states",
                old_value=previous.character_states[person],
                new_value=value,
                evidence=event,
            )
        )
        state.character_states[person] = value
    state.timeline.append(event)
    state.known_facts.append(event)
    state.summary = chapter.summary
    for thread in chapter.thread_updates:
        state.open_threads.remove(thread)
    for secret in book.planned_reveals:
        if secret in chapter.text and secret not in state.revealed:
            if state.open_threads:
                raise ValueError("Tiết lộ bí mật quá sớm.")
            state.revealed.append(secret)
    return Memory(
        changes=changes,
        open_threads=state.open_threads,
        closed_threads=chapter.thread_updates,
        conflicts=[],
        summary=chapter.summary,
        state=state,
    )
