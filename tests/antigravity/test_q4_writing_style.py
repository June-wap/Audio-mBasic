"""Comprehensive offline unit tests for Q4 Vietnamese Writing Style & Engagement Extension."""

from __future__ import annotations

import pytest

from backend.app.story.genre_rules import catalog as codex_catalog
from backend.app.story.writing_contract import STYLE as CODEX_WRITING_STYLE
from backend.app.story.quality_ext.writing_style import (
    TROPE_STYLE_MODIFIERS,
    ChapterEmotionPlan,
    EngagementPlan,
    PronounPairRule,
    SceneSpec,
    build_writing_style_fragment,
    evaluate_engagement_plan,
    get_style_profile,
    list_style_profiles,
    validate_dialogue,
    validate_emotion_plan,
    validate_scene_quality,
    validate_vietnamese_prose,
)


# ---------------------------------------------------------------------------
# 1. Writing Style Profiles
# ---------------------------------------------------------------------------


def test_style_profiles_cover_all_nine_codex_genres() -> None:
    codex_genres = set(codex_catalog()["genres"])
    profiles = list_style_profiles()
    profile_genres = {p.genre for p in profiles}
    assert len(profiles) == 9
    assert profile_genres == codex_genres
    for priority in ("Linh dị/quy tắc", "Trọng sinh", "Mạt thế"):
        p = get_style_profile(priority)
        assert p.genre == priority
        assert len(p.common_writing_mistakes) >= 3


def test_style_profile_applies_trope_modifiers_and_rejects_unknown_genre() -> None:
    codex_tropes = set(codex_catalog()["tropes"])
    assert set(TROPE_STYLE_MODIFIERS.keys()) == codex_tropes

    profile = get_style_profile(
        "Trọng sinh",
        tropes=["Báo thù", "Thay đổi số phận", "Báo thù"],
    )
    assert len(profile.trope_modifiers) == 2
    assert any(m.startswith("Báo thù:") for m in profile.trope_modifiers)
    assert any(m.startswith("Thay đổi số phận:") for m in profile.trope_modifiers)

    with pytest.raises(ValueError):
        get_style_profile("Thể loại không tồn tại")


# ---------------------------------------------------------------------------
# 2. Emotion Plan (No Mandatory Cliffhanger)
# ---------------------------------------------------------------------------


def test_emotion_plan_valid_without_any_cliffhanger() -> None:
    plans = [
        ChapterEmotionPlan(
            chapter_ordinal=1,
            emotional_starting_state="Bình thản nhưng mệt mỏi",
            emotional_objective="Khơi dậy bất an nhẹ trước chi tiết lệch chuẩn",
            conflict="Bức thư không có dấu bưu điện xuất hiện trên bàn thờ",
            curiosity_gap="Ai đã vào nhà trong lúc cửa vẫn khóa trong?",
            emotional_beat="Nhận ra nét chữ giống hệt người anh đã mất",
            mini_payoff="Tìm thấy chiếc chìa khóa phụ bị dịch vị trí",
            emotional_ending_state="Cảnh giác lạnh gáy",
            has_cliffhanger=False,
        ),
        ChapterEmotionPlan(
            chapter_ordinal=2,
            emotional_starting_state="Cảnh giác lạnh gáy",
            emotional_objective="Chuyển từ sợ hãi mơ hồ sang quyết tâm dò tìm sự thật",
            conflict="Hàng xóm phủ nhận đã thấy ai đến nhà đêm qua",
            curiosity_gap="Vì sao đồng hồ treo tường dừng đúng 2 giờ 15?",
            emotional_beat="Nhớ lại lời dặn cuối cùng của bà nội",
            mini_payoff="Xác nhận quy tắc đầu tiên trong sổ tay cũ",
            emotional_ending_state="Tỉnh táo và kiên định",
            has_cliffhanger=False,
        ),
    ]
    assert validate_emotion_plan(plans) == []


