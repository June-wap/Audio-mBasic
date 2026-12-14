"""Comprehensive offline/MOCK tests for Q3 Structured Memory & Narrative Consistency."""

from __future__ import annotations

import json
import pytest
from pydantic import ValidationError

from backend.app.story.quality_ext.contracts import build_story_writing_contract
from backend.app.story.quality_ext.structured_memory import (
    ACTIVE_GROUPS_BY_GENRE,
    ChapterSummaryRecord,
    CharacterStateRecord,
    DynamicStoryStateExt,
    ForeshadowingClue,
    ForeshadowingLedger,
    ForeshadowingUpdate,
    ImmutableBibleView,
    InventoryChange,
    KnowledgeEntry,
    KnowledgeUsage,
    LocationMove,
    PendingStateDelta,
    PlotThreadRecord,
    PlotThreadUpdate,
    PowerProgressRecord,
    PowerUpdate,
    TimelineEvent,
    build_chapter_context,
    commit_delta,
    create_handoff_envelope,
    detect_knowledge_leakage,
    find_affected_chapters,
    resolve_active_memory_groups,
    resume_from_checkpoint,
    serialize_checkpoint,
    validate_state_transition,
    verify_handoff_integrity,
)
from backend.app.story.schemas import Bible, Character, Context, Fixed, Plan, State


def _make_sample_bible(*, extra_rules: list[str] | None = None) -> Bible:
    rules = [
        "Không thể dịch chuyển giữa các vùng nếu không có phù truyền tống.",
        "Mọi bí mật chỉ được biết khi có nguồn chứng kiến hoặc tài liệu.",
        "Chuông đồng kêu ba tiếng báo hiệu quy tắc đêm có hiệu lực.",
    ]
    if extra_rules:
        rules.extend(extra_rules)
    fixed = Fixed(
        characters=[
            Character(id="c_linh", name="Linh", goal="Tìm sự thật về căn phòng khóa", motive="Cứu em trai"),
            Character(id="c_minh", name="Minh", goal="Che giấu cuốn sổ nợ", motive="Bảo vệ gia tộc"),
            Character(id="c_hoa", name="Hoa", goal="Rời khỏi khu tập thể", motive="Sống sót"),
            Character(id="c_son", name="Sơn", goal="Canh cổng khu trọ", motive="Giữ lời thề"),
        ],
        world_rules=rules,
        setting="Khu tập thể cũ ven sông",
        pov="Ngôi thứ ba giới hạn",
        timeline_constraints="Diễn biến liên tục trong 3 đêm",
    )
    initial_state = State(
        character_states={
            "c_linh": "khỏe mạnh",
            "c_minh": "cảnh giác",
            "c_hoa": "hoang mang",
            "c_son": "trực cổng",
        },
        relationships={"c_linh->c_minh": "nghi ngờ", "c_hoa->c_son": "quen biết"},
        known_facts=["fact_curfew"],
        resources=["c_linh:den_pinx1"],
        open_threads=["Bí mật căn phòng 404"],
        timeline=[],
        revealed=[],
        summary="Khởi đầu tại khu tập thể cũ.",
        world_rules=rules,
    )
    return Bible(fixed=fixed, initial_state=initial_state, planned_reveals=["clue_key_404"])


def _make_plan(ordinal: int = 2, characters: list[str] | None = None) -> Plan:
    return Plan(
        ordinal=ordinal,
        target_units=1000,
        goal="Linh đối chất Minh về chiếc chìa khóa phòng 404 trước khi chuông đồng vang lên.",
        events=["Linh kiểm tra hành lang tầng 4", "Minh lộ sơ hở về cuốn sổ nợ"],
        characters=characters if characters is not None else ["c_linh", "c_minh"],
        required_facts=["fact_key_location"],
        thread_updates=["thread_1"],
        transition="Chuông đồng bất ngờ điểm tiếng thứ nhất.",
    )


# ---------------------------------------------------------------------------
# 1. Four-Layer Memory Separation
# ---------------------------------------------------------------------------


