"""MOCK unit & regression tests for Wave Semantic Verification (Tasks A, B, C, D, E)."""
from types import SimpleNamespace as NS

import pytest

from backend.app.story import evidence, gates
from backend.app.story.genre_rules import build_extended_contract, render_contract
from backend.app.story.schemas import Bible, Chapter, Context, FindingVerdict, Outline, SemanticAdjudication


SAMPLE_TEXT = (
    "Mai bước đến tủ sổ, một chiếc tủ gỗ cũ kỹ, được gắn đèn dầu lấp lánh. "
    "Ông Tư đã nói với cô rằng chìa khóa tủ nằm trong tay ông, và ông đang giữ chìa khóa.\n\n"
    "Hồi một đã khóa giờ. Mai đối chiếu hai bản ghi trên bàn."
)


def test_task_a_ground_evidence_exact_candidate_and_ambiguous():
    exact = evidence.ground_evidence("Hồi một đã khóa giờ.", SAMPLE_TEXT, chapter_id=1)
    assert exact["match_kind"] == "exact"
    assert exact["paragraph_index"] == 2
    assert exact["sentence_index"] == 1
    assert exact["span_hash"] and exact["start_offset"] < exact["end_offset"]

    # Truncated quote (like 35/36 words '...giữ chì.') proposes candidate_unique, NEVER auto-verified
    truncated = (
        "Mai bước đến tủ sổ, một chiếc tủ gỗ cũ kỹ, được gắn đèn dầu lấp lánh. "
        "Ông Tư đã nói với cô rằng chìa khóa tủ nằm trong tay ông, và ông đang giữ chì."
    )
    cand = evidence.ground_evidence(truncated, SAMPLE_TEXT, chapter_id=1)
    assert cand["match_kind"] == "candidate_unique"
    assert cand["paragraph_index"] == 1
    verified = evidence.verify_finding(
        dict(chapter_id=1, type="event", severity="high", evidence=truncated, required_action="U09 Kiểm tra"),
        SAMPLE_TEXT,
        build_extended_contract(["Linh dị/quy tắc"], [], 30),
        chapter_id=1,
    )
    assert verified["evidence_present"] is False
    assert verified["verification_status"] == "UNVERIFIED"
    assert verified["verification_reason"] == "evidence_not_anchored"
    assert verified["evidence_grounding"]["match_kind"] == "candidate_unique"

    # Ambiguous duplicate spans stay candidate_ambiguous and UNVERIFIED
    dup_text = "Câu lặp lại ở đây.\n\nCâu lặp lại ở đây."
    amb = evidence.ground_evidence("Câu lặp lại ở đây.", dup_text, chapter_id=1)
    assert amb["match_kind"] == "candidate_ambiguous"
    assert amb["candidate_count"] == 2


def test_task_b_and_d_rule_applicability_and_p08_context_optimization():
    contract = build_extended_contract(["Linh dị/quy tắc"], [], 30)
    unfiltered = render_contract(contract, "P08", ())
    plan_ch1 = NS(ordinal=1)
    plan_ch4 = NS(ordinal=4)
    filtered_ch1 = render_contract(contract, "P08", (NS(), plan_ch1, NS()))
    filtered_ch4 = render_contract(contract, "P08", (NS(), plan_ch4, NS()))

    # GD_LD_02 is middle-only -> excluded on Ch1, included on Ch4
    assert "GD_LD_02" in unfiltered
    assert "GD_LD_02" not in filtered_ch1
    assert "GD_LD_02" in filtered_ch4
    # Mandatory applicable rules (GD_LD_01, U09, LD13) remain in Ch1
    for mandatory_id in ("GD_LD_01", "U09", "LD13"):
        assert mandatory_id in filtered_ch1
    assert len(filtered_ch1) < len(unfiltered)

    # Multi-genre check: Trọng sinh contract excludes Linh dị rules
    ts_contract = build_extended_contract(["Trọng sinh"], [], 30)
    ts_p08 = render_contract(ts_contract, "P08", (NS(), plan_ch1, NS()))
    assert "LD13" not in ts_p08 and "GD_LD_01" not in ts_p08


