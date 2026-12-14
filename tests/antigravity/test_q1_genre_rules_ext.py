"""Q1 Targeted Offline Tests for Extended Genre, Trope & Compatibility Rules."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from backend.app.story.genre_rules import build_contract as codex_build_contract
from backend.app.story.genre_rules import catalog as codex_catalog
from backend.app.story.genre_rules import render_contract as codex_render_contract
from backend.app.story.quality_ext.contracts import OFFICIAL_RUBRIC_WEIGHTS
from backend.app.story.quality_ext.genre_rules_ext import (
    PRECEDENCE_ORDER,
    ExtendedRule,
    ExtendedRuleRegistry,
    RulePack,
    get_extended_registry,
)


def test_registry_loads_and_zero_duplicate_ids():
    registry = get_extended_registry()
    codex_ids = {r.id for r in registry.codex_rules}
    ext_ids = {r.id for r in registry.extension_rules}

    assert len(codex_ids) == 173
    assert len(ext_ids) == len(registry.extension_rules)
    assert len(ext_ids) >= 70
    assert codex_ids.isdisjoint(ext_ids)
    assert len(registry.all_rules) == len(codex_ids) + len(ext_ids)


def test_trope_and_genre_depth_coverage_counts():
    registry = get_extended_registry()
    trope_counts = registry.count_by_trope()
    genre_counts = registry.count_by_genre()

    assert set(trope_counts.keys()) == set(registry.tropes)
    for trope, counts in trope_counts.items():
        assert counts["extension"] >= 4, f"Trope {trope} must have >= 4 extended rules"
        assert counts["total"] >= 5

    priority_genres = {"Linh dị/quy tắc", "Trọng sinh", "Mạt thế"}
    for genre, counts in genre_counts.items():
        assert counts["codex"] == 15
        if genre in priority_genres:
            assert counts["extension"] >= 5, f"Priority genre {genre} must have >= 5 deep rules"
            assert counts["total"] >= 20
        else:
            assert counts["extension"] >= 2, f"Genre {genre} must have >= 2 deep rules"
            assert counts["total"] >= 17


def test_extended_rules_metadata_examples_and_style_safety():
    registry = get_extended_registry()
    for rule in registry.extension_rules:
        assert rule.rubric in OFFICIAL_RUBRIC_WEIGHTS
        assert len(rule.positive_examples) >= 1
        assert len(rule.negative_examples) >= 1
        assert rule.evidence_requirements.strip()
        assert rule.rewrite_instructions.strip()
        # Never turn style/advisory preferences into Critical or High errors
        if rule.execution_kind == "advisory" or not rule.mandatory:
            assert rule.severity in ("medium", "low")
            assert rule.conflict_resolution == "defer_to_mandatory"
        else:
            assert rule.severity in ("critical", "high")
            assert rule.conflict_resolution == "block"


@pytest.mark.parametrize(
    "overrides",
    [
        {"rubric": "nonexistent_rubric"},
        {"mandatory": False, "execution_kind": "advisory", "severity": "critical", "conflict_resolution": "defer_to_mandatory"},
        {"mandatory": False, "execution_kind": "advisory", "severity": "high", "conflict_resolution": "defer_to_mandatory"},
        {"mandatory": True, "execution_kind": "advisory", "severity": "high", "conflict_resolution": "block"},
        {"mandatory": True, "execution_kind": "semantic", "severity": "high", "conflict_resolution": "defer_to_mandatory"},
        {"genre": "Trọng sinh", "trope": "Báo thù"},
        {"genre": "", "trope": ""},
        {"positive_examples": ()},
        {"negative_examples": ()},
        {"extra_unexpected": "nope"},
    ],
)
def test_extended_rule_strict_schema_rejects_invalid_definitions(overrides):
    base = {
        "id": "TR_TEST_01",
        "version": "1.2.0",
        "name": "Test rule",
        "description": "Test description",
        "genre": "",
        "trope": "Báo thù",
        "applicability": {"stages": ("P04", "P06"), "chapter_scope": "middle"},
        "mandatory": True,
        "execution_kind": "semantic",
        "severity": "high",
        "rubric": "logic",
        "validation_method": "review",
        "positive_examples": ("Ví dụ đạt",),
        "negative_examples": ("Ví dụ sai",),
        "evidence_requirements": "Trích dẫn chương.",
        "rewrite_instructions": "Sửa lại theo nhân quả.",
        "conflict_resolution": "block",
    }
    base.update(overrides)
    with pytest.raises((ValidationError, ValueError)):
        ExtendedRule.model_validate(base)


def test_duplicate_id_across_codex_and_extension_fails_integrity(tmp_path: Path):
    registry = get_extended_registry()
    raw_trope = json.loads(
        (Path(__file__).resolve().parents[2] / "backend/app/story/quality_ext/data/trope_rule_packs.json").read_text(
            encoding="utf-8"
        )
    )
    # Duplicate inside pack
    raw_trope["rules"].append(dict(raw_trope["rules"][0]))
    bad_pack = tmp_path / "bad_trope.json"
    bad_pack.write_text(json.dumps(raw_trope, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValidationError):
        RulePack.model_validate_json(bad_pack.read_bytes())

    # Duplicate across trope & genre_depth packs
    raw_genre = json.loads(
        (Path(__file__).resolve().parents[2] / "backend/app/story/quality_ext/data/genre_depth_packs.json").read_text(
            encoding="utf-8"
        )
    )
    raw_genre["rules"][0]["id"] = registry.trope_pack.rules[0].id
    bad_genre = tmp_path / "bad_genre.json"
    bad_genre.write_text(json.dumps(raw_genre, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="Trùng ID quy tắc"):
        ExtendedRuleRegistry(genre_depth_packs_path=bad_genre)


def test_compatibility_hard_conditional_synergies_and_precedence():
    registry = get_extended_registry()

    # Synced hard conflicts with Codex
    codex_pairs = {frozenset(p) for p in codex_catalog()["conflicts"]}
    ext_pairs = {frozenset(c.pair) for c in registry.compatibility_matrix.hard_conflicts}
    assert codex_pairs == ext_pairs
    assert registry.compatibility_matrix.precedence_order == PRECEDENCE_ORDER

    # Hard conflict + conditional note: Linh dị/quy tắc + Đọc tâm
    report_blocked = registry.detect_compatibility(["Linh dị/quy tắc"], ["Đọc tâm"])
    assert not report_blocked.is_compatible
    assert len(report_blocked.hard_conflicts) == 1
    assert any(c.id == "COND_LD_DT" for c in report_blocked.conditional_rules)
    with pytest.raises(ValueError, match="xung đột"):
        registry.resolve_rules(["Linh dị/quy tắc"], ["Đọc tâm"], 30)

    # Hard conflict: Đô thị + Tu tiên
    report_dt_tt = registry.detect_compatibility(["Đô thị", "Tu tiên"], [])
    assert not report_dt_tt.is_compatible
    assert any(c.id == "COND_DT_TT" for c in report_dt_tt.conditional_rules)

    # Allowed + conditional + synergy: Trọng sinh + Báo thù
    report_ok = registry.detect_compatibility(["Trọng sinh"], ["Báo thù"])
    assert report_ok.is_compatible
    assert len(report_ok.hard_conflicts) == 0
    assert any(c.id == "COND_TS_BT" and c.status == "active" for c in report_ok.conditional_rules)
    assert any(set(s.pair) == {"Trọng sinh", "Báo thù"} for s in report_ok.synergies)


def test_immutable_versioned_snapshot_and_disabled_advisory():
    registry = get_extended_registry()
    snap = registry.resolve_rules(
        genres=["Mạt thế"],
        tropes=["Tích trữ"],
        duration=45,
        disabled_advisory=("U19", "TR_TT_04"),
    )
    snap2 = registry.resolve_rules(
        genres=["Mạt thế"],
        tropes=["Tích trữ"],
        duration=45,
        disabled_advisory=("U19", "TR_TT_04"),
    )

    assert snap.snapshot_hash == snap2.snapshot_hash
    assert snap.codex_registry_version == "1.0.0"
    assert snap.extension_versions["trope_rule_packs"] == "1.2.0"
    assert snap.extension_versions["genre_depth_packs"] == "1.2.0"

    ids = {r.id for r in snap.rules}
    assert {"MT01", "GD_MT_01", "T02", "TR_TT_01", "S45"} <= ids
    assert "U19" not in ids
    assert "TR_TT_04" not in ids
    assert "S30" not in ids
    assert "LD01" not in ids

    # Immutability check
    with pytest.raises(ValidationError):
        snap.duration = 60  # type: ignore[misc]

    # Disabling a mandatory Codex or Extension rule must fail
    with pytest.raises(ValueError):
        registry.resolve_rules(["Mạt thế"], ["Tích trữ"], 30, disabled_advisory=("GD_MT_01",))
    with pytest.raises(ValueError):
        registry.resolve_rules(["Mạt thế"], ["Tích trữ"], 30, disabled_advisory=("U01",))
    with pytest.raises(ValueError):
        registry.resolve_rules(["Mạt thế"], [], 30, disabled_advisory=("TR_TT_04",))


def test_relevant_rule_filtering_by_stage_chapter_and_precedence():
    registry = get_extended_registry()
    snap = registry.resolve_rules(["Trọng sinh"], ["Báo thù"], duration=30)

    # Opening chapter (1 of 7) includes opening rules, excludes ending/climax-only rules
    opening_p06 = registry.select_relevant_rules(snap, "P06", chapter_ordinal=1)
    opening_ids = {r.id for r in opening_p06}
    assert "TR_BT_01" in opening_ids
    assert "GD_TS_03" in opening_ids
    assert "TR_BT_04" not in opening_ids
    assert "TR_BT_03" not in opening_ids
    assert len(opening_p06) < len(snap.rules)

    # Middle chapter (3 of 7) excludes opening-only and ending-only rules
    middle_p06 = registry.select_relevant_rules(snap, "P06", chapter_ordinal=3)
    middle_ids = {r.id for r in middle_p06}
    assert "TR_BT_02" in middle_ids
    assert "GD_TS_02" in middle_ids
    assert "U01" not in middle_ids
    assert "TR_BT_01" not in middle_ids
    assert "TR_BT_04" not in middle_ids

    # Climax chapter (6 of 7) includes climax rules
    climax_p06 = registry.select_relevant_rules(snap, "P06", chapter_ordinal=6)
    climax_ids = {r.id for r in climax_p06}
    assert "TR_BT_03" in climax_ids

    # Ending chapter (7 of 7) includes ending rules
    ending_p06 = registry.select_relevant_rules(snap, "P06", chapter_ordinal=7)
    ending_ids = {r.id for r in ending_p06}
    assert "TR_BT_04" in ending_ids

    # Precedence ordering: mandatory_deterministic <= mandatory_semantic <= advisory
    buckets = [r.precedence_bucket for r in middle_p06]
    bucket_ranks = [PRECEDENCE_ORDER.index(b) for b in buckets]
    assert bucket_ranks == sorted(bucket_ranks)

    # Token-efficient max_rules cap prioritizes mandatory over advisory
    capped = registry.select_relevant_rules(snap, "P06", chapter_ordinal=3, max_rules=8)
    assert len(capped) == 8
    assert all(r.mandatory for r in capped)

    # Post-script stages return empty
    assert registry.select_relevant_rules(snap, "P11") == []
    assert registry.render_relevant_rules(snap, "P12") == ""

    rendered = registry.render_relevant_rules(snap, "P06", chapter_ordinal=3, max_rules=6)
    assert "P06 · Chương 3" in rendered
    assert "TR_BT_02" in rendered or "GD_TS_01" in rendered


def test_backward_compatibility_with_codex_and_story_writing_contract_ext():
    registry = get_extended_registry()
    snap = registry.resolve_rules(["Linh dị/quy tắc"], ["Giả heo ăn thịt hổ"], duration=30, disabled_advisory=("U19",))

    # Exact match with Codex build_contract
    direct_codex = codex_build_contract(["Linh dị/quy tắc"], ["Giả heo ăn thịt hổ"], 30, disabled=("U19",))
    assert snap.codex_contract == direct_codex

    # Codex render_contract works seamlessly on snap.codex_contract
    ctx = SimpleNamespace(chapter_outline=SimpleNamespace(ordinal=2))
    rendered_codex = codex_render_contract(snap.codex_contract, "P06", (ctx,))
    assert "LD03 " in rendered_codex

    # Seamless conversion to Wave 0 StoryWritingContractExt
    contract_ext = snap.to_story_writing_contract("story-q1-001", prompt_versions={"P06": 2})
    assert contract_ext.story_id == "story-q1-001"
    assert contract_ext.codex_contract == direct_codex
    assert "GD_LD_01" in contract_ext.mandatory_rules
    assert "TR_GH_01" in contract_ext.mandatory_rules
    assert "GD_LD_05" in contract_ext.advisory_rules
    assert contract_ext.model_provenance.contract_hash == contract_ext.snapshot_hash()
    assert sum(contract_ext.quality_rubric.values()) == 100
