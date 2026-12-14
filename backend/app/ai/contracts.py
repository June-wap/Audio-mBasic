import json
from dataclasses import dataclass
from decimal import Decimal
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator
from jsonschema import Draft202012Validator, SchemaError

from ..core.execution_contract import AuthMode, ConnectionMode

Money = Annotated[Decimal, Field(ge=0, le=1000000, decimal_places=6)]
Name = Annotated[str, Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,119}$")]


class Fault(Exception):
    def __init__(self, code, message, status=400, delay=0):
        self.code, self.status, self.delay = code, status, delay
        super().__init__(message)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class Provider(Input):
    kind: Literal["mock", "openai", "gemini", "local_llm", "openai_account"]
    timeout: int = Field(30, ge=1, le=180)
    rpm: int = Field(20, ge=1, le=10000)
    budget: Money = Decimal(0)
    enabled: bool = False
    api_key: SecretStr | None = None
    auth_mode: AuthMode | None = None
    base_url: str | None = None


class Model(Input):
    provider: Name
    name: Annotated[str, Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,119}$")]
    input_price: Money
    output_price: Money


class Route(Input):
    task: Name
    primary_model: Name
    fallback_model: Name | None = None
    allow_fallback: bool = False
    allow_paid_fallback: bool = False
    execution_mode: ConnectionMode | None = None


def local_schema(value):
    if isinstance(value, dict):
        for key, child in value.items():
            if key in ("$ref", "$dynamicRef", "$recursiveRef", "$id", "$schema"):
                raise ValueError("Only inline schemas supported")
            local_schema(child)
    elif isinstance(value, list):
        for child in value:
            local_schema(child)


class Request(Input):
    mock_scenario: Literal[
        "success", "schema_error", "timeout", "rate_limit", "incomplete"
    ] = "success"
    single_attempt: bool = False
    task: Name
    prompt: str = Field(min_length=1, max_length=50000)
    max_tokens: int = Field(512, ge=16, le=32768)
    output_schema: dict | None = None
    # Bind consent to the exact route displayed by the caller.
    approved_models: list[Name] = Field(default_factory=list, max_length=2)

    @model_validator(mode="after")
    def validate_schema(self):
        if self.output_schema is not None:
            if len(json.dumps(self.output_schema)) > 16000:
                raise ValueError("Schema too large")
            local_schema(self.output_schema)
            try:
                Draft202012Validator.check_schema(self.output_schema)
            except SchemaError:
                raise ValueError("Invalid schema") from None
        return self


@dataclass(frozen=True)
class Reply:
    text: str
    inputs: int
    outputs: int
    complete: bool = True
