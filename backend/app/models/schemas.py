from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator


class ExceptionRecord(BaseModel):
    id: str
    uetr: str
    amount: float
    currency: str
    tier: Literal[1, 2, 3]
    status: str
    rule_id: str
    raw_xml: str
    repaired_xml: str
    xpath: str
    rule_citation: str
    confidence: float = Field(ge=0, le=1)
    reference_source: str
    rationale: str
    blocked_reason: str | None = None
    investigation_xml: str | None = None
    maker: str | None = None
    checker: str | None = None


class Controls(BaseModel):
    global_auto_repair_kill_switch: bool = False
    shadow_mode: bool = False
    updated_at: datetime


class ControlsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    global_auto_repair_kill_switch: bool | None = None
    shadow_mode: bool | None = None

    @field_validator("global_auto_repair_kill_switch", "shadow_mode")
    @classmethod
    def must_include_bool_when_provided(cls, value: bool | None) -> bool | None:
        return value


class DecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    maker_id: str = Field(min_length=1, max_length=128)
    checker_id: str = Field(min_length=1, max_length=128)

    @field_validator("maker_id", "checker_id")
    @classmethod
    def strip_operator_id(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("operator ID cannot be blank")
        return value


class DecisionResponse(BaseModel):
    uetr: str
    status: str
    maker_id: str
    checker_id: str
    audit_event: dict[str, Any]


class AuditResponse(BaseModel):
    case_id: str
    uetr: str
    generated_at: datetime
    rule_id: str
    confidence: float
    decision: str
    events: list[dict[str, Any]]
    record_integrity: Literal["append-only"] = "append-only"


class ResetResponse(BaseModel):
    status: Literal["reset"] = "reset"
    exceptions: int
    controls: Controls

