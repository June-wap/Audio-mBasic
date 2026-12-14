"""Q4 Vietnamese Writing Style, Emotion/Engagement Plans & Prose/Dialogue Validators.

Zero-conflict extension module for AI Story Factory V1.2 (SCRIPT ONLY).
Reuses Codex's ``writing_contract.STYLE`` and Q0's ``ExtendedFinding`` without
modifying any Codex-owned file or duplicating Q1's plot/world rules.

Core design principles:
- Frequency & context-aware Vietnamese prose checks (never single-phrase bans).
- Severity discipline: personal style/craft advisories stay ``low``/``medium``;
  only hard script contamination (Markdown, AI boilerplate, technical notes) is ``high``.
- Slow emotional breather scenes with genuine emotional shift are explicitly preserved.
- Cliffhangers are NOT mandatory in every chapter.
- Engagement assessment is explicitly labeled ``structural_engagement_assessment``
  and never claims real listener retention without audience data.
- Prompt fragments are 100% deterministic and identical across GPT, Gemini, and Local.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ..writing_contract import STYLE as CODEX_WRITING_STYLE
from .contracts import ExtendedFinding

# ---------------------------------------------------------------------------
# 1. Writing Style Profiles (9 Codex Genres + 8 Trope Modifiers)
# ---------------------------------------------------------------------------


class WritingStyleProfile(BaseModel):
    """Stylistic execution and audio-readability profile for a Codex genre."""

    model_config = ConfigDict(extra="forbid")

    profile_id: str = Field(min_length=1)
    genre: str = Field(min_length=1)
    trope_modifiers: list[str] = Field(default_factory=list)
    narrative_tone: str = Field(min_length=1)
    point_of_view: str = Field(min_length=1)
    vocabulary_register: str = Field(min_length=1)
    sentence_rhythm: str = Field(min_length=1)
    dialogue_style: str = Field(min_length=1)
    description_density: str = Field(min_length=1)
    emotional_intensity: str = Field(min_length=1)
    pacing_profile: str = Field(min_length=1)
    common_writing_mistakes: list[str] = Field(min_length=1)


_BASE_STYLE_PROFILES: dict[str, WritingStyleProfile] = {
    "Linh dị/quy tắc": WritingStyleProfile(
        profile_id="q4-style-linh-di-quy-tac",
        genre="Linh dị/quy tắc",
        narrative_tone="Lạnh lẽo, kìm nén, căng thẳng âm ỉ và rợn ngợp từ chi tiết đời thường lệch chuẩn",
        point_of_view="Ngôi thứ nhất hoặc ngôi thứ ba cận cảnh, khóa chặt cảm giác quan sát trực tiếp",
        vocabulary_register="Tiếng Việt đời thường sắc lạnh, giàu từ tượng thanh và giác quan, tránh lối tả ma quái sáo rỗng",
        sentence_rhythm="Xen kẽ câu ngắn dứt khoát khi nguy hiểm áp sát với câu trung bình chậm rãi khi dò xét dấu hiệu lạ",
        dialogue_style="Ngắn, dè chừng, nhiều khoảng lặng và hàm ý; lời nói thay đổi độ gấp gáp khi chạm giới hạn tâm lý",
        description_density="Tập trung vào âm thanh, ánh sáng, nhiệt độ và một chi tiết dị thường nổi bật mỗi cảnh thay vì tả tràn lan",
        emotional_intensity="Bất an tăng dần theo lớp, ưu tiên phản ứng sinh lý (lạnh gáy, cứng họng, nín thở) hơn là gọi tên nỗi sợ",
        pacing_profile="Khởi nhịp chậm có chủ đích để dựng không khí, siết nhịp đột ngột ở khoảnh khắc dị biến rồi lắng ngắn trước đợt sau",
        common_writing_mistakes=[
            "Lạm dụng tính từ hô hào như 'đáng sợ vô cùng', 'rùng rợn tột độ' thay vì tả dấu hiệu cụ thể",
            "Nhồi liên tiếp nhiều cảnh hù dọa làm trơ cảm giác nghe",
            "Giải thích dài dòng cơ chế kỳ dị ngay lúc cần giữ nhịp căng thẳng",
        ],
    ),
    "Trọng sinh": WritingStyleProfile(
        profile_id="q4-style-trong-sinh",
        genre="Trọng sinh",
        narrative_tone="Tỉnh táo, sắc sảo, ẩn giấu dư chấn quá khứ dưới bề mặt điềm tĩnh",
        point_of_view="Ngôi thứ nhất hoặc ngôi thứ ba bám sát nội tâm nhân vật quay lại",
        vocabulary_register="Tiếng Việt hiện đại gọn gàng, giàu đối chiếu tinh tế giữa sắc thái cũ và mới",
        sentence_rhythm="Nhịp chắc, dứt khoát trong suy tính; chậm và trầm xuống khi chạm ký ức đau thương hoặc người thân cũ",
        dialogue_style="Có lớp nghĩa ngầm giữa điều nhân vật nói ra và điều giữ lại; tránh độc thoại giải thích quá đà",
        description_density="Vừa phải, nhấn vào vật chứng, nét mặt quen thuộc và cảm giác lệch pha khi bước lại khung cảnh cũ",
        emotional_intensity="Nén chặt rồi vỡ đúng chỗ; giữ sức nặng hối tiếc và cảnh giác thay vì lạnh lùng vô cảm",
        pacing_profile="Nhanh gọn ở đoạn tái lập tình huống quen, chậm lại ở điểm rẽ nhánh mới và các cuộc đối đầu tâm lý",
        common_writing_mistakes=[
            "Kể lể quá dài ký ức đời trước khiến mở đầu ì ạch khi nghe",
            "Để nhân vật lúc nào cũng đắc thắng một màu, mất độ chân thực cảm xúc",
            "Lặp lại liên tục cụm 'kiếp trước tôi đã...' ở đầu nhiều đoạn liền nhau",
        ],
    ),
    "Mạt thế": WritingStyleProfile(
        profile_id="q4-style-mat-the",
        genre="Mạt thế",
        narrative_tone="Khốc liệt, thực dụng, gấp gáp nhưng vẫn giữ những khoảng lặng nhân tính",
        point_of_view="Ngôi thứ ba cận cảnh hoặc ngôi thứ nhất trực diện theo nhịp sinh tồn",
        vocabulary_register="Tiếng Việt gãy gọn, cụ thể về vật tư, địa hình, thể lực và thời tiết; hạn chế thuật ngữ ngoại lai thừa",
        sentence_rhythm="Câu ngắn, động từ mạnh trong cảnh chạy trốn và va chạm; giãn nhịp vừa đủ khi nghỉ chân hoặc kiểm kê",
        dialogue_style="Thực tế, cắt bỏ xã giao thừa, rõ vai trò và mức độ tin cậy giữa các thành viên",
        description_density="Ưu tiên chi tiết vật lý có tác động trực tiếp đến sống còn (đói, khát, tiếng động, tầm nhìn, vết thương)",
        emotional_intensity="Căng thẳng bền bỉ xen những khoảnh khắc lắng đọng ngắn về mất mát hoặc lòng tin",
        pacing_profile="Đẩy nhịp cao theo chuỗi áp lực nguồn lực và đe dọa, chừa khoảng thở ngắn để người nghe kịp thấm hậu quả",
        common_writing_mistakes=[
            "Liệt kê danh sách đồ đạc như hóa đơn kéo dài làm đứt mạch truyện nghe",
            "Đẩy hành động liên hồi không có điểm nghỉ khiến người nghe mệt tai",
            "Diễn đạt lời thoại quá văn hoa không hợp hoàn cảnh sinh tồn khẩn cấp",
        ],
    ),
    "Xuyên không": WritingStyleProfile(
        profile_id="q4-style-xuyen-khong",
        genre="Xuyên không",
        narrative_tone="Sống động, giàu tò mò và va chạm cảm giác giữa tư duy hiện đại với nếp sống xa lạ",
        point_of_view="Ngôi thứ nhất hoặc ngôi thứ ba bám nhân vật mới đến để người nghe khám phá cùng",
        vocabulary_register="Tiếng Việt tự nhiên, pha sắc thái cổ phong hoặc địa phương vừa phải, dễ nghe, không lạm dụng Hán Việt nặng",
        sentence_rhythm="Mềm mại khi tả phong vật và nếp sống, nhanh và sắc hơn khi nhân vật ứng biến trước tình huống lạ",
        dialogue_style="Phân tách rõ giọng nói tự nhiên của nhân vật mới đến với cách xưng hô, lễ nghi của người bản địa",
        description_density="Giàu hình ảnh đời sống (mùi khói, chất vải, tiếng chợ, phép tắc) nhưng chắt lọc 2-3 chi tiết đắt mỗi cảnh",
        emotional_intensity="Từ bỡ ngỡ, đề phòng chuyển dần sang gắn bó hoặc quyết tâm thích nghi",
        pacing_profile="Mở nhịp bằng cú sốc đổi môi trường, giữ nhịp vừa phải kết hợp khám phá và giải quyết rào cản từng bước",
        common_writing_mistakes=[
            "Dùng ngôn ngữ mạng hiện đại chen lạc lõng vào lời kể bối cảnh cổ",
            "Nhồi kiến thức lịch sử hoặc phong tục dài dòng như sách giáo khoa",
            "Đổi cách xưng hô cổ - hiện đại lộn xộn trong cùng một cuộc thoại",
        ],
    ),
    "Xuyên sách": WritingStyleProfile(
        profile_id="q4-style-xuyen-sach",
        genre="Xuyên sách",
        narrative_tone="Sắc bén, có độ tỉnh táo quan sát và tương phản nhẹ giữa dự đoán với thực tế sống động",
        point_of_view="Ngôi thứ nhất hoặc ngôi thứ ba cận cảnh giàu độc thoại nội tâm tiết chế",
        vocabulary_register="Tiếng Việt hiện đại mạch lạc, tránh lạm dụng thuật ngữ meta như 'plot', 'flag', 'buff' trong văn bản audio",
        sentence_rhythm="Linh hoạt, có nhịp ngắt thông minh khi nhân vật phát hiện chi tiết thực tế khác bản gốc trong đầu",
        dialogue_style="Tự nhiên theo bối cảnh thế giới trong sách; giữ lời thoại sống như người thật thay vì đọc kịch bản",
        description_density="Tập trung vào ánh mắt, cử chỉ và phản ứng ngoài dự liệu của các nhân vật vốn bị xem là 'vai mẫu'",
        emotional_intensity="Chuyển từ tâm thế người ngoài cuộc sang lo âu, đồng cảm và buộc phải nhập cuộc thật sự",
        pacing_profile="Nhanh gọn ở đoạn nhận diện tình thế, tăng dần độ căng khi cốt truyện trượt khỏi quỹ đạo cũ",
        common_writing_mistakes=[
            "Chêm quá nhiều từ tiếng Anh hoặc thuật ngữ cộng đồng đọc truyện gây sượng khi đọc thành tiếng",
            "Để nhân vật bình luận meta liên tục làm đứt mạch nhập tâm của người nghe",
            "Miêu tả nhân vật khác như hình nộm một chiều trong lời kể",
        ],
    ),
    "Hệ thống": WritingStyleProfile(
        profile_id="q4-style-he-thong",
        genre="Hệ thống",
        narrative_tone="Rõ ràng, mạch lạc, có nhịp thử thách - phản hồi dứt khoát nhưng vẫn giữ hơi thở con người",
        point_of_view="Ngôi thứ nhất hoặc ngôi thứ ba bám nhân vật chính",
        vocabulary_register="Tiếng Việt gọn, dễ đọc thành tiếng; Việt hóa thông báo hệ thống ngắn gọn, tránh bảng biểu dài",
        sentence_rhythm="Tách nhịp rõ giữa lời kể cảm xúc với thông báo hệ thống ngắn lạnh lùng để người nghe dễ phân biệt",
        dialogue_style="Tương tác gọn, sắc; lời hệ thống (nếu có giọng riêng) cần nhất quán về âm sắc và độ súc tích",
        description_density="Ưu tiên cảm giác vật lý và tâm lý khi nhận nhiệm vụ hoặc chịu hệ quả hơn là đọc dài chỉ số",
        emotional_intensity="Cân bằng giữa hứng khởi vượt ải với áp lực ràng buộc và nghi ngờ bản chất cuộc chơi",
        pacing_profile="Nhịp rõ theo chu kỳ mục tiêu nhỏ - trở ngại - trả giá - chuyển nấc, tránh lặp công thức đơn điệu",
        common_writing_mistakes=[
            "Đọc tràn lan bảng chỉ số, phần trăm, ký hiệu ngoặc vuông làm vỡ nhịp audio",
            "Chêm từ game tiếng Anh dày đặc thay vì diễn đạt tiếng Việt tự nhiên",
            "Lặp cùng một mẫu câu thông báo giống hệt nhau quá nhiều lần trong một chương",
        ],
    ),
    "Tu tiên": WritingStyleProfile(
        profile_id="q4-style-tu-tien",
        genre="Tu tiên",
        narrative_tone="Hào hùng pha trầm mặc, có chiều sâu thời gian và cảm giác khắc nghiệt của con đường tu luyện",
        point_of_view="Ngôi thứ ba cận cảnh (phổ biến) hoặc ngôi thứ nhất trầm tĩnh",
        vocabulary_register="Tiếng Việt giàu âm hưởng cổ trang vừa phải, trong sáng, tránh Hán Việt cầu kỳ khó hiểu khi nghe",
        sentence_rhythm="Khoan thai, có nhạc tính khi tả cảnh giới và tâm cảnh; dồn dập, sắc gọn khi giao đấu",
        dialogue_style="Đĩnh đạc, rõ tôn ti sư đồ - tông môn - tán tu; tránh khẩu hiệu lên gân sáo mòn",
        description_density="Nhấn vào khí chất, biến đổi cảm quan, thiên địa và cái giá thể xác/tâm ma thay vì tả chiêu thức rườm rà",
        emotional_intensity="Sâu lắng, kìm nén, tôn trọng sự cô độc và lựa chọn đánh đổi",
        pacing_profile="Xen kẽ nhịp chậm của tu hành, tích lũy với nhịp bùng nổ ngắn và rõ nét ở các trận chiến hay độ kiếp",
        common_writing_mistakes=[
            "Dịch word-by-word kiểu văn mạng Trung Quốc ('một cách lãnh đạm', 'không khỏi hít vào một ngụm khí lạnh')",
            "Kể tên chiêu thức và cảnh giới dài dằng dặc gây rối tai người nghe",
            "Lạm dụng cụm từ sáo mòn như 'ánh mắt lóe lên hàn quang' lặp lại liên tục",
        ],
    ),
    "Đô thị": WritingStyleProfile(
        profile_id="q4-style-do-thi",
        genre="Đô thị",
        narrative_tone="Chân thực, gần gũi, sắc sảo về áp lực công việc, tiền bạc và quan hệ xã hội hiện đại",
        point_of_view="Ngôi thứ nhất hoặc ngôi thứ ba cận cảnh tự nhiên",
        vocabulary_register="Tiếng Việt đương đại chuẩn xác, đúng ngữ cảnh nghề nghiệp nhưng không biến thành văn bản hành chính",
        sentence_rhythm="Gọn gàng, linh hoạt, bám nhịp sống thành thị và tiết tấu đối đáp đời thường",
        dialogue_style="Đời thường, có ẩn ý xã giao và va chạm lợi ích; phân biệt rõ giọng cấp trên, đồng nghiệp, người thân",
        description_density="Chấm phá bằng chi tiết đời thực (tiếng thang máy, ánh đèn văn phòng, tin nhắn chưa đọc, quán ăn khuya)",
        emotional_intensity="Tinh tế, thấm chậm từ mệt mỏi, tự trọng, tổn thương đến khoảnh khắc bứt phá",
        pacing_profile="Nhịp đều, sắc nét qua các cuộc thương lượng, bước ngoặt nghề nghiệp và khoảng lắng cuối ngày",
        common_writing_mistakes=[
            "Chêm tiếng Anh công sở vô tội vạ làm câu văn lợn cợn khi đọc audio",
            "Lời thoại dài dòng như bài thuyết trình hoặc giải thích kiến thức tài chính khô khan",
            "Dùng đại từ 'anh ấy/cô ấy' máy móc thay cho tên riêng hoặc cách xưng hô đời thực",
        ],
    ),
    "Ngôn tình": WritingStyleProfile(
        profile_id="q4-style-ngon-tinh",
        genre="Ngôn tình",
        narrative_tone="Giàu cảm xúc, tinh tế, chân thành và chú trọng rung động giữa các khoảng lặng",
        point_of_view="Ngôi thứ nhất hoặc ngôi thứ ba cận cảnh luân phiên có kiểm soát rõ ràng",
        vocabulary_register="Tiếng Việt mềm mại, giàu sắc thái biểu cảm nhưng trong sáng, tránh sến súa sáo rỗng",
        sentence_rhythm="Uyển chuyển, có độ ngân ở những câu chạm cảm xúc; ngắt gọn khi hai người giằng co hoặc né tránh",
        dialogue_style="Giàu ẩn ý tình cảm, có nhịp ngập ngừng, phản ứng nhỏ và thay đổi xưng hô theo độ thân mật",
        description_density="Tập trung vào ánh nhìn, khoảng cách cơ thể, giọng nói, cử chỉ chăm sóc hoặc rạn nứt nhỏ",
        emotional_intensity="Cao nhưng có lớp lang phát triển tự nhiên, ưu tiên hành động nhỏ thay cho lời kể cảm xúc trực diện",
        pacing_profile="Cho phép nhịp chậm ở các cảnh bồi đắp tình cảm hoặc hàn gắn, giữ độ căng mềm qua hiểu lầm có căn cứ",
        common_writing_mistakes=[
            "Kể thẳng cảm xúc quá nhiều ('cô cảm thấy đau lòng vô cùng') thay vì tả hành vi và phản ứng",
            "Lặp lại công thức miêu tả ngoại hình kiểu dịch máy",
            "Đổi xưng hô anh-em / tôi-anh thất thường không gắn với chuyển biến tâm lý",
        ],
    ),
}

TROPE_STYLE_MODIFIERS: dict[str, str] = {
    "Báo thù": "Giữ giọng văn tỉnh táo và sắc lạnh khi chuẩn bị đòn đáp trả; tránh hả hê quá đà làm mất chiều sâu cái giá phải trả.",
    "Tích trữ": "Tả vật tư qua trải nghiệm cụ thể (mùi, trọng lượng, không gian chất đầy) thay vì đọc danh sách mua sắm kéo dài.",
    "Thiên kim thật giả": "Phân biệt rõ giọng điệu, thói quen ứng xử và độ tự chủ của hai nhân vật bằng chi tiết đời sống, tránh tô đen một chiều.",
    "Nữ phụ thức tỉnh": "Chuyển dần nhịp câu từ dè dặt, phụ thuộc sang chủ động, dứt khoát; thể hiện sự tỉnh thức qua lựa chọn ngôn từ.",
    "Đọc tâm": "Tách nhịp rõ giữa lời nói thành tiếng và dòng suy nghĩ nghe được để người nghe audio không bị lẫn kênh.",
    "Truy thê hỏa táng tràng": "Giữ tiết chế ở lời xin lỗi và sự kiên định trong giọng từ chối; tránh sướt mướt lặp lại cùng một lời cầu xin.",
    "Thay đổi số phận": "Tạo độ tương phản tinh tế giữa chi tiết quen thuộc cũ với biến số mới nảy sinh bằng nhịp ngắt bất ngờ.",
    "Giả heo ăn thịt hổ": "Phân lớp rõ giữa bề ngoài mềm mỏng trong đối thoại với sự sắc bén, ngắn gọn trong độc thoại nội tâm.",
}


def list_style_profiles() -> list[WritingStyleProfile]:
    """Return all 9 base genre style profiles in deterministic order."""
    return [profile.model_copy(deep=True) for profile in _BASE_STYLE_PROFILES.values()]


def get_style_profile(
    genre: str,
    tropes: list[str] | None = None,
) -> WritingStyleProfile:
    """Return a WritingStyleProfile for one of Codex's 9 genres with optional trope modifiers."""
    if genre not in _BASE_STYLE_PROFILES:
        valid = ", ".join(_BASE_STYLE_PROFILES.keys())
        raise ValueError(f"Thể loại chưa có hồ sơ văn phong Q4: '{genre}'. Hợp lệ: {valid}")
    profile = _BASE_STYLE_PROFILES[genre].model_copy(deep=True)
    modifiers: list[str] = []
    seen: set[str] = set()
    for trope in tropes or []:
        if trope in TROPE_STYLE_MODIFIERS and trope not in seen:
            modifiers.append(f"{trope}: {TROPE_STYLE_MODIFIERS[trope]}")
            seen.add(trope)
    profile.trope_modifiers = modifiers
    return profile