def test_immutable_bible_view_hash_and_immutability():
    bible = _make_sample_bible()
    view = ImmutableBibleView.from_bible(bible)
    assert len(view.integrity_hash) == 64
    assert view.verify_integrity() is True
    assert view.verify_against(bible) is True

    # Frozen model rejects mutation
    with pytest.raises(ValidationError):
        view.integrity_hash = "0" * 64  # type: ignore[misc]

    # Modified bible fails hash comparison
    altered = bible.model_copy(deep=True)
    altered.planned_reveals.append("unauthorized_reveal")
    assert view.verify_against(altered) is False


def test_pending_delta_never_commits_when_unapproved_and_is_idempotent():
    bible = _make_sample_bible()
    state = DynamicStoryStateExt.from_codex_state(bible.initial_state, genres=["Mạt thế"], tropes=["Tích trữ"])
    state.inventory["c_linh"] = {"nuoc": 2}

    delta = PendingStateDelta(
        delta_id="delta-ch1-v1",
        chapter_ordinal=1,
        summary_record=ChapterSummaryRecord(
            chapter_ordinal=1,
            summary="Linh tìm thấy thêm chai nước ở hành lang.",
            characters_present=["c_linh"],
            facts_introduced=["fact_water_cache"],
        ),
        inventory_changes=[InventoryChange(owner_id="c_linh", item_name="nuoc", delta_qty=3)],
        timeline_additions=[
            TimelineEvent(event_id="ev1", chapter=1, timestamp_order=1, label="Tìm kho nước", participants=["c_linh"])
        ],
    )

    # Blocked / unapproved chapter MUST NOT commit
    rejected = commit_delta(state, delta, chapter_approved=False)
    assert rejected.committed is False
    assert rejected.reason == "chapter_not_approved"
    assert rejected.state.state_version == 0
    assert rejected.state.last_committed_chapter == 0
    assert rejected.state.inventory["c_linh"]["nuoc"] == 2

    # Approved chapter commits atomically (original state remains untouched)
    committed = commit_delta(state, delta, chapter_approved=True)
    assert committed.committed is True
    assert committed.skipped_duplicate is False
    assert state.state_version == 0  # original untouched
    assert committed.state.state_version == 1
    assert committed.state.last_committed_chapter == 1
    assert committed.state.inventory["c_linh"]["nuoc"] == 5
    assert "delta-ch1-v1" in committed.state.committed_delta_ids

    # Re-committing same delta_id is idempotent (no double inventory addition)
    duplicate = commit_delta(committed.state, delta, chapter_approved=True)
    assert duplicate.committed is False
    assert duplicate.skipped_duplicate is True
    assert duplicate.reason == "duplicate_delta_id"
    assert duplicate.state.state_version == 1
    assert duplicate.state.inventory["c_linh"]["nuoc"] == 5


def test_commit_delta_atomicity_on_error():
    bible = _make_sample_bible()
    state = DynamicStoryStateExt.from_codex_state(bible.initial_state, genres=["Mạt thế"])
    state.inventory["c_linh"] = {"nuoc": 1}

    bad_delta = PendingStateDelta(
        delta_id="delta-bad-inv",
        chapter_ordinal=1,
        relationship_updates={"c_linh->c_minh": "đồng minh"},
        inventory_changes=[InventoryChange(owner_id="c_linh", item_name="nuoc", delta_qty=-5)],
    )
    with pytest.raises(ValueError, match="Inventory underflow"):
        commit_delta(state, bad_delta, chapter_approved=True)

    # Original state was NOT partially mutated
    assert state.state_version == 0
    assert state.relationships["c_linh->c_minh"] == "nghi ngờ"
    assert state.inventory["c_linh"]["nuoc"] == 1


