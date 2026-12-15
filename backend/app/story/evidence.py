"""Associate review observations with the frozen contract without changing wire schemas."""
from hashlib import sha256
import re

from .similarity import canonical

PRIORITY = {"critical": 4, "high": 3, "medium": 2, "low": 1}
DEFAULT_RULES = {
    "character":"C01", "timeline":"U06", "world":"U07", "thread":"U15", "event":"U09",
    "logic":"U04", "state":"C02", "length":"U09", "repeat":"U20", "duplicate":"U13",
    "similarity":"U13", "hook":"U01", "audio_prose":"U19", "punctuation":"A02",
    "ending":"U17", "emotion":"U14", "originality":"U13", "pacing":"U12",
}


_RULE_PREFIX = re.compile(r"^\s*[\[!]*([A-Z]{1,2}\d{2}|[A-Z]{2,4}_[A-Z0-9]{2,4}_\d{2})\b")
_REVIEW_RESOLUTIONS = frozenset(("FALSE_POSITIVE", "DISPROVED", "DUPLICATE", "NOT_APPLICABLE"))


def _paragraph_bounds(text):
    spans = []
    pos = 0
    for block in re.split(r"(\r?\n\s*\r?\n)", text):
        end = pos + len(block)
        if block.strip():
            left = pos + (len(block) - len(block.lstrip()))
            right = end - (len(block) - len(block.rstrip()))
            spans.append((left, right))
        pos = end
    return spans


def _sentences_in_paragraph(p_text):
    return [m.group(0).strip() for m in re.finditer(r"[^.!?\n]+[.!?…]?", p_text) if m.group(0).strip()]


def annotate_chapter(text):
    """Number every paragraph and sentence as [P{i}.S{j}] for deterministic P08 grounding."""
    out = []
    for p_idx, (p_start, p_end) in enumerate(_paragraph_bounds(text), 1):
        sents = _sentences_in_paragraph(text[p_start:p_end])
        tagged = " ".join(f"[P{p_idx}.S{s_idx}] {s}" for s_idx, s in enumerate(sents, 1))
        if tagged:
            out.append(tagged)
    return "\n\n".join(out)


def resolve_indexed_sentence(text, paragraph_index, sentence_index=None):
    """Return exact verbatim sentence (or paragraph) from text at 1-based (paragraph_index, sentence_index)."""
    if not paragraph_index or paragraph_index < 1:
        return ""
    bounds = _paragraph_bounds(text)
    if paragraph_index > len(bounds):
        return ""
    p_start, p_end = bounds[paragraph_index - 1]
    p_text = text[p_start:p_end]
    if sentence_index and sentence_index >= 1:
        sents = _sentences_in_paragraph(p_text)
        if sentence_index <= len(sents):
            return sents[sentence_index - 1]
    return p_text


def ground_evidence(quote, text, chapter_id=None):
    """Locate exact evidence or a unique bounded candidate span without promoting fuzzy matches."""
    q_norm = canonical(quote or "")
    if not q_norm or not text:
        return dict(chapter_id=chapter_id, match_kind="missing", paragraph_index=None,
                    sentence_index=None, start_offset=None, end_offset=None,
                    span_hash=None, exact_text="")
    paragraphs = _paragraph_bounds(text)

    def _span_meta(p_idx, p_start, p_end, kind):
        p_text = text[p_start:p_end]
        sents = [m for m in re.finditer(r"[^.!?\n]+[.!?…]?", p_text) if m.group(0).strip()]
        s_idx = 1
        for idx, sm in enumerate(sents, 1):
            if q_norm[:40] in canonical(sm.group(0)):
                s_idx = idx
                break
        return dict(chapter_id=chapter_id, match_kind=kind, paragraph_index=p_idx,
                    sentence_index=s_idx, start_offset=p_start, end_offset=p_end,
                    span_hash=sha256(p_text.encode("utf8")).hexdigest()[:16],
                    exact_text=p_text if kind == "exact" else p_text[:240])

    # 1. Exact canonical match within a paragraph (or across full text)
    exact_hits = []
    for p_idx, (p_start, p_end) in enumerate(paragraphs, 1):
        if " " + q_norm + " " in " " + canonical(text[p_start:p_end]) + " ":
            exact_hits.append((p_idx, p_start, p_end))
    if len(exact_hits) == 1:
        p_idx, p_start, p_end = exact_hits[0]
        return _span_meta(p_idx, p_start, p_end, "exact")
    if len(exact_hits) > 1:
        return dict(chapter_id=chapter_id, match_kind="candidate_ambiguous", paragraph_index=None,
                    sentence_index=None, start_offset=None, end_offset=None,
                    span_hash=None, exact_text="", candidate_count=len(exact_hits))
    if " " + q_norm + " " in " " + canonical(text) + " ":
        return dict(chapter_id=chapter_id, match_kind="exact", paragraph_index=None,
                    sentence_index=None, start_offset=None, end_offset=None,
                    span_hash=sha256(quote.encode("utf8")).hexdigest()[:16], exact_text=quote[:240])

    # 2. Bounded candidate search (>=85% contiguous word prefix, min 6 words) — NEVER auto-verified
    q_words = q_norm.split()
    if len(q_words) >= 6:
        prefix_len = max(6, int(len(q_words) * 0.85))
        prefix = " " + " ".join(q_words[:prefix_len]) + " "
        cand_hits = []
        for p_idx, (p_start, p_end) in enumerate(paragraphs, 1):
            if prefix in " " + canonical(text[p_start:p_end]) + " ":
                cand_hits.append((p_idx, p_start, p_end))
        if len(cand_hits) == 1:
            p_idx, p_start, p_end = cand_hits[0]
            return _span_meta(p_idx, p_start, p_end, "candidate_unique")
        if len(cand_hits) > 1:
            return dict(chapter_id=chapter_id, match_kind="candidate_ambiguous", paragraph_index=None,
                        sentence_index=None, start_offset=None, end_offset=None,
                        span_hash=None, exact_text="", candidate_count=len(cand_hits))
    return dict(chapter_id=chapter_id, match_kind="missing", paragraph_index=None,
                sentence_index=None, start_offset=None, end_offset=None,
                span_hash=None, exact_text="")