# ---------------------------------------------------------------------------
# 2. Emotion Plan (Per-Chapter Emotional Arc, No Mandatory Cliffhanger)
# ---------------------------------------------------------------------------


class ChapterEmotionPlan(BaseModel):
    """Per-chapter emotional progression plan.

    Explicitly does NOT require a cliffhanger in every chapter.
    """

    model_config = ConfigDict(extra="forbid")

    chapter_ordinal: int = Field(ge=1)
    emotional_starting_state: str = Field(min_length=1)
    emotional_objective: str = Field(min_length=1)
    conflict: str = Field(min_length=1)
    curiosity_gap: str = Field(min_length=1)
    emotional_beat: str = Field(min_length=1)
    mini_payoff: str = Field(min_length=1)
    emotional_ending_state: str = Field(min_length=1)
    has_cliffhanger: bool = False


def _norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def validate_emotion_plan(plans: list[ChapterEmotionPlan]) -> list[ExtendedFinding]:
    """Validate emotional shift, ordering, and variety across chapter emotion plans.

    Never requires ``has_cliffhanger=True``; chapters may close on emotional resonance,
    quiet dread, relief, or revelation without a cliffhanger.
    """
    findings: list[ExtendedFinding] = []
    if not plans:
        findings.append(
            ExtendedFinding(
                finding_id="Q4-EMO-001-0",
                rule_id="Q4-EMO-001",
                category="emotion",
                severity="medium",
                confidence=1.0,
                chapter_id=0,
                evidence="emotion_plan=[]",
                expected_behavior="Có kế hoạch cảm xúc theo từng chương với điểm đầu, nhịp chuyển và điểm kết.",
                actual_behavior="Danh sách kế hoạch cảm xúc đang trống.",
                root_cause="Chưa lập bản đồ cảm xúc cho các chương.",
                revision_instruction="Bổ sung ChapterEmotionPlan cho từng chương trước khi viết bản thảo.",
                verification_status="CONFIRMED",
                source_layer="deterministic",
            )
        )
        return findings

    seen_ordinals: set[int] = set()
    prev_ordinal = 0
    prev_signature: tuple[str, str, str] | None = None

    for idx, plan in enumerate(plans):
        ch = plan.chapter_ordinal
        if ch in seen_ordinals or ch <= prev_ordinal:
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q4-EMO-002-{idx}",
                    rule_id="Q4-EMO-002",
                    category="emotion",
                    severity="medium",
                    confidence=1.0,
                    chapter_id=ch,
                    evidence=f"chapter_ordinal={ch} sau chương {prev_ordinal}",
                    expected_behavior="Số thứ tự chương trong kế hoạch cảm xúc tăng dần và không trùng lặp.",
                    actual_behavior=f"Chương {ch} bị trùng hoặc sai thứ tự so với chương {prev_ordinal}.",
                    root_cause="Thứ tự chương trong kế hoạch cảm xúc không nhất quán.",
                    revision_instruction="Sắp xếp lại chapter_ordinal tăng dần liên tục và loại bỏ chương trùng.",
                    verification_status="CONFIRMED",
                    source_layer="deterministic",
                )
            )
        seen_ordinals.add(ch)
        prev_ordinal = ch

        start_norm = _norm(plan.emotional_starting_state)
        end_norm = _norm(plan.emotional_ending_state)
        if start_norm == end_norm:
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q4-EMO-003-{ch}",
                    rule_id="Q4-EMO-003",
                    category="emotion",
                    severity="low",
                    confidence=0.85,
                    chapter_id=ch,
                    evidence=f"{plan.emotional_starting_state} -> {plan.emotional_ending_state}",
                    expected_behavior="Trạng thái cảm xúc cuối chương có độ dịch chuyển rõ so với đầu chương.",
                    actual_behavior=f"Chương {ch} giữ nguyên trạng thái '{plan.emotional_starting_state}' từ đầu đến cuối.",
                    root_cause="Thiếu chuyển biến cảm xúc sau xung đột và mini_payoff của chương.",
                    revision_instruction="Làm rõ sắc thái cảm xúc mới ở emotional_ending_state sau emotional_beat.",
                    verification_status="CONFIRMED",
                    source_layer="advisory",
                )
            )

        signature = (start_norm, end_norm, _norm(plan.emotional_objective))
        if prev_signature is not None and signature == prev_signature:
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q4-EMO-004-{ch}",
                    rule_id="Q4-EMO-004",
                    category="emotion",
                    severity="medium",
                    confidence=0.85,
                    chapter_id=ch,
                    evidence=f"Chương {ch}: {plan.emotional_objective}",
                    expected_behavior="Hai chương liên tiếp cần thay đổi mục tiêu hoặc cung cảm xúc để tránh đơn điệu.",
                    actual_behavior=f"Chương {ch} lặp nguyên cung cảm xúc và mục tiêu của chương liền trước.",
                    root_cause="Chu kỳ cảm xúc bị lặp qua ranh giới chương.",
                    revision_instruction="Điều chỉnh emotional_objective hoặc trạng thái kết của chương này để tạo bước tiến mới.",
                    verification_status="CONFIRMED",
                    source_layer="advisory",
                )
            )
        prev_signature = signature

    return findings


