"""Offline structural checks before chapter generation and before memory updates."""
import json
import re
from difflib import SequenceMatcher

from ..ai.contracts import Fault
from . import validators, evidence
from .context import count
from .live_execution import verify
from .similarity import canonical


def preflight(data, duration, *, partial=False, quality_ext_inputs=None):
    if not partial and not all(f"P{i:02}" in data for i in range(1, 6)):
        raise Fault("preflight", "Thiếu bước trong kế hoạch P01–P05.", 409)

    def require(condition, code):
        if not condition:
            raise Fault("preflight", f"Chưa thể viết chương. Kiểm tra {code}.", 409)

    def filled(values):
        return bool(values) and all(v.strip() for v in values)

    ideas, rank = data["P01"], data["P02"]
    require(verify("P01", ideas, ()) and verify("P02", rank, (ideas,)), "P02 / lựa chọn ý tưởng")
    idea = next(i for i in ideas.ideas if i.id == rank.recommended_id)
    require(filled(list(idea.model_dump().values())), "P01 / động cơ, xung đột, bước ngoặt, kết")
    if "P03" not in data:
        return
    book = data["P03"]
    require(verify("P03", book, ()), "P03 / trạng thái ban đầu")
    require(filled([book.fixed.setting, book.fixed.timeline_constraints, *book.fixed.world_rules]),
            "P03 / thế giới và thời gian")
    require(all(filled(list(c.model_dump().values())) for c in book.fixed.characters),
            "P03 / định danh, mục tiêu và động cơ")
    require(filled(book.planned_reveals), "P03 / kế hoạch hé lộ")
    if "P04" not in data:
        return
    outline = data["P04"]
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
    if "P05" not in data:
        return
    hooks = data["P05"]
    require(all(1 <= h.outline_reference <= count(duration) and filled([h.text, h.question])
                for h in hooks.hooks), "P05 / hook và chương tham chiếu")
    if quality_ext_inputs:
        from .quality_ext.creative_design import validate_prewriting_package
        ext_result = validate_prewriting_package(
            idea=quality_ext_inputs.get("selected_idea") or idea,
            bible=book,
            characters=quality_ext_inputs.get("character_dna") or book.fixed.characters,
            causality_graph=quality_ext_inputs.get("plot_causality_graph"),
            outline=outline,
            duration=duration,
            target_genres=quality_ext_inputs.get("genres"),
            decisions=quality_ext_inputs.get("decisions"),
            existing_premises=quality_ext_inputs.get("existing_premises"),
        )
        if not ext_result.passed:
            first = next((f for f in ext_result.findings if f.is_blocking()), ext_result.findings[0])
            raise Fault("preflight", f"Chưa thể viết chương. Kiểm tra Q2 ({first.rule_id}): {first.actual_behavior or first.root_cause}", 409)


def draft_constraints(outline, ordinal):
    return dict(forbidden_future_events=[
        {"chapter": plan.ordinal, "events": [*plan.events, plan.transition]}
        for plan in outline.chapters[ordinal:ordinal + 2]
    ])


def classify_sentence_modality(sentence):
    """Generic timeline semantics classifier. No story-specific terms."""
    low = sentence.strip().lower()
    if not low:
        return "UNKNOWN"
    if re.search(r"\b(nhớ lại|hồi tưởng|ký ức|năm xưa|ngày trước|từng xảy ra)\b", low):
        return "MEMORY"
    if re.search(r"\b(cô biết|anh biết|ông biết|nhận ra rằng|hiểu rằng|nghe nói|đồn rằng)\b", low):
        return "CHARACTER_KNOWLEDGE"
    if re.search(r"\b(nếu|giả sử|có lẽ|có thể|ước gì|chắc chắn sẽ|dự đoán)\b", low):
        return "PREDICTION"
    if re.search(r"\b(sắp|sẽ sớm|báo hiệu|dấu hiệu|dự báo|chỉ còn chờ|sắp đến)\b", low):
        return "FORESHADOWING"
    if re.search(r"\b(thừa nhận|tiết lộ|sự thật là|hóa ra|bí mật)\b", low):
        return "REVEAL"
    return "EVENT"


