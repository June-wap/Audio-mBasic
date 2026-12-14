"""Q5 Golden Dataset Infrastructure (Offline Local JSON/JSONL Storage).

Manages Owner-accepted writing specimens with strict anti-leakage isolation
between ``split="prompt_example"`` and ``split="holdout_eval"``.

Policy guarantees:
- Supports specimen types: golden_story, hook, plot_twist, dialogue, ending,
  negative_example.
- Admission requires explicit ``license_or_rights`` AND ``owner_approved=True``.
- ``get_prompt_examples()`` NEVER returns ``holdout_eval`` items.
- Content hash collision across splits is rejected to prevent data leakage.
- 100% offline local storage; zero network calls, zero LIVE generation.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SpecimenType = Literal[
    "golden_story",
    "hook",
    "plot_twist",
    "dialogue",
    "ending",
    "negative_example",
]
DatasetSplit = Literal["prompt_example", "holdout_eval"]
SourceOrigin = Literal["owner_authored", "owner_licensed", "synthetic_mock"]

_INVALID_RIGHTS_VALUES: frozenset[str] = frozenset(
    {
        "",
        "none",
        "null",
        "n/a",
        "na",
        "unknown",
        "unlicensed",
        "scraped",
        "todo",
        "tbd",
    }
)


def _content_digest(text: str) -> str:
    normalized = " ".join(text.strip().split()).casefold()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


class GoldenSpecimen(BaseModel):
    """Canonical schema for an Owner-curated golden or negative specimen."""

    model_config = ConfigDict(extra="forbid")

    specimen_id: str = Field(min_length=1)
    specimen_type: SpecimenType
    split: DatasetSplit
    genre: str = Field(min_length=1)
    title: str = Field(min_length=1)
    content: str = Field(min_length=1)
    rationale: str = Field(min_length=1)
    quality_tags: list[str] = Field(default_factory=list)
    license_or_rights: str = Field(min_length=1)
    owner_approved: bool = False
    approved_by: str = ""
    source_origin: SourceOrigin = "owner_authored"
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    content_sha256: str = ""

    @model_validator(mode="after")
    def _validate_rights_and_digest(self) -> "GoldenSpecimen":
        if self.license_or_rights.strip().casefold() in _INVALID_RIGHTS_VALUES:
            raise ValueError(
                "license_or_rights must specify explicit valid rights/license; "
                "unlicensed or placeholder values are forbidden."
            )
        if not self.content_sha256:
            self.content_sha256 = _content_digest(self.content)
        return self


class GoldenDatasetStore:
    """Local JSONL/JSON manager enforcing rights admission & split isolation."""

    def __init__(self, storage_path: str | Path) -> None:
        self.storage_path = Path(storage_path)
        self._items: dict[str, GoldenSpecimen] = {}
        if self.storage_path.exists():
            self.load()

    def load(self) -> None:
        """Load specimens from local JSONL or JSON file."""
        self._items.clear()
        if not self.storage_path.exists():
            return
        raw = self.storage_path.read_text(encoding="utf-8").strip()
        if not raw:
            return
        if self.storage_path.suffix.lower() == ".json":
            payload = json.loads(raw)
            records = payload if isinstance(payload, list) else payload.get("items", [])
            for rec in records:
                item = GoldenSpecimen.model_validate(rec)
                self._items[item.specimen_id] = item
        else:
            for line in raw.splitlines():
                line = line.strip()
                if not line:
                    continue
                item = GoldenSpecimen.model_validate_json(line)
                self._items[item.specimen_id] = item

    def save(self) -> None:
        """Persist specimens deterministically to local JSONL or JSON file."""
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        ordered = [self._items[k] for k in sorted(self._items.keys())]
        if self.storage_path.suffix.lower() == ".json":
            serialized = json.dumps(
                [item.model_dump(mode="json") for item in ordered],
                ensure_ascii=False,
                indent=2,
            )
            self.storage_path.write_text(serialized + "\n", encoding="utf-8")
        else:
            lines = [
                json.dumps(item.model_dump(mode="json"), ensure_ascii=False)
                for item in ordered
            ]
            self.storage_path.write_text(
                ("\n".join(lines) + "\n") if lines else "",
                encoding="utf-8",
            )

    def admit(self, specimen: GoldenSpecimen, *, persist: bool = True) -> GoldenSpecimen:
        """Admit a specimen after enforcing owner_approved, rights, and anti-leakage."""
        if not specimen.owner_approved:
            raise ValueError(
                f"Specimen '{specimen.specimen_id}' cannot be admitted without owner_approved=True."
            )
        if specimen.license_or_rights.strip().casefold() in _INVALID_RIGHTS_VALUES:
            raise ValueError(
                f"Specimen '{specimen.specimen_id}' lacks valid license_or_rights."
            )
        if specimen.specimen_id in self._items:
            raise ValueError(f"Duplicate specimen_id: '{specimen.specimen_id}'.")

        # Prevent data leakage: identical content must never exist in both splits
        for existing in self._items.values():
            if (
                existing.content_sha256 == specimen.content_sha256
                and existing.split != specimen.split
            ):
                raise ValueError(
                    f"Data leakage detected: content of '{specimen.specimen_id}' "
                    f"matches '{existing.specimen_id}' in opposite split '{existing.split}'."
                )

        self._items[specimen.specimen_id] = specimen
        if persist:
            self.save()
        return specimen

    def get_prompt_examples(
        self,
        *,
        genre: str | None = None,
        specimen_type: SpecimenType | None = None,
        limit: int = 5,
    ) -> list[GoldenSpecimen]:
        """Return ONLY owner-approved ``prompt_example`` items.

        STRICT INVARIANT: NEVER returns ``holdout_eval`` items.
        """
        genre_key = genre.strip().casefold() if genre else None
        results: list[GoldenSpecimen] = []
        for item in self._items.values():
            if item.split != "prompt_example":
                continue
            if not item.owner_approved:
                continue
            if genre_key and item.genre.strip().casefold() != genre_key:
                continue
            if specimen_type and item.specimen_type != specimen_type:
                continue
            results.append(item)
        results.sort(key=lambda x: x.specimen_id)
        return results[: max(0, limit)]

    def get_holdout_eval_set(
        self,
        *,
        genre: str | None = None,
        specimen_type: SpecimenType | None = None,
    ) -> list[GoldenSpecimen]:
        """Return ONLY owner-approved ``holdout_eval`` items for offline evaluation."""
        genre_key = genre.strip().casefold() if genre else None
        results: list[GoldenSpecimen] = []
        for item in self._items.values():
            if item.split != "holdout_eval":
                continue
            if not item.owner_approved:
                continue
            if genre_key and item.genre.strip().casefold() != genre_key:
                continue
            if specimen_type and item.specimen_type != specimen_type:
                continue
            results.append(item)
        results.sort(key=lambda x: x.specimen_id)
        return results

    def count_by_split(self) -> dict[DatasetSplit, int]:
        """Return item counts per split."""
        counts: dict[DatasetSplit, int] = {"prompt_example": 0, "holdout_eval": 0}
        for item in self._items.values():
            counts[item.split] += 1
        return counts
