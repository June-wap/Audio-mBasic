"""B14 Script-Only Export Package tests (V12-E01)."""

import io
import json
import unicodedata
import zipfile
from hashlib import sha256
from uuid import uuid4

import httpx
import pytest

from backend.app.ai.contracts import Fault
from backend.app.ai.local_llm import LocalOpenAIProvider
from backend.app.db import transaction
from backend.app.story import local, quality, script_export, storage
from backend.app.story.schemas import OUTPUT
from test_local_llm import verified_transport
from test_story_live import fixtures, wire_value


def _sample_story(*, chapters_count=7, score=92, approved=True, issues=None, stale_from=None):
    chapters = [
        {
            "id": f"ch-{i}",
            "ordinal": i,
            "version": 1,
            "text": f"Ngày {i}, Minh An bước qua bến sông sương mù. " + ("Câu chuyện tiếp diễn tự nhiên. " * 20) + "Mọi thứ khép lại.",
        }
        for i in range(1, chapters_count + 1)
    ]
    story = {
        "id": "story-b14-test",
        "title": "Bến Sóng Đêm",
        "genre": "Linh dị/quy tắc",
        "trope": "Lời hứa cũ",
        "version": 1,
        "mode": "LOCAL",
        "simulation": False,
        "duration": 30,
        "approved": approved,
        "stale_from": stale_from,
        "bible": {
            "fixed": {
                "characters": [
                    {"id": "c1", "name": "Minh An", "goal": "Tìm sự thật", "motive": "Gia đình"},
                    {"id": "c2", "name": "Bác Ba", "goal": "Giữ bến", "motive": "Lời hứa"},
                ],
                "world_rules": ["Cửa kho chỉ mở khi nước rút."],
                "setting": "Bến Sóng",
                "pov": "Ngôi thứ ba",
                "timeline_constraints": "Mỗi ngày một chặng theo thứ tự tăng dần",
            },
            "initial_state": {"known_facts": ["Bến sông có sương."], "open_threads": ["Ai gõ cửa?"]},
            "planned_reveals": ["Chiếc đèn cũ"],
        },
        "chapters": chapters,
        "cost": {"input_tokens": 100, "output_tokens": 200, "cost_microusd": 0, "calls": 10},
    }
    outline = {
        "chapters": [
            {"ordinal": i, "target_units": 900, "goal": f"Mục tiêu {i}", "events": [f"Sự kiện {i}"]}
            for i in range(1, chapters_count + 1)
        ],
        "ending_payoffs": ["Chiếc đèn cũ"],
    }
    quality_report = {
        "total": score,
        "passed": score >= 85 and not any(x.get("severity") in ("high", "critical") for x in (issues or [])),
        "state_valid": True,
        "issues": issues or [],
        "scores": {"hook": 14, "logic": 18, "character": 9, "pacing": 14, "originality": 14, "emotion": 9, "audio_prose": 9, "ending": 5},
        "reviewer_scores": {"hook": 14, "logic": 18, "character": 9, "pacing": 14, "originality": 14, "emotion": 9, "audio_prose": 9, "ending": 5},
    }
    return story, outline, quality_report


def test_b14_full_package_and_checksums():
    story, outline, report = _sample_story()
    # Inject NFD Vietnamese text in chapter 1 to verify NFC normalization
    nfd_text = unicodedata.normalize("NFD", "Tiếng chuông ngân vang.   \nMinh An mở cửa.")
    story["chapters"][0]["text"] = nfd_text

    pkg = script_export.build_b14_package(
        story=story,
        outline=outline,
        quality_report=report,
        attempts=[{"task": "P06-01", "retry_index": 0, "input_tokens": 24, "output_tokens": 11, "elapsed_ms": 12, "status": "ok"}],
        prompts={"P01": {"version": 1}, "P06": {"version": 2}},
        model="gemma3:4b",
    )

    verified = script_export.verify_b14_package(pkg.zip_bytes, expected_chapters=7, min_score=85)
    assert verified["ok"] is True
    assert verified["chapters"] == 7
    assert verified["score"] == 92

    with zipfile.ZipFile(io.BytesIO(pkg.zip_bytes), "r") as zf:
        names = set(zf.namelist())
        expected = {
            "full_script.txt",
            "full_script.json",
            "story_bible.json",
            "outline.json",
            "quality_report.json",
            "metadata.json",
            "manifest.json",
            "checksums.json",
            *(f"chapters/chapter_{i:02d}.txt" for i in range(1, 8)),
        }
        assert names == expected
        full_txt = zf.read("full_script.txt").decode("utf-8")
        assert unicodedata.is_normalized("NFC", full_txt)
        assert "   \n" not in full_txt
        checksums = json.loads(zf.read("checksums.json").decode("utf-8"))
        assert len(checksums) == len(expected) - 1
        for fname, expected_sha in checksums.items():
            assert sha256(zf.read(fname)).hexdigest() == expected_sha