def mechanical_findings(text, outline, book, ordinal, prior=None):
    """Compare unquoted, declarative sentences to uniquely scheduled plan events."""
    def event_sentences(value):
        return [sentence.strip() for sentence in re.split(r"(?<=[.!?])\s+|\n+", value)
                if sentence.strip()]

    def assertion(sentence):
        if (not sentence.endswith(".") or any(char in sentence for char in '"“”«»')
                or classify_sentence_modality(sentence) in ("PREDICTION", "FORESHADOWING", "MEMORY")):
            return ""
        normalized = canonical(sentence)
        return normalized if len(normalized.split()) >= 5 else ""

    scheduled = {}
    for plan in outline.chapters:
        for event in [*plan.events, plan.transition]:
            for sentence in event_sentences(event):
                key = assertion(sentence)
                if key:
                    scheduled.setdefault(key, set()).add(plan.ordinal)
    known = (*book.initial_state.known_facts, *(prior.known_facts if prior else ()),
             *(prior.timeline if prior else ()))
    established = {assertion(sentence) for fact in known for sentence in event_sentences(fact)}
    narration = re.sub(r'“[^”]*(?:”|$)|«[^»]*(?:»|$)|"[^"]*(?:"|$)', "\n", text)
    narration = re.sub(r"(?m)^\s*[-–—][^\n]*", "", narration)
    for sentence in event_sentences(narration):
        key = assertion(sentence)
        chapters = scheduled.get(key, set())
        if key not in established and len(chapters) == 1 and ordinal < min(chapters):
            yield dict(type="timeline", severity="high", evidence=sentence,
                       required_action=f"U06 Sự kiện này có lịch tại P04 chương {min(chapters)}.")


def _strip_quoted_speech(text):
    """Remove dialogue, quotations, and internal monologue markers to isolate narration."""
    cleaned = re.sub(r'“[^”]*(?:”|$)|«[^»]*(?:»|$)|"[^"]*(?:"|$)|‘[^’]*(?:’|$)', " ", text)
    cleaned = re.sub(r"(?m)^\s*[-–—][^\n]*", " ", cleaned)
    return cleaned


def check_pov_consistency(text, pov, *, authorized_transitions=()):
    """Check narration POV against Story Bible without banning 1st-person dialogue or authorized transitions."""
    pov_low = (pov or "").lower()
    if not pov_low or "ngôi thứ nhất" in pov_low or "first" in pov_low:
        return None
    if any("ngôi thứ nhất" in (t or "").lower() or "first" in (t or "").lower() for t in authorized_transitions):
        return None
    if "ngôi thứ ba" not in pov_low and "third" not in pov_low:
        return None
    paras = [p.strip() for p in re.split(r"\r?\n\s*\r?\n", text) if p.strip()]
    hits = []
    for idx, p in enumerate(paras, 1):
        narr = _strip_quoted_speech(p)
        count_toi = len(re.findall(r"\btôi\b", narr, re.I))
        if count_toi:
            hits.append((idx, count_toi, p))
    total = sum(c for _, c, _ in hits)
    if total >= 3 and len(hits) >= 2:
        first_para = hits[0][2]
        return dict(
            type="pov",
            severity="high",
            evidence=first_para[:180],
            required_action=f"U18 Lời dẫn truyện lệch sang ngôi thứ nhất ({total} lần ở {len(hits)} đoạn), trái với POV '{pov}'.",
            narration_hits=total,
            affected_paragraphs=[idx for idx, _, _ in hits],
        )
    return None


