"""Local comparisons only. No external embedding service is configured."""

import re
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
        premise=state["known_facts"][0],
        conflict=state["open_threads"],
        motive=[c["motive"] for c in bible["fixed"]["characters"]],
        twist=bible["planned_reveals"],
    )


def compare_library(q, story, text, embedding: EmbeddingSimilarity | None = None):
    raw, normal, grams, bits = fingerprint(text)
    candidate = plot(story["bible"])
    candidate["ending"] = story["selection"]["ending"]
    candidate["events"] = story["events"]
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
        a, b, g, h = fingerprint(other)
        features = plot(json.loads(row["bible_json"]))
        features["ending"] = json.loads(row["genre_json"])["ending"]
        features["events"] = events(chapters)
        common = [k for k, v in candidate.items() if v == features[k]]
        overlap = len(grams & g) / max(1, len(grams | g))
        distance = (bits ^ h).bit_count()
        exact = raw == a or normal == b
        decision = (
            "reject"
            if exact or overlap >= 0.95
            else "review"
            if overlap >= 0.8
            or len(common) == len(candidate)
            or (distance <= 3 and overlap >= 0.65)
            else "distinct"
        )
        matches.append(
            dict(
                story_id=row["id"],
                title=row["title"],
                version=row["script_version"],
                sha256=raw == a,
                normalized=normal == b,
                ngram=round(overlap, 4),
                simhash_distance=distance,
                plot=common,
                different=sorted(set(candidate) - set(common)),
                decision=decision,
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
        sha256=raw,
        normalized=normal,
        simhash=f"{bits:016x}",
        plot=digest(json.dumps(candidate, sort_keys=True)),
    ), matches


def events(chapters):
    return [
        m.group(1) for text in chapters if (m := re.search("kế hoạch “([^”]+)”", text))
    ]
