"""Versioned, one-call LIVE review checkpoints. No network in commit()."""

import json
from time import time
from uuid import uuid4
from . import evidence, catalog, validators as rules, similarity, storage
from .schemas import Finding, State, OUTPUT
from .live_execution import instructions
from ..db import transaction
from ..ai.contracts import Fault


_ISSUE_CATEGORY_ALIASES = {
    "narrative_voice": "audio_prose",
    "style": "audio_prose",
    "dialogue": "audio_prose",
    "prose": "audio_prose",
    "repetition": "pacing",
    "character_motivation": "character",
    "character_state": "character",
    "plot_threads": "ending",
    "ending_payoff": "ending",
    "knowledge_state": "logic",
    "foreshadowing": "logic",
}


def issue(i, kind, severity, description, evidence, action, *, script=True):
    if script:
        kind = _ISSUE_CATEGORY_ALIASES.get(kind, kind)
    if kind not in rules.LIMITS and kind not in (
        "world",
        "timeline",
        "state",
        "event",
        "thread",
        "repeat",
        "duplicate",
        "similarity",
        "length",
        "punctuation",
    ):
        kind = "logic"
    return rules.finding(i, kind, severity, description, evidence, action).model_dump()


def reusable_prefix(chapters, data, end):
    # local.advance verifies the complete pinned checkpoint chain before evaluate.
    return len(chapters) >= end and all(
        c["ordinal"] == n and c["version"] == 1 and c["text"] == data[f"P06-{n:02}"].text
        for n, c in enumerate(chapters[:end], 1)
    )


def library_decision(matches):
    priority = {"distinct": 0, "review": 1, "reject": 2}
    decision = max((m["decision"] for m in matches), key=priority.__getitem__, default="distinct")
    return OUTPUT["P11"](
        decision=decision,
        similarities=sorted({r for m in matches for r in m["reasons"]}),
        differences=[],
        reason="Đối chiếu SHA256, n-gram, SimHash và cốt truyện trong kho nội bộ.",
    )


def rewrite_target(issues):
    priority = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    local = [f for f in issues if f["chapter_id"]]
    if not local:
        return None
    return min(local, key=lambda f: (priority[f["severity"]], f["chapter_id"]))["chapter_id"]