def test_find_affected_chapters_transitive_and_selective():
    history = [
        ChapterSummaryRecord(
            chapter_ordinal=1,
            summary="Ch1",
            characters_present=["c_linh"],
            facts_introduced=["fact_key"],
            threads_opened=["t_404"],
        ),
        ChapterSummaryRecord(
            chapter_ordinal=2,
            summary="Ch2 unrelated subplot",
            characters_present=["c_hoa", "c_son"],
            facts_introduced=["fact_gate"],
            threads_opened=["t_gate"],
        ),
        ChapterSummaryRecord(
            chapter_ordinal=3,
            summary="Ch3 uses fact_key from Ch1",
            characters_present=["c_minh"],
            facts_used=["fact_key"],
            facts_introduced=["fact_ledger"],
        ),
        ChapterSummaryRecord(
            chapter_ordinal=4,
            summary="Ch4 transitively depends on Ch3's fact_ledger",
            characters_present=["c_son"],
            facts_used=["fact_ledger"],
        ),
    ]
    affected = find_affected_chapters(history, rewritten_chapter=1)
    assert affected == [3, 4]
    assert 2 not in affected

    # Unknown rewritten chapter conservatively invalidates all downstream chapters
    assert find_affected_chapters(history, rewritten_chapter=0) == [1, 2, 3, 4]


# ---------------------------------------------------------------------------
# 2. Genre-Activated Structured Memory Groups
# ---------------------------------------------------------------------------


def test_genre_activated_memory_groups():
    assert "power_progression" in ACTIVE_GROUPS_BY_GENRE["Tu tiên"]
    assert "power_progression" in ACTIVE_GROUPS_BY_GENRE["Hệ thống"]
    assert "power_progression" not in ACTIVE_GROUPS_BY_GENRE["Ngôn tình"]
    assert "power_progression" not in ACTIVE_GROUPS_BY_GENRE["Đô thị"]

    assert "inventory" in ACTIVE_GROUPS_BY_GENRE["Mạt thế"]
    assert "inventory" in ACTIVE_GROUPS_BY_GENRE["Tích trữ"]
    assert "inventory" not in ACTIVE_GROUPS_BY_GENRE["Ngôn tình"]
    assert "inventory" not in ACTIVE_GROUPS_BY_GENRE["Linh dị/quy tắc"]

    linh_di = set(ACTIVE_GROUPS_BY_GENRE["Linh dị/quy tắc"])
    assert {"knowledge_state", "foreshadowing", "location", "plot_threads", "timeline"} <= linh_di

    # Trope activation merges cleanly
    groups = resolve_active_memory_groups(["Đô thị"], ["Tích trữ", "Đọc tâm"])
    assert "inventory" in groups
    assert "knowledge_state" in groups
    assert "power_progression" not in groups


# ---------------------------------------------------------------------------
# 3. Knowledge State & Leakage Detection
# ---------------------------------------------------------------------------


def test_detect_knowledge_leakage_cases():
    entries = [
        KnowledgeEntry(
            character_id="c_linh",
            fact_id="fact_safe_code",
            learned_chapter=3,
            source="Đọc nhật ký của em trai ở chương 3",
            disclosure_status="known",
        ),
        KnowledgeEntry(
            character_id="c_minh",
            fact_id="fact_fake_alibi",
            learned_chapter=1,
            source="Nghe tin đồn sai",
            disclosure_status="misled",
        ),
        KnowledgeEntry(
            character_id="c_hoa",
            fact_id="fact_unsourced",
            learned_chapter=1,
            source="   ",
            disclosure_status="known",
        ),
    ]

    # Valid usage at chapter 3 -> 0 findings
    ok_findings = detect_knowledge_leakage(
        entries,
        [KnowledgeUsage(character_id="c_linh", fact_id="fact_safe_code", chapter=3, action_type="act_on")],
    )
    assert ok_findings == []

    # Premature usage (chapter 2 < learned_chapter 3), misled usage, unsourced usage, unknown fact
    bad_usages = [
        KnowledgeUsage(character_id="c_linh", fact_id="fact_safe_code", chapter=2, action_type="reveal"),
        KnowledgeUsage(character_id="c_minh", fact_id="fact_fake_alibi", chapter=2, action_type="act_on"),
        KnowledgeUsage(character_id="c_hoa", fact_id="fact_unsourced", chapter=2, action_type="act_on"),
        KnowledgeUsage(character_id="c_son", fact_id="fact_secret_room", chapter=2, action_type="reveal"),
    ]
    findings = detect_knowledge_leakage(entries, bad_usages)
    assert len(findings) == 4
    assert all(f.rule_id == "Q3_KNOWLEDGE_LEAK" for f in findings)
    assert findings[0].severity == "critical"  # premature
    assert findings[1].severity == "high"      # misled
    assert findings[2].severity == "high"      # unsourced
    assert findings[3].severity == "critical"  # missing entry

    # Public fact is ignored
    pub = detect_knowledge_leakage(
        entries,
        [KnowledgeUsage(character_id="c_son", fact_id="fact_public", chapter=1)],
        public_facts={"fact_public"},
    )
    assert pub == []