def test_task_e_generic_timeline_modality_classification():
    assert gates.classify_sentence_modality("Cánh cửa sắt đóng sập lại.") == "EVENT"
    assert gates.classify_sentence_modality("Tiếng bíp báo hiệu sắp đến thời điểm đóng cổng.") == "FORESHADOWING"
    assert gates.classify_sentence_modality("Nếu mở cửa bây giờ, mọi thứ sẽ sụp đổ.") == "PREDICTION"
    assert gates.classify_sentence_modality("Cô nhớ lại ngày xưa từng đi qua cây cầu này.") == "MEMORY"
    assert gates.classify_sentence_modality("Anh biết rằng chiếc hộp vẫn còn khóa.") == "CHARACTER_KNOWLEDGE"
    assert gates.classify_sentence_modality("Hóa ra người ký tờ đơn chính là quản đốc.") == "REVEAL"


def test_task_c_bounded_semantic_adjudication_statuses():
    contract = build_extended_contract(["Linh dị/quy tắc"], [], 30)
    plan = NS(ordinal=1, target_units=986, goal="Mở đầu", events=["Hồi một đã khóa giờ."],
              characters=["mai"], required_facts=[], thread_updates=[], transition="Chuyển cảnh.",
              model_dump=lambda: dict(ordinal=1, events=["Hồi một đã khóa giờ."], thread_updates=[]))
    book = NS(
        fixed=NS(world_rules=["Luật một."]),
        initial_state=NS(known_facts=["Sự thật một."], open_threads=["Câu hỏi mở?"]),
        planned_reveals=["Tiết lộ cuối."],
    )
    ch = NS(ordinal=1, text=SAMPLE_TEXT)
    data = {"P06-01": ch, "P04": NS(chapters=[plan]), "P03": book}
    base_finding = evidence.verify_finding(
        dict(id="1-0", chapter_id=1, type="logic", severity="critical",
             evidence="Hồi một đã khóa giờ.", required_action="LD13 Áp sai luật hồi sinh"),
        SAMPLE_TEXT, contract, chapter_id=1,
    )
    assert base_finding["verification_status"] == "UNVERIFIED"
    assert base_finding["verification_reason"] == "semantic_verification_needed"

    def make_exec(status):
        calls = []
        def run(task, prompt, schema, args):
            calls.append(task)
            assert task == "P08" and schema is SemanticAdjudication
            return SemanticAdjudication(verdicts=[
                FindingVerdict(finding_id="1-0", status=status, reason="Căn cứ rõ ràng.", evidence="Luật một.")
            ]), {"input_tokens": 100}
        return NS(run=run, calls=calls)

    # 1. NOT_APPLICABLE unblocks chapter without lowering severity
    ex1 = make_exec("NOT_APPLICABLE")
    out1, blocked1 = gates.adjudicate_findings(data, "01", [base_finding], contract, ex1, {"passed": False})
    assert len(ex1.calls) == 1
    assert out1[0]["verification_status"] == "NOT_APPLICABLE"
    assert out1[0]["severity"] == "critical"
    assert out1[0]["unverified"] is False
    assert blocked1 is False

    # 2. DISPROVED maps to FALSE_POSITIVE and unblocks chapter
    ex2 = make_exec("DISPROVED")
    out2, blocked2 = gates.adjudicate_findings(data, "01", [base_finding], contract, ex2, {"passed": False})
    assert out2[0]["verification_status"] == "FALSE_POSITIVE"
    assert out2[0]["adjudication_status"] == "DISPROVED"
    assert blocked2 is False

    # 3. VERIFIED keeps blocking and marks unverified=False so P10 can patch
    ex3 = make_exec("VERIFIED")
    out3, blocked3 = gates.adjudicate_findings(data, "01", [base_finding], contract, ex3, {"passed": False})
    assert out3[0]["verification_status"] == "VERIFIED"
    assert out3[0]["unverified"] is False
    assert blocked3 is True

    # 4. UNRESOLVED keeps UNVERIFIED and BLOCKED
    ex4 = make_exec("UNRESOLVED")
    out4, blocked4 = gates.adjudicate_findings(data, "01", [base_finding], contract, ex4, {"passed": False})
    assert out4[0]["verification_status"] == "UNVERIFIED"
    assert out4[0]["unverified"] is True
    assert blocked4 is True

    # 5. Unanchored finding is NOT sent to semantic adjudication (0 calls)
    unanchored = dict(base_finding, evidence_present=False, verification_reason="evidence_not_anchored")
    ex5 = make_exec("VERIFIED")
    out5, blocked5 = gates.adjudicate_findings(data, "01", [unanchored], contract, ex5, {"passed": False})
    assert len(ex5.calls) == 0
    assert out5[0]["unverified"] is True and blocked5 is True