def classify_duplicate_scenes(ch_text, prior_texts=(), *, threshold=0.72):
    """Distinguish exact/near duplicate scenes from intentional refrains, dialogue, or rule reminders."""
    def _is_exempt(p_text):
        stripped = p_text.strip()
        words = stripped.split()
        if len(words) < 20:
            return True  # Short refrain / beat
        if len(words) <= 30 and re.match(r'^[“"‘«\-–—]', stripped):
            return True  # Short repeated dialogue
        if len(words) <= 30 and re.match(r"^(quy tắc|điều luật|luật|nhắc lại|theo quy định)\b", stripped, re.I):
            return True  # Short rule reminder
        if len(words) <= 30 and classify_sentence_modality(stripped) == "FORESHADOWING":
            return True  # Short foreshadowing
        return False

    paras = [p.strip() for p in re.split(r"\r?\n\s*\r?\n", ch_text) if p.strip()]
    matches = []
    for idx in range(len(paras)):
        if _is_exempt(paras[idx]):
            continue
        w1 = paras[idx].split()
        for jdx in range(idx + 1, len(paras)):
            if _is_exempt(paras[jdx]):
                continue
            w2 = paras[jdx].split()
            ratio = SequenceMatcher(None, w1, w2, autojunk=False).ratio()
            if ratio >= threshold:
                kind = "EXACT_DUPLICATE" if ratio >= 0.999 else ("NEAR_DUPLICATE" if ratio >= 0.85 else "REPEATED_SCENE")
                if kind == "REPEATED_SCENE" and min(len(w1), len(w2)) < 25:
                    continue
                matches.append(dict(kind=kind, scope="intra_chapter", p1=idx + 1, p2=jdx + 1, similarity=round(ratio, 4)))
    prior_paras = [
        p.strip()
        for txt in prior_texts
        for p in re.split(r"\r?\n\s*\r?\n", txt)
        if p.strip() and not _is_exempt(p.strip())
    ]
    for idx, p in enumerate(paras):
        if _is_exempt(p):
            continue
        w1 = p.split()
        for old in prior_paras:
            w2 = old.split()
            ratio = SequenceMatcher(None, w1, w2, autojunk=False).ratio()
            if ratio >= threshold:
                kind = "EXACT_DUPLICATE" if ratio >= 0.999 else ("NEAR_DUPLICATE" if ratio >= 0.85 else "REPEATED_SCENE")
                if kind == "REPEATED_SCENE" and min(len(w1), len(w2)) < 25:
                    continue
                matches.append(dict(kind=kind, scope="cross_chapter", p1=idx + 1, similarity=round(ratio, 4)))
    return matches


def _has_duplicate_scene(ch_text, prior_texts=()):
    """Generic deterministic check for U20 (excludes intentional refrains, dialogue, rule reminders)."""
    return bool(classify_duplicate_scenes(ch_text, prior_texts))