# ---------------------------------------------------------------------------
# 4. Foreshadowing Ledger & Intentional Open Endings
# ---------------------------------------------------------------------------


def test_foreshadowing_ledger_intentional_open_and_non_mandatory():
    ledger = ForeshadowingLedger()
    ledger.register(
        ForeshadowingClue(
            clue_id="clue_main_murder",
            description="Vết cào trên khung cửa 404",
            setup_chapter=1,
            related_plot_thread="thread_1",
            characters_aware=["c_linh"],
            resolution_status="developed",
            mandatory=True,
        )
    )
    ledger.register(
        ForeshadowingClue(
            clue_id="clue_open_sequel",
            description="Tiếng bước chân tầng thượng vào đêm mưa",
            setup_chapter=2,
            resolution_status="intentional_open",
            mandatory=True,
        )
    )
    ledger.register(
        ForeshadowingClue(
            clue_id="clue_minor_detail",
            description="Màu áo khoác cũ của ông bảo vệ",
            setup_chapter=1,
            resolution_status="setup",
            mandatory=False,
        )
    )

    # At ending: ONLY unresolved mandatory clue_main_murder is flagged;
    # intentional_open and non-mandatory minor detail are NOT flagged.
    findings = ledger.validate_at_ending(final_chapter=6)
    assert len(findings) == 1
    assert findings[0].finding_id == "Q3-CLUE-clue_main_murder"

    # Pay off mandatory clue -> 0 findings
    ledger.update_status("clue_main_murder", resolution_status="paid_off", chapter=6, evidence="Linh mở được cửa")
    assert ledger.validate_at_ending(final_chapter=6) == []

    # Invalid payoff_chapter < setup_chapter rejected
    with pytest.raises(ValidationError):
        ForeshadowingClue(clue_id="bad", description="bad", setup_chapter=4, payoff_chapter=2)


# ---------------------------------------------------------------------------
# 5. Deterministic State Transition Validator
# ---------------------------------------------------------------------------


