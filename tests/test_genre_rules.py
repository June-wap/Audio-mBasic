"""Offline V1.2 registry and snapshot checks."""
from types import SimpleNamespace

import pytest

from backend.app.story.genre_rules import Registry, build_contract, catalog, render_contract


def test_registry_and_unique_rules():
    data = catalog()
    assert len({r["description"] for r in data["rules"] if r["category"] == "universal"}) >= 20
    for genre in data["genres"]:
        assert len({r["description"] for r in data["rules"] if r["genre"] == genre}) >= 15
    data["rules"].append(data["rules"][0])
    with pytest.raises(ValueError):
        Registry.model_validate(data)
    data = catalog()
    data["rules"][0]["version"] = "2.0.0"
    with pytest.raises(ValueError):
        Registry.model_validate(data)


@pytest.mark.parametrize("genres,tropes,disabled", [
    (["Trọng sinh", "Xuyên sách"], [], []),
    (["Linh dị/quy tắc"], ["Đọc tâm"], []),
    (["Mạt thế"], [], ["U01"]),
    (["Đô thị"], ["Mạt thế"], []),
    ([], [], []),
])
def test_conflicts(genres, tropes, disabled):
    with pytest.raises(ValueError):
        build_contract(genres, tropes, 30, disabled)


def test_snapshot_projection_and_duration(monkeypatch):
    contract = build_contract(["Trọng sinh", "Ngôn tình"], ["Báo thù", "Tích trữ"], 30, ["U19"])
    ids = {r["id"] for r in contract["rules"]}
    assert {"TS01", "NT01", "T01", "T02", "S30"} <= ids
    assert ids.isdisjoint({"U19", "S45", "LD01"})
    assert sum(contract["rubric"].values()) == 100
    assert contract["target_units"] == 6900
    monkeypatch.setattr("backend.app.story.genre_rules._registry", lambda: pytest.fail("should use snapshot"))
    ctx = SimpleNamespace(chapter_outline=SimpleNamespace(ordinal=2))
    rendered = render_contract(contract, "P06", (ctx,))
    assert "U01 " not in rendered and "TS03 " in rendered
    assert render_contract(contract, "P06", (ctx,)) == rendered
    assert render_contract(contract, "P11") == ""
