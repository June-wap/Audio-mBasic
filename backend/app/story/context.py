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


def build_budgeted_context(book, plan, state, previous, opening, *, genres=(), token_budget=2400):
    """CR-Q3-001: Opt-in token-budgeted chapter context compatible with schemas.Context."""
    from .quality_ext.structured_memory import (
        DynamicStoryStateExt,
        ImmutableBibleView,
        build_chapter_context,
    )
    bible_view = ImmutableBibleView.from_bible(book)
    ext_state = DynamicStoryStateExt.from_codex_state(state, genres=list(genres))
    packet = build_chapter_context(
        bible=bible_view,
        state=ext_state,
        plan=plan,
        previous_summary=state.summary,
        token_budget=token_budget,
        previous_tail=previous.text[-500:] if previous else "",
        approved_hook_if_first=opening if not previous else "",
    )
    return Context.model_validate(packet.to_codex_context_dict(book))