# ---------------------------------------------------------------------------
# 3. Engagement Plan (Structural Engagement Assessment Only)
# ---------------------------------------------------------------------------


class EngagementPlan(BaseModel):
    """Structural engagement blueprint across a complete story script."""

    model_config = ConfigDict(extra="forbid")

    opening_hook: str = ""
    narrative_promise: str = ""
    curiosity_hooks: list[str] = Field(default_factory=list)
    conflict_progression: list[str] = Field(default_factory=list)
    meaningful_scenes: list[str] = Field(default_factory=list)
    information_reveals: list[str] = Field(default_factory=list)
    payoffs: list[str] = Field(default_factory=list)
    chapter_transitions: list[str] = Field(default_factory=list)
    climax_setup: str = ""
    ending_satisfaction: str = ""


class EngagementAssessment(BaseModel):
    """Explicitly labeled structural engagement assessment (never real retention)."""

    model_config = ConfigDict(extra="forbid")

    assessment_type: Literal["structural_engagement_assessment"] = "structural_engagement_assessment"
    disclaimer: str = (
        "Đánh giá cấu trúc kịch bản (structural_engagement_assessment), "
        "không phải số liệu giữ chân người nghe thực tế (real listener retention)."
    )
    criteria_status: dict[str, bool]
    coverage_ratio: float = Field(ge=0.0, le=1.0)
    findings: list[ExtendedFinding] = Field(default_factory=list)