def test_validate_state_transition_detects_all_contradiction_classes():
    bible = _make_sample_bible()
    bible_view = ImmutableBibleView.from_bible(bible)
    state = DynamicStoryStateExt.from_codex_state(
        bible.initial_state,
        genres=["Tu tiên", "Mạt thế", "Linh dị/quy tắc"],
        power_tiers_order=["Luyện Khí", "Trúc Cơ", "Kim Đan", "Nguyên Anh"],
        location_graph={"San_Truoc": ["Hanh_Lang"], "Hanh_Lang": ["San_Truoc", "Phong_404"]},
    )
    state.last_committed_chapter = 2
    state.timeline_events.append(
        TimelineEvent(event_id="ev_ch2", chapter=2, timestamp_order=10, label="Đêm thứ nhất")
    )
    state.character_records["c_hoa"].vital_status = "dead"
    state.inventory["c_linh"] = {"thuoc": 1}
    state.locations["c_linh"] = "San_Truoc"
    state.power_progression["c_linh"] = PowerProgressRecord(
        character_id="c_linh", tier="Luyện Khí", rank_index=0
    )
    state.foreshadowing.register(
        ForeshadowingClue(
            clue_id="clue_mandatory",
            description="Bí mật chuông đồng",
            setup_chapter=1,
            mandatory=True,
            resolution_status="setup",
        )
    )

    bad_delta = PendingStateDelta(
        delta_id="delta-ch4-bad",
        chapter_ordinal=4,  # timeline skip (expected 3)
        timeline_additions=[
            TimelineEvent(
                event_id="ev_bad_ts",
                chapter=4,
                timestamp_order=5,  # regressed timestamp
                label="Quay ngược vô lý",
                participants=["c_hoa"],  # dead character acting
            )
        ],
        knowledge_usages=[
            KnowledgeUsage(character_id="c_linh", fact_id="fact_unlearned", chapter=4, action_type="reveal")
        ],
        inventory_changes=[
            InventoryChange(owner_id="c_linh", item_name="thuoc", delta_qty=-3)  # negative qty
        ],
        location_moves=[
            LocationMove(
                character_id="c_linh",
                from_location="San_Truoc",
                to_location="Phong_404",  # unreachable directly from San_Truoc
                via_teleport_or_rule=False,
                travel_explained=True,
            )
        ],
        power_updates=[
            PowerUpdate(
                character_id="c_linh",
                new_tier="Kim Đan",
                new_rank_index=2,  # skipped Trúc Cơ without milestone
                milestone_evidence="",
            )
        ],
    )

    findings = validate_state_transition(
        bible_view,
        state,
        bad_delta,
        is_final_chapter=True,
    )
    rule_ids = {f.rule_id for f in findings}
    assert "Q3_TIMELINE_ORDER" in rule_ids
    assert "Q3_CHARACTER_STATE" in rule_ids
    assert "Q3_KNOWLEDGE_LEAK" in rule_ids
    assert "Q3_INVENTORY_INCONSISTENCY" in rule_ids
    assert "Q3_LOCATION_JUMP" in rule_ids
    assert "Q3_POWER_JUMP" in rule_ids
    assert "Q3_UNRESOLVED_MANDATORY_THREAD" in rule_ids
    assert "Q3_UNRESOLVED_MANDATORY_CLUE" in rule_ids
    assert all(f.verification_status == "CONFIRMED" for f in findings)
    assert all(f.source_layer == "deterministic" for f in findings)


def test_validate_state_transition_allows_valid_resurrection_teleport_and_milestone():
    bible = _make_sample_bible(extra_rules=["Nhân vật có thể hồi sinh bằng nghi lễ chuông đồng."])
    bible_view = ImmutableBibleView.from_bible(bible)
    state = DynamicStoryStateExt.from_codex_state(
        bible.initial_state,
        genres=["Tu tiên"],
        location_graph={"San_Truoc": ["Hanh_Lang"]},
    )
    state.last_committed_chapter = 1
    state.character_records["c_hoa"].vital_status = "dead"
    state.locations["c_linh"] = "San_Truoc"
    state.power_progression["c_linh"] = PowerProgressRecord(
        character_id="c_linh", tier="Luyện Khí", rank_index=0
    )

    valid_delta = PendingStateDelta(
        delta_id="delta-ch2-ok",
        chapter_ordinal=2,
        character_updates={
            "c_hoa": CharacterStateRecord(character_id="c_hoa", vital_status="alive", status_note="được hồi sinh")
        },
        location_moves=[
            LocationMove(
                character_id="c_linh",
                from_location="San_Truoc",
                to_location="Phong_404",
                via_teleport_or_rule=True,
            )
        ],
        power_updates=[
            PowerUpdate(
                character_id="c_linh",
                new_tier="Kim Đan",
                new_rank_index=2,
                milestone_evidence="Hấp thụ nội đan cổ ở bí cảnh chương 2",
            )
        ],
        plot_thread_updates=[PlotThreadUpdate(thread_id="thread_1", status="intentional_open")],
    )

    findings = validate_state_transition(bible_view, state, valid_delta, is_final_chapter=True)
    assert findings == []


# ---------------------------------------------------------------------------
# 6. Token-Budgeted Chapter Context Builder
# ---------------------------------------------------------------------------