def chapter(data, number, check, contract=None):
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
    if match := re.search(r"(?m)^\s*(?:#{1,6} |```|\[(?:AI|SFX|TTS)\])[^\n]*", ch.text):
        findings.append(dict(chapter_id=i, type="audio_prose", severity="high",
                             evidence=match[0].strip()[:120], required_action="A02 Bỏ chỉ dẫn kỹ thuật và Markdown."))
    if contract:
        from .quality_ext.writing_style import validate_vietnamese_prose
        for ext_f in validate_vietnamese_prose(ch.text, chapter_id=i):
            if ext_f.rule_id == "Q4-PROSE-CONTAMINATION":
                findings.append(dict(chapter_id=i, type="audio_prose", severity="high",
                                     evidence=ext_f.evidence[:120],
                                     required_action="A02 " + (ext_f.revision_instruction or "Bỏ lời dẫn AI / ghi chú kỹ thuật.")))
    context = data.get("CONTEXT-" + number)
    verified_events = list(mechanical_findings(
        ch.text, data["P04"], data["P03"], i, context.story_state if context else None
    ))
    prior_texts = [data[f"P06-{j:02}"].text for j in range(1, i) if f"P06-{j:02}" in data]
    dup_scene = None
    for f in check["issues"]:
        blocking = f["severity"] in validators.BLOCK
        issue = dict(f, chapter_id=i)
        action = canonical(f["required_action"])
        if (blocking and not plan.thread_updates and context and re.search(r"giải (?:thích|đáp)|trả lời", action)
                and any(canonical(thread) and canonical(thread) in action
                        for thread in context.story_state.open_threads)):
            # Flag likely premature demands for review. Keep the existing blocker.
            issue.update(unverified=True, verification_reason="unverified_premise_flag")
        deterministic = any(all(f.get(k) == v for k, v in candidate.items()) for candidate in verified_events)
        resolution = None
        if evidence.rule_id(issue, contract or {}) == "U20":
            if dup_scene is None:
                dup_scene = _has_duplicate_scene(ch.text, prior_texts)
            if dup_scene:
                deterministic = True
            else:
                resolution = "DISPROVED"
        findings.append(evidence.verify_finding(issue, ch.text, contract,
                                                chapter_id=i, deterministic=deterministic,
                                                resolution=resolution))
    if not check["passed"] and not any(f["severity"] in validators.BLOCK for f in findings):
        findings.append(dict(chapter_id=i, severity="medium", type="logic",
                             evidence=check["reason"], required_action="Xác minh lý do P08 chưa đạt."))
    findings = evidence.distinct(findings, contract or {})
    for n, f in enumerate(findings):
        if "verification_status" not in f:
            direct = f["type"] == "audio_prose" and evidence.anchored(f["evidence"], ch.text) and (
                re.match(r"^(?:#{1,6} |```|\[(?:AI|SFX|TTS)\])", f["evidence"])
                or f["required_action"].startswith("A02 ")
            )
            f.update(evidence.verify_finding(f, ch.text, contract, chapter_id=i, deterministic=bool(direct)))
        f.update(id=f"{i}-{n}", rule_id=evidence.rule_id(f, contract or {}), preserve="Hồ sơ, dàn ý và phần không có lỗi",
                 dependencies=[p.ordinal for p in data["P04"].chapters[i:]])
    blocked = not check["passed"] or any(
        f["severity"] in validators.BLOCK
        and f.get("verification_status") not in ("FALSE_POSITIVE", "NOT_APPLICABLE", "DUPLICATE")
        for f in findings
    )
    return findings, blocked