def test_emotion_plan_detects_empty_order_flat_and_loop() -> None:
    empty_findings = validate_emotion_plan([])
    assert len(empty_findings) == 1
    assert empty_findings[0].rule_id == "Q4-EMO-001"

    bad_plans = [
        ChapterEmotionPlan(
            chapter_ordinal=1,
            emotional_starting_state="Lo âu",
            emotional_objective="Tăng áp lực",
            conflict="Mất điện toàn khu",
            curiosity_gap="Tiếng gõ phát ra từ đâu?",
            emotional_beat="Nghe tiếng bước chân ngoài hành lang",
            mini_payoff="Chặn được cửa chính",
            emotional_ending_state="Lo âu",  # flat
        ),
        ChapterEmotionPlan(
            chapter_ordinal=1,  # duplicate ordinal + identical loop
            emotional_starting_state="Lo âu",
            emotional_objective="Tăng áp lực",
            conflict="Mất điện tiếp",
            curiosity_gap="Tiếng gõ lại vang lên?",
            emotional_beat="Nghe tiếng cửa rung",
            mini_payoff="Vẫn chặn cửa",
            emotional_ending_state="Lo âu",
        ),
    ]
    findings = validate_emotion_plan(bad_plans)
    rule_ids = {f.rule_id for f in findings}
    assert "Q4-EMO-002" in rule_ids
    assert "Q4-EMO-003" in rule_ids
    assert "Q4-EMO-004" in rule_ids
    assert all(f.severity in ("low", "medium") for f in findings)


# ---------------------------------------------------------------------------
# 3. Engagement Plan (Structural Engagement Assessment Only)
# ---------------------------------------------------------------------------


def test_engagement_plan_full_and_partial_assessment() -> None:
    full_plan = EngagementPlan(
        opening_hook="Bản kiểm kê khu nhà trọ ghi thừa đúng một cái tên đã mất tích.",
        narrative_promise="Truy tìm quy tắc sống sót trong khu tập thể cũ.",
        curiosity_hooks=["Ai ghi tên phòng 404?", "Vì sao gương hành lang bị che?"],
        conflict_progression=["Phát hiện tờ quy tắc", "Người hàng xóm phá luật", "Mắc kẹt tầng bốn"],
        meaningful_scenes=["Đọc tờ giấy dưới khe cửa", "Bữa cơm lặng lẽ với bà chủ nhà"],
        information_reveals=["Quy tắc giờ giới nghiêm", "Bí mật vụ cháy năm xưa"],
        payoffs=["Giải mã chữ ký trên sổ trực", "Thoát khỏi hành lang lặp"],
        chapter_transitions=["Tiếng chuông tầng dưới nối sang sáng hôm sau"],
        climax_setup="Đèn cầu thang tắt khi đồng hồ điểm nửa đêm.",
        ending_satisfaction="Trả lại di vật đúng chủ và khép vòng lặp của khu nhà.",
    )
    full_result = evaluate_engagement_plan(full_plan)
    assert full_result.assessment_type == "structural_engagement_assessment"
    assert "listener retention" in full_result.disclaimer.casefold()
    assert full_result.coverage_ratio == 1.0
    assert full_result.findings == []

    partial_plan = EngagementPlan(
        opening_hook="Một cuộc gọi lúc nửa đêm.",
        curiosity_hooks=["Người gọi là ai?"],
    )
    partial_result = evaluate_engagement_plan(partial_plan)
    assert partial_result.assessment_type == "structural_engagement_assessment"
    assert partial_result.coverage_ratio < 0.3
    rule_ids = {f.rule_id for f in partial_result.findings}
    assert "Q4-ENG-007" in rule_ids
    assert "Q4-ENG-011" in rule_ids
    assert all(f.severity in ("low", "medium") for f in partial_result.findings)


# ---------------------------------------------------------------------------
# 4. Vietnamese Prose & Dialogue Validators
# ---------------------------------------------------------------------------


