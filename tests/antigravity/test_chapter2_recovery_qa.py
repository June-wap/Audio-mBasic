"""Independent QA regression suite for Chapter 2 Recovery & Hybrid Acceptance (Task I)."""
import json
from pathlib import Path
from uuid import uuid4

import pytest

from backend.app.ai.contracts import Fault
from backend.app.db import transaction
from backend.app.story import gates, local
from backend.app.story.genre_rules import build_extended_contract


def test_01_pov_drift_in_narration_is_detected():
    text = (
        "Tôi nhìn ông Tư đang đứng cạnh bàn trực, lòng đầy bất an.\n\n"
        "Tôi bước chậm lại gần cuốn sổ cũ và tôi mở trang cuối ra xem."
    )
    res = gates.check_pov_consistency(text, "Ngôi thứ ba giới hạn theo Mai")
    assert res is not None
    assert res["type"] == "pov" and res["severity"] == "high"
    assert res["narration_hits"] == 3 and res["affected_paragraphs"] == [1, 2]


def test_02_first_person_dialogue_is_allowed_in_third_person_story():
    text = (
        'Mai hỏi khẽ: "Tôi đã kiểm tra lại sổ trực đêm qua, tôi thấy số ca bị lệch."\n\n'
        'Ông Tư đáp: “Tôi giữ chìa khóa tủ này đã mười chín năm, tôi không làm sai.”\n\n'
        "Mai khép cuốn sổ lại, ánh mắt dõi theo mặt sông."
    )
    assert gates.check_pov_consistency(text, "Ngôi thứ ba giới hạn theo Mai") is None


def test_03_authorized_pov_transition_or_first_person_bible_allowed():
    text = (
        "Tôi nhìn ông Tư đang đứng cạnh bàn trực, lòng đầy bất an.\n\n"
        "Tôi bước chậm lại gần cuốn sổ cũ và tôi mở trang cuối ra xem."
    )
    assert gates.check_pov_consistency(text, "Ngôi thứ nhất theo Mai") is None
    assert gates.check_pov_consistency(
        text, "Ngôi thứ ba giới hạn theo Mai", authorized_transitions=("Chuyển sang ngôi thứ nhất ở hồi ức",)
    ) is None


def test_04_and_05_duplicate_scene_vs_intentional_refrain_dialogue_and_rule_reminder():
    scene = (
        "Mai bước tới gần bàn trực, nhìn vào dòng chữ cũ trên cuốn sổ bìa da đã sờn mép "
        "và nhận ra nét mực đỏ hoàn toàn khác với ca trực buổi sáng hôm qua."
    )
    near_scene = (
        "Mai bước tới gần bàn trực, nhìn vào dòng chữ cũ trên cuốn sổ bìa da đã sờn mép "
        "và nhận ra nét mực đen hoàn toàn khác với ca trực buổi sáng hôm qua."
    )
    # Exact + near duplicate -> detected
    assert gates._has_duplicate_scene(scene + "\n\n" + scene) is True
    assert gates.classify_duplicate_scenes(scene + "\n\n" + scene)[0]["kind"] == "EXACT_DUPLICATE"
    assert gates.classify_duplicate_scenes(scene + "\n\n" + near_scene)[0]["kind"] == "NEAR_DUPLICATE"

    # Intentional short refrain (< 20 words), repeated dialogue, rule reminder, foreshadowing -> 0 false positives
    refrain = "Tiếng chuông ngân dài trong sương đêm lạnh buốt."
    dialogue = '"Đừng hỏi thêm nữa, hãy làm đúng phần việc của mình trước khi trời sáng đi thôi."'
    rule = "Quy tắc của trạm phà nêu rõ trước hồi ba chỉ người ký sai mới được phép sửa tên trong biên bản."
    foreshadow = "Tiếng loa rè rè báo hiệu sắp đến thời điểm đóng ca và khóa toàn bộ sổ sách trên bến phà cũ kỹ."
    non_dup_text = "\n\n".join([refrain, refrain, dialogue, dialogue, rule, rule, foreshadow, foreshadow])
    assert gates.classify_duplicate_scenes(non_dup_text) == []
    assert gates._has_duplicate_scene(non_dup_text) is False

    # Task B safety: long (>30 words) verbatim dialogue loop MUST NOT be exempted
    long_dialogue = (
        '"Tôi đã đứng ở bến phà này suốt mười chín năm trời, chứng kiến biết bao chuyến tàu đêm '
        'rời bến trong sương mù dày đặc mà chưa bao giờ thấy cuốn sổ trực tự đổi tên người ký như hôm nay."'
    )
    assert len(long_dialogue.split()) > 30
    assert gates._has_duplicate_scene(long_dialogue + "\n\n" + long_dialogue) is True