def adjudicate_findings(data, number, findings, contract, executor, check):
    """At most one bounded semantic verification call for grounded, applicable High/Critical findings."""
    from .schemas import SemanticAdjudication

    i = int(number)
    ch = data["P06-" + number]
    plan = data["P04"].chapters[i - 1]
    book = data["P03"]
    ctx = data.get("CONTEXT-" + number)
    candidates = [
        f for f in findings
        if f["severity"] in validators.BLOCK
        and f.get("verification_status") == "UNVERIFIED"
        and f.get("verification_reason") == "semantic_verification_needed"
        and f.get("evidence_present") is True
        and f.get("rule_applicable") is not False
    ]
    if not candidates:
        return findings, (not check["passed"]) or any(
            f["severity"] in validators.BLOCK
            and f.get("verification_status") not in ("FALSE_POSITIVE", "NOT_APPLICABLE", "DUPLICATE")
            for f in findings
        )
    active_rules = evidence._rules(contract or {})
    items = []
    for f in candidates:
        rid = f.get("candidate_rule_id") or f.get("rule_id")
        rdef = active_rules.get(rid, {})
        grounding = f.get("evidence_grounding") or {}
        items.append(dict(
            finding_id=f["id"],
            rule_id=rid,
            rule_definition=dict(
                name=rdef.get("name", ""),
                description=rdef.get("description", ""),
                positive_examples=rdef.get("positive_examples", []),
                negative_examples=rdef.get("negative_examples", []),
            ),
            reviewer_claim=f.get("required_action", ""),
            exact_evidence=f.get("evidence", ""),
            paragraph_context=grounding.get("exact_text", "")[:500],
        ))
    payload = dict(
        chapter_ordinal=i,
        chapter_outline=plan.model_dump(),
        known_facts=list(ctx.story_state.known_facts if ctx else book.initial_state.known_facts),
        world_rules=list(book.fixed.world_rules),
        open_threads=list(ctx.story_state.open_threads if ctx else book.initial_state.open_threads),
        planned_reveals=list(book.planned_reveals),
        findings=items,
    )
    prompt = (
        "Bạn là bộ thẩm định độc lập (Bounded Semantic Adjudication) cho từng finding High/Critical.\n"
        "Đối chiếu từng finding với ĐÚNG định nghĩa quy tắc (rule_definition), bối cảnh đoạn văn, known_facts, world_rules, chapter_outline, open_threads và planned_reveals.\n"
        "Quy tắc thẩm định nghiêm ngặt:\n"
        "- Chọn NOT_APPLICABLE nếu quy tắc không áp dụng cho đối tượng/sự kiện này (ví dụ: quy tắc hồi sinh nhân vật áp cho thiết bị/loa, hoặc quy tắc đổi cấm kỵ khi chưa có cấm kỵ nào bị đổi).\n"
        "- Chọn DISPROVED nếu reviewer đòi giải thích bí ẩn đang nằm trong open_threads/planned_reveals chưa đến chương giải đáp theo outline.thread_updates, hoặc mâu thuẫn với known_facts.\n"
        "- Chọn VERIFIED chỉ khi bằng chứng thực sự vi phạm đúng rule_definition tại chương hiện tại và có thể sửa.\n"
        "- Chọn DUPLICATE nếu trùng hoàn toàn một finding khác.\n"
        "- Chọn UNRESOLVED nếu không đủ căn cứ kết luận.\n"
        "Trả về verdicts cho từng finding_id kèm reason ngắn gọn và evidence trích căn cứ.\n"
        + json.dumps(payload, ensure_ascii=False)
    )
    adjudication, _ = executor.run("P08", prompt, SemanticAdjudication, (ch, plan, book))
    verdicts = {v.finding_id: v for v in adjudication.verdicts}
    updated = []
    for f in findings:
        v = verdicts.get(f["id"])
        if v and f in candidates and v.reason.strip():
            if v.status == "VERIFIED" and f.get("evidence_present") and f.get("rule_applicable") is not False:
                nf = dict(f, verification_status="VERIFIED", verification_reason="bounded_semantic_adjudication",
                          adjudication_status="VERIFIED", adjudication_reason=v.reason.strip(),
                          adjudication_evidence=v.evidence.strip(), unverified=False)
            elif v.status in ("DISPROVED", "NOT_APPLICABLE", "DUPLICATE"):
                mapped = "FALSE_POSITIVE" if v.status == "DISPROVED" else v.status
                nf = dict(f, verification_status=mapped, verification_reason="bounded_semantic_adjudication",
                          adjudication_status=v.status, adjudication_reason=v.reason.strip(),
                          adjudication_evidence=v.evidence.strip(), unverified=False)
            else:
                nf = dict(f, verification_status="UNVERIFIED", verification_reason="adjudication_unresolved",
                          adjudication_status="UNRESOLVED", adjudication_reason=v.reason.strip(),
                          adjudication_evidence=v.evidence.strip(), unverified=True)
            updated.append(nf)
        else:
            updated.append(f)
    still_blocking = any(
        f["severity"] in validators.BLOCK
        and f.get("verification_status") not in ("FALSE_POSITIVE", "NOT_APPLICABLE", "DUPLICATE")
        for f in updated
    )
    # Only block if active blocking findings remain (do not block solely on raw passed=False when all High/Critical were disproved)
    if not still_blocking and not any(f["severity"] in validators.BLOCK for f in updated):
        still_blocking = not check.get("passed", True)
    return updated, still_blocking


def rewrite_echo(before, after, issues):
    """Reject copies and near copies that leave all blocking evidence untouched."""
    original = before.split()
    revised = after.split()
    if original == revised:
        return True
    blocking = [i for i in issues if i["severity"] in validators.BLOCK]
    if not blocking or SequenceMatcher(None, original, revised, autojunk=False).ratio() < 0.98:
        return False
    revised_text = " " + " ".join(revised) + " "
    for issue in blocking:
        quote = issue["evidence"].split()
        if not quote:
            return False
        starts = [n for n in range(len(original)) if original[n:n+len(quote)] == quote]
        if len(starts) != 1:
            return False
        n = starts[0]
        context = " ".join(original[max(0, n-12):n+len(quote)+12])
        if " " + context + " " not in revised_text:
            return False
    return True