_ENGAGEMENT_LABELS: dict[str, tuple[str, str]] = {
    "opening_hook": ("Q4-ENG-001", "Thiếu móc câu mở đầu (opening_hook) tạo tò mò ngay đoạn đầu."),
    "narrative_promise": ("Q4-ENG-002", "Thiếu lời hứa tự sự (narrative_promise) định hướng kỳ vọng thể loại."),
    "curiosity_hooks": ("Q4-ENG-003", "Thiếu danh sách câu hỏi/móc tò mò duy trì lực kéo giữa truyện."),
    "conflict_progression": ("Q4-ENG-004", "Thiếu lộ trình leo thang xung đột qua các chặng."),
    "meaningful_scenes": ("Q4-ENG-005", "Thiếu danh sách cảnh chủ chốt mang giá trị chuyển biến."),
    "information_reveals": ("Q4-ENG-006", "Thiếu nhịp tiết lộ thông tin phân bổ theo tiến trình."),
    "payoffs": ("Q4-ENG-007", "Thiếu các điểm trả thưởng cảm xúc hoặc giải đáp (payoffs)."),
    "chapter_transitions": ("Q4-ENG-008", "Thiếu cầu nối chuyển chương tự nhiên giữa các hồi."),
    "climax_setup": ("Q4-ENG-009", "Thiếu bước đệm dẫn vào cao trào (climax_setup)."),
    "ending_satisfaction": ("Q4-ENG-010", "Thiếu định hướng độ thỏa mãn của cái kết (ending_satisfaction)."),
}


def _has_meaningful_items(value: str | list[str]) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    return any(item.strip() for item in value)


def evaluate_engagement_plan(plan: EngagementPlan) -> EngagementAssessment:
    """Evaluate structural engagement criteria without claiming real audience retention."""
    criteria_status: dict[str, bool] = {}
    findings: list[ExtendedFinding] = []

    for field_name, (rule_id, message) in _ENGAGEMENT_LABELS.items():
        present = _has_meaningful_items(getattr(plan, field_name))
        criteria_status[field_name] = present
        if not present:
            severity: Literal["low", "medium"] = (
                "medium"
                if field_name in {"opening_hook", "conflict_progression", "payoffs", "climax_setup", "ending_satisfaction"}
                else "low"
            )
            findings.append(
                ExtendedFinding(
                    finding_id=f"{rule_id}-0",
                    rule_id=rule_id,
                    category="pacing" if field_name != "opening_hook" else "hook",
                    severity=severity,
                    confidence=0.95,
                    chapter_id=0,
                    evidence=f"{field_name}=empty",
                    expected_behavior=f"Kế hoạch gắn kết cấu trúc cần điền rõ tiêu chí '{field_name}'.",
                    actual_behavior=message,
                    root_cause=f"Thiếu thành phần cấu trúc '{field_name}' trong EngagementPlan.",
                    revision_instruction=f"Bổ sung nội dung cụ thể cho '{field_name}' trong kế hoạch kịch bản.",
                    verification_status="CONFIRMED",
                    source_layer="advisory",
                )
            )

    if _has_meaningful_items(plan.curiosity_hooks) and not _has_meaningful_items(plan.payoffs):
        findings.append(
            ExtendedFinding(
                finding_id="Q4-ENG-011-0",
                rule_id="Q4-ENG-011",
                category="ending",
                severity="medium",
                confidence=0.9,
                chapter_id=0,
                evidence=f"curiosity_hooks={len(plan.curiosity_hooks)}, payoffs=0",
                expected_behavior="Mọi móc tò mò lớn đã gieo cần có điểm trả thưởng tương ứng.",
                actual_behavior="Đã đặt móc tò mò nhưng chưa có điểm trả thưởng (payoffs) nào được lên kế hoạch.",
                root_cause="Mất cân bằng giữa gieo tò mò và giải tỏa/trả thưởng.",
                revision_instruction="Ghép mỗi curiosity_hook chính với ít nhất một payoff cụ thể.",
                verification_status="CONFIRMED",
                source_layer="advisory",
            )
        )

    passed_count = sum(1 for ok in criteria_status.values() if ok)
    coverage_ratio = round(passed_count / len(criteria_status), 4)
    return EngagementAssessment(
        criteria_status=criteria_status,
        coverage_ratio=coverage_ratio,
        findings=findings,
    )


# ---------------------------------------------------------------------------
# 4. Vietnamese Prose & Dialogue Validators (Frequency/Context-Aware)
# ---------------------------------------------------------------------------


class PronounPairRule(BaseModel):
    """Expected xưng hô (self, other) between two named characters."""

    model_config = ConfigDict(extra="forbid")

    speaker: str = Field(min_length=1)
    listener: str = Field(min_length=1)
    expected_self: list[str] = Field(min_length=1)
    expected_other: list[str] = Field(min_length=1)


# Hard script contamination patterns -> severity="high", source_layer="deterministic"
_CONTAMINATION_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    ("markdown_bold", re.compile(r"\*\*[^*\n]{1,120}\*\*"), "Ký hiệu Markdown in đậm (**...**)"),
    ("markdown_heading", re.compile(r"(?m)^\s*#{1,6}\s+\S+"), "Tiêu đề Markdown (### ...)"),
    ("markdown_codefence", re.compile(r"```"), "Khối mã Markdown (```)"),
    (
        "technical_note",
        re.compile(r"\[(?:Ghi chú|Lưu ý|Note|TODO|SFX|BGM|Nhạc nền|Chuyển cảnh|Cắt cảnh)[^\]]*\]", re.I),
        "Ghi chú kỹ thuật trong ngoặc vuông",
    ),
    (
        "chapter_meta_header",
        re.compile(r"(?m)^\s*(?:Chương|Chapter)\s+\d+\s*:[^\n]*", re.I),
        "Nhãn tiêu đề chương dạng meta trong thân kịch bản",
    ),
    (
        "ai_boilerplate_vi",
        re.compile(
            r"(?:Dưới đây là|Sau đây là|Hy vọng đoạn (?:văn|truyện) này|Nếu bạn muốn tôi viết tiếp|Tôi có thể giúp bạn)[^\n.!?]{0,120}",
            re.I,
        ),
        "Lời dẫn/hậu thoại của AI",
    ),
    (
        "ai_boilerplate_en",
        re.compile(
            r"\b(?:As an AI|I cannot|Here is the|Certainly!|Sure, here(?:'s| is))[^\n.!?]{0,120}",
            re.I,
        ),
        "Lời dẫn/từ chối tiếng Anh của AI",
    ),
]

# Translationese patterns (frequency-gated, NEVER single-phrase bans)
_MOT_CACH_RE = re.compile(r"\bmột cách\s+[\wÀ-ỹ]+(?:\s+[\wÀ-ỹ]+)?", re.I)
_PASSIVE_BOI_RE = re.compile(r"\b(?:bị|được)\s+[\wÀ-ỹ]+(?:\s+[\wÀ-ỹ]+)?\s+bởi\b", re.I)
_CALQUE_PRONOUN_RE = re.compile(r"\b(?:cô ấy|anh ấy|ông ấy|bà ấy)\b", re.I)