def test_06_07_08_09_routing_blocking_budget_and_blocked_checkpoint_resume():
    contract = build_extended_contract(["Linh dị/quy tắc"], [], 30)
    plan = json.loads(Path("docs/benchmarks/hybrid_manual_30m_plan.json").read_text(encoding="utf-8"))
    state = local.create(uuid4().hex, genre="Linh dị/quy tắc", writing_contract=contract, manual_plan=plan)
    sid = state["story_id"]

    # 06. Verified finding routes to P10-02
    verified_issue = dict(id="2-0", chapter_id=2, type="logic", severity="high",
                          evidence="mẫu", required_action="U05 Sửa", unverified=False,
                          verification_status="VERIFIED")
    with transaction(True) as q:
        story = local.storage.get_story(q, sid)
        local.reject_draft(q, story, "02", [verified_issue])
        st_p10 = local.status(q, sid)
    assert st_p10["stage"] == "P10-02"

    # 07 & 09. Unverified finding blocks immediately and cannot be bypassed via advance()
    unverified_issue = dict(verified_issue, id="2-1", unverified=True, verification_status="UNVERIFIED")
    with transaction(True) as q:
        story = local.storage.get_story(q, sid)
        local.reject_draft(q, story, "02", [unverified_issue])
        st_blocked = local.status(q, sid)
    assert st_blocked["stage"] == "BLOCKED"
    with pytest.raises(Fault) as exc:
        local.advance(sid, st_blocked["cursor"])
    assert exc.value.code == "version"

    # 08. Rewrite budget cap (2 rounds) blocks even for verified findings and does not reset
    with transaction(True) as q:
        q("INSERT INTO rewrites VALUES(?,1,0,0,?)", sid, json.dumps({"chapter": 2, "outcome": "p10_echo"}))
        q("INSERT INTO rewrites VALUES(?,2,0,0,?)", sid, json.dumps({"chapter": 2, "outcome": "p10_echo"}))
        story = local.storage.get_story(q, sid)
        local.reject_draft(q, story, "02", [verified_issue])
        st_cap = local.status(q, sid)
    assert st_cap["stage"] == "BLOCKED" and len(st_cap["rewrite_history"]) == 2


def test_10_and_11_p07_idempotency_and_snapshot_compatibility():
    contract = build_extended_contract(["Linh dị/quy tắc"], [], 30)
    # 11. Frozen snapshot hash remains strictly backward-compatible with baseline
    assert contract["extension_snapshot_hash"] == "7965cd24bb95dc2fb15c2979db99f6516761bd7ed9910e13eda715951c8ee427"

    # 10. P07 idempotency: stale cursor at P07-01 cannot commit P07-01 a second time after advancing to CONTEXT-02
    plan = json.loads(Path("docs/benchmarks/hybrid_manual_30m_plan.json").read_text(encoding="utf-8"))
    state = local.create(uuid4().hex, genre="Linh dị/quy tắc", writing_contract=contract, manual_plan=plan)
    sid = state["story_id"]
    with transaction(True) as q:
        job_id = q("SELECT id FROM jobs WHERE story_id=?", sid).first()["id"]
        q("UPDATE jobs SET stage='P07-01' WHERE id=?", job_id)
        stale_cursor = local.status(q, sid)["cursor"]
        q("INSERT INTO artifacts VALUES('art-1',?,'P07-01',1,'p1','s1','[]',1.0)", sid)
        q("INSERT INTO steps(job_id,stage,unit_index,input_hash,status,output_artifact_id) VALUES(?,?,?,?,?,?)",
          job_id, "P07-01", 9, "h1", "COMPLETED", "art-1")
        q("UPDATE jobs SET stage='CONTEXT-02' WHERE id=?", job_id)
    with pytest.raises(Fault) as exc:
        local.advance(sid, stale_cursor)
    assert exc.value.code == "version"
    with transaction() as q:
        assert q("SELECT count(*) c FROM artifacts WHERE story_id=? AND kind='P07-01'", sid).first()["c"] == 1


