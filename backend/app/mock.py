"""Offline contract probe. No generated story, usage or media."""

from typing import Literal
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class Batch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quantity: int = Field(default=1, ge=1, le=20, strict=True)
    duration: int = Field(default=45, ge=30, le=60, strict=True)
    mode: Literal["semi"] = "semi"
    outputs: list[Literal["audio", "mp3", "wav", "16:9", "9:16"]] = Field(
        default=["audio"], min_length=1, max_length=2
    )
    budget_usd: Decimal = Field(
        default=Decimal(0), ge=0, max_digits=12, decimal_places=6
    )
    genre: str = Field(default="Tự động", min_length=1, max_length=80)
    voice_profile_id: str | None = Field(None, max_length=80)
    template_id: str | None = Field(None, max_length=80)


STAGES = ("CONFIG", "MOCK", "MANIFEST")


class MockGateway:
    def run(self, stage, config, previous):
        batch = Batch.model_validate_json(config)
        if stage == "CONFIG":
            return {"simulation": True, "config": batch.model_dump(mode="json")}
        if not previous or previous.get("simulation") is not True:
            raise ValueError("Invalid simulation input")
        if stage == "MOCK":
            return {
                "simulation": True,
                "target_units": batch.duration * 230,
                "genre": previous["config"]["genre"],
            }
        if stage == "MANIFEST":
            return {
                "simulation": True,
                "plan": previous,
                "outputs": batch.outputs,
                "media": [],
                "cost_microusd": 0,
            }
        raise ValueError("Unknown stage")