def test_single_natural_occurrences_are_never_banned() -> None:
    """Frequency-based discipline: single occurrences must NEVER trigger false bans."""
    natural_text = (
        "Sáng hôm sau, Lan mở cửa sổ một cách cẩn thận để tránh đánh thức bà ngoại.\n\n"
        "Cô ấy đặt chiếc ấm đồng lên bếp, nhìn tờ giấy được viết bởi nét mực cũ.\n\n"
        "Lan cảm thấy lo lắng khi thấy mép giấy bị rách, nhưng vẫn hít sâu rồi bước ra sân.\n\n"
        "\"Bà dậy sớm thế ạ?\" Lan hỏi.\n\n"
        "\"Ừ, trời trở gió nên bà ngủ không say.\""
    )
    findings = validate_vietnamese_prose(natural_text, chapter_id=1)
    assert findings == []


def test_frequency_gated_translationese_emotions_transitions_and_repetition() -> None:
    noisy_text = (
        "Sáng hôm sau, cô ấy bước ra cửa một cách chậm rãi. "
        "Cô ấy cảm thấy buồn bã khi nhìn lá thư bị xé bởi gió đêm. "
        "Cô ấy nhặt mảnh giấy dưới bậc thềm gỗ cũ.\n\n"
        "Ngày hôm sau, cô ấy quay lại sân một cách vội vã. "
        "Cô ấy cảm thấy sợ hãi vì chiếc đèn bị tắt bởi ai đó. "
        "Cô ấy nhặt mảnh giấy dưới bậc thềm gỗ cũ.\n\n"
        "Một lúc sau, cô ấy đóng cổng một cách lạnh lùng. "
        "Cô ấy cảm thấy tuyệt vọng khi cánh cửa bị khóa bởi người lạ. "
        "Cô ấy nhặt mảnh giấy dưới bậc thềm gỗ cũ.\n\n"
        "Cô ấy đứng lặng hồi lâu ngoài hiên nhà."
    )
    findings = validate_vietnamese_prose(noisy_text, chapter_id=2)
    rule_ids = {f.rule_id for f in findings}
    assert "Q4-PROSE-TRANSLATIONESE" in rule_ids
    assert "Q4-PROSE-TELL-EMOTION" in rule_ids
    assert "Q4-PROSE-FORMULAIC-TRANS" in rule_ids
    assert "Q4-PROSE-REPETITION" in rule_ids
    # Style issues MUST stay low/medium, never high/critical
    assert all(f.severity in ("low", "medium") for f in findings)


def test_ai_boilerplate_markdown_and_technical_notes_are_high_severity() -> None:
    contaminated_samples = [
        "### Mở đầu chương\nMưa rơi ngoài hiên.",
        "Lan nhìn thấy **manh mối quan trọng** trên bàn.",
        "Chương 1: Bóng tối\nCửa kho đóng sầm lại.",
        "Tiếng bước chân dừng lại [Ghi chú: thêm hiệu ứng tiếng mưa].",
        "Dưới đây là đoạn văn đã được chỉnh sửa theo yêu cầu của bạn.",
        "As an AI language model, I cannot generate violent scenes.",
    ]
    for sample in contaminated_samples:
        findings = validate_vietnamese_prose(sample, chapter_id=3)
        contam = [f for f in findings if f.rule_id == "Q4-PROSE-CONTAMINATION"]
        assert contam, f"Expected contamination finding for: {sample}"
        assert all(f.severity == "high" for f in contam)
        assert all(f.severity != "critical" for f in contam)


def test_mixed_language_leakage_respects_allowed_terms() -> None:
    leaked_text = "Minh bước vào phòng, however anh lại suddenly dừng chân vì quá bất ngờ."
    findings = validate_vietnamese_prose(leaked_text, chapter_id=1)
    assert any(f.rule_id == "Q4-PROSE-MIXED-LANG" for f in findings)

    allowed_text = "Minh kiểm tra email công ty và xem lại camera hành lang trước khi rời đi."
    assert validate_vietnamese_prose(allowed_text, chapter_id=1) == []

    custom_allowed_text = "Bảng thông báo hiện rõ từ khóa System cùng cấp độ kỹ năng."
    assert (
        validate_vietnamese_prose(
            custom_allowed_text,
            chapter_id=1,
            allowed_terms={"System"},
        )
        == []
    )


