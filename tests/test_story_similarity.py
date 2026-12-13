"""Hand-labelled Vietnamese miniatures. No runtime calls or external corpus."""

import json
import pytest
from backend.app.story.similarity import compare, fingerprint, thresholds, Thresholds
from backend.app.ai.contracts import Fault

# genre, common trope, original, paraphrase, unrelated same-genre story,
# independently annotated plot and alternate plot. Labels are not used by compare().
CASES = [
    (
        "Trọng sinh",
        "Cơ hội thứ hai",
        "Lần thứ hai tỉnh dậy trước phiên đấu giá, Hà đem chiếc đồng hồ của cha đổi lấy sổ nợ. Cô đốt trang cuối để cứu xưởng in của cả làng.",
        "Trở về buổi bán đấu giá, Hà chuộc cuốn sổ bằng kỷ vật đeo tay cha để lại. Khi tờ giấy cuối hóa tro, nhà in thoát cảnh phát mãi.",
        "Được sống lại ngày chia tay, Lộc chọn chuyến tàu ngược chiều. Anh tìm thấy người thầy đầu tiên và học lại nghề đóng đàn.",
        "đấu giá|nợ xưởng|cứu làng|sổ nợ|đổi đồng hồ rồi đốt giấy|giữ xưởng",
        "chia tay|lỡ nghề|học đàn|gặp thầy|đổi tàu|đóng đàn",
    ),
    (
        "Xuyên không",
        "Thư thất lạc",
        "Vy bước qua vách ga cũ, tới năm con đê vỡ. Lá thư chưa gửi ghi giờ nước lên. Cô rung chuông trường để dân làng chạy lên đồi.",
        "Phía sau bức tường nhà ga là mùa lụt xưa. Đọc mảnh thư báo con nước, Vy gióng hồi chuông gọi mọi nhà sơ tán lên cao.",
        "Từ căn bếp cung đình, bếp trưởng rơi vào hội chợ tương lai. Một bức thư lạc địa chỉ dẫn ông tới quầy gia vị của cháu gái.",
        "ga cũ|vỡ đê|cứu dân|giờ lũ|đọc thư rồi rung chuông|sơ tán",
        "bếp xưa|lạc thời|tìm nhà|địa chỉ|đọc thư tới hội chợ|gặp cháu",
    ),
    (
        "Linh dị/quy tắc",
        "Lời hứa",
        "Quán trọ chỉ nhận khách không bóng. Mai hứa đưa em về trước sáng. Cô che đèn để cả hai đi qua cửa, bỏ lại chiếc bóng thứ ba.",
        "Muốn rời nhà nghỉ, hai chị em phải giấu bóng mình. Mai úp chụp đèn, giữ lời đưa em ra ngoài lúc trời chưa sáng. Một bóng lạ ở lại.",
        "Đêm rằm không ai được huýt sáo bên cầu. Người giữ bến đã hứa gọi thuyền cho mẹ nên gõ hai viên đá vào nhau.",
        "quán trọ|bóng|cứu em|bóng thứ ba|che đèn|thoát",
        "bến sông|cấm sáo|đón mẹ|đá|gõ đá|gọi thuyền",
    ),
    (
        "Tu tiên",
        "Giấu thân phận",
        "Đệ tử quét sân giấu linh căn trong chậu mai. Khi kiếm trận sụp đổ, cậu bẻ một cành khô làm kiếm. Môn phái được cứu nhưng cây mai không nở nữa.",
        "Thiếu niên làm tạp dịch đã gửi pháp lực vào gốc mai. Trận pháp tan vỡ buộc cậu dùng nhánh cây thay lưỡi kiếm. Từ đó sân chùa vắng hoa.",
        "Vị trưởng lão cải trang thành người bán trà để tìm kẻ trộm đan dược. Vệt mật trên miệng chén tố cáo con chồn nhỏ.",
        "quét sân|vỡ trận|cứu môn phái|linh căn|bẻ cành|mai tàn",
        "bán trà|trộm thuốc|truy tìm|chồn|xem chén|bắt chồn",
    ),
    (
        "Mạt thế",
        "Chia khẩu phần",
        "Giếng cuối cùng đã nhiễm mặn. Tổ trưởng tháo pin đài phát thanh chạy máy lọc. Cả trạm có nước uống nhưng bỏ lỡ bản tin cứu hộ.",
        "Mặn chát đến giọt cuối, nước giếng cần được lọc ngay. Người chỉ huy rút nguồn chiếc radio nuôi bộ lọc. Không ai nghe thấy giờ trực thăng đến.",
        "Đoàn xe chia gạo ở cửa hầm. Một đứa bé gieo phần của mình trong chiếc ủng rách và mùa sau đổi hạt giống lấy bản đồ.",
        "giếng mặn|khát|cứu trạm|pin|lọc nước|lỡ cứu hộ",
        "đoàn xe|đói|gieo gạo|ủng|đổi hạt|bản đồ",
    ),
]


