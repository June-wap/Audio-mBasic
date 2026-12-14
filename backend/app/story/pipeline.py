import hashlib
import json
from .context import count, context
from .execution import Execution, MockExecution
from .catalog import history, render
from .schemas import OUTPUT, Selection, Script, Manifest
from ..db import transaction


def stages(duration):
    seq = ["SELECTION", "P01", "P02", "P03", "P04", "P05"]
    for i in range(1, count(duration) + 1):
        seq.extend(f"{name}-{i:02}" for name in ("CONTEXT", "P06", "P08", "P07"))
    return seq + ["ASSEMBLY", "EXPORT"]


def unpack(records):
    return {
        name: OUTPUT[name.split("-")[0]].model_validate(value["data"])
        for name, value in records.items()
    }


def assemble(texts):
    script = "\n\n".join(texts)
    return Script(full_script=script, units=len(script.split()), chapters=len(texts))


def accounting(q, sid):
    return [
        dict(r)
        for r in q(
            """SELECT provider,model,SUM(input_tokens) input_tokens,SUM(output_tokens) output_tokens,COALESCE(SUM(cost_microusd),0) cost_microusd FROM usage WHERE story_id=? GROUP BY provider,model ORDER BY provider,model""",
            sid,
        )
    ]


def manifest(story, version, script, prompts, usage):
    mode = "LIVE" if any(u["provider"] != "mock" for u in usage) else "MOCK"
    sources = {u["provider"] for u in usage}
    if sources == {"local_llm"}:
        mode = "LOCAL"
    elif sources == {"openai_account"}:
        mode = "ACCOUNT"
    elif "gemini_free" in sources or sources == {"openai_account", "local_llm"}:
        mode = "HYBRID"
    return Manifest(
        simulation=mode == "MOCK",
        mode=mode,
        usage=usage,
        story_id=story,
        version=version,
        chapters=script.chapters,
        units=script.units,
        prompt_versions={k: v["version"] for k, v in prompts.items()},
        cost_microusd=sum(u["cost_microusd"] for u in usage),
        files=["full_script.txt", "full_script.json", "manifest.json"],
        sha256=hashlib.sha256(script.full_script.encode()).hexdigest(),
    )