def _rules(contract):
    return {r["id"]: r for r in contract.get("rules", []) + contract.get("extension_rules", [])}


def _explicit_rule(item):
    if "rule_origin" in item:
        return item.get("candidate_rule_id") if item["rule_origin"].startswith("explicit") else None
    match = _RULE_PREFIX.match(item.get("required_action", ""))
    return match[1] if match else item.get("rule_id")


def rule_id(item, contract):
    active = _rules(contract)
    explicit = _RULE_PREFIX.match(item.get("required_action", ""))
    if explicit and explicit[1] in active:
        return explicit[1]
    default = DEFAULT_RULES.get(item["type"], "U04")
    return default if not active or default in active else item["type"]


def _applies(rule, contract, stage, chapter):
    scope = rule.get("applicability", {})
    stages = scope.get("stages") or rule.get("stages")
    if stage and stages and stage not in stages:
        return False
    chapter_scope = scope.get("chapter_scope", "all")
    structure = contract.get("structure", {})
    total = structure.get("chapters")
    if chapter_scope == "all" or chapter is None or total is None:
        return True
    if not 1 <= chapter <= total:
        return False
    from .quality_ext.genre_rules_ext import _resolve_chapter_phase
    return chapter_scope == _resolve_chapter_phase(chapter, total, structure.get("climax"))


def verify_finding(item, text, contract=None, *, chapter_id=None, stage="P08",
                   deterministic=False, duplicate=False, resolution=None):
    """Classify a finding without treating model assertions or an anchor as proof.

    deterministic, duplicate and resolution are supplied by trusted callers.
    A rule mismatch alone does not dismiss the underlying claim when the cited
    evidence could still violate another rule.
    """
    contract = contract or {}
    active = _rules(contract)
    explicit = _explicit_rule(item)
    inferred = DEFAULT_RULES.get(item["type"])
    candidate = explicit or inferred
    origin = "inferred" if inferred else "none"
    if explicit:
        origin = "explicit" if explicit in active else "explicit_unknown"
    rule = active.get(candidate)
    present = anchored(item.get("evidence", ""), text)
    chapter = item.get("chapter_id", chapter_id)
    applicable = _applies(rule, contract, stage, chapter_id if chapter_id is not None else chapter) if rule else None
    if resolution is not None and resolution not in _REVIEW_RESOLUTIONS | {"VERIFIED"}:
        raise ValueError("Invalid trusted finding resolution.")
    if resolution in _REVIEW_RESOLUTIONS:
        status = "FALSE_POSITIVE" if resolution == "DISPROVED" else resolution
        reason = "review_resolution"
    elif duplicate:
        status, reason = "DUPLICATE", "duplicate"
    elif chapter_id is not None and chapter != chapter_id:
        status, reason = "UNVERIFIED", "chapter_mismatch"
    elif not present:
        status, reason = "UNVERIFIED", "evidence_not_anchored"
    elif applicable is False:
        status, reason = "UNVERIFIED", "rule_scope_mismatch"
    elif explicit and explicit not in active and active:
        status, reason = "UNVERIFIED", "unknown_rule"
    elif (deterministic or resolution == "VERIFIED") and candidate and (not active or rule):
        status = "VERIFIED"
        reason = "deterministic_check" if deterministic else "review_resolution"
    elif item.get("verification_reason") == "unverified_premise_flag":
        status, reason = "UNVERIFIED", "unverified_premise_flag"
    else:
        status, reason = "UNVERIFIED", "semantic_verification_needed"
    grounding = ground_evidence(item.get("evidence", ""), text, chapter_id if chapter_id is not None else chapter)
    return dict(item, verification_status=status, verification_reason=reason,
                evidence_present=present, evidence_grounding=grounding,
                rule_origin=origin, candidate_rule_id=candidate,
                rule_applicable=applicable, rule_in_snapshot=candidate in active if active else None,
                unverified=status == "UNVERIFIED" and item["severity"] in ("high", "critical"))


def distinct(issues, contract):
    seen = {}
    for item in issues:
        evidence = canonical(item["evidence"])
        key = (item["chapter_id"], rule_id(item, contract), evidence or item.get("description"),
               item["type"])
        if key not in seen or PRIORITY[seen[key]["severity"]] < PRIORITY[item["severity"]]:
            seen[key] = item
    return list(seen.values())


def anchored(evidence, text):
    quote = canonical(evidence)
    return bool(quote and " " + quote + " " in " " + canonical(text) + " ")


def instruction(item, contract, total):
    chapter = item["chapter_id"]
    return dict(item, rule_id=rule_id(item, contract),
                expected=item["required_action"], actual=item.get("description", item["type"]),
                preserve="Giữ hồ sơ, dàn ý, giọng kể và phần không có lỗi.",
                dependencies=list(range(chapter + 1, total + 1)))