def entry(text, meta):
    return dict(
        text=text,
        features=dict(
            zip(
                ("premise", "conflict", "motive", "twist", "events", "ending"),
                meta.split("|"),
                strict=True,
            )
        ),
    )


def labelled():
    for i, (genre, trope, original, para, other, meta, alternate) in enumerate(CASES):
        base = entry(original, meta)
        yield (
            genre,
            "copy" if i < 3 else "normalized",
            True,
            base,
            entry(original if i < 3 else original.upper() + "!", meta),
        )
        # Independent annotations can differ even when the plots match.
        paraphrase_meta = (
            meta
            if i < 3
            else meta.replace("mai tàn", "sân không hoa").replace(
                "lỡ cứu hộ", "không nghe tin"
            )
        )
        yield genre, "paraphrase", True, base, entry(para, paraphrase_meta)
        yield genre, "same_genre_trope", False, base, entry(other, alternate)
        other_case = CASES[(i + 1) % len(CASES)]
        yield genre, "independent", False, base, entry(other_case[2], other_case[5])


def evaluate(pairs, policy):
    results = []
    summary = dict(TP=0, TN=0, FP=0, FN=0)
    for genre, kind, positive, a, b in pairs:
        match = compare(
            fingerprint(a["text"]),
            fingerprint(b["text"]),
            a["features"],
            b["features"],
            policy,
        )
        predicted = match["decision"] != "distinct"
        bucket = ("T" if predicted == positive else "F") + ("P" if predicted else "N")
        summary[bucket] += 1
        results.append(dict(genre=genre, kind=kind, bucket=bucket, **match))
    return summary, results


def test_offline_calibration():
    summary, results = evaluate(labelled(), Thresholds())
    assert summary == dict(TP=8, TN=10, FP=0, FN=2)
    assert all(
        r["decision"] == "reject"
        for r in results
        if r["kind"] in ("copy", "normalized")
    )
    assert all(
        r["decision"] == "distinct" for r in results if r["kind"] == "same_genre_trope"
    )
    assert {r["kind"] for r in results if r["bucket"] == "FN"} == {"paraphrase"}
    assert all(r["reasons"] for r in results if r["decision"] != "distinct")


def test_config_and_invalid(monkeypatch):
    a = fingerprint("một hai ba bốn năm sáu bảy tám chín mười")
    b = fingerprint("một hai ba bốn năm sáu bảy tám chín khác")
    assert compare(a, b, {}, {}, Thresholds())["decision"] == "distinct"
    monkeypatch.setenv("ASF_SIMILARITY", json.dumps(dict(review=0.7)))
    result = compare(a, b, {}, {}, thresholds())
    assert result["decision"] == "review" and result["shared_5grams"] == 5
    monkeypatch.setenv("ASF_SIMILARITY", '{"review":0.99}')
    with pytest.raises(Fault):
        thresholds()


if __name__ == "__main__":
    print(json.dumps(evaluate(labelled(), thresholds()), ensure_ascii=False))