def test_indexed_sentence_grounding_and_cjk_guard_and_token_caps():
    import json
    from backend.app.ai.contracts import Reply
    from backend.app.story.local_execution import LocalExecution
    from backend.app.story.schemas import LocalChapterReview, LocalRuleViolation

    annotated = evidence.annotate_chapter(SAMPLE_TEXT)
    assert "[P1.S1]" in annotated and "[P2.S1]" in annotated
    assert evidence.resolve_indexed_sentence(SAMPLE_TEXT, 2, 1) == "Hồi một đã khóa giờ."

    # Truncated/mangled quote resolves to exact verbatim sentence via (paragraph_index, sentence_index)
    review = LocalChapterReview(
        rule_violations=[
            LocalRuleViolation(
                severity="high", type="U09", evidence="Hồi một đã bị khóa lại.",
                required_action="Kiểm tra mốc.", rule_id="U09", plan_reference="P04-1",
                paragraph_index=2, sentence_index=1,
            )
        ],
        style_notes=[],
        reason="Kiểm tra.",
    )
    check = review.as_chapter_check(chapter_text=SAMPLE_TEXT)
    assert check.issues[0].evidence == "Hồi một đã khóa giờ."
    assert evidence.anchored(check.issues[0].evidence, SAMPLE_TEXT) is True

    # CJK guard rejects Chinese reply at retry 0 and retries with Vietnamese-only hint + max_tokens=768 for adjudication
    seen_limits = []
    replies = [
        Reply(text=json.dumps({"verdicts": [{"finding_id": "1-0", "status": "DISPROVED", "reason": "这是中文理由", "evidence": ""}]}),
              inputs=100, outputs=40, complete=True),
        Reply(text=json.dumps({"verdicts": [{"finding_id": "1-0", "status": "DISPROVED", "reason": "Không vi phạm quy tắc.", "evidence": ""}]}),
              inputs=120, outputs=45, complete=True),
    ]

    class FakeProvider:
        transport = None
        def generate(self, model, req):
            seen_limits.append(req.max_tokens)
            return replies.pop(0)

    ex = LocalExecution(FakeProvider(), 30, model="qwen2.5:7b-instruct-q4_K_M")
    val, _ = ex.run("P08", "Thẩm định", SemanticAdjudication, ())
    assert seen_limits == [768, 1024]
    assert val.verdicts[0].reason == "Không vi phạm quy tắc."
    assert ex.attempts[0][-1] == "invalid" and ex.attempts[1][-1] == "stop"


def test_track_a_live_execution_separates_p06_length_from_ordinal():
    from backend.app.ai.contracts import Fault
    from backend.app.story.live_execution import Consent, LiveExecution, Scope
    from backend.app.story.schemas import Chapter

    class FakeGateway:
        def __init__(self, ordinal, text):
            self.payload = dict(ordinal=ordinal, text=text, summary="s", proposed_state_delta=[], thread_updates=[])
        def run(self, request, model_id, scope=None):
            return dict(data=dict(self.payload), provider="gemini", model=model_id,
                        request_id="r1", input_tokens=10, output_tokens=10, cost_microusd=0)

    consent = Consent(approved=True, model_id="gemini-mock", context_tokens=32768, max_tokens=4096, max_microusd=1000)
    scope = Scope(sid="s1", consent=consent, guard=lambda q: None)
    ctx = NS(chapter_outline=NS(ordinal=1))

    # Short chapter -> incomplete with exact word count
    with pytest.raises(Fault, match="120 đơn vị") as exc_short:
        LiveExecution(FakeGateway(1, " ".join(["từ"] * 120) + "."), scope).run("P06", "prompt", Chapter, (ctx,))
    assert exc_short.value.code == "incomplete"

    # Wrong ordinal -> schema
    with pytest.raises(Fault) as exc_ord:
        LiveExecution(FakeGateway(2, " ".join(["từ"] * 900) + "."), scope).run("P06", "prompt", Chapter, (ctx,))
    assert exc_ord.value.code == "schema"


def test_track_b_deterministic_u20_positive_and_negative():
    p1 = "Mai bước tới gần bàn trực đêm, nhìn kỹ vào dòng chữ cũ trên cuốn sổ bìa da đã sờn mép dưới ánh đèn."
    p2 = "Ông Tư đứng lặng bên cửa sổ nhìn ra mặt sông tối đen, hai tay vẫn nắm chặt chiếc chìa khóa tủ sổ cũ."
    assert gates._has_duplicate_scene(p1 + "\n\n" + p2) is False
    assert gates._has_duplicate_scene(p1 + "\n\n" + p2 + "\n\n" + p1) is True
    assert gates._has_duplicate_scene(p2, prior_texts=[p1 + "\n\n" + p2]) is True
