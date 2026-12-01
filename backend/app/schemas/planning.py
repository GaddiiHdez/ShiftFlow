import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.domain.rules import RuleInputSchema


class CoverageCreate(BaseModel):
    area_id: uuid.UUID
    weekday: int | None = Field(default=None, ge=0, le=6)
    specific_date: date | None = None
    start_minute: int = Field(ge=0, lt=1440)
    end_minute: int = Field(gt=0, le=2880)
    minimum: int = Field(ge=0, le=100)
    desired: int = Field(ge=0, le=100)

    @model_validator(mode="after")
    def validate_cov(self) -> "CoverageCreate":
        if self.end_minute <= self.start_minute:
            raise ValueError("El fin de cobertura debe ser posterior al inicio.")
        if self.desired < self.minimum:
            raise ValueError("La cobertura deseada no puede ser menor que la mínima.")
        if self.weekday is None and self.specific_date is None:
            raise ValueError("Debe especificar weekday o specific_date.")
        return self


class CoverageResponse(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    area_id: uuid.UUID
    weekday: int | None
    specific_date: date | None
    start_minute: int
    end_minute: int
    minimum: int
    desired: int


class OperatingHourCreate(BaseModel):
    area_id: uuid.UUID | None = None
    weekday: int | None = Field(default=None, ge=0, le=6)
    specific_date: date | None = None
    start_minute: int = Field(ge=0, lt=1440)
    end_minute: int = Field(gt=0, le=2880)
    closed: bool = False


class OperatingHourResponse(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    area_id: uuid.UUID | None
    weekday: int | None
    specific_date: date | None
    start_minute: int
    end_minute: int
    closed: bool


class AbsenceCreate(BaseModel):
    employee_id: uuid.UUID
    date_from: date
    date_to: date
    kind: str = Field(min_length=2, max_length=48)
    approved: bool = True
    target_adjustment_minutes: int = Field(default=0, ge=0, le=10080)
    justified_minutes: int = Field(default=0, ge=0, le=10080)
    restricted_note: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_dates(self) -> "AbsenceCreate":
        if self.date_to < self.date_from:
            raise ValueError("date_to no puede ser anterior a date_from.")
        return self


class AbsenceResponse(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    employee_id: uuid.UUID
    date_from: date
    date_to: date
    kind: str
    approved: bool
    target_adjustment_minutes: int
    justified_minutes: int
    restricted_note: str | None = None


class RuleCreate(RuleInputSchema):
    pass


class RuleResponse(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    rule_type: str
    scope: str
    parameters: dict[str, Any]
    priority: str
    weight: int
    valid_from: date | None
    valid_to: date | None
    enabled: bool
    version: int


class TaskCreate(BaseModel):
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=120)
    area_id: uuid.UUID
    skill_id: uuid.UUID | None = None
    exclusive: bool = True
    duration_minutes: int = Field(gt=0, le=480)
    required_count: int = Field(default=1, ge=0, le=20)
    window_start: int = Field(ge=0, lt=1440)
    window_end: int = Field(gt=0, le=2880)
    required_shift_start: int | None = Field(default=None, ge=0, lt=1440)
    rotation_priority: Literal["hard", "soft", "none"] = "soft"


class TaskResponse(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    code: str
    name: str
    area_id: uuid.UUID
    skill_id: uuid.UUID | None
    exclusive: bool
    duration_minutes: int
    required_count: int
    window_start: int
    window_end: int
    required_shift_start: int | None
    rotation_priority: str
    active: bool


class ScheduleCreate(BaseModel):
    week_start: date


class TaskAssignmentResponse(BaseModel):
    id: uuid.UUID
    task_id: uuid.UUID
    start_minute: int
    end_minute: int


class ScheduleAssignmentResponse(BaseModel):
    id: uuid.UUID
    employee_id: uuid.UUID
    work_date: date
    shift_template_id: uuid.UUID | None
    effective_area_id: uuid.UUID | None
    start_minute: int | None
    end_minute: int | None
    breaks: list[dict[str, Any]]
    status: str
    locked: bool
    task_assignments: list[TaskAssignmentResponse] = []


class ScheduleResponse(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    week_start: date
    version: int
    status: str
    parent_id: uuid.UUID | None
    snapshot_hash: str
    revision: int
    published_at: datetime | None
    assignments: list[ScheduleAssignmentResponse] = []


class GenerateScheduleRequest(BaseModel):
    mode: Literal["full", "partial"] = "full"
    expected_revision: int = Field(ge=1)
    time_limit_seconds: int = Field(default=30, ge=1, le=300)
    auto_process: bool = True


class GenerationJobResponse(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    schedule_id: uuid.UUID
    mode: str
    expected_revision: int
    time_limit_seconds: int
    status: str
    cancel_requested: bool
    diagnostics: list[dict[str, Any]]
    solver_metrics: dict[str, Any]
    result_payload: dict[str, Any] | None = None
    started_at: datetime | None
    finished_at: datetime | None


class ValidationApiResponse(BaseModel):
    valid: bool
    errors: list[dict[str, Any]]
    warnings: list[dict[str, Any]]
    metrics: dict[str, Any]
    revision: int


class AssignmentPatchRequest(BaseModel):
    expected_revision: int = Field(ge=1)
    status: Literal[
        "WORK",
        "REST",
        "APPROVED_ABSENCE",
        "SPECIAL_LEAVE",
        "LEAVE",
        "NOT_SCHEDULED",
    ]
    shift_template_id: uuid.UUID | None = None
    effective_area_id: uuid.UUID | None = None
    start_minute: int | None = Field(default=None, ge=0, lt=1440)
    end_minute: int | None = Field(default=None, gt=0, le=2880)
    breaks: list[dict[str, Any]] = Field(default_factory=list)
    locked: bool = False


class AssignmentUpsertRequest(AssignmentPatchRequest):
    employee_id: uuid.UUID
    work_date: date


class AssignmentMutationResponse(BaseModel):
    assignment: ScheduleAssignmentResponse
    validation: ValidationApiResponse


class SwapAssignmentsRequest(BaseModel):
    expected_revision: int = Field(ge=1)
    work_date: date
    employee_a_id: uuid.UUID
    employee_b_id: uuid.UUID


class TaskAssignmentCreateRequest(BaseModel):
    expected_revision: int = Field(ge=1)
    schedule_assignment_id: uuid.UUID
    task_id: uuid.UUID
    start_minute: int = Field(ge=0, lt=1440)
    end_minute: int = Field(gt=0, le=2880)


class PublishScheduleRequest(BaseModel):
    expected_revision: int = Field(ge=1)


class CloneScheduleRequest(BaseModel):
    target_week_start: date | None = None
