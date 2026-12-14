"""Versioned V1.2 rule packs. Rendering reads only the snapshot pinned to the job."""
import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .context import count
from .validators import LIMITS

Text = Annotated[str, Field(min_length=1)]
Version = Annotated[str, Field(pattern=r"^\d+\.\d+\.\d+$")]


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str = Field(pattern=r"^[A-Z]{1,2}\d{2}$")
    name: Text
    description: Text
    category: Literal["universal", "genre", "trope", "structure", "character_world", "audio"]
    genre: str
    trope: str
    version: Version
    mandatory: bool
    severity: Literal["high", "medium", "low", "critical"]
    rubric: Text
    stages: list[Annotated[str, Field(pattern=r"^P(0[1-9]|10)$")]] = Field(min_length=1)
    duration: Literal[30, 45, 60] | None
    positive_examples: list[Text] = Field(min_length=1)
    negative_examples: list[Text] = Field(min_length=1)
    validation_method: Literal["review", "sentence_length", "paragraph_repeat", "name_presence", "similarity"]
    evidence_requirements: Text
    rewrite_instructions: Text
    conflict_resolution: Literal["block", "defer_to_mandatory"]


class Registry(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: Version
    genres: list[Text]
    tropes: list[Text]
    conflicts: list[list[Text]]
    rules: list[Rule]

    @model_validator(mode="after")
    def verify(self):
        names = self.genres + self.tropes
        if len(set(names)) != len(names) or len({r.id for r in self.rules}) != len(self.rules):
            raise ValueError("Trùng tên nhóm hoặc ID quy tắc.")
        if any(len(set(pair)) != 2 or len(pair) != 2 or not set(pair) <= set(names) for pair in self.conflicts):
            raise ValueError("Ma trận xung đột không hợp lệ.")
        if set(names) != {r.genre or r.trope for r in self.rules if r.genre or r.trope}:
            raise ValueError("Thiếu nhóm quy tắc.")
        for r in self.rules:
            if (r.rubric not in LIMITS or r.version != self.version
                or bool(r.genre) != (r.category == "genre") or bool(r.trope) != (r.category == "trope")
                or bool(r.duration) != (r.category == "structure")
                or r.genre and r.genre not in self.genres or r.trope and r.trope not in self.tropes
                or r.mandatory != (r.conflict_resolution == "block")):
                raise ValueError("Sai nhóm, phiên bản hoặc mức ưu tiên " + r.id)
        return self


@lru_cache(maxsize=1)
def _registry():
    return Registry.model_validate_json(Path(__file__).with_suffix(".json").read_bytes())


def catalog():
    return _registry().model_dump(mode="json")


def build_contract(genres, tropes, duration, disabled=()):
    source = _registry()
    if (not genres or type(duration) is not int or duration not in (30, 45, 60)
        or not set(genres) <= set(source.genres) or not set(tropes) <= set(source.tropes)
        or len(set(genres)) != len(genres) or len(set(tropes)) != len(tropes)):
        raise ValueError("Tổ hợp thể loại, mô típ hoặc thời lượng không hợp lệ.")
    selected = set(genres) | set(tropes)
    for pair in source.conflicts:
        if set(pair) <= selected:
            raise ValueError("Cần giải quyết xung đột giữa " + " và ".join(pair))
    active = [r for r in source.rules if (not r.genre or r.genre in genres)
              and (not r.trope or r.trope in tropes) and r.duration in (None, duration)]
    if not set(disabled) <= {r.id for r in active if not r.mandatory}:
        raise ValueError("Chỉ được tắt quy tắc khuyến nghị đang áp dụng.")
    active = [r for r in active if r.id not in disabled]
    chapters = count(duration)
    return dict(
        genres=list(genres), tropes=list(tropes), duration=duration, target_units=duration * 230,
        structure=dict(chapters=chapters, climax=chapters-1, ending=chapters),
        versions={"registry": source.version, **{r.genre or r.trope or r.category: r.version for r in active}},
        rules=[r.model_dump(mode="json") for r in active],
        character_constraints=[r.description for r in active if r.rubric == "character"],
        world_constraints=[r.description for r in active if r.rubric == "logic"],
        style=[r.description for r in active if r.rubric == "audio_prose"],
        rubric=LIMITS.copy(), mandatory_plot=[r.id for r in active if r.mandatory],
        disabled=list(disabled),
    )


def render_contract(contract, task, args=()):
    if task in ("P11", "P12", "P13"):
        return ""
    stage_rules = [r for r in contract["rules"] if task in r["stages"]]
    if task == "P06" and args:
        ordinal = args[0].chapter_outline.ordinal
        if ordinal != 1:
            stage_rules = [r for r in stage_rules if r["rubric"] != "hook"]
        if ordinal == contract["structure"]["ending"]:
            stage_rules += [r for r in contract["rules"] if r["rubric"] == "ending" and r not in stage_rules]
    lines = [f"\nQuy tắc {contract['versions']['registry']} · " + ", ".join(contract["genres"] + contract["tropes"]),
             f"{contract['duration']} phút, {contract['target_units']} đơn vị, "
             f"{contract['structure']['chapters']} chương, cao trào dự kiến chương {contract['structure']['climax']}.",
             "! bắt buộc, ? khuyến nghị. Ưu tiên quy tắc bắt buộc."]
    if task in ("P08", "P09"):
        lines.append("Với mỗi lỗi ghi ID quy tắc ở đầu required_action và trích đúng bằng chứng.")
    if task == "P09":
        lines.append(json.dumps(contract["rubric"], ensure_ascii=False))
    for rule in stage_rules:
        mark = "!" if rule["mandatory"] else "?"
        group = " " + rule["rubric"] if task == "P09" else ""
        lines.append(f"{mark}{rule['id']}{group} {rule['description']}")
    if contract.get("extension_snapshot_hash"):
        from .quality_ext.genre_rules_ext import get_extended_registry
        reg = get_extended_registry()
        snap = reg.resolve_rules(
            contract["genres"],
            contract.get("tropes", []),
            contract["duration"],
            disabled_advisory=tuple(contract.get("disabled", ())),
        )
        ordinal = args[0].chapter_outline.ordinal if (task == "P06" and args) else None
        selected = reg.select_relevant_rules(
            snap, task, chapter_ordinal=ordinal,
            total_chapters=contract["structure"]["chapters"],
        )
        ext_only = [r for r in selected if r.source != "codex"][:6]
        if ext_only:
            lines.append("\nQuy tắc mở rộng chuyên sâu:")
            for r in ext_only:
                mark = "!" if r.mandatory else "?"
                tag = "DET" if r.execution_kind == "deterministic" else ("SEM" if r.execution_kind == "semantic" else "ADV")
                lines.append(f"{mark}[{tag}] {r.id} ({r.rubric}): {r.description}")
    return "\n".join(lines)


def build_extended_contract(genres, tropes, duration, disabled=()):
    """CR-Q1-001: Opt-in extended contract pinning 244-rule Q1 snapshot alongside Codex v1.0.0."""
    from .quality_ext.genre_rules_ext import get_extended_registry
    base = build_contract(genres, tropes, duration, disabled=disabled)
    snap = get_extended_registry().resolve_rules(genres, tropes, duration, disabled_advisory=disabled)
    base["extension_snapshot_hash"] = snap.snapshot_hash
    base["extension_versions"] = dict(snap.extension_versions)
    return base
