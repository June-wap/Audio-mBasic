"""Unit tests for Q2 Creative Story & Character Architect Extension (offline/mock only)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from backend.app.story.quality_ext.creative_design import (
    IDEA_RUBRIC_WEIGHTS,
    PLANNING_PROMPT_FRAGMENTS,
    CandidateIdea,
    CausalEvent,
    CharacterArcStage,
    CharacterDecision,
    CharacterDNA,
    IdeaCandidateBatch,
    IdeaRubricScores,
    PlotCausalityGraph,
    analyze_plot_causality,
    compute_premise_similarity,
    from_codex_character,
    get_planning_prompt_fragment,
    select_best_idea,
    to_codex_character,
    to_codex_idea,
    validate_character_decision,
    validate_prewriting_package,
)
from backend.app.story.schemas import Bible, Character, Fixed, Idea, Outline, Plan, State


def _make_candidate(
    idea_id: str,
    *,
    title: str = "Bức Thư Từ Tầng Hầm Thứ Bảy",
    premise: str = "Một nữ lưu trữ viên phát hiện hồ sơ vụ mất tích của anh trai mình bị sửa đổi ngay trong kho lưu trữ tòa án.",
    protagonist: str = "Minh Anh, lưu trữ viên trầm lặng nhưng cực kỳ tỉ mỉ",
    main_conflict: str = "Minh Anh phải phơi bày đường dây xóa dấu vết trước khi chánh án tiêu hủy toàn bộ kho hồ sơ cũ.",
    usp: str = "Mỗi trang hồ sơ có mực dấu thời gian tiết lộ kẻ sửa đổi là người vẫn ngồi chung phòng làm việc.",
    emotion: str = "Nỗi đau mất người thân hòa cùng cảm giác nghẹt thở khi niềm tin bị phản bội từng lớp.",
    twist: str = "Chính người đồng nghiệp giúp cô giải mã mật thư lại là nhân chứng từng ký lệnh che giấu vụ án.",
    ending: str = "Minh Anh công bố bản sao vi phim ngay phiên tòa công khai, giải oan cho anh trai nhưng đánh đổi sự nghiệp.",
    genres: list[str] | None = None,
    ai_scores: IdeaRubricScores | None = None,
) -> CandidateIdea:
    return CandidateIdea(
        idea_id=idea_id,
        title=title,
        premise=premise,
        protagonist=protagonist,
        main_conflict=main_conflict,
        unique_selling_point=usp,
        emotional_promise=emotion,
        plot_twist_potential=twist,
        ending_potential=ending,
        genres=genres or ["trinh_tham", "tam_ly"],
        tropes=["ho_so_mat", "phan_boi"],
        ai_scores=ai_scores,
    )


def _make_major_dna(character_id: str = "C1", name: str = "Minh Anh") -> CharacterDNA:
    return CharacterDNA(
        character_id=character_id,
        name=name,
        role="protagonist",
        is_major=True,
        external_goal="Tìm ra sự thật về vụ mất tích của anh trai và đưa kẻ chủ mưu ra ánh sáng.",
        internal_need="Học cách tin tưởng người khác thay vì gánh mọi tội lỗi một mình.",
        motivation="Day dứt vì từng khuyên anh trai im lặng trước ngày anh biến mất.",
        fear="Sợ trở thành kẻ tiếp tay cho sự im lặng như quá khứ.",
        emotional_wound="Chứng kiến gia đình tan vỡ sau phiên tòa oan sai 5 năm trước.",
        strength="Trí nhớ chi tiết hồ sơ và khả năng giữ bình tĩnh dưới áp lực.",
        weakness="Đa nghi, thường giấu thông tin quan trọng khỏi đồng minh.",
        moral_boundaries=["Không ngụy tạo chứng cứ giả", "Không đẩy người vô tội vào nguy hiểm"],
        secret="Cô từng giấu một mảnh biên bản gốc của anh trai suốt ba năm vì sợ liên lụy.",
        character_arc=[
            CharacterArcStage(
                stage="beginning",
                chapter_hint=1,
                belief_or_state="Tin rằng pháp luật tự vận hành nếu mình giữ đúng quy trình.",
            ),
            CharacterArcStage(
                stage="midpoint",
                chapter_hint=4,
                belief_or_state="Nhận ra quy trình đã bị thao túng từ bên trong.",
                catalyst_event="Kho lưu trữ bị phóng hỏa ngay sau khi cô báo cáo cấp trên.",
                behavioral_shift="Chấp nhận phá vỡ quy trình nội bộ để tuồn bản sao hồ sơ ra ngoài.",
            ),
        ],
        relationships={"C2": "Đồng nghiệp cũ vừa là đồng minh vừa là nghi phạm"},
        speech_characteristics="Câu ngắn, dùng thuật ngữ hồ sơ, ít bộc lộ cảm xúc trực tiếp.",
    )


def _make_valid_graph() -> PlotCausalityGraph:
    return PlotCausalityGraph(
        events=[
            CausalEvent(
                event_id="E1",
                cause="Minh Anh phát hiện biên bản gốc bị thay chữ ký trong kho lưu trữ.",
                decision="Bí mật sao chụp hồ sơ thay vì nộp ngay cho trưởng phòng.",
                action="Ở lại kho sau giờ làm để quét toàn bộ tập hồ sơ năm 2021.",
                obstacle="Hệ thống camera hành lang tự bật chế độ ghi hình ban đêm.",
                consequence="Cô lấy được bản sao nhưng để lại dấu thẻ ra vào trong nhật ký bảo vệ.",
                dependencies=[],
                related_characters=["C1"],
                chapter_assignment=1,
                is_inciting_incident=True,
            ),
            CausalEvent(
                event_id="E2",
                cause="Nhật ký bảo vệ khiến trưởng phòng nghi ngờ Minh Anh đang điều tra.",
                decision="Minh Anh tìm đến Hoàng để đối chiếu con dấu lưu trữ.",
                action="Trao đổi mảnh hồ sơ sao chụp trong quán cà phê cũ.",
                obstacle="Hoàng cảnh báo kho lưu trữ sắp bị niêm phong và có người theo dõi.",
                consequence="Cả hai phát hiện chữ ký giả khớp với hồ sơ phê duyệt của chánh án.",
                dependencies=["E1"],
                related_characters=["C1", "C2"],
                chapter_assignment=3,
            ),
            CausalEvent(
                event_id="E3",
                cause="Chánh án biết tin hồ sơ bị lộ nên ra lệnh tiêu hủy toàn bộ kho cũ.",
                decision="Minh Anh chấp nhận phá quy trình để xâm nhập phòng máy chủ cứu bản vi phim.",
                action="Đột nhập phòng lưu trữ trước khi lệnh xóa dữ liệu hoàn tất.",
                obstacle="Cửa từ bị khóa và bảo vệ tuần tra chặn lối thoát chính.",
                consequence="Cô cứu được cuộn vi phim gốc nhưng bị đình chỉ công tác ngay sáng hôm sau.",
                dependencies=["E2"],
                related_characters=["C1", "C2"],
                chapter_assignment=5,
                is_climax=True,
            ),
            CausalEvent(
                event_id="E4",
                cause="Bản vi phim gốc chứng minh lệnh che giấu vụ mất tích có chữ ký chánh án.",
                decision="Minh Anh công bố toàn bộ chứng cứ trước hội đồng giám sát công khai.",
                action="Trình chiếu đối chiếu chữ ký gốc và bản sửa đổi ngay phiên điều trần.",
                obstacle="Luật sư của chánh án tìm cách bác bỏ tính hợp pháp của nguồn tài liệu.",
                consequence="Vụ án anh trai được lật lại, chánh án bị tạm đình chỉ, Minh Anh rời ngành thanh thản.",
                dependencies=["E3"],
                related_characters=["C1", "C2"],
                chapter_assignment=7,
                is_ending=True,
            ),
        ]
    )


def _make_valid_outline(num_chapters: int = 7) -> Outline:
    # 30 minutes -> chapter_count_for_duration(30) == 7, target total == 6900
    per_ch = [985, 985, 985, 985, 985, 985, 990]
    goals = [
        "Phát hiện dấu vết sửa hồ sơ trong kho lưu trữ",
        "Lần theo nhật ký bảo vệ và đối chất đồng nghiệp",
        "Giải mã mối liên hệ giữa chữ ký giả và phiên tòa cũ",
        "Đánh chặn âm mưu phóng hỏa kho tài liệu",
        "Đột nhập phòng máy chủ cứu bản vi phim gốc",
        "Chạy đua bảo vệ nhân chứng trước phiên điều trần",
        "Công bố chứng cứ trước hội đồng và khép lại oan án",
    ]
    chapters = [
        Plan(
            ordinal=i + 1,
            target_units=per_ch[i],
            goal=goals[i],
            events=[f"Sự kiện chính chương {i + 1}: {goals[i]}"],
            characters=["C1", "C2"],
            required_facts=["Hồ sơ năm 2021 bị sửa chữ ký"] if i == 0 else [],
            thread_updates=[f"Cập nhật manh mối chương {i + 1}"],
            transition=f"Dẫn sang chương {i + 2}" if i + 1 < num_chapters else "Khép lại toàn bộ mạch truyện.",
        )
        for i in range(num_chapters)
    ]
    return Outline(
        chapters=chapters,
        ending_payoffs=[
            "Giải oan cho anh trai Minh Anh bằng bản vi phim gốc",
            "Minh Anh vượt qua nỗi sợ im lặng và chọn sự thật",
        ],
    )


def _make_valid_bible() -> Bible:
    return Bible(
        fixed=Fixed(
            characters=[
                Character(id="C1", name="Minh Anh", goal="Tìm sự thật", motive="Day dứt quá khứ"),
                Character(id="C2", name="Hoàng", goal="Bảo vệ nhân chứng", motive="Chuộc lỗi cũ"),
            ],
            world_rules=["Mọi hồ sơ tòa án đều có bản vi phim đối chiếu."],
            setting="Tòa án thành phố vào mùa mưa cuối năm.",
            pov="Ngôi thứ ba giới hạn theo Minh Anh.",
            timeline_constraints="Diễn ra liên tục trong 7 ngày trước phiên điều trần.",
        ),
        initial_state=State(
            character_states={"C1": "Bắt đầu nghi ngờ", "C2": "Thận trọng"},
            relationships={"C1-C2": "Đồng nghiệp cũ"},
            known_facts=["Hồ sơ năm 2021 bị sửa chữ ký"],
            resources=["Thẻ ra vào kho lưu trữ"],
            open_threads=["Ai đã ký lệnh che giấu vụ mất tích của anh trai?"],
            timeline=[],
            revealed=[],
            summary="Mở đầu tại kho lưu trữ tòa án.",
            world_rules=["Mọi hồ sơ tòa án đều có bản vi phim đối chiếu."],
        ),
        planned_reveals=["Hoàng từng là người sao lưu bản vi phim gốc."],
    )


# ---------------------------------------------------------------------------
# 1. Creative Idea Selection Tests
# ---------------------------------------------------------------------------


def test_idea_rubric_weights_sum_to_100() -> None:
    assert sum(IDEA_RUBRIC_WEIGHTS.values()) == 100
    assert IDEA_RUBRIC_WEIGHTS == {
        "originality": 25,
        "audience_curiosity": 20,
        "conflict_potential": 20,
        "plot_twist_potential": 15,
        "emotion": 10,
        "genre_duration_fit": 10,
    }
    perfect = IdeaRubricScores(
        originality=25,
        audience_curiosity=20,
        conflict_potential=20,
        plot_twist_potential=15,
        emotion=10,
        genre_duration_fit=10,
    )
    assert perfect.total_score() == 100.0


def test_idea_batch_requires_5_to_10_unique_candidates() -> None:
    four = [_make_candidate(f"I{i}") for i in range(4)]
    with pytest.raises(ValidationError):
        IdeaCandidateBatch(candidates=four)

    eleven = [_make_candidate(f"I{i}") for i in range(11)]
    with pytest.raises(ValidationError):
        IdeaCandidateBatch(candidates=eleven)

    dup_ids = [_make_candidate("I1"), _make_candidate("I1"), *(_make_candidate(f"I{i}") for i in range(3, 6))]
    with pytest.raises(ValidationError):
        IdeaCandidateBatch(candidates=dup_ids)

    valid_five = IdeaCandidateBatch(candidates=[_make_candidate(f"I{i}") for i in range(1, 6)])
    assert len(valid_five.candidates) == 5


def test_select_best_idea_rejects_duplicate_premise_despite_perfect_ai_score() -> None:
    existing_premise = (
        "Một nữ lưu trữ viên phát hiện hồ sơ vụ mất tích của anh trai mình bị sửa đổi ngay trong kho lưu trữ tòa án."
    )
    dup_candidate = _make_candidate(
        "I_DUP",
        premise=existing_premise,
        ai_scores=IdeaRubricScores(
            originality=25,
            audience_curiosity=20,
            conflict_potential=20,
            plot_twist_potential=15,
            emotion=10,
            genre_duration_fit=10,
        ),
    )
    fresh_winner = _make_candidate(
        "I_FRESH",
        title="Tiếng Vọng Từ Ngọn Hải Đăng Đóng Cửa",
        premise="Người gác hải đăng về hưu nhận được tín hiệu mã Morse phát ra từ con tàu đã chìm mười năm trước.",
        protagonist="Ông Hải, cựu kỹ thuật viên vô tuyến mang nỗi ám ảnh vụ đắm tàu năm xưa",
        main_conflict="Ông phải lần theo nguồn phát sóng giữa bão lớn trước khi đội trục vớt tư nhân bịt đầu mối.",
        usp="Tín hiệu lặp lại chính xác nhật ký mật mà chỉ người sống sót duy nhất từng nghe thấy.",
        emotion="Sự cô độc kéo dài mười năm chuyển hóa thành khát vọng trả lại công bằng cho đồng đội.",
        twist="Tín hiệu không phát từ xác tàu mà từ trạm tiếp âm ngầm do kẻ chủ mưu năm xưa vận hành.",
        ending="Ông Hải phát trực tiếp băng ghi âm gốc lên tần số cứu hộ hàng hải giữa cơn bão.",
        ai_scores=IdeaRubricScores(
            originality=22,
            audience_curiosity=18,
            conflict_potential=18,
            plot_twist_potential=13,
            emotion=9,
            genre_duration_fit=9,
        ),
    )
    others = [
        _make_candidate(
            f"I_{i}",
            title=f"Vụ Án Quán Trọ Đêm Mưa {i}",
            premise=f"Một bác sĩ pháp y nghỉ hưu bị kẹt trong quán trọ vùng cao cùng nhóm khách lạ có liên quan đến hồ sơ cũ số {i}.",
            ai_scores=IdeaRubricScores(
                originality=18,
                audience_curiosity=15,
                conflict_potential=15,
                plot_twist_potential=11,
                emotion=7,
                genre_duration_fit=8,
            ),
        )
        for i in range(1, 4)
    ]

    batch = IdeaCandidateBatch(candidates=[dup_candidate, fresh_winner, *others])
    result = select_best_idea(batch, existing_premises=[existing_premise], target_genres=["trinh_tham"])

    assert "I_DUP" in result.rejected_ids
    assert result.selected is not None
    assert result.selected.idea_id == "I_FRESH"
    assert any(f.rule_id == "Q2_IDEA_DUPLICATE_PREMISE" for f in result.findings)


def test_select_best_idea_does_not_blindly_trust_inflated_ai_score() -> None:
    thin_inflated = CandidateIdea(
        idea_id="I_THIN",
        title="Bí ẩn",
        premise="Một bí ẩn.",
        protagonist="Nam",
        main_conflict="Đấu tranh.",
        unique_selling_point="Hay.",
        emotional_promise="Cảm động.",
        plot_twist_potential="Bất ngờ.",
        ending_potential="Kết mở.",
        genres=["trinh_tham"],
        ai_scores=IdeaRubricScores(
            originality=25,
            audience_curiosity=20,
            conflict_potential=20,
            plot_twist_potential=15,
            emotion=10,
            genre_duration_fit=10,
        ),
    )
    solid = _make_candidate(
        "I_SOLID",
        title="Người Giữ Chìa Khóa Hầm Nhạc",
        premise="Nghệ sĩ chỉnh dây đàn phát hiện bản nhạc cổ chứa mật mã chỉ vị trí kho di vật thất lạc thời chiến.",
        ai_scores=IdeaRubricScores(
            originality=21,
            audience_curiosity=17,
            conflict_potential=17,
            plot_twist_potential=12,
            emotion=8,
            genre_duration_fit=9,
        ),
    )
    fillers = [
        _make_candidate(
            f"I_F{i}",
            title=f"Bến Phà Cuối Đêm {i}",
            premise=f"Người lái phà phát hiện hành khách cuối cùng mang theo chiếc vali giống hệt vụ mất tích cách đây {i + 2} năm.",
            ai_scores=IdeaRubricScores(
                originality=16,
                audience_curiosity=14,
                conflict_potential=14,
                plot_twist_potential=10,
                emotion=7,
                genre_duration_fit=7,
            ),
        )
        for i in range(3)
    ]

    result = select_best_idea(IdeaCandidateBatch(candidates=[thin_inflated, solid, *fillers]))
    assert result.selected is not None
    assert result.selected.idea_id == "I_SOLID"
    thin_eval = next(e for e in result.evaluations if e.idea_id == "I_THIN")
    assert thin_eval.completeness_score < 50.0
    assert thin_eval.final_score < 70.0


def test_to_codex_idea_adapter_validates_against_codex_schema() -> None:
    cand = _make_candidate("I_ADAPT")
    adapted = to_codex_idea(cand)
    codex_idea = Idea.model_validate(adapted)
    assert codex_idea.id == "I_ADAPT"
    assert codex_idea.title == cand.title
    assert codex_idea.central_conflict == cand.main_conflict
    assert codex_idea.distinctive_element == cand.unique_selling_point
    assert all(v.strip() for v in codex_idea.model_dump().values())


# ---------------------------------------------------------------------------
# 2. Character DNA & Character Decision Model Tests
# ---------------------------------------------------------------------------


def test_character_dna_codex_adapters_roundtrip() -> None:
    codex_char = Character(id="C9", name="Lâm", goal="Bảo vệ xưởng đóng tàu", motive="Giữ di sản của cha")
    dna = from_codex_character(codex_char, role="protagonist", is_major=True)
    assert dna.character_id == "C9"
    assert dna.external_goal == codex_char.goal
    assert dna.motivation == codex_char.motive
    assert "internal_need" in dna.missing_major_fields()

    back_dict = to_codex_character(dna)
    back_char = Character.model_validate(back_dict)
    assert back_char == codex_char


def test_character_decision_allows_justified_character_growth() -> None:
    dna = _make_major_dna()
    growth_decision = CharacterDecision(
        decision_id="D_GROWTH",
        character_id="C1",
        chapter_id=5,
        goal="Cứu bản vi phim gốc trước khi bị tiêu hủy.",
        available_knowledge=["Kho lưu trữ vừa bị phóng hỏa", "Chánh án ra lệnh xóa máy chủ"],
        required_knowledge=["Kho lưu trữ vừa bị phóng hỏa"],
        motivation="Không thể để sự thật bị xóa sạch lần nữa như 5 năm trước.",
        options=["Chờ thanh tra nội bộ", "Đột nhập phòng máy chủ cứu bản sao"],
        action="Phá quy trình nội bộ, đột nhập phòng máy chủ tuồn bản vi phim ra ngoài.",
        risk="Bị kỷ luật, mất việc và đối mặt truy tố hành chính.",
        consequence="Cứu được chứng cứ nhưng bị đình chỉ công tác.",
        diverges_from_initial_profile=True,
        arc_transition_event="Kho lưu trữ bị phóng hỏa ngay sau khi cô tin tưởng báo cáo cấp trên.",
        arc_stage_ref="midpoint",
    )
    passed, findings = validate_character_decision(dna, growth_decision)
    assert passed is True
    assert not any(f.rule_id == "Q2_DECISION_UNJUSTIFIED_OOC" for f in findings)


def test_character_decision_flags_unjustified_ooc_and_knowledge_leak() -> None:
    dna = _make_major_dna()
    broken_decision = CharacterDecision(
        decision_id="D_BROKEN",
        character_id="C1",
        chapter_id=2,
        goal="Hạ bệ đối thủ nhanh chóng.",
        available_knowledge=["Chỉ mới thấy một trang hồ sơ bị rách"],
        required_knowledge=["Mật khẩu két sắt bí mật của chánh án"],
        motivation="Muốn thắng nhanh.",
        options=["Làm giả chữ ký để gài bẫy chánh án"],
        action="Ngụy tạo biên bản giả để vu khống chánh án trước tòa.",
        risk="Bị phát hiện làm giả tài liệu.",
        consequence="Đẩy đồng nghiệp vô tội vào vòng điều tra.",
        violates_moral_boundary=True,
        diverges_from_initial_profile=True,
        arc_transition_event="",
    )
    passed, findings = validate_character_decision(dna, broken_decision)
    assert passed is False
    rule_ids = {f.rule_id for f in findings}
    assert "Q2_DECISION_UNJUSTIFIED_OOC" in rule_ids
    assert "Q2_DECISION_UNKNOWN_KNOWLEDGE" in rule_ids


# ---------------------------------------------------------------------------
# 3. Plot Causality Graph Tests
# ---------------------------------------------------------------------------


def test_causality_graph_valid_passes() -> None:
    report = analyze_plot_causality(_make_valid_graph(), known_character_ids={"C1", "C2"}, total_chapters=7)
    assert report.passed is True
    assert report.event_count == 4
    assert report.coincidence_count == 0
    assert report.climax_event_ids == ["E3"]
    assert report.ending_event_ids == ["E4"]
    assert report.findings == []


def test_causality_graph_detects_plot_holes_and_cycle() -> None:
    graph = PlotCausalityGraph(
        events=[
            CausalEvent(
                event_id="E1",
                cause="Khởi đầu.",
                action="Hành động 1.",
                obstacle="Trở ngại 1.",
                consequence="Hệ quả 1.",
                dependencies=["E2"],  # cycle + temporal break
                chapter_assignment=1,
                is_inciting_incident=True,
            ),
            CausalEvent(
                event_id="E2",
                cause="Tiếp nối.",
                action="Hành động 2.",
                obstacle="Trở ngại 2.",
                consequence="Hệ quả 2.",
                dependencies=["E1", "E_MISSING"],  # unknown dependency
                chapter_assignment=2,
            ),
        ]
    )
    report = analyze_plot_causality(graph)
    assert report.passed is False
    rule_ids = {f.rule_id for f in report.findings}
    assert "Q2_PLOT_HOLE_CYCLE" in rule_ids
    assert "Q2_PLOT_HOLE_MISSING_DEPENDENCY" in rule_ids
    assert "Q2_PLOT_HOLE_TEMPORAL_BREAK" in rule_ids


def test_causality_graph_detects_deus_ex_machina_coincidences_weak_conflict_and_unsupported_ending() -> None:
    graph = PlotCausalityGraph(
        events=[
            CausalEvent(
                event_id="E1",
                cause="Mở đầu vụ án.",
                action="Điều tra hiện trường.",
                obstacle="Bị cản trở.",
                consequence="Có manh mối đầu tiên.",
                dependencies=[],
                chapter_assignment=1,
                is_inciting_incident=True,
            ),
            CausalEvent(
                event_id="E2",
                cause="",  # unsupported event!
                action="Tình cờ nhặt được chìa khóa.",
                obstacle="",  # weak conflict!
                consequence="",  # weak conflict!
                dependencies=["E1"],
                chapter_assignment=2,
                is_coincidence=True,
            ),
            CausalEvent(
                event_id="E3",
                cause="Người lạ bất ngờ xuất hiện đưa bằng chứng.",
                action="Bắt hung thủ ngay lập tức.",
                obstacle="Không đáng kể.",
                consequence="Hung thủ nhận tội.",
                dependencies=[],  # deus ex machina!
                chapter_assignment=5,
                is_coincidence=True,
                is_climax=True,
            ),
            CausalEvent(
                event_id="E4",
                cause="Mọi chuyện tự ổn thỏa.",
                action="Nhân vật tổ chức tiệc mừng.",
                obstacle="",
                consequence="Kết thúc êm đẹp.",
                dependencies=["E1"],  # not linked to climax E3 -> unsupported ending!
                chapter_assignment=7,
                is_ending=True,
            ),
        ]
    )
    report = analyze_plot_causality(graph)
    assert report.passed is False
    rule_ids = {f.rule_id for f in report.findings}
    assert "Q2_UNSUPPORTED_EVENT" in rule_ids
    assert "Q2_DEUS_EX_MACHINA" in rule_ids
    assert "Q2_EXCESSIVE_COINCIDENCES" in rule_ids
    assert "Q2_WEAK_CONFLICT" in rule_ids
    assert "Q2_UNSUPPORTED_ENDING" in rule_ids


# ---------------------------------------------------------------------------
# 4. Pre-writing Validator & Planning Prompt Fragments Tests
# ---------------------------------------------------------------------------


def test_prewriting_validator_passes_complete_package() -> None:
    c1 = _make_major_dna("C1", "Minh Anh")
    c2 = _make_major_dna("C2", "Hoàng")
    c2.role = "ally"
    res = validate_prewriting_package(
        idea=_make_candidate("I1"),
        characters=[c1, c2],
        outline=_make_valid_outline(),
        bible=_make_valid_bible(),
        causality_graph=_make_valid_graph(),
        duration=30,
        target_genres=["trinh_tham"],
    )
    assert res.passed is True
    assert res.findings == []
    assert set(res.checks_run) >= {
        "idea_quality",
        "genre_fit",
        "character_motivation",
        "outline_structure",
        "timeline_ordering",
        "chapter_objectives",
        "conflict_progression",
        "climax_placement",
        "ending_payoff",
    }


def test_prewriting_validator_catches_premature_climax_and_flat_outline() -> None:
    outline = _make_valid_outline()
    outline.chapters[1].goal = outline.chapters[0].goal  # duplicate chapter goal
    outline.ending_payoffs = []  # missing ending payoff

    early_climax_graph = _make_valid_graph()
    early_climax_graph.events[2].chapter_assignment = 2  # climax too early for 7-chapter story
    early_climax_graph.events[1].chapter_assignment = 1

    res = validate_prewriting_package(
        idea=to_codex_idea(_make_candidate("I_CODEX")),
        characters=[
            Character(id="C1", name="Minh Anh", goal="Tìm sự thật", motive="Day dứt"),
            Character(id="C2", name="Hoàng", goal="Bảo vệ nhân chứng", motive="Chuộc lỗi"),
        ],
        outline=outline,
        bible=_make_valid_bible(),
        causality_graph=early_climax_graph,
        duration=30,
    )
    assert res.passed is False
    rule_ids = {f.rule_id for f in res.findings}
    assert "Q2_PREWRITING_FLAT_CONFLICT" in rule_ids
    assert "Q2_PREWRITING_CLIMAX_TOO_EARLY" in rule_ids
    assert "Q2_PREWRITING_MISSING_ENDING_PAYOFF" in rule_ids


def test_planning_prompt_fragments_compact_and_complete() -> None:
    for step in ("P01", "P02", "P03", "P04"):
        frag = get_planning_prompt_fragment(step)
        assert frag == PLANNING_PROMPT_FRAGMENTS[step]
        assert len(frag) < 350
    with pytest.raises(KeyError):
        get_planning_prompt_fragment("P99")


def test_premise_similarity_uses_canonical_normalization() -> None:
    sim = compute_premise_similarity(
        "Một nữ lưu trữ viên phát hiện hồ sơ bị sửa!",
        "  một nữ lưu trữ viên phát hiện hồ sơ bị sửa  ",
    )
    assert sim["exact_canonical"] == 1.0
    assert sim["combined"] == 1.0
