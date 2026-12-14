"""Associate review observations with the frozen contract without changing wire schemas."""
import re

from .similarity import canonical

PRIORITY = {"critical": 4, "high": 3, "medium": 2, "low": 1}
DEFAULT_RULES = {
    "character":"C01", "timeline":"U06", "world":"U07", "thread":"U15", "event":"U09",
    "logic":"U04", "state":"C02", "length":"U09", "repeat":"U20", "duplicate":"U13",
    "similarity":"U13", "hook":"U01", "audio_prose":"U19", "punctuation":"A02",
    "ending":"U17", "emotion":"U14", "originality":"U13", "pacing":"U12",
}


_RULE_PREFIX = re.compile(r"^\s*\[?([A-Z]{1,2}\d{2}|[A-Z]{2,4}_[A-Z0-9]{2,4}_\d{2})\b")
_REVIEW_RESOLUTIONS = frozenset(("FALSE_POSITIVE", "DUPLICATE", "NOT_APPLICABLE"))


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
        status, reason = resolution, "review_resolution"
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
    return dict(item, verification_status=status, verification_reason=reason,
                evidence_present=present, rule_origin=origin, candidate_rule_id=candidate,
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
