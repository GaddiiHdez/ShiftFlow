import uuid
from typing import Literal

from pydantic import BaseModel, Field


class ContractInput(BaseModel):
    contract_type: Literal["TC", "TP"]
    weekly_minutes: int = Field(ge=0, le=10080)
    workdays: int = Field(ge=0, le=7)
    rest_days: int = Field(ge=0, le=7)


class ContractResponse(BaseModel):
    id: uuid.UUID
    contract_type: str
    weekly_minutes: int
    workdays: int
    rest_days: int
    active: bool


class EmployeeCreate(BaseModel):
    employee_code: str = Field(min_length=1, max_length=32)
    display_name: str = Field(min_length=1, max_length=160)
    position_id: uuid.UUID
    active: bool = True
    contract: ContractInput
    skill_ids: list[uuid.UUID] = Field(default_factory=list)
    eligible_area_ids: list[uuid.UUID] = Field(default_factory=list)
    allowed_weekdays: list[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4, 5, 6])


class EmployeeUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=160)
    position_id: uuid.UUID | None = None
    active: bool | None = None
    contract: ContractInput | None = None
    skill_ids: list[uuid.UUID] | None = None
    eligible_area_ids: list[uuid.UUID] | None = None
    allowed_weekdays: list[int] | None = None


class EmployeeResponse(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    employee_code: str
    display_name: str
    position_id: uuid.UUID
    position_name: str
    primary_area_id: uuid.UUID
    primary_area_code: str
    primary_area_name: str
    active: bool
    contract: ContractResponse | None
    skill_ids: list[uuid.UUID]
    skill_codes: list[str]
    eligible_area_ids: list[uuid.UUID]
    allowed_weekdays: list[int]


class EmployeeListResponse(BaseModel):
    items: list[EmployeeResponse]
    total: int
    limit: int
    offset: int
