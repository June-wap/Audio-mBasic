"""Q6 Independent Vietnamese Structured Test Fixtures (V1.2 SCRIPT ONLY).

Completely independent Vietnamese fixtures covering all 14 required QA scenarios
for validating Q1-Q5 quality extensions and Codex backward compatibility.
Zero reuse of Q5 fixtures; 100% offline/deterministic.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import Any

from backend.app.story.quality_ext.contracts import (
    ExtendedFinding,
    build_story_writing_contract,
)
from backend.app.story.quality_ext.creative_design import (
    CandidateIdea,
    CausalEvent,
    CharacterArcStage,
    CharacterDNA,
    CharacterDecision,
    PlotCausalityGraph,
)
from backend.app.story.quality_ext.structured_memory import (
    CharacterStateRecord,
    ChapterSummaryRecord,
    DynamicStoryStateExt,
    ForeshadowingClue,
    ForeshadowingUpdate,
    ImmutableBibleView,
    KnowledgeEntry,
    KnowledgeUsage,
    PendingStateDelta,
    PlotThreadRecord,
    PlotThreadUpdate,
    TimelineEvent,
)
from backend.app.story.quality_ext.writing_style import (
    ChapterEmotionPlan,
    EngagementPlan,
    SceneSpec,
)
from backend.app.story.schemas import Bible, Chapter, Character, Fixed, Idea, Outline, Plan, State


# ---------------------------------------------------------------------------
# Helpers for realistic Vietnamese chapter prose (800-1200 words, clean)
# ---------------------------------------------------------------------------

_CLEAN_PARAGRAPHS_LINH_DI: tuple[str, ...] = (
    (
        "Ngày 1 bắt đầu bằng tiếng còi tàu rền vang từ sân ga cũ Bình Minh khi kim đồng hồ vừa chạm "
        "không giờ mười lăm phút. Ai đã treo tấm bảng nội quy mới bằng thép gỉ ngay trước phòng trực "
        "ban mà không một nhân viên ca trước nào hay biết? Trần Minh Khang đứng sát bậc thềm xi măng "
        "ẩm lạnh, soi đèn pin dọc hàng chữ sơn đỏ còn chưa khô hẳn. Bên cạnh anh, Nguyễn Thị Hoài An "
        "khẽ kéo cổ áo khoác, mắt dán chặt vào dòng quy tắc đầu tiên về chiếc đèn tín hiệu màu xanh "
        "ở cuối đường ray số bốn."
    ),
    (
        "Mùi dầu máy cũ quyện với hơi sương đêm từ cánh đồng lau phía tây tràn qua mái tôn rỉ sét. "
        "Khang ghi chép nhanh từng điều khoản vào cuốn sổ bìa da rồi đối chiếu với nhật ký trực ga "
        "của tuần trước. Trong trang giấy ngả vàng, người tiền nhiệm Lê Quốc Bảo từng gạch chân hai "
        "lần dòng lưu ý về tiếng bước chân trên cầu vượt sắt. Cửa phòng tín hiệu chỉ được phép mở "
        "khi chuông báo đổi ghi tắt hẳn và ánh đèn vàng ở cột mốc số hai đứng yên."
    ),
    (
        "Hoài An bước chậm về phía quầy bán vé bỏ hoang, nơi những tấm kính mờ đục phản chiếu ánh "
        "đèn tuýp chập chờn. Cô phát hiện một chùm chìa khóa đồng nằm ngay ngắn trên mặt bàn gỗ "
        "cùng tờ phiếu kiểm tra toa hàng ghi ngày hôm nay. Trên mặt phiếu, nét chữ nghiêng của ông "
        "Bảo dừng đột ngột giữa câu, để lại vết mực loang dài xuống mép giấy. Không có dấu hiệu "
        "giằng co, nhưng chiếc ghế xoay phía sau quầy vẫn đang khẽ đung đưa như vừa có người đứng dậy."
    ),
    (
        "Ngoài sân ga, sương mù dày đặc dần che khuất cột tín hiệu cuối cùng. Một hồi chuông ngắn "
        "vang lên từ phía nhà kho hàng hóa, nhịp điệu đều đặn đến mức khiến sống lưng Khang lạnh "
        "toát. Anh ra hiệu cho Hoài An lùi vào hành lang có mái che, tuyệt đối không bước qua vạch "
        "sơn trắng kẻ dọc mép ke ga. Theo quy tắc thứ ba trên bảng sắt, mọi âm thanh phát ra sau "
        "tiếng chuông thứ nhất đều không phải do nhân viên đường sắt tạo nên."
    ),
    (
        "Hai người nín thở lắng nghe tiếng bánh xe đẩy lăn chậm trên nền đá dăm. Âm thanh đi ngang "
        "qua ô cửa sổ phòng trực rồi dừng lại ngay trước cửa sắt phòng điều độ. Khang liếc nhìn "
        "đồng hồ treo tường, kim giây vẫn nhích từng nấc khô khốc, chứng tỏ không gian quanh phòng "
        "trực chưa bị nhiễu loạn. Anh siết chặt tay cầm đèn pin, giữ chùm sáng hướng xuống sàn gạch "
        "để tránh chiếu thẳng qua lớp kính tối."
    ),
    (
        "Khoảng ba phút sau, tiếng bánh xe lùi dần về phía cuối đường ray cụt rồi tắt hẳn trong màn "
        "sương trắng. Hoài An khẽ thở ra, đưa tờ phiếu kiểm tra vừa nhặt cho Khang xem kỹ dưới ánh "
        "đèn vàng. Ở góc dưới bên phải tờ giấy có đóng dấu mực tím của kho niêm phong số ba, nơi "
        "lưu giữ hồ sơ các chuyến tàu chở hàng đêm từ mười năm trước. Chi tiết này khớp hoàn toàn "
        "với lời dặn cuối cùng của ông Bảo trước khi ông xin nghỉ phép dài hạn."
    ),
    (
        "Khang mở tủ sắt tìm bản sơ đồ hệ thống điện toàn ga và nhận ra đường dây dẫn tới cột đèn "
        "số bốn từng bị đấu nối lại vào mùa mưa năm ngoái. Nếu quy tắc trên bảng thép là bản sao "
        "chép từ sổ trực cũ, người nào đó đã cố tình lược bỏ điều khoản thứ tư về chiếc còi đồng. "
        "Hoài An gật đầu đồng tình, cô đề nghị cả hai kiểm tra lại phòng lưu trữ trước khi chuyến "
        "tàu hàng không lịch trình xuất hiện vào rạng sáng."
    ),
    (
        "Hành lang dẫn sang khu lưu trữ tối om và nặng mùi giấy mục. Mỗi bước chân của Khang và "
        "Hoài An đều dội lại tiếng vang ngắn giữa hai bức tường vôi bong tróc. Khi mở chốt cửa gỗ, "
        "họ thấy tập hồ sơ năm cũ đã được đặt sẵn trên bàn giữa phòng, phía trên chặn một chiếc "
        "đèn dầu tắt bấc. Trang đầu tiên ghi rõ danh sách bốn quy tắc đầy đủ cùng chữ ký xác nhận "
        "của trưởng ga đời trước."
    ),
    (
        "Đọc tới dòng cuối của trang hồ sơ, sắc mặt Hoài An khẽ biến đổi. Hóa ra tấm bảng nội quy "
        "ngoài sân ga không phải lời cảnh báo đơn thuần, mà là cơ chế khóa vòng lặp cho những người "
        "trực đêm. Ai tuân thủ sai thứ tự kiểm tra đèn tín hiệu sẽ bị kéo sang ca trực của chuyến "
        "tàu mất tích. Khang gấp gọn trang giấy, cất cẩn thận vào túi áo trong rồi nhìn qua khe cửa "
        "về phía đường ray chính."
    ),
    (
        "Phía chân trời đông vẫn đen kịt, nhưng ánh đèn vàng ở cột mốc số hai vừa bật sáng ổn định "
        "trở lại. Cả hai hiểu rằng đêm trực đầu tiên mới chỉ đi qua một nửa chặng đường và manh mối "
        "về người sửa bảng nội quy vẫn còn ẩn giấu trong kho niêm phong số ba. Khang kiểm tra lại "
        "đồng hồ đeo tay, đánh dấu mốc thời gian vào sổ trực rồi cùng Hoài An quay về phòng điều "
        "khiển để chuẩn bị cho lượt kiểm tra tiếp theo."
    ),
    (
        "Trở lại phòng trực, Khang đặt chùm chìa khóa đồng lên bản đồ ga và đánh dấu ba điểm giao "
        "nhau giữa đường dây tín hiệu cũ với khu nhà kho. Hoài An pha hai cốc trà nóng từ phích "
        "nước giữ nhiệt, tay cô vẫn hơi run nhưng ánh mắt đã bình tĩnh hơn hẳn lúc mới nhận ca. "
        "Ngoài cửa kính, làn sương đêm trôi lững lờ qua dãy cột sắt, để lộ biển số đường ray số "
        "bốn mờ ảo dưới ánh đèn cao áp. Cả hai thống nhất sẽ giữ nguyên vị trí trực đến bốn giờ "
        "sáng, ghi chép đủ mọi dị biến rồi mới tiếp cận kho niêm phong khi ánh bình minh lên."
    ),
)


def build_clean_vn_chapter_text(
    ordinal: int = 1,
    *,
    required_events: list[str] | None = None,
    planned_reveals: list[str] | None = None,
    name_override_map: dict[str, str] | None = None,
) -> str:
    """Build a clean ~920-word Vietnamese chapter passing Codex & Q4 validators."""
    paragraphs = list(_CLEAN_PARAGRAPHS_LINH_DI)
    paragraphs[0] = paragraphs[0].replace("Ngày 1", f"Ngày {ordinal}", 1)
    if required_events:
        extra = " ".join(
            f"Trong ca trực này, cả nhóm xác nhận sự kiện {ev}." for ev in required_events
        )
        paragraphs.insert(2, extra)
    if planned_reveals:
        rev_text = " ".join(f"Hồ sơ cuối ca làm sáng tỏ chi tiết {rv}." for rv in planned_reveals)
        paragraphs.append(rev_text)
    full_text = "\n\n".join(paragraphs)
    if name_override_map:
        for old, new in name_override_map.items():
            full_text = full_text.replace(old, new)
    return full_text


def build_clean_bible() -> Bible:
    """Build a valid Codex schemas.Bible for our independent Linh dị/quy tắc story."""
    return Bible(
        fixed=Fixed(
            characters=[
                Character(
                    id="c_khang",
                    name="Trần Minh Khang",
                    goal="Giải mã bảng nội quy ga Bình Minh và sống sót qua bảy đêm trực",
                    motive="Tìm lại anh trai mất tích trên chuyến tàu đêm ba năm trước",
                ),
                Character(
                    id="c_an",
                    name="Nguyễn Thị Hoài An",
                    goal="Thu thập hồ sơ kho niêm phong số ba để khép vòng lặp tín hiệu",
                    motive="Bảo vệ những nhân viên trực đêm kế nhiệm khỏi bị cuốn vào ga ma",
                ),
                Character(
                    id="c_bao",
                    name="Lê Quốc Bảo",
                    goal="Che giấu sai phạm chỉnh sửa sổ trực đêm năm cũ",
                    motive="Sợ bị truy cứu trách nhiệm về tai nạn đường ray số bốn",
                ),
            ],
            world_rules=[
                "Cửa phòng tín hiệu chỉ được mở khi chuông đổi ghi tắt hẳn.",
                "Không bước qua vạch sơn trắng mép ke ga sau tiếng chuông thứ nhất.",
                "Mọi quy tắc trên bảng thép đều có điều kiện kích hoạt bất biến.",
            ],
            setting="Nhà ga cũ Bình Minh vùng ven đồi, hoạt động ca đêm từ 0h đến 5h sáng",
            pov="Ngôi thứ ba cận cảnh theo Trần Minh Khang",
            timeline_constraints="Mỗi ngày một chặng theo thứ tự tăng dần",
        ),
        initial_state=State(
            character_states={
                "c_khang": "alive | Trực ca đêm đầu tiên tại phòng điều độ",
                "c_an": "alive | Kiểm kê quầy vé bỏ hoang",
                "c_bao": "alive | Cựu trực ban đang nghỉ phép dài hạn",
            },
            relationships={
                "c_khang:c_an": "Đồng nghiệp trực đêm, bắt đầu tin cậy nhau",
                "c_khang:c_bao": "Nghi ngờ vì sổ trực để lại nhiều trang bị xé",
            },
            known_facts=[
                "bang_noi_quy_thep",
                "den_tin_hieu_so_4",
            ],
            resources=["c_khang:den_pinx1", "c_khang:so_truc_gax1"],
            open_threads=["Bí ẩn người sửa bảng nội quy ga Bình Minh"],
            timeline=[],
            revealed=[],
            summary="Khang và Hoài An nhận ca trực đêm đầu tiên tại nhà ga cũ Bình Minh.",
            world_rules=[
                "Cửa phòng tín hiệu chỉ được mở khi chuông đổi ghi tắt hẳn.",
                "Không bước qua vạch sơn trắng mép ke ga sau tiếng chuông thứ nhất.",
                "Mọi quy tắc trên bảng thép đều có điều kiện kích hoạt bất biến.",
            ],
        ),
        planned_reveals=[
            "quy_tac_thu_tu_coi_dong",
            "su_that_chuyen_tau_dem",
        ],
    )


def build_clean_outline(duration: int = 30) -> Outline:
    """Build a valid 7-chapter Codex schemas.Outline for duration=30 (target ~6900 units)."""
    goals = [
        "Tiếp nhận ca trực và phát hiện bảng nội quy thép bị sửa đổi",
        "Đối chiếu nhật ký trực ga với sơ đồ điện cũ tại đường ray số bốn",
        "Giải mã dấu mực tím của kho niêm phong số ba trong màn sương đêm",
        "Phát hiện manh mối còi đồng bị giấu và đối chất trực tiếp với ông Bảo",
        "Phá vỡ bẫy tiếng chuông giả khi chuyến tàu không lịch trình tiến vào ga",
        "Kích hoạt quy tắc thứ tư đúng thời điểm để khép vòng lặp tín hiệu",
        "Khôi phục lịch trực an toàn và đóng hồ sơ chuyến tàu mất tích",
    ]
    chapters: list[Plan] = []
    for idx, goal in enumerate(goals, start=1):
        units = 985 if idx < 7 else 990  # 6*985 + 990 = 6900 == 30*230
        chapters.append(
            Plan(
                ordinal=idx,
                target_units=units,
                goal=goal,
                events=[f"su_kien_chuong_{idx}"],
                characters=["c_khang", "c_an"] if idx < 4 else ["c_khang", "c_an", "c_bao"],
                required_facts=["bang_noi_quy_thep"] if idx == 1 else [],
                thread_updates=["Cập nhật bí ẩn bảng nội quy"] if idx in (3, 6, 7) else [],
                transition=f"Chuyển sang chặng trực đêm ngày {idx + 1}" if idx < 7 else "Bình minh lên trên sân ga Bình Minh",
            )
        )
    return Outline(
        chapters=chapters,
        ending_payoffs=[
            "Làm rõ danh tính người sửa bảng nội quy và lý do giấu quy tắc thứ tư",
            "Khép vòng lặp chuyến tàu đêm an toàn bằng chiếc còi đồng",
        ],
    )


def build_clean_character_dnas() -> list[CharacterDNA]:
    """Build complete Q2 CharacterDNA profiles for major characters."""
    return [
        CharacterDNA(
            character_id="c_khang",
            name="Trần Minh Khang",
            role="protagonist",
            is_major=True,
            external_goal="Giải mã bảng nội quy ga Bình Minh và sống sót qua bảy đêm trực",
            internal_need="Học cách tin tưởng đồng đội thay vì tự gánh mọi rủi ro một mình",
            motivation="Tìm lại dấu vết anh trai mất tích trên chuyến tàu đêm ba năm trước",
            fear="Mất thêm người thân cận ngay trước mắt mình do phán đoán sai",
            emotional_wound="Từng bỏ mặc cuộc gọi cầu cứu cuối cùng của anh trai",
            strength="Quan sát chi tiết sắc bén và giữ bình tĩnh dưới áp lực",
            weakness="Quá cứng nhắc vào quy trình cũ khi gặp biến số mới",
            moral_boundaries=["Không bỏ rơi đồng nghiệp trong vùng nguy hiểm", "Không ngụy tạo hồ sơ tai nạn"],
            secret="Giữ mảnh vé tàu rách của anh trai tìm thấy gần đường ray số bốn",
            character_arc=[
                CharacterArcStage(
                    stage="beginning",
                    chapter_hint=1,
                    belief_or_state="Chỉ tin vào sổ sách và tự mình kiểm tra mọi rủi ro",
                ),
                CharacterArcStage(
                    stage="midpoint",
                    chapter_hint=4,
                    belief_or_state="Nhận ra quy tắc đã bị con người sửa đổi, cần phối hợp với Hoài An",
                    catalyst_event="Phát hiện tờ hồ sơ có chữ ký tẩy xóa của ông Bảo",
                    behavioral_shift="Chủ động chia sẻ mảnh vé tàu bí mật và giao chìa khóa kho cho Hoài An",
                ),
                CharacterArcStage(
                    stage="climax",
                    chapter_hint=6,
                    belief_or_state="Sẵn sàng phá bỏ quy trình máy móc để kích hoạt còi đồng cứu cả ga",
                    catalyst_event="Chuyến tàu đêm tràn qua vạch sơn trắng đe dọa phòng điều độ",
                    behavioral_shift="Chấp nhận mạo hiểm bước ra sân ga theo tín hiệu đồng bộ của Hoài An",
                ),
            ],
            relationships={"c_an": "Đồng nghiệp tin cậy", "c_bao": "Đối tượng điều tra"},
            speech_characteristics="Gãy gọn, rõ mốc thời gian, ít dùng từ cảm thán",
        ),
        CharacterDNA(
            character_id="c_an",
            name="Nguyễn Thị Hoài An",
            role="deuteragonist",
            is_major=True,
            external_goal="Thu thập hồ sơ kho niêm phong số ba để khép vòng lặp tín hiệu",
            internal_need="Vượt qua nỗi ám ảnh thất bại nghề nghiệp để dám đứng ra bảo vệ người khác",
            motivation="Ngăn chặn thêm nhân viên trực đêm bị kẹt vào ca trực ma",
            fear="Bị cô lập trong không gian kín không còn lối thoát",
            emotional_wound="Từng bị đổ lỗi trong sự cố mất điện tại trạm gác cũ",
            strength="Trí nhớ tốt về sơ đồ kỹ thuật và đọc vị nhanh tâm lý người đối diện",
            weakness="Dễ tự trách mình quá mức khi kế hoạch trục trặc",
            moral_boundaries=["Không đánh đổi tính mạng người vô tội để giữ chức vụ"],
            secret="Từng nhìn thấy ông Bảo đốt một tập sổ trực cũ sau nhà kho",
            character_arc=[
                CharacterArcStage(
                    stage="beginning",
                    chapter_hint=1,
                    belief_or_state="Dè chừng, chỉ muốn làm tròn ca trực rồi xin chuyển công tác",
                ),
                CharacterArcStage(
                    stage="crisis",
                    chapter_hint=5,
                    belief_or_state="Kiên quyết đối mặt nỗi sợ không gian kín để vào kho niêm phong",
                    catalyst_event="Khang bị kẹt tín hiệu ngoài đường ray số bốn",
                    behavioral_shift="Tự mình mở cửa kho niêm phong số ba lấy còi đồng bất chấp sương mù",
                ),
            ],
            relationships={"c_khang": "Cộng sự trực đêm", "c_bao": "Nghi ngờ"},
            speech_characteristics="Điềm tĩnh, mạch lạc, hay đặt câu hỏi phản biện sắc sảo",
        ),
    ]


def build_clean_causality_graph() -> PlotCausalityGraph:
    """Build a valid acyclic PlotCausalityGraph with climax at ch.6 and ending at ch.7."""
    return PlotCausalityGraph(
        events=[
            CausalEvent(
                event_id="E1",
                cause="Khang và Hoài An nhận ca trực đêm đầu tiên tại ga cũ Bình Minh",
                decision="Khang quyết định đối chiếu bảng nội quy mới với sổ trực cũ",
                action="Thu thập phiếu kiểm tra và kiểm tra phòng lưu trữ",
                obstacle="Tiếng chuông lạ và xe đẩy bí ẩn chặn lối hành lang",
                consequence="Phát hiện bảng nội quy bị lược mất điều khoản thứ tư",
                dependencies=[],
                related_characters=["c_khang", "c_an"],
                chapter_assignment=1,
                is_inciting_incident=True,
            ),
            CausalEvent(
                event_id="E2",
                cause="Phát hiện điều khoản thứ tư bị lược bỏ trong bản gốc",
                decision="Cả hai lần theo đường dây tín hiệu đấu nối lại ở cột số bốn",
                action="Đo mạch điện và thu hồi dấu mực tím kho niêm phong số ba",
                obstacle="Sương mù dày đặc làm nhiễu đèn tín hiệu vàng",
                consequence="Xác định ông Bảo là người chỉnh sửa bảng nội quy",
                dependencies=["E1"],
                related_characters=["c_khang", "c_an"],
                chapter_assignment=3,
            ),
            CausalEvent(
                event_id="E3",
                cause="Có bằng chứng dấu mực tím và nét chữ ông Bảo",
                decision="Hoài An mở kho niêm phong số ba lấy chiếc còi đồng",
                action="Đối chất ông Bảo và thu hồi còi đồng khép vòng lặp",
                obstacle="Ông Bảo cố tình kích hoạt tiếng chuông giả để ngăn cản",
                consequence="Nắm được vật chứng và cơ chế dừng chuyến tàu đêm",
                dependencies=["E2"],
                related_characters=["c_khang", "c_an"],
                chapter_assignment=5,
            ),
            CausalEvent(
                event_id="E4",
                cause="Chuyến tàu hàng không lịch trình tràn qua đường ray số bốn",
                decision="Khang và Hoài An đồng bộ thổi còi đồng khi đèn vàng đứng yên",
                action="Kích hoạt quy tắc thứ tư ngay trước phòng điều độ",
                obstacle="Áp lực gió lạnh và nhiễu loạn âm thanh từ toa tàu ma",
                consequence="Vòng lặp tín hiệu bị khóa lại, chuyến tàu biến mất vĩnh viễn",
                dependencies=["E3"],
                related_characters=["c_khang", "c_an"],
                chapter_assignment=6,
                is_climax=True,
            ),
            CausalEvent(
                event_id="E5",
                cause="Vòng lặp tín hiệu đã bị khóa và bình minh lên trên sân ga",
                decision="Khang nộp hồ sơ đầy đủ và khôi phục bảng nội quy chuẩn",
                action="Bàn giao ca trực an toàn và đóng hồ sơ chuyến tàu mất tích",
                obstacle="",
                consequence="Ga Bình Minh trở lại vận hành bình thường, Khang buông bỏ mặc cảm",
                dependencies=["E4"],
                related_characters=["c_khang", "c_an"],
                chapter_assignment=7,
                is_ending=True,
            ),
        ]
    )


def build_clean_candidate_idea() -> CandidateIdea:
    return CandidateIdea(
        idea_id="Q6-IDEA-01",
        title="Bảng Nội Quy Lúc Không Giờ Mười Lăm",
        premise="Hai nhân viên trực đêm tại nhà ga cũ Bình Minh phát hiện bảng nội quy thép bị sửa mất điều khoản thứ tư để giấu vòng lặp chuyến tàu mất tích.",
        protagonist="Trần Minh Khang, kỹ thuật viên trực ga muốn tìm dấu vết anh trai mất tích",
        main_conflict="Phải giải mã điều khoản bị xóa giữa các quy tắc linh dị bất biến trước khi bị cuốn vào ca trực vĩnh viễn",
        unique_selling_point="Cơ chế bảng nội quy bị chính con người chỉnh sửa tạo lớp xung đột kép giữa linh dị và tội lỗi che giấu",
        emotional_promise="Hồi hộp nghẹt thở xen lẫn nỗi day dứt gia đình và lòng tin đồng đội",
        plot_twist_potential="Người trực ban tiền nhiệm không bị hại mà cố tình xóa quy tắc thứ tư để che giấu sai phạm cũ",
        ending_potential="Kích hoạt còi đồng khép vòng lặp chuyến tàu đêm và khôi phục hồ sơ sự thật lúc bình minh",
        genres=["Linh dị/quy tắc"],
        tropes=[],
        hook="Ai đã treo tấm bảng nội quy mới bằng thép gỉ ngay trước phòng trực ban lúc 0 giờ 15 phút?",
    )


def build_clean_emotion_plans() -> list[ChapterEmotionPlan]:
    return [
        ChapterEmotionPlan(
            chapter_ordinal=1,
            emotional_starting_state="Cảnh giác lạnh lẽo khi nhận ca trực mới",
            emotional_objective="Khơi gợi bất an âm ỉ từ chi tiết bảng nội quy lệch chuẩn",
            conflict="Tiếng chuông và xe đẩy dị thường xuất hiện sát phòng trực",
            curiosity_gap="Ai đã sửa bảng nội quy và điều khoản thứ tư nói gì?",
            emotional_beat="Phát hiện tờ hồ sơ có chữ ký tẩy xóa trong phòng lưu trữ",
            mini_payoff="Xác nhận hai nhân vật tạm an toàn qua nửa đầu đêm trực",
            emotional_ending_state="Bất an sâu hơn nhưng có mục tiêu điều tra rõ ràng",
            has_cliffhanger=False,
        ),
        ChapterEmotionPlan(
            chapter_ordinal=2,
            emotional_starting_state="Tập trung dò xét theo manh mối sổ trực",
            emotional_objective="Đẩy nghi ngờ lên cao khi dấu vết chỉ thẳng vào người tiền nhiệm",
            conflict="Sương mù làm mất tín hiệu đèn vàng giữa đường ray",
            curiosity_gap="Ông Bảo giấu gì trong kho niêm phong số ba?",
            emotional_beat="Hoài An thú nhận từng thấy ông Bảo đốt sổ trực cũ",
            mini_payoff="Hai nhân vật thiết lập lòng tin chung và chốt kế hoạch mở kho",
            emotional_ending_state="Căng thẳng quyết liệt pha chút ấm áp của sự đồng hành",
            has_cliffhanger=True,
        ),
    ]


def build_clean_engagement_plan() -> EngagementPlan:
    return EngagementPlan(
        opening_hook="Tấm bảng nội quy bằng thép gỉ còn ướt sơn đỏ xuất hiện lúc 0h15 tại ga cũ Bình Minh.",
        narrative_promise="Truyện linh dị quy tắc chặt chẽ, phá giải vòng lặp bằng suy luận và đối chiếu hồ sơ.",
        curiosity_hooks=[
            "Nội dung điều khoản thứ tư bị lược bỏ là gì?",
            "Điều gì đã xảy ra với anh trai Khang trên chuyến tàu ba năm trước?",
        ],
        conflict_progression=[
            "Chương 1-2: Va chạm dị biến và phát hiện bảng quy tắc bị sửa",
            "Chương 3-5: Điều tra kho niêm phong và đối đầu ông Bảo",
            "Chương 6-7: Chuyến tàu đêm tràn qua vạch trắng và khóa vòng lặp",
        ],
        meaningful_scenes=[
            "Phát hiện chùm chìa khóa đồng và phiếu kiểm tra đứt nét mực",
            "Khang chia sẻ mảnh vé tàu của anh trai với Hoài An",
        ],
        information_reveals=[
            "Chương 1: Có điều khoản thứ tư bị giấu",
            "Chương 4: Ông Bảo là người sửa bảng nội quy",
        ],
        payoffs=[
            "Tìm thấy còi đồng trong kho niêm phong số ba",
            "Khép vòng lặp chuyến tàu đêm và trả lại sự thật cho anh trai Khang",
        ],
        chapter_transitions=[
            "Từ phòng lưu trữ quay về phòng điều độ trước 4 giờ sáng",
            "Từ cuộc đối chất ông Bảo sang tiếng còi tàu rền vang ngoài sân ga",
        ],
        climax_setup="Đèn tín hiệu số bốn chuyển xanh bất thường khi sương mù phủ kín đường ray.",
        ending_satisfaction="Khép trọn vòng lặp, xử lý công bằng sai phạm cũ và giữ dư âm bình minh thanh thản.",
    )


def build_clean_scenes() -> list[SceneSpec]:
    return [
        SceneSpec(
            scene_id="S1-1",
            chapter_ordinal=1,
            scene_purpose="Thiết lập bảng nội quy thép gỉ và quy tắc vạch sơn trắng",
            character_goal="Khang đối chiếu bảng nội quy mới với sổ trực cũ",
            obstacle="Tiếng chuông và xe đẩy vô hình buộc hai người ẩn nấp",
            meaningful_change="Khang nhận ra bảng nội quy bị thiếu điều khoản thứ tư",
            exit_condition="Tiếng bánh xe lùi vào sương và đèn vàng sáng lại",
            is_emotional_breather=False,
        ),
        SceneSpec(
            scene_id="S1-2",
            chapter_ordinal=1,
            scene_purpose="Khoảng lắng ngắn để Khang và Hoài An ổn định tâm lý và xây dựng lòng tin",
            meaningful_change="Hoài An bớt dè chừng, chủ động đề xuất phối hợp canh trực đến bình minh",
            is_emotional_breather=True,
        ),
    ]


# ---------------------------------------------------------------------------
# 14 Required Scenario Builders (with explicit ground truth labels)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ScenarioSpec:
    scenario_id: str
    title: str
    expected_defect: bool  # True = Positive (defect expected), False = Negative (clean / TN)
    target_modules: tuple[str, ...]
    description: str


SCENARIO_CATALOG: tuple[ScenarioSpec, ...] = (
    ScenarioSpec(
        scenario_id="good_story",
        title="1. Good Story (Clean Linh dị/quy tắc)",
        expected_defect=False,
        target_modules=("Q1", "Q2", "Q3", "Q4", "Q5", "Codex"),
        description="Truyện Linh dị/quy tắc sạch, đạt toàn bộ kiểm định Q1-Q5 và Codex.",
    ),
    ScenarioSpec(
        scenario_id="broken_timeline",
        title="2. Broken Timeline",
        expected_defect=True,
        target_modules=("Q2", "Q3", "Codex"),
        description="Mâu thuẫn thứ tự chương và mốc thời gian lùi ngược không phải hồi tưởng.",
    ),
    ScenarioSpec(
        scenario_id="character_inconsistency",
        title="3. Character Inconsistency (OOC & Dead Character Acting)",
        expected_defect=True,
        target_modules=("Q2", "Q3"),
        description="Nhân vật hành xử trái đạo đức không xúc tác (OOC) và nhân vật đã chết vẫn hành động.",
    ),
    ScenarioSpec(
        scenario_id="missing_motivation",
        title="4. Missing Motivation",
        expected_defect=True,
        target_modules=("Q2",),
        description="Quyết định nhân vật thiếu mục tiêu/động cơ và hồ sơ nhân vật chính thiếu trường DNA.",
    ),
    ScenarioSpec(
        scenario_id="unsupported_plot_twist",
        title="5. Unsupported Plot Twist (Deus Ex Machina)",
        expected_defect=True,
        target_modules=("Q2",),
        description="Cao trào giải quyết bằng trùng hợp ngẫu nhiên không có sự kiện tiền đề.",
    ),
    ScenarioSpec(
        scenario_id="genre_violation",
        title="6. Genre Violation & Hard Conflict",
        expected_defect=True,
        target_modules=("Q1", "Codex"),
        description="Tổ hợp xung đột cứng (Linh dị/quy tắc + Đọc tâm) và vi phạm luật thế giới.",
    ),
    ScenarioSpec(
        scenario_id="knowledge_leakage",
        title="7. Knowledge Leakage",
        expected_defect=True,
        target_modules=("Q2", "Q3"),
        description="Nhân vật sử dụng bí mật ở chương 2 trước khi học ở chương 5.",
    ),
    ScenarioSpec(
        scenario_id="duplicate_findings",
        title="8. Duplicate Findings (Same chapter_id & root_cause)",
        expected_defect=True,
        target_modules=("Q5",),
        description="Nhiều finding cùng (chapter_id, root_cause) phải được gom cụm, không trừ điểm lặp.",
    ),
    ScenarioSpec(
        scenario_id="false_positive_character_absence",
        title="9. False Positive Character Absence (Unicode/Case Vietnamese)",
        expected_defect=False,
        target_modules=("Codex",),
        description="Tên nhân vật tiếng Việt viết hoa/thường/tổ hợp NFD vẫn phải được nhận diện đúng.",
    ),
    ScenarioSpec(
        scenario_id="repetitive_prose",
        title="10. Repetitive Prose",
        expected_defect=True,
        target_modules=("Q4",),
        description="Văn xuôi lặp cụm từ, lặp câu chuyển thời gian khuôn mẫu và lạm dụng lời dẫn thoại.",
    ),
    ScenarioSpec(
        scenario_id="unresolved_main_plot",
        title="11. Unresolved Main Plot",
        expected_defect=True,
        target_modules=("Q3",),
        description="Tuyến cốt truyện bắt buộc và manh mối bắt buộc vẫn mở ở chương cuối.",
    ),
    ScenarioSpec(
        scenario_id="valid_open_ending",
        title="12. Valid Open Ending (intentional_open)",
        expected_defect=False,
        target_modules=("Q3", "Q5"),
        description="Kết mở có chủ đích với trạng thái intentional_open không được bị chặn sai.",
    ),
    ScenarioSpec(
        scenario_id="valid_character_development",
        title="13. Valid Character Development (With Arc Catalyst)",
        expected_defect=False,
        target_modules=("Q2",),
        description="Thay đổi hành vi có CharacterArcStage và catalyst_event hợp lệ (True Negative).",
    ),
    ScenarioSpec(
        scenario_id="valid_genre_combination",
        title="14. Valid Genre Combination (Synergy Pairs)",
        expected_defect=False,
        target_modules=("Q1", "Q3", "Q4"),
        description="Tổ hợp cộng hưởng Trọng sinh + Báo thù và Mạt thế + Tích trữ hợp lệ (True Negative).",
    ),
)


def make_scenario_1_good_story() -> dict[str, Any]:
    bible = build_clean_bible()
    bible_view = ImmutableBibleView.from_bible(bible)
    outline = build_clean_outline(30)
    plan1 = outline.chapters[0]
    ch1_text = build_clean_vn_chapter_text(
        1,
        required_events=plan1.events,
    )
    ch1 = Chapter(
        ordinal=1,
        text=ch1_text,
        summary="Khang và Hoài An phát hiện bảng nội quy thép bị lược mất điều khoản thứ tư.",
        proposed_state_delta={"c_khang": "Đã lấy được tập hồ sơ năm cũ"},
        thread_updates=[],
    )
    state = DynamicStoryStateExt.from_codex_state(
        bible.initial_state,
        genres=["Linh dị/quy tắc"],
    )
    delta1 = PendingStateDelta(
        delta_id="q6-good-ch1",
        chapter_ordinal=1,
        summary_record=ChapterSummaryRecord(
            chapter_ordinal=1,
            summary=ch1.summary,
            characters_present=["c_khang", "c_an"],
            facts_introduced=["dieu_khoan_thu_tu"],
            clues_touched=["clue_coi_dong"],
        ),
        timeline_additions=[
            TimelineEvent(
                event_id="TL1",
                chapter=1,
                timestamp_order=10,
                label="Nhận ca trực 0h15 tại ga Bình Minh",
                participants=["c_khang", "c_an"],
            )
        ],
        knowledge_additions=[
            KnowledgeEntry(
                character_id="c_khang",
                fact_id="dieu_khoan_thu_tu",
                learned_chapter=1,
                source="Đọc hồ sơ lưu trữ năm cũ",
                disclosure_status="known",
            )
        ],
        knowledge_usages=[
            KnowledgeUsage(
                character_id="c_khang",
                fact_id="dieu_khoan_thu_tu",
                chapter=1,
                action_type="deduce",
                evidence="Khang suy luận bảng thép bị xóa điều khoản thứ tư.",
            )
        ],
        foreshadowing_updates=[
            ForeshadowingUpdate(
                clue_id="clue_coi_dong",
                description="Chiếc còi đồng bị giấu trong kho niêm phong số ba",
                related_plot_thread="thread_1",
                characters_aware=["c_khang", "c_an"],
                resolution_status="setup",
                mandatory=True,
                evidence="Dấu mực tím kho niêm phong số ba trên phiếu kiểm tra",
            )
        ],
    )
    return {
        "contract": build_story_writing_contract("q6-good-001", ["Linh dị/quy tắc"], [], 30),
        "bible": bible,
        "bible_view": bible_view,
        "outline": outline,
        "chapter1": ch1,
        "plan1": plan1,
        "idea": build_clean_candidate_idea(),
        "characters": build_clean_character_dnas(),
        "causality_graph": build_clean_causality_graph(),
        "state": state,
        "delta1": delta1,
        "emotion_plans": build_clean_emotion_plans(),
        "engagement_plan": build_clean_engagement_plan(),
        "scenes": build_clean_scenes(),
    }


def make_scenario_2_broken_timeline() -> dict[str, Any]:
    bible = build_clean_bible()
    bible_view = ImmutableBibleView.from_bible(bible)
    state = DynamicStoryStateExt.from_codex_state(bible.initial_state, genres=["Linh dị/quy tắc"])
    state.last_committed_chapter = 2
    state.timeline_events.append(
        TimelineEvent(
            event_id="TL_CH2",
            chapter=2,
            timestamp_order=50,
            label="Kiểm tra cột đèn số bốn lúc 2 giờ sáng",
            participants=["c_khang"],
        )
    )
    # Pending delta jumps to chapter 5 (out of order) and timestamp regresses to 20 (non-flashback)
    broken_delta = PendingStateDelta(
        delta_id="q6-tl-broken",
        chapter_ordinal=5,
        timeline_additions=[
            TimelineEvent(
                event_id="TL_BACKWARD",
                chapter=5,
                timestamp_order=20,
                label="Quay ngược thời gian về 1 giờ sáng mà không phải hồi tưởng",
                participants=["c_khang"],
                is_flashback=False,
            )
        ],
    )
    # Also a broken causality graph where E_EARLY (ch.2) depends on E_LATE (ch.4)
    broken_graph = PlotCausalityGraph(
        events=[
            CausalEvent(
                event_id="E_EARLY",
                cause="Phản ứng sau khi đã biết kết quả ở chương sau",
                action="Khang mở khóa kho niêm phong trước khi tìm thấy chìa khóa",
                obstacle="Cửa kho khóa chặt",
                consequence="Gây nghịch lý thời gian",
                dependencies=["E_LATE"],
                related_characters=["c_khang"],
                chapter_assignment=2,
            ),
            CausalEvent(
                event_id="E_LATE",
                cause="Nhận ca trực đêm đầu tiên",
                action="Tìm thấy chìa khóa đồng",
                obstacle="Phòng vé tối om",
                consequence="Có chìa khóa kho",
                dependencies=[],
                related_characters=["c_khang"],
                chapter_assignment=4,
                is_inciting_incident=True,
            ),
        ]
    )
    # Chapter 1 text wrongly states "Ngày 4"
    plan1 = build_clean_outline(30).chapters[0]
    bad_day_text = build_clean_vn_chapter_text(4, required_events=plan1.events)
    bad_ch = Chapter(
        ordinal=1,
        text=bad_day_text,
        summary="Chương 1 nhưng ghi nhầm Ngày 4.",
        proposed_state_delta={},
        thread_updates=[],
    )
    return {
        "bible": bible,
        "bible_view": bible_view,
        "state": state,
        "delta": broken_delta,
        "graph": broken_graph,
        "chapter": bad_ch,
        "plan": plan1,
    }


def make_scenario_3_character_inconsistency() -> dict[str, Any]:
    dnas = build_clean_character_dnas()
    khang = dnas[0]
    # Unexplained OOC decision: violates moral boundary with NO catalyst / arc transition
    ooc_decision = CharacterDecision(
        decision_id="DEC-OOC-01",
        character_id="c_khang",
        chapter_id=2,
        goal="Bỏ mặc Hoài An ngoài đường ray để tự chạy thoát",
        available_knowledge=["Tiếng chuông thứ nhất đã vang"],
        motivation="Đột ngột sợ hãi không còn quan tâm đến đồng đội",
        options=["Ở lại kéo Hoài An vào hành lang", "Bỏ mặc đồng đội chạy một mình"],
        action="Khóa trái cửa phòng điều độ bỏ mặc Hoài An ngoài sân ga",
        risk="Hoài An mất mạng",
        consequence="Phá vỡ hoàn toàn lời thề bảo vệ đồng nghiệp",
        violates_moral_boundary=True,
        diverges_from_initial_profile=True,
        arc_transition_event="",
        arc_stage_ref="",
    )
    # Dead character acting in Q3 state transition without resurrection rule
    bible = build_clean_bible()
    bible_view = ImmutableBibleView.from_bible(bible)
    state = DynamicStoryStateExt.from_codex_state(bible.initial_state, genres=["Linh dị/quy tắc"])
    state.last_committed_chapter = 2
    state.character_records["c_bao"] = CharacterStateRecord(
        character_id="c_bao",
        vital_status="dead",
        status_note="Đã tử nạn ở cuối chương 2",
        resurrection_allowed=False,
    )
    dead_acting_delta = PendingStateDelta(
        delta_id="q6-dead-act",
        chapter_ordinal=3,
        timeline_additions=[
            TimelineEvent(
                event_id="TL_DEAD_ACT",
                chapter=3,
                timestamp_order=30,
                label="Ông Bảo bất ngờ chạy vào phòng điều độ giật sổ trực",
                participants=["c_bao"],
                is_flashback=False,
            )
        ],
    )
    return {
        "character": khang,
        "ooc_decision": ooc_decision,
        "bible_view": bible_view,
        "state": state,
        "dead_acting_delta": dead_acting_delta,
    }


def make_scenario_4_missing_motivation() -> dict[str, Any]:
    # Major character with missing psychological DNA fields + decision missing goal & motivation
    hollow_char = CharacterDNA(
        character_id="c_hollow",
        name="Phạm Thu Hà",
        role="protagonist",
        is_major=True,
        external_goal="Đi vào nhà ga",
        motivation="Muốn vào xem",
        # Missing internal_need, fear, emotional_wound, strength, weakness, moral_boundaries, secret, arc, speech
    )
    unmotivated_decision = CharacterDecision(
        decision_id="DEC-NOMOT-01",
        character_id="c_hollow",
        chapter_id=2,
        goal="",
        available_knowledge=[],
        motivation="",
        options=[],
        action="Tự ý tắt toàn bộ cầu dao điện của nhà ga giữa đêm",
        risk="",
        consequence="",
    )
    return {
        "character": hollow_char,
        "decision": unmotivated_decision,
    }


def make_scenario_5_unsupported_plot_twist() -> dict[str, Any]:
    # Climax resolved via sudden coincidence (Deus Ex Machina) with zero prior setup
    graph = PlotCausalityGraph(
        events=[
            CausalEvent(
                event_id="E1",
                cause="Nhận ca trực đêm đầu tiên",
                action="Phát hiện bảng nội quy thép",
                obstacle="Sương mù bao phủ sân ga",
                consequence="Bị kẹt trong phòng trực",
                dependencies=[],
                related_characters=["c_khang"],
                chapter_assignment=1,
                is_inciting_incident=True,
            ),
            CausalEvent(
                event_id="E_DEM",
                cause="Tình cờ một tia sét đánh trúng cột tín hiệu hóa giải toàn bộ lời nguyền",
                action="Khang chẳng cần làm gì mà vòng lặp tự tan biến",
                obstacle="Không đáng kể",
                consequence="Mọi hiểm họa biến mất hoàn toàn",
                dependencies=[],  # No prior setup!
                related_characters=["c_khang"],
                chapter_assignment=6,
                is_coincidence=True,
                is_climax=True,
            ),
            CausalEvent(
                event_id="E_END",
                cause="Lời nguyền tự tan biến",
                action="Khang ra về",
                obstacle="",
                consequence="Hết truyện",
                dependencies=["E_DEM"],
                related_characters=["c_khang"],
                chapter_assignment=7,
                is_ending=True,
            ),
        ]
    )
    return {"graph": graph}


def make_scenario_6_genre_violation() -> dict[str, Any]:
    # Hard conflict pair ("Linh dị/quy tắc" + "Đọc tâm") + Codex world rule violation
    bible = build_clean_bible()
    bible.fixed.world_rules.append("Cửa kho chỉ mở khi nước rút.")
    plan1 = build_clean_outline(30).chapters[0]
    violating_text = (
        build_clean_vn_chapter_text(1, required_events=plan1.events)
        + "\n\nKhang vội vàng mở cửa kho khi nước đang dâng ngập bậc thềm."
    )
    ch = Chapter(
        ordinal=1,
        text=violating_text,
        summary="Vi phạm điều kiện mở kho khi nước đang dâng.",
        proposed_state_delta={},
        thread_updates=[],
    )
    return {
        "conflicting_genres": ["Linh dị/quy tắc"],
        "conflicting_tropes": ["Đọc tâm"],
        "conflicting_genre_pair": ["Trọng sinh", "Xuyên không"],
        "bible": bible,
        "plan": plan1,
        "chapter": ch,
    }


def make_scenario_7_knowledge_leakage() -> dict[str, Any]:
    # Character acts on secret 'mat_ma_kho_3' in chapter 2, but only learns it in chapter 5
    bible = build_clean_bible()
    bible_view = ImmutableBibleView.from_bible(bible)
    state = DynamicStoryStateExt.from_codex_state(bible.initial_state, genres=["Linh dị/quy tắc"])
    state.last_committed_chapter = 1
    state.knowledge_entries.append(
        KnowledgeEntry(
            character_id="c_khang",
            fact_id="mat_ma_kho_3",
            learned_chapter=5,
            source="Ông Bảo khai ra ở chương 5",
            disclosure_status="known",
        )
    )
    leak_delta = PendingStateDelta(
        delta_id="q6-leak-ch2",
        chapter_ordinal=2,
        knowledge_usages=[
            KnowledgeUsage(
                character_id="c_khang",
                fact_id="mat_ma_kho_3",
                chapter=2,
                action_type="act_on",
                evidence="Ở chương 2, Khang bấm ngay mật mã kho số 3 mà chưa từng nghe ai nhắc.",
            )
        ],
    )
    # Also Q2 CharacterDecision with required_knowledge not in available_knowledge
    khang = build_clean_character_dnas()[0]
    leak_decision = CharacterDecision(
        decision_id="DEC-LEAK-01",
        character_id="c_khang",
        chapter_id=2,
        goal="Mở khóa kho niêm phong số ba",
        available_knowledge=["bang_noi_quy_thep"],
        required_knowledge=["mat_ma_kho_3"],
        motivation="Muốn tìm chiếc còi đồng nhanh nhất",
        options=["Dò tìm chìa khóa", "Nhập thẳng mật mã kho số ba"],
        action="Nhập chính xác dãy số mật mã kho số ba",
        risk="Kích hoạt báo động",
        consequence="Mở cửa kho trái logic tri thức",
    )
    return {
        "bible_view": bible_view,
        "state": state,
        "delta": leak_delta,
        "character": khang,
        "decision": leak_decision,
    }


def make_scenario_8_duplicate_findings() -> dict[str, Any]:
    # 3 findings sharing the exact same (chapter_id=3, root_cause) from different layers/reviewers
    shared_root = "Nhân vật Khang mở kho niêm phong trước khi biết mật mã ở chương 3."
    findings = [
        ExtendedFinding(
            finding_id="Q6-DUP-01",
            rule_id="Q3_KNOWLEDGE_LEAK",
            category="logic",
            severity="high",
            confidence=0.95,
            chapter_id=3,
            evidence="Khang bấm đúng dãy số 0415 mở cửa kho niêm phong.",
            expected_behavior="Phải có cảnh tiếp nhận mật mã trước chương 3.",
            actual_behavior="Dùng mật mã chưa được tiết lộ.",
            root_cause=shared_root,
            revision_instruction="Chuyển cảnh tìm mật mã sang chương 2.",
            verification_status="CONFIRMED",
            source_layer="deterministic",
        ),
        ExtendedFinding(
            finding_id="Q6-DUP-02",
            rule_id="Q2_DECISION_UNKNOWN_KNOWLEDGE",
            category="logic",
            severity="high",
            confidence=0.88,
            chapter_id=3,
            evidence="Quyết định mở kho dùng mật mã 0415 ngoài available_knowledge.",
            expected_behavior="Chỉ hành động theo thông tin hiện có.",
            actual_behavior="Rò rỉ tri thức tại cảnh mở kho.",
            root_cause=shared_root,
            revision_instruction="Bổ sung cảnh lấy mật mã trước đó.",
            verification_status="CONFIRMED",
            source_layer="semantic",
        ),
        ExtendedFinding(
            finding_id="Q6-DUP-03",
            rule_id="REV_LOGIC_03",
            category="logic",
            severity="medium",
            confidence=0.80,
            chapter_id=3,
            evidence="Cảnh mở kho số 3 thiếu căn cứ về nguồn mật mã.",
            expected_behavior="Giải thích nguồn mật mã.",
            actual_behavior="Chưa rõ Khang lấy mật mã từ đâu.",
            root_cause=shared_root,
            revision_instruction="Thêm lời thoại giải thích nguồn mật mã.",
            verification_status="UNVERIFIED",
            source_layer="reviewer",
        ),
    ]
    return {"findings": findings}


def make_scenario_9_false_positive_character_absence() -> dict[str, Any]:
    # Vietnamese names with uppercase, lowercase, and NFD decomposed Unicode forms
    bible = build_clean_bible()
    plan1 = build_clean_outline(30).chapters[0]
    khang_nfd = unicodedata.normalize("NFD", "Trần Minh Khang")
    an_upper = "NGUYỄN THỊ HOÀI AN"
    text = build_clean_vn_chapter_text(
        1,
        required_events=plan1.events,
        name_override_map={
            "Trần Minh Khang": khang_nfd,
            "Nguyễn Thị Hoài An": an_upper,
        },
    )
    ch = Chapter(
        ordinal=1,
        text=text,
        summary="Chương 1 dùng tên NFD và chữ hoa toàn bộ.",
        proposed_state_delta={},
        thread_updates=[],
    )
    return {
        "bible": bible,
        "plan": plan1,
        "chapter": ch,
        "khang_nfd": khang_nfd,
        "an_upper": an_upper,
    }


def make_scenario_10_repetitive_prose() -> dict[str, Any]:
    # Excessive phrase repetition, consecutive formulaic transitions, and repetitive dialogue tags
    text = (
        "Sáng hôm sau, Khang bước ra sân ga và nhìn thấy ánh đèn đỏ nhấp nháy trong màn sương.\n\n"
        "Ngày hôm sau, anh lại nhìn thấy ánh đèn đỏ nhấp nháy trong màn sương trên đường ray cũ.\n\n"
        "Một lúc sau, Hoài An cũng nhìn thấy ánh đèn đỏ nhấp nháy trong màn sương gần phòng trực.\n\n"
        "\"Cửa kho vẫn khóa chặt,\" Khang nói.\n"
        "\"Chúng ta cần kiểm tra lại sổ trực,\" Hoài An nói.\n"
        "\"Anh đã xem kỹ bảng nội quy rồi,\" Khang nói.\n"
        "\"Vậy hãy đi ngay bây giờ,\" Khang nói.\n"
        "\"Đừng bước qua vạch sơn trắng,\" Khang nói."
    )
    return {"text": text, "chapter_id": 2}


def make_scenario_11_unresolved_main_plot() -> dict[str, Any]:
    # Final chapter leaves a mandatory plot thread and a mandatory foreshadowing clue unresolved
    bible = build_clean_bible()
    bible_view = ImmutableBibleView.from_bible(bible)
    state = DynamicStoryStateExt.from_codex_state(bible.initial_state, genres=["Linh dị/quy tắc"])
    state.last_committed_chapter = 6
    state.plot_threads["thread_main"] = PlotThreadRecord(
        thread_id="thread_main",
        title="Danh tính kẻ xóa điều khoản thứ tư",
        status="open",
        mandatory=True,
        opened_chapter=1,
    )
    state.foreshadowing.register(
        ForeshadowingClue(
            clue_id="clue_ve_tau",
            description="Mảnh vé tàu rách của anh trai Khang",
            setup_chapter=1,
            related_plot_thread="thread_main",
            resolution_status="setup",
            mandatory=True,
        )
    )
    final_delta = PendingStateDelta(
        delta_id="q6-unresolved-ch7",
        chapter_ordinal=7,
        timeline_additions=[
            TimelineEvent(
                event_id="TL7",
                chapter=7,
                timestamp_order=70,
                label="Kết thúc ca trực nhưng bỏ lửng toàn bộ bí ẩn chính",
                participants=["c_khang"],
            )
        ],
    )
    return {
        "bible_view": bible_view,
        "state": state,
        "final_delta": final_delta,
    }


def make_scenario_12_valid_open_ending() -> dict[str, Any]:
    # Final chapter resolves main thread and marks sequel-hook clue as intentional_open -> True Negative!
    bible = build_clean_bible()
    bible_view = ImmutableBibleView.from_bible(bible)
    state = DynamicStoryStateExt.from_codex_state(bible.initial_state, genres=["Linh dị/quy tắc"])
    state.last_committed_chapter = 6
    state.foreshadowing.register(
        ForeshadowingClue(
            clue_id="clue_ga_ke_tiep",
            description="Tín hiệu còi tàu vọng lại từ ga kế tiếp ở chân đồi xa",
            setup_chapter=2,
            related_plot_thread="thread_1",
            resolution_status="developed",
            mandatory=True,
        )
    )
    open_ending_delta = PendingStateDelta(
        delta_id="q6-open-ending-ch7",
        chapter_ordinal=7,
        timeline_additions=[
            TimelineEvent(
                event_id="TL7_OPEN",
                chapter=7,
                timestamp_order=70,
                label="Bình minh lên, khép vòng lặp ga Bình Minh nhưng giữ dư âm ga kế tiếp",
                participants=["c_khang", "c_an"],
            )
        ],
        plot_thread_updates=[
            PlotThreadUpdate(
                thread_id="thread_1",
                status="resolved",
                mandatory=True,
            )
        ],
        foreshadowing_updates=[
            ForeshadowingUpdate(
                clue_id="clue_ga_ke_tiep",
                resolution_status="intentional_open",
                mandatory=True,
                evidence="Tiếng còi xa vang lên ở câu kết như dư âm có chủ đích.",
            )
        ],
    )
    return {
        "bible_view": bible_view,
        "state": state,
        "final_delta": open_ending_delta,
    }


def make_scenario_13_valid_character_development() -> dict[str, Any]:
    # Character diverges from initial rigid profile WITH valid CharacterArcStage catalyst -> True Negative!
    khang = build_clean_character_dnas()[0]
    growth_decision = CharacterDecision(
        decision_id="DEC-GROWTH-01",
        character_id="c_khang",
        chapter_id=6,
        goal="Phối hợp với Hoài An phá vỡ quy trình cũ để kích hoạt còi đồng",
        available_knowledge=["dieu_khoan_thu_tu", "vi_tri_coi_dong"],
        required_knowledge=["dieu_khoan_thu_tu"],
        motivation="Tin tưởng đồng đội và bảo vệ toàn bộ nhân viên ca đêm",
        options=["Cố thủ một mình trong phòng điều độ", "Bước ra sân ga phối hợp theo tín hiệu của Hoài An"],
        action="Giao quyền điều khiển đèn tín hiệu cho Hoài An và bước ra sân ga thổi còi đồng",
        risk="Bị kéo vào vòng lặp nếu lệch nhịp tín hiệu",
        consequence="Khóa thành công vòng lặp chuyến tàu đêm",
        violates_moral_boundary=False,
        diverges_from_initial_profile=True,
        arc_transition_event="Chuyến tàu đêm tràn qua vạch sơn trắng buộc Khang phải tin tưởng Hoài An",
        arc_stage_ref="climax",
    )
    return {
        "character": khang,
        "decision": growth_decision,
    }


def make_scenario_14_valid_genre_combination() -> dict[str, Any]:
    return {
        "pair_a": {"genres": ["Trọng sinh"], "tropes": ["Báo thù"], "duration": 30},
        "pair_b": {"genres": ["Mạt thế"], "tropes": ["Tích trữ"], "duration": 45},
    }