def execute(task, records, executor: Execution | None = None):
    executor = executor or MockExecution()
    args = ()
    cfg = json.loads(task["config_snapshot"])
    if cfg["engine"] != "story_" + executor.mode.lower():
        raise ValueError("Chế độ thực thi không khớp.")
    stage = task["stage"]
    name, _, num = stage.partition("-")
    duration = cfg["duration"]
    story = task["story_id"]
    sequence = stages(duration)
    if (
        list(records) != sequence[: task["unit_index"]]
        or sequence[task["unit_index"]] != stage
    ):
        raise ValueError("Checkpoint không đúng thứ tự.")
    data = unpack(records)
    gated = bool(cfg.get("writing_contract") or cfg.get("preset"))
    if gated:
        from .gates import preflight
        if stage in ("CONTEXT-01", "P06-01"):
            preflight(data, duration, quality_ext_inputs=cfg.get("writing_contract"))
    prompt = None
    usage = None
    inputs = {}
    choice = Selection.model_validate(cfg["selection"])
    if name == "SELECTION":
        result = choice
    elif name == "P01":
        inputs = dict(
            genre_config=choice.model_dump(),
            recent_fingerprints=cfg["recent"],
            duration=duration,
            genre_rules=choice.rule,
        )
        args = (choice,)
    elif name == "P02":
        inputs = dict(
            ideas=data["P01"].model_dump()["ideas"], recent_matches=cfg["recent"]
        )
        args = (
            data["P01"],
            choice.seed,
        )
    elif name in ("P03", "P04", "P05"):
        idea = next(i for i in data["P01"].ideas if i.id == data["P02"].recommended_id)
        if name == "P03":
            inputs = dict(selected_idea=idea.model_dump(), genre_rules=choice.rule)
            args = (
                choice,
                idea,
            )
        elif name == "P04":
            inputs = dict(
                bible=data["P03"].model_dump(),
                idea=idea.model_dump(),
                target_units=duration * 230,
            )
            args = (
                data["P03"],
                idea,
                duration,
            )
        else:
            inputs = dict(
                idea=idea.model_dump(),
                bible=data["P03"].model_dump(),
                outline=data["P04"].model_dump(),
            )
            args = (idea,)
    elif num:
        i = int(num)
        book = data["P03"]
        plan = data["P04"].chapters[i - 1]
        state = book.initial_state if i == 1 else data[f"P07-{i - 1:02}"].state
        if name == "CONTEXT":
            result = context(
                book,
                plan,
                state,
                data.get(f"P06-{i - 1:02}"),
                data["P05"].hooks[0].text,
            )
        elif name == "P06":
            ctx = data["CONTEXT-" + num]
            inputs = ctx.model_dump()
            if cfg.get("writing_contract"):
                frozen = cfg["writing_contract"]
                if frozen.get("extension_snapshot_hash"):
                    from .context import build_budgeted_context
                    focused = build_budgeted_context(
                        book, plan, state, data.get(f"P06-{i - 1:02}"), data["P05"].hooks[0].text,
                        genres=frozen["genres"])
                    # The full checkpoint, timeline, open threads and world rules
                    # remain authoritative. Scope only the P06 wire payload.
                    inputs["previous_summary"] = focused.previous_summary
                    inputs["previous_tail"] = focused.previous_tail
                    inputs["story_state"]["known_facts"] = list(dict.fromkeys(
                        [*plan.required_facts, *focused.story_state.known_facts]))
                ids = set(plan.characters)
                inputs["fixed_bible"]["characters"] = [
                    c for c in inputs["fixed_bible"]["characters"] if c["id"] in ids]
                inputs["story_state"]["character_states"] = {
                    k: v for k, v in state.character_states.items() if k in ids}
            args = (ctx,)
        elif name == "P08":
            chapter = data["P06-" + num]
            inputs = dict(
                chapter=chapter.model_dump(),
                outline=plan.model_dump(),
                fixed_bible=book.fixed.model_dump(),
                previous_state=state.model_dump(),
            )
            args = (chapter, plan, book)
            if gated:
                from .gates import mechanical_findings
                violations = list(mechanical_findings(chapter.text, data["P04"], book, i))
                if violations:
                    result = OUTPUT["P08"](issues=violations, passed=False,
                                           reason="Kiểm tra cơ học trước khi gọi reviewer.")
                    inputs = {}
        else:
            if executor.mode == "MOCK" and not data["P08-" + num].passed:
                raise ValueError("Chương không khớp hồ sơ hoặc dàn ý.")
            chapter = data["P06-" + num]
            inputs = dict(
                previous_state=state.model_dump(),
                accepted_chapter=chapter.model_dump(),
                fixed_bible=book.fixed.model_dump(),
            )
            args = (
                state,
                chapter,
                book,
                plan,
            )
    elif name == "ASSEMBLY":
        total = count(duration)
        last = data[f"P07-{total:02}"].state
        if executor.mode == "MOCK" and (
            last.open_threads or last.revealed != data["P03"].planned_reveals
        ):
            raise ValueError("Còn nút thắt chưa giải quyết.")
        result = assemble([data[f"P06-{i:02}"].text for i in range(1, total + 1)])
    elif name == "EXPORT":
        with transaction() as q:
            result = manifest(
                story, 1, data["ASSEMBLY"], history(q, story), accounting(q, story)
            )
    else:
        raise ValueError("Bước không hợp lệ.")
    if inputs:
        with transaction() as q:
            source = history(q, story)[name]
        text = render(source["template"], inputs)
        if gated and name == "P06":
            from .gates import draft_constraints
            constraints = draft_constraints(data["P04"], int(num), plan.target_units)
            text += ("\nforbidden_future_events: chưa cho các sự kiện sau xảy ra ở chương này. "
                     "Có thể nhắc luật hoặc dự báo. Phân bổ khoảng bốn nhịp để hoàn thành đủ chương "
                     "mà không mượn sự kiện chương sau.\n" + json.dumps(constraints, ensure_ascii=False))
        if executor.mode == "LIVE":
            from .live_execution import instructions

            text += instructions(name, duration, script=False)
        result, usage = executor.run(name, text, OUTPUT[name], args)
        if (cfg.get("writing_contract") or cfg.get("preset")) and name in ("P02", "P03", "P04", "P05"):
            # Validate the candidate before freezing this step, so failed plans
            # can be corrected without replaying earlier accepted stages.
            preflight({**data, name: result}, duration, partial=True,
                      quality_ext_inputs=cfg.get("writing_contract"))
        prompt = dict(
            task=name,
            version=source["version"],
            sha256=getattr(executor, "prompt_hash", hashlib.sha256(text.encode()).hexdigest()),
        )
    output = dict(
        simulation=executor.mode == "MOCK",
        mode=executor.mode,
        stage=stage,
        data=OUTPUT[name].model_validate(result).model_dump(),
        prompt=prompt,
        usage=usage,
    )
    if name == "P02":
        output["selected"] = next(
            i.model_dump() for i in data["P01"].ideas if i.id == result.recommended_id
        )
    return output
