import re
from . import catalog, simulation, similarity, validators as checks
from .schemas import OUTPUT, ChapterCheck, Comparison, GlobalCheck, Revision
from ..ai.gateway import Gateway


class Reviewer:
    def __init__(self, prompts):
        self.prompts = prompts
        self.calls = []

    def call(self, task, fixture, **inputs):
        source = self.prompts[task]
        prompt = catalog.render(source["template"], inputs)
        # Large MOCK inputs are indexed by digest. Validators always read full text.
        if len(prompt) > 50000:
            prompt = catalog.render(
                source["template"],
                {k: similarity.digest(str(v)) for k, v in inputs.items()},
            )
        result, usage = Gateway.story_mock(task, prompt, OUTPUT[task], fixture)
        self.calls.append(
            dict(
                task=task,
                version=source["version"],
                sha256=similarity.digest(prompt),
                provider="mock",
                model="fixture",
                **usage,
            )
        )
        return result

    def review(self, q, story, data, text):
        book = data["P03"]
        outline = data["P04"]
        state = book.initial_state
        issues = []
        states = []
        seen = {}
        start = story["stale_from"] or 1
        sections = []
        for item, plan in zip(story["chapters"], outline.chapters, strict=True):
            i = plan.ordinal
            if item["ordinal"] != i:
                raise ValueError("Sai thứ tự chương")
            chapter = data[f"P06-{i:02}"].model_copy(update=dict(text=item["text"]))
            local = checks.validate(chapter, plan, book)
            key = similarity.digest(similarity.canonical(chapter.text))
            if key in seen:
                local.append(
                    checks.finding(
                        i,
                        "duplicate",
                        "high",
                        "Trùng toàn chương.",
                        f"Trùng chương {seen[key]}",
                        "Kiểm tra bản ghép.",
                    )
                )
            seen[key] = i
            sections.append(
                dict(
                    ordinal=i,
                    sha256=similarity.digest(chapter.text),
                    opening=chapter.text[:120],
                    tail=chapter.text[-120:],
                )
            )
            previous = state
            try:
                if i < start:
                    state = data[f"P07-{i:02}"].state
                else:
                    state = simulation.remember(previous, chapter, book, plan).state
            except ValueError as error:
                if not any(x.type == "state" for x in issues):
                    local.append(
                        checks.finding(
                            i,
                            "state",
                            "high",
                            "Không tái lập được trạng thái.",
                            str(error),
                            "Sửa bằng chứng rồi kiểm tra lại.",
                        )
                    )
            states.append(state.model_dump())
            check = self.call(
                "P08",
                ChapterCheck(
                    issues=[
                        x.model_dump(
                            include={"severity", "type", "evidence", "required_action"}
                        )
                        for x in local
                    ],
                    passed=not any(x.severity in checks.BLOCK for x in local),
                    reason="Đối chiếu chương MOCK",
                ),
                chapter=chapter.model_dump(),
                outline=plan.model_dump(),
                fixed_bible=book.fixed.model_dump(),
                previous_state=previous.model_dump(),
            )
            if len(check.issues) != len(local):
                raise ValueError("Sai số lỗi chương")
            issues.extend(local)
        if state.open_threads or state.revealed != book.planned_reveals:
            issues.append(
                checks.finding(
                    0,
                    "thread",
                    "high",
                    "Thiếu lời giải cuối truyện.",
                    str(state.open_threads or book.planned_reveals),
                    "Đối chiếu bí mật và kết thúc.",
                )
            )
        if "mẹ" not in text and "gia đình" not in text:
            issues.append(
                checks.finding(
                    0,
                    "emotion",
                    "medium",
                    "Thiếu liên hệ với động cơ gia đình MOCK.",
                    book.fixed.characters[0].motive,
                    "Kiểm tra động cơ trong bản thảo.",
                )
            )
        fp, matches = similarity.compare_library(
            q,
            dict(
                story, events=similarity.events([c["text"] for c in story["chapters"]])
            ),
            text,
        )
        best = matches[0] if matches else {}
        comparison = self.call(
            "P11",
            Comparison(
                decision=best.get("decision", "distinct"),
                similarities=best.get("plot", []),
                differences=best.get("different", []),
                reason="Đối chiếu cục bộ theo văn bản và cốt truyện MOCK.",
            ),
            candidate_fingerprint=fp,
            nearest_matches=matches[:5],
        )
        if comparison.decision != "distinct":
            issues.append(
                checks.finding(
                    0,
                    "similarity",
                    "critical" if comparison.decision == "reject" else "high",
                    "Giống truyện trong kho.",
                    f"{best['title']} · n-gram {best['ngram']}",
                    "So sánh trực tiếp hai bản thảo.",
                )
            )
        scores = checks.scoring(issues)
        report = self.call(
            "P09",
            GlobalCheck(
                scores=scores,
                issues=issues,
                coverage="MOCK · Quét toàn văn bằng quy tắc cục bộ. P09 dùng chỉ mục chương.",
                passed=checks.passed(scores, issues),
            ),
            full_script_or_indexed_sections=sections,
            bible=book.model_dump(),
            outline=outline.model_dump(),
            states=[s["summary"] for s in states],
        )
        valid = not any(
            x.type
            in {
                "character",
                "timeline",
                "world",
                "event",
                "state",
                "thread",
                "duplicate",
            }
            for x in issues
        )
        return dict(
            report.model_dump(),
            mode="MOCK",
            version=story["version"],
            fingerprint=fp,
            threshold=checks.THRESHOLD,
            total=sum(scores.values()),
            limits=checks.LIMITS,
            matches=matches,
            comparison=comparison.model_dump(),
            states=states if valid else [],
            state_valid=valid,
            rechecked_from=start,
            calls=self.calls,
        )

    def rewrite(self, story, report, data):
        changes = {}
        book = data["P03"]
        plans = data["P04"].chapters
        for item in story["chapters"]:
            i = item["ordinal"]
            local = [x for x in report["issues"] if x["chapter_id"] == i]
            if not local:
                continue
            text = item["text"]
            # Only repair known fixture typos, the planned date and exact repeats.
            for wrong, right in checks.bad_names(text, book):
                if wrong in {"Minh Anh", "Hải Nam"}:
                    text = re.sub(r"\b" + re.escape(wrong) + r"\b", right, text)
            event = plans[i - 1].events[0]
            if event not in text and event.startswith(f"Ngày {i},"):
                text = re.sub(
                    r"\bNgày \d+" + re.escape(event[len(f"Ngày {i}") :]),
                    lambda _: event,
                    text,
                    count=1,
                )
            repeats = set(checks.repetitions(text))
            kept = []
            for paragraph in text.split("\n\n"):
                if paragraph not in repeats or paragraph not in kept:
                    kept.append(paragraph)
            text = "\n\n".join(kept)
            if text == item["text"]:
                continue
            ch = data[f"P06-{i:02}"].model_copy(update=dict(text=text))
            remaining = {x.id for x in checks.validate(ch, plans[i - 1], book)}
            prior = book.initial_state if i == 1 else data[f"P07-{i - 1:02}"].state
            revision = self.call(
                "P10",
                Revision(
                    text=text,
                    resolved_issue_ids=[
                        x["id"] for x in local if x["id"] not in remaining
                    ],
                    remaining_issues=sorted(remaining),
                ),
                chapter=item,
                issues=local,
                bible=book.model_dump(),
                previous_state=prior.model_dump(),
                next_chapter_constraints=plans[i].model_dump()
                if i < len(plans)
                else {},
            )
            changes[i] = revision.text
            break
        return changes
