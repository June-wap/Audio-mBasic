"""Structural and fixture-specific checks, never a creative assessment."""

import re
import unicodedata
from .schemas import Finding
from .similarity import canonical

LIMITS = dict(
    hook=15,
    logic=20,
    character=10,
    pacing=15,
    originality=15,
    emotion=10,
    audio_prose=10,
    ending=5,
)
THRESHOLD = 85
BLOCK = {"high", "critical"}
WRONG_DAY = re.compile(r"\bNgày (\d+)\b", re.I)
FLOOD = re.compile(
    r"(?:mở cửa kho|cửa kho [^.\n]{0,18}mở)[^.\n]{0,40}(?:nước (?:đang )?(?:lên|dâng|chưa rút)|triều lên)",
    re.I,
)


def finding(i, kind, severity, description, evidence, action, text=""):
    offset = text.find(evidence)
    location = f"Chương {i}" if i else "Toàn truyện"
    if offset >= 0 and evidence:
        location += f" · ký tự {offset + 1}"
    return Finding(
        chapter_id=i,
        id=f"{i}-{kind}",
        location=location,
        type=kind,
        severity=severity,
        description=description,
        evidence=evidence[:180],
        required_action=action,
    )


def bad_names(text, book):
    for person in book.fixed.characters:
        first, _, last = person.name.partition(" ")
        for m in re.finditer(r"\b" + re.escape(first) + r" (\w+)\b", text):
            if (
                last
                and m[1][0].isupper()
                and m[1] != last.split()[0]
                and not any(c.name.startswith(m[0]) for c in book.fixed.characters)
            ):
                yield m[0], person.name


def repetitions(text):
    seen = set()
    for p in text.split("\n\n"):
        key = canonical(p)
        if len(key) >= 30 and key in seen:
            yield p
        seen.add(key)


def mentions(text, name):
    def normalized(value):
        return " ".join(unicodedata.normalize("NFC", value).casefold().split())

    return bool(name.strip() and re.search(r"(?<!\w)" + re.escape(normalized(name)) + r"(?!\w)", normalized(text)))


def validate(ch, plan, book, *, live=False, script=False, unicode_names=False):
    text = ch.text
    i = plan.ordinal
    issues = []

    def add(*args):
        issues.append(finding(i, *args, text=text))

    for wrong, right in bad_names(text, book):
        add(
            "character",
            "high",
            "Tên khác hồ sơ nhân vật.",
            wrong,
            "Xác minh tên " + right,
        )
        break
    for person in book.fixed.characters:
        present = mentions(text, person.name) if script or unicode_names else person.name in text
        if person.id in plan.characters and not present and (script or not issues):
            add(
                "character",
                "high",
                "Thiếu nhân vật bắt buộc.",
                person.name,
                "Khôi phục tên theo hồ sơ.",
            )
    wrong = next((m[0] for m in WRONG_DAY.finditer(text) if m[1] != str(i)), None)
    if wrong and (
        not live
        or book.fixed.timeline_constraints == "Mỗi ngày một chặng theo thứ tự tăng dần"
    ):
        add(
            "timeline", "high", "Ngày không khớp thứ tự.", wrong, f"Đối chiếu ngày {i}."
        )
    if "Cửa kho chỉ mở khi nước rút." in book.fixed.world_rules and (
        m := FLOOD.search(text)
    ):
        add("world", "critical", "Trái điều kiện mở kho.", m[0], "Chỉ mở khi nước rút.")
    if not live and any(e not in text for e in plan.events):
        add(
            "event",
            "high",
            "Thiếu bằng chứng sự kiện theo dàn ý.",
            plan.events[0],
            "Đối chiếu sự kiện đã chốt.",
        )
    if (
        not live
        and plan.thread_updates
        and any(s not in text for s in book.planned_reveals)
    ):
        add(
            "thread",
            "high",
            "Nút thắt chưa giải quyết.",
            plan.thread_updates[0],
            "Kiểm tra lời giải và kết thúc.",
        )
    units = len(text.split())
    if not 800 <= units <= 1200:
        add(
            "length",
            "high",
            "Chương ngoài khoảng độ dài.",
            str(units),
            "Điều chỉnh về 800–1200 đơn vị.",
        )
    if repeat := next(repetitions(text), None):
        add("repeat", "medium", "Đoạn bị lặp.", repeat, "Bỏ bản lặp.")
    if not live and i == 1 and "?" not in text[:250]:
        add(
            "hook",
            "medium",
            "Thiếu câu hỏi mở đầu MOCK.",
            text[:100],
            "Đối chiếu hook đã chọn.",
        )
    if long := next(
        (s for s in re.split(r"[.!?\n]", text) if len(s.split()) > 55), None
    ):
        add(
            "audio_prose", "medium", "Câu dài khi đọc.", long, "Chia câu tại điểm ngắt."
        )
    ending = text.rstrip().rstrip("”’\"')»") if script else text.rstrip()
    if not ending or ending[-1] not in ".!?…":
        add("punctuation", "low", "Thiếu dấu kết.", text[-40:], "Thêm dấu câu.")
    return issues


def scoring(issues):
    scores = LIMITS.copy()
    deductions = dict(
        logic=("logic", 10),
        pacing=("pacing", 7),
        originality=("originality", 15),
        ending=("ending", 5),
        character=("character", 10),
        timeline=("logic", 10),
        world=("logic", 10),
        event=("logic", 6),
        state=("logic", 10),
        thread=("ending", 5),
        length=("pacing", 10),
        repeat=("pacing", 7),
        duplicate=("originality", 15),
        similarity=("originality", 15),
        hook=("hook", 12),
        audio_prose=("audio_prose", 6),
        punctuation=("audio_prose", 1),
        emotion=("emotion", 5),
    )
    for item in issues:
        key, n = deductions[item.type]
        scores[key] = max(0, scores[key] - n)
    return scores


def passed(scores, issues):
    return (
        set(scores) == set(LIMITS)
        and all(0 <= scores[k] <= v for k, v in LIMITS.items())
        and sum(scores.values()) >= THRESHOLD
        and not any(x.severity in BLOCK for x in issues)
    )