def test_build_chapter_context_filters_relevant_slice_and_codex_compat():
    bible = _make_sample_bible()
    bible_view = ImmutableBibleView.from_bible(bible)
    state = DynamicStoryStateExt.from_codex_state(bible.initial_state, genres=["Linh dị/quy tắc"])
    state.knowledge_entries.extend(
        [
            KnowledgeEntry(
                character_id="c_linh",
                fact_id="fact_key_location",
                learned_chapter=1,
                source="Tìm thấy sơ đồ",
                disclosure_status="known",
            ),
            KnowledgeEntry(
                character_id="c_son",
                fact_id="fact_irrelevant_gate_code",
                learned_chapter=1,
                source="Sổ trực",
                disclosure_status="known",
            ),
        ]
    )
    state.plot_threads["t_unrelated"] = PlotThreadRecord(
        thread_id="t_unrelated",
        title="Sửa mái nhà kho",
        status="open",
        mandatory=False,
        opened_chapter=1,
        involved_characters=["c_son"],
    )
    state.foreshadowing.register(
        ForeshadowingClue(
            clue_id="clue_404",
            description="Vết xước trên ổ khóa 404",
            setup_chapter=1,
            related_plot_thread="thread_1",
            characters_aware=["c_linh"],
            mandatory=True,
        )
    )
    state.foreshadowing.register(
        ForeshadowingClue(
            clue_id="clue_son_only",
            description="Chiếc còi rỉ của Sơn",
            setup_chapter=1,
            related_plot_thread="t_unrelated",
            characters_aware=["c_son"],
            mandatory=False,
        )
    )

    plan = _make_plan(ordinal=2, characters=["c_linh"])
    packet = build_chapter_context(
        bible_view,
        state,
        plan,
        previous_summary="Chương 1 Linh phát hiện sơ đồ tầng 4.",
        token_budget=1800,
        previous_tail="Cánh cửa khẽ kẽo kẹt trong bóng tối.",
    )

    # Selective slicing: ONLY c_linh, NOT c_son / c_hoa; excludes unrelated thread/clue/fact
    assert [c.id for c in packet.relevant_characters] == ["c_linh"]
    assert "fact_key_location" in packet.relevant_facts
    assert "fact_irrelevant_gate_code" not in packet.relevant_facts
    assert all(t.thread_id != "t_unrelated" for t in packet.open_plot_threads)
    assert [c.clue_id for c in packet.active_foreshadowing] == ["clue_404"]
    assert "power_progression" not in packet.relevant_state_slice
    assert packet.estimated_tokens <= 1800

    # Codex schemas.Context compatibility (even with 1 relevant character, pads Fixed.characters to >= 2)
    codex_dict = packet.to_codex_context_dict(bible_view)
    validated_ctx = Context.model_validate(codex_dict)
    assert validated_ctx.chapter_outline.ordinal == 2
    assert len(validated_ctx.fixed_bible.characters) >= 2


def test_build_chapter_context_trims_under_tight_budget():
    bible = _make_sample_bible()
    bible_view = ImmutableBibleView.from_bible(bible)
    state = DynamicStoryStateExt.from_codex_state(bible.initial_state, genres=["Linh dị/quy tắc"])
    plan = _make_plan(ordinal=2, characters=["c_linh", "c_minh"])

    packet = build_chapter_context(
        bible_view,
        state,
        plan,
        previous_summary="Tóm tắt rất dài " * 80,
        token_budget=250,
        previous_tail="Đoạn cuối chương trước " * 40,
    )
    assert packet.budget_trimmed is True
    assert len(packet.previous_summary) <= 200


# ---------------------------------------------------------------------------
# 7. Cross-Model Contract Preservation & Checkpoint Resume (MOCK)
# ---------------------------------------------------------------------------


