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


def rule_id(item, contract):
    active = {r["id"] for r in contract.get("rules", []) + contract.get("extension_rules", [])}
    match = re.match(r"^\s*\[?([A-Z]{1,2}\d{2}|[A-Z]{2,4}_[A-Z0-9]{2,4}_\d{2})\b", item.get("required_action", ""))
    if match and match[1] in active:
        return match[1]
    default = DEFAULT_RULES.get(item["type"], "U04")
    return default if not active or default in active else item["type"]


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
