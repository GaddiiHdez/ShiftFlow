import uuid
from datetime import date
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field, field_validator


class BranchCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    timezone: str = Field(default="America/Mazatlan", max_length=64)
    locale: str = Field(default="es-MX", max_length=16)

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, v: str) -> str:
        try:
            ZoneInfo(v)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Zona horaria inválida: {v}") from exc
        return v


class BranchUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    timezone: str | None = Field(default=None, max_length=64)
    locale: str | None = Field(default=None, max_length=16)
    active: bool | None = None

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, v: str | None) -> str | None:
        if v is not None:
            try:
                ZoneInfo(v)
            except ZoneInfoNotFoundError as exc:
                raise ValueError(f"Zona horaria inválida: {v}") from exc
        return v


class BranchResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    timezone: str
    locale: str
    active: bool
    role: str | None = None


class AreaCreate(BaseModel):
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=120)


class AreaUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    active: bool | None = None


class AreaResponse(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    code: str
    name: str
    active: bool


class PositionCreate(BaseModel):
    area_id: uuid.UUID
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=120)


class PositionUpdate(BaseModel):
    area_id: uuid.UUID | None = None
    name: str | None = Field(default=None, min_length=1, max_length=120)
    active: bool | None = None


class PositionResponse(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    area_id: uuid.UUID
    code: str
    name: str
    active: bool


class SkillCreate(BaseModel):
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=120)


class SkillUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    active: bool | None = None


class SkillResponse(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    code: str
    name: str
    active: bool


class PolicyResponse(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    version: int
    effective_from: date
    config: dict[str, Any]
    review_required: bool


class PolicyUpdate(BaseModel):
    effective_from: date | None = None
    config: dict[str, Any]
    review_required: bool | None = None