# Over-explained emotions (frequency-gated)
_TELL_EMOTION_RE = re.compile(
    r"\b(?:cảm thấy|thấy trong lòng|lòng tràn ngập|trong lòng dâng lên)\s+(?:rất\s+|vô cùng\s+|hết sức\s+)?"
    r"(?:buồn bã|vui sướng|tức giận|sợ hãi|lo lắng|đau khổ|tuyệt vọng|hạnh phúc|bất an|hoang mang|phẫn nộ|xót xa|căng thẳng)\b",
    re.I,
)

# Formulaic transitions at paragraph start (frequency/consecutive-gated)
_FORMULAIC_TRANSITION_RE = re.compile(
    r"^\s*(?:Thời gian trôi qua|Sáng hôm sau|Ngày hôm sau|Một lúc sau|Vài ngày sau|Không lâu sau|Chẳng mấy chốc|Đêm hôm đó)\b",
    re.I,
)

# Unambiguous English prose leakage words (strictly excluding valid unaccented Vietnamese words)
_ENGLISH_LEAKAGE_WORDS: frozenset[str] = frozenset(
    {
        "the", "and", "because", "however", "actually", "suddenly", "meanwhile",
        "therefore", "although", "character", "chapter", "scene", "story", "draft",
        "summary", "warning", "please", "sorry", "really", "would", "could", "should",
        "their", "there", "where", "which", "while", "through", "between", "without",
        "against", "before", "after", "something", "nothing", "everything", "someone",
        "everyone", "immediately", "completely", "slowly", "quietly", "looked",
        "walked", "replied", "asked", "thought", "wanted", "needed", "started",
        "stopped", "turned", "opened", "closed", "probably", "certainly", "definitely",
        "obviously", "basically", "literally", "unfortunately", "fortunately",
        "especially", "eventually", "previously", "currently", "already", "different",
        "important", "possible", "necessary", "available",
    }
)

_DEFAULT_ALLOWED_LOANWORDS: frozenset[str] = frozenset(
    {
        "email", "wifi", "video", "camera", "taxi", "cafe", "ok", "sms", "gps",
        "dna", "vip", "pdf", "app", "web", "file", "link", "chat", "ship",
        "kg", "km", "cm", "mm", "ml", "usd", "vnd", "atm", "cccd", "cmnd",
    }
)

# Dialogue extraction & speech tag patterns
_QUOTED_DIALOGUE_RE = re.compile(r"[“\"«]([^”\"»\n]{2,})[”\"»]")
_DASH_DIALOGUE_RE = re.compile(r"(?m)^\s*[–—-]\s+(.+)$")
_DIALOGUE_TAG_RE = re.compile(
    r"\b(?:anh|cô|hắn|ông|bà|nó|tôi|em|chị|chú|bác|[A-ZÀ-Ỹ][a-zà-ỹ]+)\s+"
    r"(?:nói|đáp|hỏi|trả lời|bảo|gắt|thì thầm|lầm bầm|cười nói|khẽ nói|lạnh lùng nói)\b",
    re.I,
)

# Common Vietnamese relational pronouns for pair-consistency checks
_VI_PRONOUNS: frozenset[str] = frozenset(
    {
        "tôi", "tao", "mình", "ta", "em", "anh", "chị", "cháu", "con",
        "bà", "ông", "cô", "chú", "bác", "mày", "cậu", "ngươi", "hắn",
    }
)

_VI_STOPWORDS: frozenset[str] = frozenset(
    {
        "là", "và", "của", "trong", "ngoài", "trên", "dưới", "với", "cho",
        "từ", "đến", "khi", "mà", "thì", "nhưng", "hoặc", "nếu", "vì",
        "đã", "đang", "sẽ", "không", "chưa", "cũng", "rất", "lại", "này",
        "kia", "đó", "ấy", "một", "những", "các", "có", "được", "bị",
    }
)


def _normalize_pronoun_rules(
    pronoun_map: dict[tuple[str, str], tuple[str, str]] | list[PronounPairRule] | None,
) -> list[PronounPairRule]:
    if not pronoun_map:
        return []
    if isinstance(pronoun_map, list):
        return pronoun_map
    rules: list[PronounPairRule] = []
    for (speaker, listener), (exp_self, exp_other) in pronoun_map.items():
        rules.append(
            PronounPairRule(
                speaker=speaker,
                listener=listener,
                expected_self=[exp_self],
                expected_other=[exp_other],
            )
        )
    return rules


def _check_pronoun_consistency(
    text: str,
    chapter_id: int,
    rules: list[PronounPairRule],
) -> list[ExtendedFinding]:
    """Check xưng hô consistency for explicitly provided character pairs."""
    findings: list[ExtendedFinding] = []
    if not rules:
        return findings

    paragraphs = [p.strip() for p in re.split(r"\n+", text) if p.strip()]
    for rule in rules:
        speaker_cf = _norm(rule.speaker)
        listener_cf = _norm(rule.listener)
        exp_self = {_norm(x) for x in rule.expected_self}
        exp_other = {_norm(x) for x in rule.expected_other}
        allowed_pair_pronouns = exp_self | exp_other

        for p_idx, para in enumerate(paragraphs):
            para_cf = _norm(para)
            if speaker_cf not in para_cf:
                continue
            # Ensure listener context is present in this paragraph or immediately adjacent paragraph
            prev_cf = _norm(paragraphs[p_idx - 1]) if p_idx > 0 else ""
            next_cf = _norm(paragraphs[p_idx + 1]) if p_idx + 1 < len(paragraphs) else ""
            if listener_cf not in para_cf and listener_cf not in prev_cf and listener_cf not in next_cf:
                continue

            quotes = _QUOTED_DIALOGUE_RE.findall(para)
            if not quotes:
                continue
            for quote in quotes:
                words = re.findall(r"[a-zà-ỹ]+", _norm(quote))
                used_pronouns = [w for w in words if w in _VI_PRONOUNS]
                if len(used_pronouns) < 2:
                    continue
                unexpected = [w for w in used_pronouns if w not in allowed_pair_pronouns]
                # Flag only if speaker's utterance uses a conflicting pronoun pair
                # and omits at least one side of the expected xưng hô.
                has_expected_self = any(w in exp_self for w in used_pronouns)
                has_expected_other = any(w in exp_other for w in used_pronouns)
                if unexpected and (not has_expected_self or not has_expected_other):
                    findings.append(
                        ExtendedFinding(
                            finding_id=f"Q4-PROSE-PRONOUN-{chapter_id}-{p_idx}",
                            rule_id="Q4-PROSE-PRONOUN",
                            category="audio_prose",
                            severity="medium",
                            confidence=0.82,
                            chapter_id=chapter_id,
                            evidence=quote[:140],
                            expected_behavior=(
                                f"Khi {rule.speaker} nói với {rule.listener}, giữ xưng hô "
                                f"{'/'.join(rule.expected_self)} - {'/'.join(rule.expected_other)}."
                            ),
                            actual_behavior=(
                                f"Lời thoại của {rule.speaker} với {rule.listener} xuất hiện xưng hô lệch "
                                f"({', '.join(dict.fromkeys(unexpected))})."
                            ),
                            root_cause="Trôi cách xưng hô giữa cặp nhân vật đã chốt.",
                            revision_instruction=(
                                f"Chỉnh lại xưng hô trong thoại về cặp "
                                f"{'/'.join(rule.expected_self)} - {'/'.join(rule.expected_other)}."
                            ),
                            verification_status="CONFIRMED",
                            source_layer="deterministic",
                        )
                    )
                    break
    return findings