def test_cr_gem_01_02_03_hybrid_adjudication_rule_prefix_and_p06_prompt(tmp_path):
    # CR-GEM-02: bang prefix (!U08, !C02, [!GD_LD_01]) resolves explicit rule ID
    from backend.app.story import evidence, live_execution
    from backend.app.story.schemas import SemanticAdjudication
    from backend.app.ai.gemini_free import FreeVerification, GeminiFreeExecution, GeminiFreeProvider, GeminiQuota
    import httpx
    from time import time

    assert evidence._RULE_PREFIX.match("!U08 Gieo ngoại lệ").group(1) == "U08"
    assert evidence._RULE_PREFIX.match("!C02 Giữ giới hạn góc nhìn").group(1) == "C02"
    assert evidence._RULE_PREFIX.match("[!GD_LD_01] Luật linh dị").group(1) == "GD_LD_01"

    # CR-GEM-03: P06 instructions enforce ordinal and double-newline paragraph breaks
    p06_instr = live_execution.instructions("P06", 30)
    assert "chapter_outline.ordinal" in p06_instr and "\\n\\n" in p06_instr

    # CR-GEM-01: GeminiFreeExecution accepts SemanticAdjudication for P08 without paid fallback
    class _Vault:
        def get(self, ref):
            return "AIzaSyTestKey1234567890"

    def _handler(request):
        if "/models" in str(request.url) and request.method == "GET":
            return httpx.Response(200, json={"models": [{"name": "models/gemini-3.1-flash-lite", "supportedGenerationMethods": ["generateContent"]}]})
        body = json.dumps({"verdicts": [{"finding_id": "1-0", "status": "DISPROVED", "reason": "Cảm giác chủ quan của nhân vật.", "evidence": "như thể nó đang phát ra"}]})
        return httpx.Response(
            200,
            json={
                "candidates": [{"content": {"parts": [{"text": body}]}, "finishReason": "STOP"}],
                "usageMetadata": {"promptTokenCount": 120, "totalTokenCount": 160},
            },
        )

    ver = FreeVerification(
        project="gen-lang-client-test",
        model="gemini-3.1-flash-lite",
        evidence="AI_STUDIO",
        expires_at=time() + 3600,
        credential_ref="ref-1",
        billing_disabled=True,
        free_confirmed=True,
        owner_approved=True,
    )
    quota = GeminiQuota(tmp_path / "q.sqlite", "gen-lang-client-test", "gemini-3.1-flash-lite", 15, 250000, 500)
    prov = GeminiFreeProvider(vault=_Vault(), ref="ref-1", verification=ver, quota=quota, transport=httpx.MockTransport(_handler))
    exe = GeminiFreeExecution(provider=prov, model="gemini-3.1-flash-lite", story_id="s-cr-gem", duration=30, request_cap=10)
    val, usage = exe.run("P08", "Adjudicate finding 1-0", SemanticAdjudication, ())
    assert isinstance(val, SemanticAdjudication)
    assert val.verdicts[0].status == "DISPROVED"
    assert usage["provider"] == "gemini_free" and usage["cost_microusd"] == 0

