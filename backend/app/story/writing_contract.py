"""V1.2 Vietnamese stage directions shared by script providers."""

STYLE = (
    " Giữ đúng ngôi kể của fixed.pov cả ngoài hội thoại, tên và cách xưng hô đã chốt."
    " Không thêm nhân vật, luật hay năng lực để giải quyết bế tắc."
    " Nối từ hậu quả cảnh trước, không chép lại lời thoại. Mỗi cảnh có lựa chọn và hệ quả."
    " Dùng tiếng Việt tự nhiên, phân biệt giọng từng người, tránh lặp lời dẫn và giải thích cảm xúc."
)
EVIDENCE = (
    " Với từng lỗi, evidence phải trích nguyên văn 4–12 từ liên tiếp của đúng chương."
    " required_action nêu điều dự kiến, sai lệch thực tế và cách sửa tối thiểu."
    " Không gán high/critical cho sở thích văn phong hay giả định về nghề nghiệp."
    " Không nhân đôi lỗi. Chỉ yêu cầu nhân vật trong danh sách characters của chương."
)
DIRECTIONS = {
    "P01": "Tách biệt ba ý tưởng về động cơ, cơ chế xung đột và cái giá của kết thúc.",
    "P02": "Chấm theo tính riêng, luật thể loại và khả năng triển khai đủ thời lượng.",
    "P03": "Luật phải có điều kiện và hệ quả kiểm chứng được. Gắn bí mật với người biết và thời điểm bật mí.",
    "P04": "characters chỉ gồm ID bắt buộc ở chương đó. Gieo manh mối trước tiết lộ, chỉ rõ điểm chuyển và hệ quả.",
    "P05": "Mở bằng hành động hoặc chi tiết bất thường trong 30–60 giây đầu. Giấu lời giải.",
    "P06": STYLE,
    "P08": EVIDENCE + " Đối chiếu lời kể ngoài hội thoại với pov và kiểm tra sự kiện tiếp nối previous_state."
           " Không coi open_threads hoặc planned_reveals chưa tới hạn là lỗi."
           " Chỉ báo thiếu lời giải nếu chương hiện tại theo outline.thread_updates hoặc outline.events"
           " phải xử lý nó. Vẫn báo tiết lộ sớm, vi phạm luật và thiếu sự kiện bắt buộc."
           " Với high/critical, ghi rule_id cụ thể và điều kiện Bible hoặc mốc Outline bị vi phạm"
           " trong required_action. Nhận xét văn phong đơn thuần dùng low/medium."
           " passed phải là false nếu có bất kỳ high/critical nào.",
    "P09": EVIDENCE + " Soát độc lập toàn văn, nhất là cảnh lặp qua ranh giới chương, luật, nhân quả và kết thúc."
           " Trừ điểm đúng nhóm và trả passed=false khi có high/critical.",
    "P10": STYLE + " Chỉ sửa đoạn liên quan finding của chương này. Trả toàn văn chương sau sửa, giữ các đoạn đúng.",
}


def style_direction(genre: str, tropes: tuple[str, ...] = (), provider: str = "local") -> str:
    """CR-Q4-001: Cross-model Vietnamese writing style fragment extending STYLE."""
    from .quality_ext.writing_style import build_writing_style_fragment
    return build_writing_style_fragment(genre=genre, tropes=list(tropes), provider=provider)