def validate_dialogue(
    text: str,
    chapter_id: int = 1,
    *,
    pronoun_map: dict[tuple[str, str], tuple[str, str]] | list[PronounPairRule] | None = None,
) -> list[ExtendedFinding]:
    """Validate Vietnamese dialogue naturalness, tag overuse, turn clarity, and xưng hô."""
    findings: list[ExtendedFinding] = []
    if not text.strip():
        return findings

    quoted_turns = _QUOTED_DIALOGUE_RE.findall(text)
    dash_turns = _DASH_DIALOGUE_RE.findall(text)
    all_turns = quoted_turns + dash_turns

    # 1. Dialogue tag overuse (frequency + ratio threshold; never flags 1-2 tags)
    tag_matches = list(_DIALOGUE_TAG_RE.finditer(text))
    if len(all_turns) >= 4 and len(tag_matches) >= 4:
        tag_ratio = len(tag_matches) / max(1, len(all_turns))
        tag_counts = Counter(_norm(m.group(0)) for m in tag_matches)
        most_common_tag, most_common_count = tag_counts.most_common(1)[0]
        if tag_ratio >= 0.75 or most_common_count >= 4:
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q4-DIAL-TAG-OVERUSE-{chapter_id}",
                    rule_id="Q4-DIAL-TAG-OVERUSE",
                    category="audio_prose",
                    severity="low",
                    confidence=0.8,
                    chapter_id=chapter_id,
                    evidence=tag_matches[0].group(0),
                    expected_behavior="Lược bớt lời dẫn thoại lặp khi người nói đã rõ, xen hành động thay lời dẫn.",
                    actual_behavior=(
                        f"Phát hiện {len(tag_matches)} lời dẫn thoại trên {len(all_turns)} lượt thoại "
                        f"(cụm lặp nhiều nhất: '{most_common_tag}' x{most_common_count})."
                    ),
                    root_cause="Lạm dụng lời dẫn thoại lặp lại gây đơn điệu khi đọc thành tiếng.",
                    revision_instruction="Bỏ lời dẫn ở các lượt đáp liền mạch đã rõ người nói hoặc thay bằng cử chỉ ngắn.",
                    verification_status="CONFIRMED",
                    source_layer="advisory",
                )
            )

    # 2. Overlong exposition monologue inside a single dialogue turn
    for idx, turn in enumerate(all_turns):
        words = turn.split()
        if len(words) > 90:
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q4-DIAL-EXPO-{chapter_id}-{idx}",
                    rule_id="Q4-DIAL-EXPO",
                    category="audio_prose",
                    severity="low",
                    confidence=0.78,
                    chapter_id=chapter_id,
                    evidence=" ".join(words[:18]),
                    expected_behavior="Giữ lượt thoại gọn, có ngắt nhịp đối đáp hoặc hành động xen kẽ.",
                    actual_behavior=f"Một lượt thoại kéo dài {len(words)} từ, dễ thành đoạn thuyết minh khô khi nghe.",
                    root_cause="Nhồi quá nhiều thông tin vào một lượt thoại liền mạch.",
                    revision_instruction="Tách lượt thoại thành 2-3 nhịp ngắn xen phản ứng của người nghe.",
                    verification_status="CONFIRMED",
                    source_layer="advisory",
                )
            )
            break

    # 3. Multiple quoted turns crammed into one paragraph (hurts audio turn clarity)
    paragraphs = [p.strip() for p in re.split(r"\n+", text) if p.strip()]
    for p_idx, para in enumerate(paragraphs):
        para_quotes = _QUOTED_DIALOGUE_RE.findall(para)
        if len(para_quotes) >= 3:
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q4-DIAL-MULTI-TURN-{chapter_id}-{p_idx}",
                    rule_id="Q4-DIAL-MULTI-TURN",
                    category="audio_prose",
                    severity="medium",
                    confidence=0.85,
                    chapter_id=chapter_id,
                    evidence=para[:140],
                    expected_behavior="Xuống dòng tách đoạn khi đổi lượt người nói để dễ theo dõi khi nghe.",
                    actual_behavior=f"Một đoạn gom tới {len(para_quotes)} lượt thoại trong cùng một khối văn bản.",
                    root_cause="Không xuống dòng khi đổi lượt thoại.",
                    revision_instruction="Tách mỗi lượt thoại sang đoạn riêng và làm rõ người nói.",
                    verification_status="CONFIRMED",
                    source_layer="advisory",
                )
            )
            break

    # 4. Character-pair xưng hô consistency
    rules = _normalize_pronoun_rules(pronoun_map)
    findings.extend(_check_pronoun_consistency(text, chapter_id, rules))
    return findings


def _detect_phrase_repetition(text: str, chapter_id: int) -> list[ExtendedFinding]:
    """Detect repeated 4-word phrases using frequency threshold and tight context window."""
    paragraphs = [p.strip() for p in re.split(r"\n+", text) if p.strip()]
    phrase_counts: Counter[str] = Counter()
    phrase_para_indices: dict[str, list[int]] = {}
    phrase_original: dict[str, str] = {}

    for p_idx, para in enumerate(paragraphs):
        raw_tokens = re.findall(r"[A-Za-zÀ-ỹ]+", para)
        norm_tokens = [_norm(t) for t in raw_tokens]
        seen_in_para: set[str] = set()
        for i in range(len(norm_tokens) - 3):
            window = norm_tokens[i : i + 4]
            if all(tok in _VI_STOPWORDS for tok in window):
                continue
            key = " ".join(window)
            phrase_counts[key] += 1
            if key not in phrase_original:
                phrase_original[key] = " ".join(raw_tokens[i : i + 4])
            if key not in seen_in_para:
                phrase_para_indices.setdefault(key, []).append(p_idx)
                seen_in_para.add(key)

    # Trigger only when repeated >= 3 times overall, OR >= 2 times inside adjacent paragraphs (distance <= 1)
    # with at least 2 content words (not stopwords).
    for key, count in phrase_counts.most_common(5):
        content_words = [w for w in key.split() if w not in _VI_STOPWORDS]
        if len(content_words) < 2:
            continue
        indices = phrase_para_indices.get(key, [])
        adjacent_repeat = any(b - a <= 1 for a, b in zip(indices, indices[1:]))
        if count >= 3 or (count >= 2 and adjacent_repeat and len(content_words) >= 3):
            return [
                ExtendedFinding(
                    finding_id=f"Q4-PROSE-REPETITION-{chapter_id}",
                    rule_id="Q4-PROSE-REPETITION",
                    category="audio_prose",
                    severity="low",
                    confidence=0.8,
                    chapter_id=chapter_id,
                    evidence=phrase_original[key],
                    expected_behavior="Đa dạng hóa cách diễn đạt, tránh lặp cụm ý trong khoảng cách gần.",
                    actual_behavior=f"Cụm '{phrase_original[key]}' lặp lại {count} lần trong chương.",
                    root_cause="Lặp cụm từ hoặc thông tin đã nêu gần đó.",
                    revision_instruction="Thay đổi cấu trúc câu hoặc lược bớt phần nhắc lại thông tin cũ.",
                    verification_status="CONFIRMED",
                    source_layer="advisory",
                )
            ]
    return []


