import uuid
from datetime import date

from pydantic import BaseModel, Field, model_validator


class BreakSegmentSchema(BaseModel):
    start_minute: int = Field(ge=0, le=2880)
    end_minute: int = Field(gt=0, le=2880)
    paid: bool = False
    counts_for_coverage: bool = False

    @model_validator(mode="after")
    def validate_range(self) -> "BreakSegmentSchema":
        if self.end_minute <= self.start_minute:
            raise ValueError("El fin de la pausa debe ser posterior al inicio.")
        return self


class ShiftTemplateCreate(BaseModel):
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=120)
    start_minute: int = Field(ge=0, lt=1440)
    end_minute: int = Field(gt=0, le=2880)
    break_segments: list[BreakSegmentSchema] = Field(default_factory=list)
    approved: bool = True
    active: bool = True
    valid_from: date | None = None
    valid_to: date | None = None

    @model_validator(mode="after")
    def validate_times(self) -> "ShiftTemplateCreate":
        if self.end_minute <= self.start_minute:
            raise ValueError("El fin del turno debe ser posterior al inicio.")
        return self


class ShiftTemplateUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    start_minute: int | None = Field(default=None, ge=0, lt=1440)
    end_minute: int | None = Field(default=None, gt=0, le=2880)
    break_segments: list[BreakSegmentSchema] | None = None
    approved: bool | None = None
    active: bool | None = None
    valid_from: date | None = None
    valid_to: date | None = None


class ShiftTemplateResponse(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    code: str
    name: str
    start_minute: int
    end_minute: int
    break_segments: list[BreakSegmentSchema]
    approved: bool
    active: bool
    valid_from: date | None
    valid_to: date | None
    gross_minutes: int
    unpaid_break_minutes: int
    computed_minutes: int
    day_minutes: int
    night_minutes: int
    classification: str
    max_allowed_minutes: int
    is_valid_for_policy: bool
    policy_errors: list[str]