def test_pronoun_consistency_and_dialogue_quality() -> None:
    pronoun_map = {("Lan", "Bà Hoa"): ("cháu", "bà")}

    consistent_text = (
        "Lan ngồi xuống cạnh Bà Hoa, khẽ đặt chén trà nóng lên bàn.\n\n"
        "Lan nói: \"Cháu mới pha trà gừng, bà uống cho ấm bụng nhé.\""
    )
    assert validate_dialogue(consistent_text, chapter_id=1, pronoun_map=pronoun_map) == []

    inconsistent_text = (
        "Lan ngồi xuống cạnh Bà Hoa, khẽ đặt chén trà nóng lên bàn.\n\n"
        "Lan nói: \"Tôi đã dặn cô đừng ra ngoài lúc trời tối rồi mà.\""
    )
    inconsistent_findings = validate_dialogue(
        inconsistent_text,
        chapter_id=1,
        pronoun_map=[
            PronounPairRule(
                speaker="Lan",
                listener="Bà Hoa",
                expected_self=["cháu"],
                expected_other=["bà"],
            )
        ],
    )
    assert any(f.rule_id == "Q4-PROSE-PRONOUN" for f in inconsistent_findings)
    assert all(f.severity in ("low", "medium") for f in inconsistent_findings)

    overtagged_dialogue = (
        "\"Cửa khóa rồi.\" Anh nói.\n\n"
        "\"Ta tìm lối khác.\" Cô đáp.\n\n"
        "\"Không kịp đâu.\" Anh nói.\n\n"
        "\"Thử đi đã.\" Cô đáp.\n\n"
        "\"Nghe tôi một lần.\" Anh nói."
    )
    tag_findings = validate_dialogue(overtagged_dialogue, chapter_id=2)
    assert any(f.rule_id == "Q4-DIAL-TAG-OVERUSE" for f in tag_findings)

    crammed_dialogue = "\"Đi ngay đi.\" \"Chờ đã.\" \"Không còn thời gian nữa.\""
    crammed_findings = validate_dialogue(crammed_dialogue, chapter_id=2)
    assert any(f.rule_id == "Q4-DIAL-MULTI-TURN" for f in crammed_findings)


# ---------------------------------------------------------------------------
# 5. Scene Quality Validator (Slow Emotional Breather Preservation)
# ---------------------------------------------------------------------------


def test_slow_emotional_breather_scene_is_preserved() -> None:
    breather = SceneSpec(
        scene_id="ch2-s2-breather",
        chapter_ordinal=2,
        scene_purpose="Cho nhân vật lắng lại sau biến cố và đối diện nỗi ân hận với gia đình",
        character_goal="",
        obstacle="",
        meaningful_change="Chấp nhận buông bỏ mặc cảm cũ để bảo vệ người ở lại",
        exit_condition="",
        is_emotional_breather=True,
    )
    assert validate_scene_quality([breather]) == []

    empty_breather = SceneSpec(
        scene_id="ch2-s3-empty",
        chapter_ordinal=2,
        scene_purpose="",
        meaningful_change="",
        is_emotional_breather=True,
    )
    breather_findings = validate_scene_quality([empty_breather])
    assert len(breather_findings) == 1
    assert breather_findings[0].rule_id == "Q4-SCENE-BREATHER-EMPTY"
    assert breather_findings[0].severity == "low"


