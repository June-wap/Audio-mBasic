"""Prepare or score the ASF-027 reader packet locally. Never contacts a provider."""

import argparse
import json
from pathlib import Path
from hashlib import sha256

from backend.app.story.similarity import compare, fingerprint, thresholds


BRIEFS = [
    (
        "Trọng sinh",
        "Cơ hội thứ hai",
        "Người thợ in trở lại ngày đóng cửa tòa báo, phải chọn giữa cứu việc làm và công bố một sai phạm.",
        "Một vận động viên sống lại buổi tuyển chọn, từ bỏ vị trí chính để tìm người em đã mất tích.",
    ),
    (
        "Xuyên không",
        "Thư thất lạc",
        "Cô lái đò đến bến sông thời ông ngoại, lá thư báo lũ khiến cô phải thay đổi tuyến sơ tán.",
        "Người làm đồng hồ đến thành phố tương lai, bức thư sai địa chỉ giúp anh tìm người tạo ra lịch mới.",
    ),
    (
        "Linh dị/quy tắc",
        "Lời hứa",
        "Người gác hải đăng hứa đón em về, nhưng chỉ được thắp đèn khi biển không có tàu.",
        "Cô giáo hứa điểm danh đủ học sinh, trong lớp có một cái tên không được đọc thành tiếng.",
    ),
    (
        "Tu tiên",
        "Giấu thân phận",
        "Đệ tử phụ bếp giấu khả năng nghe tiếng linh thảo và phát hiện thuốc cứu sư phụ đang cạn.",
        "Một trưởng lão giả làm thợ rèn để tìm người phá lời thề bảo vệ cây cầu trên mây.",
    ),
    (
        "Mạt thế",
        "Chia khẩu phần",
        "Trạm khí tượng còn một bình oxy, hai chị em phải quyết định ai sẽ sửa bộ phát tín hiệu.",
        "Người coi kho chia hạt giống cuối cùng và phát hiện một cộng đồng sống dưới đường tàu cũ.",
    ),
]
PLOT = ("premise", "conflict", "motive", "twist", "events", "ending")
LABELS = {"duplicate", "distinct"}


def prepare():
    stories = {}
    pairs = []
    for n, (genre, trope, a, b) in enumerate(BRIEFS, 1):
        for slot, brief in (
            ("A", a),
            ("B", b),
            (
                "C",
                f"Diễn đạt lại {n}A. Giữ chuỗi sự kiện, động cơ, nút thắt và kết thúc. Đổi cách kể và cấu trúc câu.",
            ),
        ):
            stories[f"{n}{slot}"] = dict(
                genre=genre,
                trope=trope,
                brief=brief,
                rights_confirmed=False,
                text="",
                features=dict.fromkeys(PLOT),
                model=None,
                prompt_versions={},
                script_version=None,
                cost_microusd=None,
            )
        for other in (f"{n}B", f"{n}C", f"{n % 5 + 1}A"):
            pairs.append(
                dict(
                    left=f"{n}A",
                    right=other,
                    reader1=None,
                    reader2=None,
                    adjudication=None,
                )
            )
    return dict(stories=stories, pairs=pairs)


def score(packet):
    policy = thresholds()
    expected = prepare()
    stories = packet["stories"]
    if set(stories) != set(expected["stories"]):
        raise ValueError("Cần đủ 15 mã truyện.")
    prints = {}
    for sid, s in stories.items():
        if (
            s["rights_confirmed"] is not True
            or not s["text"].strip()
            or s["genre"] != expected["stories"][sid]["genre"]
        ):
            raise ValueError(f"Thiếu quyền, sai nhóm hoặc thiếu nội dung {sid}.")
        if set(s["features"]) != set(PLOT) or not all(s["features"].values()):
            raise ValueError(f"Thiếu đặc trưng cốt truyện {sid}.")
        prints[sid] = fingerprint(s["text"])
    if len({f[1] for f in prints.values()}) != 15:
        raise ValueError("Cần 15 văn bản riêng biệt trước khi tạo bản sao đối chứng.")
    pairs = packet["pairs"]
    if [(r["left"], r["right"]) for r in pairs] != [
        (r["left"], r["right"]) for r in expected["pairs"]
    ]:
        raise ValueError("Danh sách cặp không khớp phiếu đánh giá.")
    results = []
    counts = dict(TP=0, TN=0, FP=0, FN=0)
    for pair in pairs:
        a, b = pair["left"], pair["right"]
        one, two = pair["reader1"], pair["reader2"]
        label = one if one == two else pair["adjudication"]
        if not {one, two, label} <= LABELS:
            raise ValueError(f"Cần hai nhãn độc lập và phân xử bất đồng cho {a}/{b}.")
        match = compare(
            prints[a], prints[b], stories[a]["features"], stories[b]["features"], policy
        )
        positive = match["decision"] != "distinct"
        bucket = ("T" if positive == (label == "duplicate") else "F") + (
            "P" if positive else "N"
        )
        counts[bucket] += 1
        results.append(dict(left=a, right=b, label=label, bucket=bucket, **match))
    controls = []
    for sid, s in stories.items():
        if sid.endswith("A"):
            for kind, other in [
                ("copy", s["text"]),
                ("normalized", "  " + s["text"] + "\n"),
            ]:
                match = compare(
                    prints[sid],
                    fingerprint(other),
                    s["features"],
                    s["features"],
                    policy,
                )
                controls.append(dict(source=sid, kind=kind, **match))

    def rate(n, d):
        return n / (n + d) if n + d else None

    return dict(
        policy=policy.model_dump(),
        counts=counts,
        fpr=rate(counts["FP"], counts["TN"]),
        fnr=rate(counts["FN"], counts["TP"]),
        hashes={k: v[0] for k, v in prints.items()},
        pairs=results,
        controls=controls,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "score"])
    action = parser.parse_args().action
    folder = Path(__file__).resolve().parents[1] / "outputs" / "ASF-027"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "readers.json"
    if action == "prepare":
        output = prepare()
    else:
        raw = path.read_bytes()
        output = score(json.loads(raw))
        output["packet_sha256"] = sha256(raw).hexdigest()
        path = folder / ("result-" + output["packet_sha256"][:12] + ".json")
    with path.open("x", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(path)