def test_cross_model_handoff_gemini_to_local_and_local_to_gemini_mock():
    contract = build_story_writing_contract(
        story_id="story-q3-handoff-01",
        genres=["Tu tiên"],
        tropes=["Tích trữ"],
        duration=30,
        execution_mode="MOCK",
    )
    bible = _make_sample_bible()
    bible_view = ImmutableBibleView.from_bible(bible)
    state = DynamicStoryStateExt.from_codex_state(
        bible.initial_state,
        genres=["Tu tiên"],
        tropes=["Tích trữ"],
        power_tiers_order=["Luyện Khí", "Trúc Cơ", "Kim Đan"],
    )
    # Commit chapter 1 delta with rich structured memory
    delta1 = PendingStateDelta(
        delta_id="delta-ch1-handoff",
        chapter_ordinal=1,
        summary_record=ChapterSummaryRecord(
            chapter_ordinal=1,
            summary="Linh đột phá Trúc Cơ và tích trữ đan dược.",
            characters_present=["c_linh"],
            facts_introduced=["fact_herb_valley"],
        ),
        knowledge_additions=[
            KnowledgeEntry(
                character_id="c_linh",
                fact_id="fact_herb_valley",
                learned_chapter=1,
                source="Bản đồ cổ",
                disclosure_status="known",
            )
        ],
        inventory_changes=[InventoryChange(owner_id="c_linh", item_name="linh_dan", delta_qty=10)],
        power_updates=[
            PowerUpdate(
                character_id="c_linh",
                new_tier="Trúc Cơ",
                new_rank_index=1,
                milestone_evidence="Bế quan bảy ngày",
            )
        ],
        foreshadowing_updates=[
            ForeshadowingUpdate(
                clue_id="clue_ancient_seal",
                description="Ấn ký trên vách đá",
                resolution_status="setup",
                mandatory=True,
                characters_aware=["c_linh"],
            )
        ],
    )
    state = commit_delta(state, delta1, chapter_approved=True).state

    # Step A: Gemini -> Local handoff via serialized checkpoint
    env_g2l = create_handoff_envelope(
        contract,
        bible_view,
        state,
        source_provider="gemini_account_mock",
        target_provider="local_ollama_mock",
    )
    checkpoint_json = serialize_checkpoint(env_g2l)
    resumed_env, resumed_bible, resumed_state = resume_from_checkpoint(
        checkpoint_json,
        expected_contract_hash=contract.snapshot_hash(),
        expected_bible_hash=bible_view.integrity_hash,
    )
    report_g2l = verify_handoff_integrity(env_g2l, resumed_env)
    assert report_g2l["passed"] is True
    assert resumed_bible.verify_integrity() is True
    assert resumed_state.inventory["c_linh"]["linh_dan"] == 10
    assert resumed_state.power_progression["c_linh"].tier == "Trúc Cơ"

    # Step B: Local executes chapter 2 and hands back Local -> Gemini
    delta2 = PendingStateDelta(
        delta_id="delta-ch2-handoff",
        chapter_ordinal=2,
        inventory_changes=[InventoryChange(owner_id="c_linh", item_name="linh_dan", delta_qty=-2)],
        foreshadowing_updates=[
            ForeshadowingUpdate(
                clue_id="clue_ancient_seal",
                resolution_status="developed",
                evidence="Ấn ký phát sáng",
            )
        ],
    )
    resumed_state = commit_delta(resumed_state, delta2, chapter_approved=True).state

    env_l2g = create_handoff_envelope(
        contract,
        resumed_bible,
        resumed_state,
        source_provider="local_ollama_mock",
        target_provider="gemini_account_mock",
    )
    checkpoint_json_2 = serialize_checkpoint(env_l2g)
    final_env, final_bible, final_state = resume_from_checkpoint(
        checkpoint_json_2,
        expected_contract_hash=contract.snapshot_hash(),
        expected_bible_hash=bible_view.integrity_hash,
    )
    report_l2g = verify_handoff_integrity(env_l2g, final_env)
    assert report_l2g["passed"] is True
    assert final_state.state_version == 2
    assert final_state.inventory["c_linh"]["linh_dan"] == 8
    assert final_state.foreshadowing.clues["clue_ancient_seal"].resolution_status == "developed"
    assert final_env.contract_snapshot_hash == contract.snapshot_hash()
    assert final_env.rule_pack_versions == contract.rule_pack_versions

    # Tampering detection on checkpoint resume
    tampered = json.loads(checkpoint_json_2)
    tampered["bible"]["planned_reveals"].append("injected_tamper")
    with pytest.raises(ValueError, match="Bible integrity hash mismatch"):
        resume_from_checkpoint(json.dumps(tampered, ensure_ascii=False))

    with pytest.raises(ValueError, match="Contract snapshot hash drift"):
        resume_from_checkpoint(checkpoint_json_2, expected_contract_hash="f" * 64)