def validate_vietnamese_prose(
    text: str,
    chapter_id: int = 1,
    *,
    allowed_terms: set[str] | list[str] | None = None,
    pronoun_map: dict[tuple[str, str], tuple[str, str]] | list[PronounPairRule] | None = None,
) -> list[ExtendedFinding]:
    """Validate Vietnamese prose quality and script cleanliness.

    Rules:
    - Hard contamination (Markdown, AI boilerplate, technical notes) -> ``high``.
    - Stylistic / prose craft checks -> ``low`` or ``medium`` (never ``high``/``critical``).
    - Translationese, over-explained emotions, formulaic transitions, and phrase
      repetitions are strictly frequency/context-gated (never single-phrase bans).
    """
    findings: list[ExtendedFinding] = []
    if not text.strip():
        return findings

    # 1. Hard script contamination -> severity="high"
    for key, pattern, label in _CONTAMINATION_PATTERNS:
        match = pattern.search(text)
        if match:
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q4-PROSE-CONTAMINATION-{chapter_id}-{key}",
                    rule_id="Q4-PROSE-CONTAMINATION",
                    category="audio_prose",
                    severity="high",
                    confidence=0.98,
                    chapter_id=chapter_id,
                    evidence=match.group(0).strip()[:140],
                    expected_behavior="Văn xuôi tiếng Việt thuần sạch, không chứa Markdown, lời AI hay ghi chú kỹ thuật.",
                    actual_behavior=f"Phát hiện {label} trong nội dung kịch bản.",
                    root_cause="Rò rỉ định dạng kỹ thuật hoặc câu dẫn của mô hình vào kịch bản đọc.",
                    revision_instruction="Xóa bỏ hoàn toàn ký hiệu định dạng, ghi chú kỹ thuật hoặc lời dẫn AI.",
                    verification_status="CONFIRMED",
                    source_layer="deterministic",
                )
            )

    # 2. Machine-translationese patterns (frequency-gated, NEVER single-phrase bans)
    mot_cach_hits = list(_MOT_CACH_RE.finditer(text))
    if len(mot_cach_hits) >= 3:
        findings.append(
            ExtendedFinding(
                finding_id=f"Q4-PROSE-TRANSLATIONESE-MOTCACH-{chapter_id}",
                rule_id="Q4-PROSE-TRANSLATIONESE",
                category="audio_prose",
                severity="low",
                confidence=0.8,
                chapter_id=chapter_id,
                evidence=mot_cach_hits[0].group(0),
                expected_behavior="Diễn đạt tiếng Việt tự nhiên, dùng động từ/tính từ trực tiếp thay vì lạm dụng 'một cách ...'.",
                actual_behavior=f"Cấu trúc 'một cách ...' xuất hiện {len(mot_cach_hits)} lần, tạo cảm giác văn dịch máy.",
                root_cause="Lặp cấu trúc phó từ kiểu dịch máy (translationese).",
                revision_instruction="Chuyển phần lớn cụm 'một cách ...' sang động từ hoặc trạng ngữ tiếng Việt tự nhiên.",
                verification_status="CONFIRMED",
                source_layer="advisory",
            )
        )

    passive_hits = list(_PASSIVE_BOI_RE.finditer(text))
    if len(passive_hits) >= 3:
        findings.append(
            ExtendedFinding(
                finding_id=f"Q4-PROSE-TRANSLATIONESE-PASSIVE-{chapter_id}",
                rule_id="Q4-PROSE-TRANSLATIONESE",
                category="audio_prose",
                severity="low",
                confidence=0.8,
                chapter_id=chapter_id,
                evidence=passive_hits[0].group(0),
                expected_behavior="Ưu tiên câu chủ động tiếng Việt thay vì lặp bị động '... bởi ...'.",
                actual_behavior=f"Cấu trúc bị động 'bị/được ... bởi' xuất hiện {len(passive_hits)} lần trong chương.",
                root_cause="Ảnh hưởng cấu trúc bị động dịch từ ngoại ngữ.",
                revision_instruction="Đổi các câu bị động nặng sang câu chủ động hoặc bỏ từ 'bởi' không cần thiết.",
                verification_status="CONFIRMED",
                source_layer="advisory",
            )
        )

    calque_pronoun_hits = list(_CALQUE_PRONOUN_RE.finditer(text))
    if len(calque_pronoun_hits) >= 8:
        findings.append(
            ExtendedFinding(
                finding_id=f"Q4-PROSE-TRANSLATIONESE-PRONOUN-{chapter_id}",
                rule_id="Q4-PROSE-TRANSLATIONESE",
                category="audio_prose",
                severity="low",
                confidence=0.75,
                chapter_id=chapter_id,
                evidence=calque_pronoun_hits[0].group(0),
                expected_behavior="Xen kẽ tên riêng hoặc cách gọi theo vai vế thay vì lặp 'anh ấy/cô ấy' liên tục.",
                actual_behavior=f"Đại từ kiểu dịch ('anh ấy/cô ấy/ông ấy/bà ấy') lặp {len(calque_pronoun_hits)} lần.",
                root_cause="Lạm dụng đại từ ngôi ba dịch máy thay cho tên nhân vật hoặc vai vế tiếng Việt.",
                revision_instruction="Thay một phần 'anh ấy/cô ấy' bằng tên nhân vật, vai vế hoặc lược chủ ngữ khi đã rõ.",
                verification_status="CONFIRMED",
                source_layer="advisory",
            )
        )

    # 3. Unintended mixed-language leakage (outside allowed_terms / default loanwords)
    allowed_cf = set(_DEFAULT_ALLOWED_LOANWORDS)
    for term in allowed_terms or ():
        allowed_cf.add(_norm(term))
    leaked_words: list[str] = []
    for m in re.finditer(r"\b[A-Za-z]{3,}\b", text):
        token = m.group(0)
        token_cf = token.casefold()
        if token_cf in allowed_cf:
            continue
        if token_cf in _ENGLISH_LEAKAGE_WORDS:
            leaked_words.append(token)
    if leaked_words:
        unique_leaked = list(dict.fromkeys(leaked_words))
        findings.append(
            ExtendedFinding(
                finding_id=f"Q4-PROSE-MIXED-LANG-{chapter_id}",
                rule_id="Q4-PROSE-MIXED-LANG",
                category="audio_prose",
                severity="medium",
                confidence=0.9,
                chapter_id=chapter_id,
                evidence=", ".join(unique_leaked[:8]),
                expected_behavior="Giữ kịch bản thuần tiếng Việt, không chêm từ tiếng Anh ngoài danh sách thuật ngữ cho phép.",
                actual_behavior=f"Phát hiện từ ngoại ngữ lẫn ngoài ngữ cảnh: {', '.join(unique_leaked[:8])}.",
                root_cause="Rò rỉ từ tiếng Anh trong quá trình sinh văn bản.",
                revision_instruction="Việt hóa các từ ngoại ngữ không nằm trong danh sách tên riêng/thuật ngữ cho phép.",
                verification_status="CONFIRMED",
                source_layer="deterministic",
            )
        )

    # 4. Phrase / info repetition (frequency + context window)
    findings.extend(_detect_phrase_repetition(text, chapter_id))

    # 5. Over-explained emotions ("tell don't show", frequency-gated >= 3)
    tell_hits = list(_TELL_EMOTION_RE.finditer(text))
    if len(tell_hits) >= 3:
        findings.append(
            ExtendedFinding(
                finding_id=f"Q4-PROSE-TELL-EMOTION-{chapter_id}",
                rule_id="Q4-PROSE-TELL-EMOTION",
                category="emotion",
                severity="low",
                confidence=0.78,
                chapter_id=chapter_id,
                evidence=tell_hits[0].group(0),
                expected_behavior="Thể hiện cảm xúc qua hành động, hơi thở, ánh nhìn và nhịp thoại thay vì gọi tên trực tiếp liên tục.",
                actual_behavior=f"Xuất hiện {len(tell_hits)} cụm giải thích cảm xúc trực tiếp kiểu '{tell_hits[0].group(0)}'.",
                root_cause="Kể thẳng nhãn cảm xúc (tell) thay vì cho thấy qua biểu hiện (show).",
                revision_instruction="Chuyển ít nhất một nửa các cụm giải thích cảm xúc sang chi tiết hành vi hoặc giác quan.",
                verification_status="CONFIRMED",
                source_layer="advisory",
            )
        )

    # 6. Formulaic transitions (frequency >= 3 OR >= 2 consecutive paragraphs)
    paragraphs = [p.strip() for p in re.split(r"\n+", text) if p.strip()]
    trans_indices: list[tuple[int, str]] = []
    for p_idx, para in enumerate(paragraphs):
        m = _FORMULAIC_TRANSITION_RE.match(para)
        if m:
            trans_indices.append((p_idx, m.group(0).strip()))
    has_consecutive_trans = any(
        b[0] - a[0] == 1 for a, b in zip(trans_indices, trans_indices[1:])
    )
    if len(trans_indices) >= 3 or has_consecutive_trans:
        findings.append(
            ExtendedFinding(
                finding_id=f"Q4-PROSE-FORMULAIC-TRANS-{chapter_id}",
                rule_id="Q4-PROSE-FORMULAIC-TRANS",
                category="pacing",
                severity="low",
                confidence=0.82,
                chapter_id=chapter_id,
                evidence=", ".join(item[1] for item in trans_indices[:3]),
                expected_behavior="Chuyển cảnh bằng hành động, âm thanh hoặc hậu quả thay vì lặp câu chuyển thời gian khuôn mẫu.",
                actual_behavior=f"Lặp {len(trans_indices)} câu mở đoạn chuyển cảnh khuôn mẫu trong chương.",
                root_cause="Lạm dụng công thức chuyển thời gian ('Sáng hôm sau', 'Thời gian trôi qua'...).",
                revision_instruction="Thay các câu chuyển khuôn mẫu bằng chi tiết bối cảnh hoặc hệ quả trực tiếp của cảnh trước.",
                verification_status="CONFIRMED",
                source_layer="advisory",
            )
        )

    # 7. Dialogue checks (including xưng hô consistency when pronoun_map provided)
    findings.extend(validate_dialogue(text, chapter_id=chapter_id, pronoun_map=pronoun_map))
    return findings


# ---------------------------------------------------------------------------
# 5. Scene Quality Validator (Preserves Slow Emotional Breather Scenes)
# ---------------------------------------------------------------------------


class SceneSpec(BaseModel):
    """Structural specification of a single scene."""

    model_config = ConfigDict(extra="forbid")

    scene_id: str = Field(min_length=1)
    chapter_ordinal: int = Field(ge=1)
    scene_purpose: str = ""
    character_goal: str = ""
    obstacle: str = ""
    meaningful_change: str = ""
    exit_condition: str = ""
    is_emotional_breather: bool = False