def test_regular_scene_validation() -> None:
    good_scene = SceneSpec(
        scene_id="ch1-s1",
        chapter_ordinal=1,
        scene_purpose="Mở xung đột chính bằng manh mối bất thường",
        character_goal="Kiểm tra căn phòng khóa kín cuối hành lang",
        obstacle="Ổ khóa rỉ sét và tiếng bước chân đang tiến gần",
        meaningful_change="Phát hiện tờ quy tắc viết bằng chính chữ tay mình",
        exit_condition="Đèn hành lang vụt tắt buộc nhân vật rút lui",
    )
    assert validate_scene_quality([good_scene]) == []

    weak_scene = SceneSpec(
        scene_id="ch1-s2",
        chapter_ordinal=1,
        scene_purpose="",
        character_goal="",
        obstacle="",
        meaningful_change="",
        exit_condition="",
    )
    findings = validate_scene_quality([weak_scene])
    rule_ids = {f.rule_id for f in findings}
    assert rule_ids == {
        "Q4-SCENE-PURPOSE",
        "Q4-SCENE-CHANGE",
        "Q4-SCENE-GOAL",
        "Q4-SCENE-OBSTACLE",
        "Q4-SCENE-EXIT",
    }
    assert all(f.severity in ("low", "medium") for f in findings)


# ---------------------------------------------------------------------------
# 6. Shared Writing Style Fragment (Cross-Model Determinism)
# ---------------------------------------------------------------------------


def test_writing_style_fragment_reuses_codex_style_and_is_cross_model_identical() -> None:
    emo = ChapterEmotionPlan(
        chapter_ordinal=1,
        emotional_starting_state="Bình thản",
        emotional_objective="Gieo nghi ngờ âm ỉ",
        conflict="Nhật ký trực đêm xuất hiện dòng chữ lạ",
        curiosity_gap="Ai trực ca đêm qua?",
        emotional_beat="Nhận ra camera bị xóa đúng 10 phút",
        mini_payoff="Giữ được bản sao giấy",
        emotional_ending_state="Bất an kìm nén",
    )
    kwargs = dict(
        genre="Linh dị/quy tắc",
        tropes=["Thay đổi số phận"],
        pov="Ngôi thứ nhất (tôi)",
        character_names=["Minh", "Ông Tư"],
        pronoun_pairs=["Minh - Ông Tư: cháu / ông"],
        emotion_plan=emo,
    )
    frag_gpt = build_writing_style_fragment(**kwargs, provider="gpt")
    frag_gemini = build_writing_style_fragment(**kwargs, provider="gemini")
    frag_local = build_writing_style_fragment(**kwargs, provider="local")

    assert frag_gpt == frag_gemini == frag_local
    assert CODEX_WRITING_STYLE.strip() in frag_gpt
    assert "Ngôi thứ nhất (tôi)" in frag_gpt
    assert "Minh, Ông Tư" in frag_gpt
    assert "Minh - Ông Tư: cháu / ông" in frag_gpt
    assert "Bất an kìm nén" in frag_gpt

    with pytest.raises(ValueError):
        build_writing_style_fragment("Linh dị/quy tắc", provider="unknown")  # type: ignore[arg-type]


def test_overlong_dialogue_monologue_and_codex_finding_adapter() -> None:
    long_speech = " ".join(["chúng tôi phải giữ kín bí mật căn kho cũ này trước khi triều dâng"] * 8)
    text = f'Minh nói: "{long_speech}."'
    findings = validate_dialogue(text, chapter_id=4)
    expo = [f for f in findings if f.rule_id == "Q4-DIAL-EXPO"]
    assert len(expo) == 1
    assert expo[0].severity == "low"
    codex_dict = expo[0].to_codex_finding_dict()
    assert codex_dict["chapter_id"] == 4
    assert codex_dict["severity"] == "low"
    assert codex_dict["type"] == "audio_prose"


def test_unaccented_vietnamese_not_flagged_as_mixed_language() -> None:
    text = "Lan an com xong roi ra san, co ba dang ngoi ben ban tra cu."
    findings = validate_vietnamese_prose(text, chapter_id=1)
    assert not any(f.rule_id == "Q4-PROSE-MIXED-LANG" for f in findings)

