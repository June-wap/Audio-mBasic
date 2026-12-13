"""Local comparisons only. No external embedding service is configured."""

import re
import os
from pydantic import Field, model_validator
from ..ai.contracts import Input, Fault
import json
from collections import Counter
from hashlib import sha256
from typing import Protocol
from unicodedata import normalize


class EmbeddingSimilarity(Protocol):
    def compare(self, left: str, right: str) -> float: ...


def digest(text):
    return sha256(text.encode()).hexdigest()


def canonical(text):
    return " ".join(re.findall(r"\w+", normalize("NFC", text).casefold()))


def fingerprint(text):
    normal = canonical(text)
    words = normal.split()
    grams = set(zip(words, words[1:], words[2:], words[3:], words[4:]))
    votes = [0] * 64
    for word, n in Counter(words).items():
        bits = int(digest(word)[:16], 16)
        for i in range(64):
            votes[i] += n if bits >> i & 1 else -n
    return (
        digest(text),
        digest(normal),
        grams,
        sum(1 << i for i, v in enumerate(votes) if v > 0),
    )


def plot(bible):
    state = bible["initial_state"]
    return dict(
        premise=next(iter(state["known_facts"]), ""),
        conflict=state["open_threads"],
        motive=[c["motive"] for c in bible["fixed"]["characters"]],
        twist=bible["planned_reveals"],
    )


class Thresholds(Input):
    review: float = Field(default=0.80, gt=0, le=1)
    reject: float = Field(default=0.95, gt=0, le=1)
    simhash_max: int = Field(default=3, ge=0, le=64)
    simhash_min_overlap: float = Field(default=0.65, gt=0, le=1)

    @model_validator(mode="after")
    def ordered(self):
        if not self.simhash_min_overlap <= self.review <= self.reject:
            raise ValueError("Ngưỡng so trùng không hợp lệ")
        return self


def thresholds():
    try:
        return Thresholds.model_validate_json(
            os.getenv("ASF_SIMILARITY", "{}"), strict=True
        )
    except ValueError:
        raise Fault("thresholds", "Kiểm tra cấu hình ASF_SIMILARITY.", 409) from None


def compare(left, right, candidate, features, policy):
    raw, normal, grams, bits = left
    a, b, g, h = right
    common = [k for k, v in candidate.items() if v and v == features.get(k)]
    overlap = len(grams & g) / max(1, len(grams | g))
    distance = (bits ^ h).bit_count()
    same_plot = set(common) == {
        "premise",
        "conflict",
        "motive",
        "twist",
        "events",
        "ending",
    }
    reasons = []
    if raw == a:
        reasons.append("sha256")
    if normal == b:
        reasons.append("normalized")
    if overlap >= policy.reject:
        reasons.append("jaccard_reject")
    reject = bool(reasons)
    if not reject and overlap >= policy.review:
        reasons.append("jaccard_review")
    if distance <= policy.simhash_max and overlap >= policy.simhash_min_overlap:
        reasons.append("simhash_and_jaccard")
    if same_plot:
        reasons.append("plot_fingerprint")
    return dict(
        sha256=raw == a,
        normalized=normal == b,
        ngram=round(overlap, 4),
        shared_5grams=len(grams & g),
        union_5grams=len(grams | g),
        simhash_distance=distance,
        plot=common,
        plot_equal=same_plot,
        different=sorted(set(candidate) - set(common)),
        reasons=reasons,
        decision="reject" if reject else "review" if reasons else "distinct",
    )


def evidence(match):
    return f"{match['story_id']} v{match['version']} · {', '.join(match['reasons'])} · J5={match['ngram']} · H={match['simhash_distance']}"


def plot_events(q, sid, chapters):
    # Use the immutable outline if prose has no explicit MOCK plan markers.
    markers = events(chapters)
    if markers:
        return markers
    from ..db import DATA

    row = q(
        "SELECT path,sha256 FROM artifacts WHERE story_id=? AND kind='P04' AND version=1",
        sid,
    ).first()
    if not row:
        return []
    path = (DATA / row["path"]).resolve()
    if not path.is_relative_to(DATA) or not path.is_file():
        raise Fault("checkpoint", "Thiếu dàn ý so trùng.", 409)
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != row["sha256"]:
        raise Fault("checkpoint", "Dàn ý đã thay đổi.", 409)
    return [p["goal"] for p in json.loads(raw)["data"]["chapters"]]


def compare_library(q, story, text, embedding: EmbeddingSimilarity | None = None):
    policy = thresholds()
    raw, normal, grams, bits = left = fingerprint(text)
    candidate = plot(story["bible"])
    candidate["ending"] = story["selection"]["ending"]
    candidate["events"] = plot_events(
        q, story["id"], [c["text"] for c in story["chapters"]]
    )
    matches = []
    for row in q(
        """SELECT id,title,script_version,bible_json,genre_json FROM stories
            WHERE id<>? AND script_version>0 AND bible_json IS NOT NULL ORDER BY id""",
        story["id"],
    ):
        chapters = [
            r["text"]
            for r in q(
                "SELECT text FROM chapters WHERE story_id=? ORDER BY ordinal", row["id"]
            )
        ]
        other = "\n\n".join(chapters)
        features = plot(json.loads(row["bible_json"]))
        features["ending"] = json.loads(row["genre_json"])["ending"]
        features["events"] = plot_events(q, row["id"], chapters)
        matches.append(
            dict(
                story_id=row["id"],
                title=row["title"],
                version=row["script_version"],
                **compare(left, fingerprint(other), candidate, features, policy),
                embedding=embedding.compare(text, other) if embedding else None,
            )
        )
    matches.sort(
        key=lambda m: (
            {"distinct": 0, "review": 1, "reject": 2}[m["decision"]],
            m["normalized"],
            m["ngram"],
        ),
        reverse=True,
    )
    return dict(
        thresholds=policy.model_dump(),
        sha256=raw,
        normalized=normal,
        simhash=f"{bits:016x}",
        plot=digest(json.dumps(candidate, sort_keys=True)),
    ), matches


def events(chapters):
    return [
        m.group(1) for text in chapters if (m := re.search("kế hoạch “([^”]+)”", text))
    ]