def evaluate(story, previous, stage, data, prompts, executor):
    text = "\n\n".join(c["text"] for c in story["chapters"])
    script = story["mode"] in ("LOCAL", "ACCOUNT", "HYBRID")
    from functools import partial
    make_issue = partial(issue, script=script)
    preset = script and bool(getattr(executor, "config", {}).get("preset"))
    contract = getattr(executor, "config", {}).get("writing_contract") or {}
    book = data["P03"]
    outline = data["P04"]
    if stage == "CHECK":
        with transaction() as q:
            fp, matches = similarity.compare_library(
                q,
                dict(
                    story,
                    events=similarity.events([c["text"] for c in story["chapters"]]),
                ),
                text,
            )
        return dict(
            mode=story["mode"],
            simulation=False,
            version=story["version"],
            fingerprint=fp,
            matches=matches,
            issues=[],
            states=[],
            calls=[],
            passed=False,
            state_valid=False,
            next="P08-01",
        )
    report = dict(previous)
    if report["fingerprint"]["sha256"] != similarity.digest(text):
        raise Fault("version", "Checksum thay đổi.", 409)
    task, _, number = stage.partition("-")

    def call(args=(), **inputs):
        if preset and task in ("P07", "P08") and reusable_prefix(story["chapters"], data, int(number)):
            cached = data[stage]
            if task == "P07":
                from .live_execution import verify

                if not verify(task, cached, args):
                    raise Fault("checkpoint", "Bộ nhớ không khớp chương.", 409)
            report.setdefault("reused", []).append(stage)
            return cached
        source = prompts[task]
        prompt = catalog.render(source["template"], inputs)
        if executor.mode == "LIVE":
            prompt += instructions(task, story["duration"], script=False)
        result, usage = executor.run(task, prompt, OUTPUT[task], args)
        report["calls"].append(
            dict(
                task=task,
                version=source["version"],
                sha256=getattr(executor, "prompt_hash", similarity.digest(prompt)),
                **usage,
            )
        )
        return result

    issues = report["issues"]
    if task in ("P08", "P07", "P10"):
        i = int(number)
        item = story["chapters"][i - 1]
        original = data[f"P06-{number}"]
        ch = original.model_copy(update={"text": item["text"]})
        if item["text"] != original.text:
            ch = ch.model_copy(
                update=dict(summary="", proposed_state_delta={}, thread_updates=[])
            )
        plan = outline.chapters[i - 1]
        prior = (
            book.initial_state
            if i == 1
            else State.model_validate(report["states"][i - 2])
        )
        if task == "P08":
            check = call(
                (ch, plan, book),
                chapter=ch.model_dump(),
                outline=plan.model_dump(),
                fixed_bible=book.fixed.model_dump(),
                previous_state=prior.model_dump(),
            )
            if item["version"] == 1:
                initial = data[f"P08-{number}"]
                for f in initial.issues:
                    if f.severity in rules.BLOCK and f not in check.issues:
                        issues.append(
                            make_issue(
                                i,
                                f.type,
                                f.severity,
                                f.type,
                                f.evidence,
                                f.required_action,
                            )
                        )
                if not initial.passed and check.passed:
                    issues.append(
                        make_issue(
                            i,
                            "logic",
                            "high",
                            "P08 ban đầu chưa đạt.",
                            initial.reason,
                            "Rà soát chương.",
                        )
                    )
            for f in check.issues:
                issues.append(
                    make_issue(i, f.type, f.severity, f.type, f.evidence, f.required_action)
                )
            if not check.passed:
                issues.append(
                    make_issue(
                        i,
                        "logic",
                        "high",
                        "P08 chưa đạt.",
                        check.reason,
                        "Rà soát chương.",
                    )
                )
            issues.extend(
                x.model_dump() for x in rules.validate(ch, plan, book, live=True, script=script)
            )
            report["next"] = "P07-" + number
        elif task == "P07":
            memory = call(
                (prior, ch, book, plan),
                previous_state=prior.model_dump(),
                accepted_chapter=ch.model_dump(),
                fixed_bible=book.fixed.model_dump(),
            )
            report["states"].append(memory.state.model_dump())
            report["next"] = f"P08-{i + 1:02}" if i < len(outline.chapters) else "P09"
        else:
            local = [x for x in issues if x["chapter_id"] == i]
            if not local or report["passed"]:
                raise Fault("rewrite", "Không có lỗi cần sửa.", 409)
            revision = call(
                chapter=dict(item, outline=plan.model_dump()) if script else item,
                issues=[evidence.instruction(f, contract, len(outline.chapters)) for f in local] if contract else local,
                bible=book.model_dump(),
                previous_state=prior.model_dump(),
                next_chapter_constraints=outline.chapters[i].model_dump()
                if i < len(outline.chapters)
                else {},
            )
            if script and not 800 <= len(revision.text.split()) <= 1200:
                raise Fault("incomplete", "Bản sửa ngoài khoảng độ dài.", 409)
            report["revision"] = revision.model_dump()
    elif task == "P09":
        raw_states = report["states"]
        compact_states = [
            {
                "character_states": s.get("character_states", {}),
                "timeline": s.get("timeline", []) if idx == len(raw_states) - 1 else s.get("timeline", [])[-1:],
                "known_facts": s.get("known_facts", []) if idx == len(raw_states) - 1 else [],
                "open_threads": s.get("open_threads", []),
                "revealed": s.get("revealed", []) if idx == len(raw_states) - 1 else [],
            }
            for idx, s in enumerate(raw_states)
        ]
        review = call(
            full_script_or_indexed_sections=[
                dict(ordinal=c["ordinal"], text=c["text"]) for c in story["chapters"]
            ],
            bible=book.model_dump(),
            outline=outline.model_dump(),
            states=compact_states,
        )
        if contract and not review.coverage.strip():
            raise Fault("review", "Chưa xác định phạm vi kiểm duyệt.", 409)
        for f in review.issues:
            if not 0 <= f.chapter_id <= len(outline.chapters):
                raise Fault("schema", "Vị trí lỗi không hợp lệ.", 502)
            if contract and f.severity in rules.BLOCK:
                source = story["chapters"][f.chapter_id-1]["text"] if f.chapter_id else text
                if not evidence.anchored(f.evidence, source):
                    report.setdefault("unverified", []).append(f.model_dump())
            issues.append(
                make_issue(
                    f.chapter_id,
                    f.type,
                    f.severity,
                    f.description,
                    f.evidence,
                    f.required_action,
                )
            )
        if contract:
            issues[:] = evidence.distinct(issues, contract)
        if (not review.passed or not rules.passed(review.scores, review.issues)) and not (
                contract and any(f.severity in rules.BLOCK for f in review.issues)):
            issues.append(
                make_issue(
                    0,
                    "logic",
                    "high",
                    "P09 chưa đạt.",
                    str(sum(review.scores.values())),
                    "Rà soát toàn truyện.",
                )
            )
        last = report["states"][-1]
        if last["open_threads"] or set(last["revealed"]) != set(book.planned_reveals):
            issues.append(
                make_issue(
                    len(outline.chapters),
                    "thread",
                    "high",
                    "Còn nút thắt.",
                    str(last["open_threads"] or book.planned_reveals),
                    "Hoàn tất lời giải.",
                )
            )
        scores = review.scores
        if script:
            report["raw_reviewer_scores"] = scores
            ceiling = rules.scoring([Finding.model_validate(f) for f in issues])
            scores = {k: min(v, ceiling[k]) for k, v in scores.items()}
        report.update(next="P11", coverage=review.coverage, reviewer_scores=scores)
    elif task == "P11":
        matches = report["matches"]
        comparison = library_decision(matches) if preset else call(
            candidate_fingerprint=dict(
                report["fingerprint"],
                features=similarity.plot(story["bible"]),
                events=[p.goal for p in outline.chapters],
                ending=story["selection"]["ending"],
            ),
            nearest_matches=[
                {k: v for k, v in m.items() if k not in ("title", "story_id")}
                for m in matches[:5]
            ],
        )
        if comparison.decision != "distinct" or any(
            m["decision"] != "distinct" for m in matches
        ):
            issues.append(
                make_issue(
                    0,
                    "similarity",
                    "high",
                    "Cần đối chiếu kho.",
                    similarity.evidence(matches[0])
                    if matches and matches[0]["decision"] != "distinct"
                    else comparison.reason,
                    "Rà soát trùng lặp.",
                )
            )
        findings = [Finding.model_validate(f) for f in issues]
        scores = rules.scoring(findings)
        valid = not any(
            x.severity in rules.BLOCK and x.type != "similarity" for x in findings
        )
        divergence = None
        if script and report.get("raw_reviewer_scores"):
            from .quality_ext.contracts import ExtendedFinding
            from .quality_ext.quality_calibration import diagnose_score_divergence
            ext_findings = [
                ExtendedFinding(
                    finding_id=f.id,
                    rule_id=evidence.rule_id(f.model_dump(), contract),
                    category=f.type,
                    severity=f.severity,
                    chapter_id=f.chapter_id,
                    evidence=f.evidence,
                    actual_behavior=f.description,
                    revision_instruction=f.required_action,
                    verification_status="UNVERIFIED"
                    if any(u.get("evidence") == f.evidence for u in report.get("unverified", []))
                    else "CONFIRMED",
                )
                for f in findings
            ]
            divergence = diagnose_score_divergence(
                reviewer_scores=report["raw_reviewer_scores"],
                final_scores=scores,
                findings=ext_findings,
            ).model_dump(mode="json")
        report.update(
            comparison=comparison.model_dump(),
            scores=scores,
            total=sum(scores.values()),
            limits=rules.LIMITS,
            threshold=rules.THRESHOLD,
            passed=valid and rules.passed(scores, findings)
            and (not script or rules.passed(report["reviewer_scores"], findings)),
            state_valid=valid,
            next="CHECK",
            **({"divergence_diagnostics": divergence} if divergence is not None else {}),
        )
    else:
        raise Fault("stage", "Sai bước kiểm duyệt.", 409)
    for n, f in enumerate(issues):
        f["id"] = f"{f['chapter_id']}-{n}"
    return report