def test_b14_blocks_missing_and_truncated_chapters():
    story, outline, report = _sample_story()
    story["chapters"].pop()  # Missing chapter 7
    with pytest.raises(Fault) as exc:
        script_export.build_b14_package(story=story, outline=outline, quality_report=report)
    assert exc.value.code == "incomplete"

    story2, outline2, report2 = _sample_story()
    story2["chapters"][2]["text"] = "Chương ba bị cắt giữa chừng không dấu kết"
    with pytest.raises(Fault) as exc2:
        script_export.build_b14_package(story=story2, outline=outline2, quality_report=report2)
    assert exc2.value.code == "incomplete"


def test_b14_blocks_quality_below_85_or_high_critical_issues():
    story, outline, report = _sample_story(score=84)
    with pytest.raises(Fault) as exc:
        script_export.build_b14_package(story=story, outline=outline, quality_report=report)
    assert exc.value.code == "quality"

    story2, outline2, report2 = _sample_story(
        score=90,
        issues=[{"severity": "high", "type": "logic", "chapter_id": 2, "description": "Lỗi logic"}],
    )
    with pytest.raises(Fault) as exc2:
        script_export.build_b14_package(story=story2, outline=outline2, quality_report=report2)
    assert exc2.value.code == "quality"


def test_b14_blocks_unapproved_and_stale():
    story, outline, report = _sample_story(approved=False)
    with pytest.raises(Fault) as exc:
        script_export.build_b14_package(story=story, outline=outline, quality_report=report)
    assert exc.value.code == "approval_gate"

    story2, outline2, report2 = _sample_story(stale_from=3)
    with pytest.raises(Fault) as exc2:
        script_export.build_b14_package(story=story2, outline=outline2, quality_report=report2)
    assert exc2.value.code == "quality"


def test_b14_verifier_rejects_tampering_and_forbidden_media():
    story, outline, report = _sample_story()
    pkg = script_export.build_b14_package(story=story, outline=outline, quality_report=report)

    # Tamper with full_script.txt inside ZIP
    tampered = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(pkg.zip_bytes), "r") as src, zipfile.ZipFile(tampered, "w") as dst:
        for name in src.namelist():
            data = b"tampered\n" if name == "full_script.txt" else src.read(name)
            dst.writestr(name, data)
    with pytest.raises(Fault) as exc:
        script_export.verify_b14_package(tampered.getvalue())
    assert exc.value.code == "checksum"

    # Inject forbidden .mp3 file
    with_mp3 = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(pkg.zip_bytes), "r") as src, zipfile.ZipFile(with_mp3, "w") as dst:
        for name in src.namelist():
            dst.writestr(name, src.read(name))
        dst.writestr("audio.mp3", b"ID3")
    with pytest.raises(Fault) as exc2:
        script_export.verify_b14_package(with_mp3.getvalue())
    assert exc2.value.code == "scope"


def test_b14_build_from_local_story_db(monkeypatch):
    key = uuid4().hex
    state = local.create(key)
    sid = state["story_id"]
    data = fixtures(sid)

    def handler(req):
        stage = state["stage"]
        spec = OUTPUT[stage[:3]].model_json_schema()
        value = wire_value(data[stage], spec, spec.get("$defs", {}))
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps(value, ensure_ascii=False)}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 20, "completion_tokens": 10},
            },
        )

    monkeypatch.setattr(local, "provider", lambda: LocalOpenAIProvider(transport=verified_transport(handler)))
    for _ in range(70):
        if state["stage"] == "COMPLETED":
            break
        if state["stage"] == "WAITING_APPROVAL":
            state = local.approve(sid, state["cursor"])
        else:
            state = local.advance(sid, state["cursor"])

    assert state["stage"] == "COMPLETED"
    with transaction() as q:
        story = storage.get_story(q, sid)
        qc = quality.view(q, sid, story["version"])
        pkg = script_export.build_b14_from_story(
            q,
            story,
            outline=data["P04"],
            quality_report=qc["report"],
            prompts={},
            model="gemma3:4b",
        )
    verified = script_export.verify_b14_package(pkg.zip_bytes, expected_chapters=7, min_score=85)
    assert verified["ok"] is True
    assert verified["score"] >= 85
