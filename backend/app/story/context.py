from .schemas import Context


def count(duration):
    return round(duration * 230 / 1000)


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