def patch_paragraph(text, issues, executor, plan, *, verified_only=False, inspect=None):
    """Replace a single unambiguous paragraph, preserving text outside its span."""
    from .local_execution import check_quality
    from .patch_validation import apply_patch, choose_target, paragraph_spans, revalidate_patch
    from .schemas import ParagraphPatch, Revision

    target, item = choose_target(text, issues, plan.ordinal, verified_only=verified_only)
    spans = paragraph_spans(text)
    index = target.paragraph_index
    original = text[target.start:target.end]

    def neighbor(position, start, end):
        if not 0 <= position < len(spans):
            return ""
        left, right = spans[position]
        return " ".join(text[left:right].split()[start:end])

    payload = dict(
        target_paragraph_index=index, paragraph=original,
        issue=dict(finding_id=target.finding_id, evidence=item["evidence"],
                   required_action=target.expected_correction),
        preservation_constraints=target.preservation_constraints,
        before=neighbor(index - 2, -35, None),
        after=neighbor(index, None, 35),
        chapter=dict(ordinal=plan.ordinal, events=plan.events, thread_updates=plan.thread_updates),
    )
    try:
        patch, usage = executor.run("P10",
            "Sửa đúng một đoạn để xử lý lỗi có bằng chứng. Giữ giọng kể, nhân vật và thời điểm. "
            "Chỉ trả target_paragraph_index và patched_text, không xuất lại chương.\n"
            + json.dumps(payload, ensure_ascii=False), ParagraphPatch, (index,))
    except Fault as exc:
        if exc.code in {"schema", "incomplete", "truncated_output"}:
            raise Fault("rewrite_patch", "Phản hồi vá đoạn không hợp lệ.", 502) from exc
        raise
    replacement = patch.patched_text.strip()
    patched = apply_patch(text, target, patch.target_paragraph_index, replacement)
    usage = dict(usage, patch=target.metadata(replacement))
    if rewrite_echo(original, replacement, [item]):
        return text, usage
    try:
        check_quality("P10", Revision(text=patched, resolved_issue_ids=[], remaining_issues=[]), (), 0)
    except Fault as exc:
        raise Fault("rewrite_patch", str(exc), exc.status) from exc
    if inspect is not None:
        revalidate_patch(text, patched, item, inspect)
    return patched, usage


def revise(data, number, report, source, executor):
    from .catalog import render
    from .schemas import Revision
    i = int(number)
    plans = data["P04"].chapters
    ch = data["P06-" + number]
    if not report or report.get("chapter") != i or not report["issues"]:
        raise Fault("rewrite", "Thiếu bằng chứng sửa bản thảo.", 409)
    if executor.mode == "LOCAL":
        plan = plans[i - 1]
        book = data["P03"]

        def inspect(text):
            candidate = ch.model_copy(update={"text": text})
            yield from mechanical_findings(text, data["P04"], book, i)
            yield from (finding.model_dump() for finding in validators.validate(candidate, plan, book, live=True, script=True))

        patched, usage = patch_paragraph(ch.text, report["issues"], executor, plan,
                                         verified_only=True, inspect=inspect)
        return ch.model_copy(update=dict(text=patched, summary="", proposed_state_delta={},
                                         thread_updates=[])).model_dump(), usage
    prompt = render(source["template"], dict(
        chapter=ch.model_dump(), issues=report["issues"], bible=data["P03"].model_dump(),
        previous_state=data["CONTEXT-" + number].story_state.model_dump(),
        next_chapter_constraints=plans[i].model_dump() if i < len(plans) else {}))
    revision, usage = executor.run("P10", prompt, Revision, ())
    return ch.model_copy(update=dict(text=revision.text, summary="", proposed_state_delta={},
                                     thread_updates=[])).model_dump(), usage
