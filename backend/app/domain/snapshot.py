import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from typing import Any, Literal

from app.domain.shifts import BreakSegment, ShiftPolicyConfig

AssignmentStatus = Literal[
    "WORK",
    "REST",
    "APPROVED_ABSENCE",
    "SPECIAL_LEAVE",
    "LEAVE",
    "NOT_SCHEDULED",
]


@dataclass(frozen=True)
class EmployeeSnapshot:
    id: str
    employee_code: str
    display_name: str
    primary_area_id: str
    eligible_area_ids: tuple[str, ...]
    contract_type: str
    contract_minutes: int
    contract_workdays: int
    contract_rest_days: int
    skills: tuple[str, ...]
    allowed_weekdays: tuple[int, ...]
    active: bool = True


@dataclass(frozen=True)
class ShiftTemplateSnapshot:
    id: str
    code: str
    start_minute: int
    end_minute: int
    break_segments: tuple[BreakSegment, ...] = ()
    approved: bool = True
    active: bool = True
    valid_from: date | None = None
    valid_to: date | None = None


@dataclass(frozen=True)
class CoverageSlotSnapshot:
    id: str
    area_id: str
    weekday: int | None
    specific_date: date | None
    start_minute: int
    end_minute: int
    minimum: int
    desired: int


@dataclass(frozen=True)
class OperatingHourSnapshot:
    area_id: str | None
    weekday: int | None
    specific_date: date | None
    start_minute: int
    end_minute: int
    closed: bool = False


@dataclass(frozen=True)
class AbsenceSnapshot:
    id: str
    employee_id: str
    date_from: date
    date_to: date
    kind: str
    approved: bool
    target_adjustment_minutes: int
    justified_minutes: int


@dataclass(frozen=True)
class RuleSnapshot:
    id: str
    rule_type: str
    scope: str
    parameters: dict[str, Any]
    priority: Literal["hard", "soft"] = "hard"
    weight: int = 10
    valid_from: date | None = None
    valid_to: date | None = None
    enabled: bool = True


@dataclass(frozen=True)
class TaskSnapshot:
    id: str
    code: str
    name: str
    area_id: str
    skill_id: str | None
    exclusive: bool
    duration_minutes: int
    required_count: int
    window_start: int
    window_end: int
    required_shift_start: int | None = None
    rotation_priority: str = "soft"


@dataclass(frozen=True)
class BoundaryAssignmentSnapshot:
    """Asignación de semana anterior o siguiente para validar descanso y solapamiento."""

    employee_id: str
    work_date: date
    start_minute: int
    end_minute: int
    effective_area_id: str


@dataclass(frozen=True)
class AssignmentDTO:
    employee_id: str
    work_date: date
    status: AssignmentStatus
    shift_template_id: str | None = None
    effective_area_id: str | None = None
    start_minute: int | None = None
    end_minute: int | None = None
    breaks: tuple[BreakSegment, ...] = ()
    locked: bool = False


@dataclass(frozen=True)
class TaskAssignmentDTO:
    employee_id: str
    work_date: date
    task_id: str
    start_minute: int
    end_minute: int


@dataclass(frozen=True)
class DiagnosticItem:
    code: str
    severity: Literal["error", "warning"]
    rule_id: str | None
    employee_ids: tuple[str, ...]
    area_id: str | None
    work_date: date | None
    interval: str | None
    message: str
    suggestions: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "rule_id": self.rule_id,
            "employee_ids": list(self.employee_ids),
            "area_id": self.area_id,
            "date": self.work_date.isoformat() if self.work_date else None,
            "interval": self.interval,
            "message": self.message,
            "suggestions": list(self.suggestions),
        }


@dataclass(frozen=True)
class ValidationResult:
    valid: bool
    errors: tuple[DiagnosticItem, ...]
    warnings: tuple[DiagnosticItem, ...]
    metrics: dict[str, Any]


@dataclass(frozen=True)
class PlanningSnapshot:
    branch_id: str
    timezone: str
    week_start: date
    policy: ShiftPolicyConfig
    employees: tuple[EmployeeSnapshot, ...]
    shift_templates: tuple[ShiftTemplateSnapshot, ...]
    coverage_requirements: tuple[CoverageSlotSnapshot, ...]
    operating_hours: tuple[OperatingHourSnapshot, ...] = ()
    absences: tuple[AbsenceSnapshot, ...] = ()
    rules: tuple[RuleSnapshot, ...] = ()
    tasks: tuple[TaskSnapshot, ...] = ()
    boundary_assignments: tuple[BoundaryAssignmentSnapshot, ...] = ()
    boundary_data_available: bool = False
    locked_assignments: tuple[AssignmentDTO, ...] = ()
    previous_assignments: tuple[AssignmentDTO, ...] = ()
    horizon_days: int = 7
    enforce_weekly_targets: bool = True
    exempt_coverage_areas: tuple[str, ...] = ("CLEAN",)
    meta: dict[str, Any] = field(default_factory=dict)

    def horizon_dates(self) -> list[date]:
        return [self.week_start + timedelta(days=i) for i in range(self.horizon_days)]

    def to_dict(self) -> dict[str, Any]:
        def _default(obj: Any) -> Any:
            if isinstance(obj, date):
                return obj.isoformat()
            raise TypeError(f"Tipo no serializable: {type(obj)}")

        raw = asdict(self)
        return json.loads(json.dumps(raw, default=_default))

    def compute_hash(self) -> str:
        payload = json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()