def validate_scene_quality(scenes: list[SceneSpec]) -> list[ExtendedFinding]:
    """Validate scene purpose and meaningful change while preserving emotional breathers.

    A slow scene with ``is_emotional_breather=True`` and valid ``scene_purpose`` +
    ``meaningful_change`` is explicitly VALID and will NOT be flagged for lacking
    an external obstacle or aggressive action goal.
    """
    findings: list[ExtendedFinding] = []
    for scene in scenes:
        ch = scene.chapter_ordinal
        sid = scene.scene_id

        if scene.is_emotional_breather:
            if not scene.scene_purpose.strip() or not scene.meaningful_change.strip():
                findings.append(
                    ExtendedFinding(
                        finding_id=f"Q4-SCENE-BREATHER-{sid}",
                        rule_id="Q4-SCENE-BREATHER-EMPTY",
                        category="emotion",
                        severity="low",
                        confidence=0.85,
                        chapter_id=ch,
                        evidence=f"scene_id={sid} (emotional_breather)",
                        expected_behavior="Cảnh lắng cảm xúc vẫn cần mục đích cảm xúc (scene_purpose) và chuyển biến tinh tế (meaningful_change).",
                        actual_behavior=f"Cảnh lắng '{sid}' thiếu scene_purpose hoặc meaningful_change.",
                        root_cause="Cảnh chậm chưa xác định giá trị cảm xúc cụ thể cho nhân vật/người nghe.",
                        revision_instruction="Nêu rõ cảnh lắng giúp nhân vật nhận ra, buông bỏ hoặc tích tụ cảm xúc gì.",
                        verification_status="CONFIRMED",
                        source_layer="advisory",
                    )
                )
            # Slow emotional breathers with valid purpose & change are intentionally preserved!
            continue

        if not scene.scene_purpose.strip():
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q4-SCENE-PURPOSE-{sid}",
                    rule_id="Q4-SCENE-PURPOSE",
                    category="pacing",
                    severity="medium",
                    confidence=0.9,
                    chapter_id=ch,
                    evidence=f"scene_id={sid}",
                    expected_behavior="Mỗi cảnh cần có mục đích tự sự rõ ràng (scene_purpose).",
                    actual_behavior=f"Cảnh '{sid}' chưa có scene_purpose.",
                    root_cause="Cảnh chưa gắn vai trò cụ thể vào tiến trình chương.",
                    revision_instruction="Xác định cảnh này dùng để đẩy xung đột, hé lộ thông tin hay đổi quan hệ.",
                    verification_status="CONFIRMED",
                    source_layer="advisory",
                )
            )
        if not scene.meaningful_change.strip():
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q4-SCENE-CHANGE-{sid}",
                    rule_id="Q4-SCENE-CHANGE",
                    category="pacing",
                    severity="medium",
                    confidence=0.9,
                    chapter_id=ch,
                    evidence=f"scene_id={sid}",
                    expected_behavior="Kết thúc cảnh phải có thay đổi có ý nghĩa về tình thế, thông tin hoặc cảm xúc.",
                    actual_behavior=f"Cảnh '{sid}' thiếu meaningful_change.",
                    root_cause="Cảnh đứng yên, không làm thay đổi trạng thái truyện.",
                    revision_instruction="Bổ sung thay đổi cụ thể ở cuối cảnh (quyết định mới, mất mát, manh mối hoặc rạn nứt).",
                    verification_status="CONFIRMED",
                    source_layer="advisory",
                )
            )
        if not scene.character_goal.strip():
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q4-SCENE-GOAL-{sid}",
                    rule_id="Q4-SCENE-GOAL",
                    category="character",
                    severity="low",
                    confidence=0.85,
                    chapter_id=ch,
                    evidence=f"scene_id={sid}",
                    expected_behavior="Nhân vật trọng tâm trong cảnh cần có mục tiêu hành động cụ thể.",
                    actual_behavior=f"Cảnh '{sid}' thiếu character_goal.",
                    root_cause="Thiếu động lực dẫn dắt hành động trong cảnh.",
                    revision_instruction="Xác định điều nhân vật muốn đạt được ngay trong cảnh này.",
                    verification_status="CONFIRMED",
                    source_layer="advisory",
                )
            )
        if not scene.obstacle.strip():
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q4-SCENE-OBSTACLE-{sid}",
                    rule_id="Q4-SCENE-OBSTACLE",
                    category="pacing",
                    severity="low",
                    confidence=0.85,
                    chapter_id=ch,
                    evidence=f"scene_id={sid}",
                    expected_behavior="Cảnh hành động/xung đột cần lực cản để tạo độ căng.",
                    actual_behavior=f"Cảnh '{sid}' thiếu obstacle.",
                    root_cause="Thiếu lực cản đối với mục tiêu của nhân vật trong cảnh.",
                    revision_instruction="Bổ sung trở ngại (con người, hoàn cảnh, thời gian hoặc mâu thuẫn nội tâm) hoặc đánh dấu is_emotional_breather=True nếu là cảnh lắng.",
                    verification_status="CONFIRMED",
                    source_layer="advisory",
                )
            )
        if not scene.exit_condition.strip():
            findings.append(
                ExtendedFinding(
                    finding_id=f"Q4-SCENE-EXIT-{sid}",
                    rule_id="Q4-SCENE-EXIT",
                    category="pacing",
                    severity="low",
                    confidence=0.8,
                    chapter_id=ch,
                    evidence=f"scene_id={sid}",
                    expected_behavior="Cảnh cần điểm kết (exit_condition) rõ để chuyển mượt sang cảnh kế.",
                    actual_behavior=f"Cảnh '{sid}' thiếu exit_condition.",
                    root_cause="Chưa xác định điều kiện đóng cảnh.",
                    revision_instruction="Ghi rõ sự kiện hoặc câu chốt khép cảnh này.",
                    verification_status="CONFIRMED",
                    source_layer="advisory",
                )
            )

    return findings


# ---------------------------------------------------------------------------
# 6. Shared Writing Style Contract Prompt Fragments (Cross-Model Deterministic)
# ---------------------------------------------------------------------------


def build_writing_style_fragment(
    genre: str,
    tropes: list[str] | None = None,
    *,
    pov: str | None = None,
    character_names: list[str] | None = None,
    pronoun_pairs: list[str] | None = None,
    emotion_plan: ChapterEmotionPlan | None = None,
    provider: Literal["gpt", "gemini", "local"] = "gpt",
) -> str:
    """Build a compact Vietnamese writing-style prompt fragment shared across GPT, Gemini, and Local.

    Reuses ``backend.app.story.writing_contract.STYLE`` verbatim and produces
    byte-for-byte identical output regardless of ``provider`` so cross-model
    voice, POV, naming, dialogue, and pacing expectations never drift.
    """
    if provider not in ("gpt", "gemini", "local"):
        raise ValueError(f"Unsupported provider: {provider}")

    profile = get_style_profile(genre, tropes)
    effective_pov = pov.strip() if pov and pov.strip() else profile.point_of_view

    lines: list[str] = [
        f"[HỢP ĐỒNG VĂN PHONG Q4 · {profile.genre}]",
        f"Nền tảng chung: {CODEX_WRITING_STYLE.strip()}",
        f"Giọng kể: {profile.narrative_tone}.",
        f"Ngôi kể: {effective_pov}.",
        f"Từ vựng: {profile.vocabulary_register}.",
        f"Nhịp câu: {profile.sentence_rhythm}.",
        f"Đối thoại: {profile.dialogue_style}.",
        f"Nhịp độ: {profile.pacing_profile}.",
    ]

    if profile.trope_modifiers:
        lines.append("Điều chỉnh mô típ: " + " | ".join(profile.trope_modifiers))
    if character_names:
        clean_names = [n.strip() for n in character_names if n.strip()]
        if clean_names:
            lines.append("Tên nhân vật đã khóa: " + ", ".join(clean_names) + ".")
    if pronoun_pairs:
        clean_pairs = [p.strip() for p in pronoun_pairs if p.strip()]
        if clean_pairs:
            lines.append("Quy ước xưng hô: " + "; ".join(clean_pairs) + ".")
    if emotion_plan is not None:
        lines.append(
            f"Mạch cảm xúc chương {emotion_plan.chapter_ordinal}: "
            f"{emotion_plan.emotional_starting_state} -> {emotion_plan.emotional_beat} -> "
            f"{emotion_plan.emotional_ending_state} (Mục tiêu: {emotion_plan.emotional_objective}; "
            f"Câu hỏi tò mò: {emotion_plan.curiosity_gap})."
        )

    lines.append(
        "Kịch bản sạch: Chỉ xuất văn xuôi tiếng Việt thuần, không chèn Markdown, lời AI hay ghi chú kỹ thuật."
    )
    return "\n".join(lines)


__all__ = [
    "WritingStyleProfile",
    "TROPE_STYLE_MODIFIERS",
    "list_style_profiles",
    "get_style_profile",
    "ChapterEmotionPlan",
    "validate_emotion_plan",
    "EngagementPlan",
    "EngagementAssessment",
    "evaluate_engagement_plan",
    "PronounPairRule",
    "validate_dialogue",
    "validate_vietnamese_prose",
    "SceneSpec",
    "validate_scene_quality",
    "build_writing_style_fragment",
]