def commit(q, story, stage, report):
    sid, v = story["id"], story["version"]
    row = q("SELECT rounds FROM quality_runs WHERE story_id=?", sid).first()
    rounds = row["rounds"] if row else 0
    state = "LIVE_CHECK"
    if stage == "P11":
        state = "READY" if report["passed"] else "NEEDS_REVIEW"
        if report["state_valid"]:
            q(
                "UPDATE stories SET stale_from=NULL,state_json=? WHERE id=?",
                json.dumps(report["states"][-1]),
                sid,
            )
        if not report["passed"] and rounds < 2 and not report.get("unverified"):
            target = rewrite_target(report["issues"]) if story["mode"] != "LIVE" else next(
                (f["chapter_id"] for f in report["issues"] if f["chapter_id"]), None
            )
            if target:
                report["next"] = f"P10-{target:02}"
        if story["mode"] in ("LOCAL", "ACCOUNT", "HYBRID") and not report["passed"] and report["next"] == "CHECK":
            report["next"] = "BLOCKED"
    elif stage.startswith("P10-"):
        if rounds >= 2:
            raise Fault("limit", "Đã đủ hai vòng sửa.", 409)
        i = int(stage[4:])
        item = story["chapters"][i - 1]
        text = report.pop("revision")["text"]
        if text.strip() and text != item["text"] and len(text) <= 50000:
            after = storage.edit(q, item["id"], text, item["version"])
        else:
            after = v
        rounds += 1
        q(
            "INSERT INTO rewrites VALUES(?,?,?,?,?)",
            sid,
            rounds,
            v,
            after,
            json.dumps(dict(chapter=i, calls=[report["calls"][-1]])),
        )
        report["next"] = "CHECK"
        state = "NEEDS_REVIEW"
    report["nonce"] = uuid4().hex
    q("UPDATE stories SET approved_script_id=NULL WHERE id=?", sid)
    q("INSERT OR REPLACE INTO quality_runs VALUES(?,?,?,0,?)", sid, v, state, rounds)
    q(
        "INSERT OR REPLACE INTO quality_reports VALUES(?,?,?,?)",
        sid,
        v,
        json.dumps(report),
        time(),
    )
