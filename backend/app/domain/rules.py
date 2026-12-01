from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

ALLOWED_RULE_TYPES = {
    "weekly_minutes",
    "workdays",
    "rest_day",
    "absence",
    "allowed_shift_types",
    "required_work",
    "required_start",
    "required_end",
    "shift_mix",
    "coverage",
    "skill_required",
    "incompatible_pair",
    "min_rest_between",
    "task_required",
    "max_consecutive_days",
    "prefer_rotation",
    "prefer_shift",
    "prefer_coverage",
    "lock_assignment",
}


class RuleInputSchema(BaseModel):
    """Validación tipada para reglas configurables en ShiftFlow."""

    rule_type: str
    scope: Literal["branch", "area", "employee", "pair"] = "employee"
    parameters: dict[str, Any] = Field(default_factory=dict)
    priority: Literal["hard", "soft"] = "hard"
    weight: int = Field(default=10, ge=0, le=10000)
    valid_from: date | None = None
    valid_to: date | None = None
    enabled: bool = True

    @model_validator(mode="after")
    def validate_rule(self) -> "RuleInputSchema":
        if self.rule_type not in ALLOWED_RULE_TYPES:
            raise ValueError(f"Tipo de regla desconocido: {self.rule_type}")

        p = self.parameters
        if self.valid_from and self.valid_to and self.valid_to < self.valid_from:
            raise ValueError("La fecha fin de vigencia no puede ser anterior al inicio.")

        if self.rule_type in {"rest_day", "required_work"}:
            wd = p.get("weekday")
            if not isinstance(wd, int) or not (0 <= wd <= 6):
                raise ValueError(f"{self.rule_type} requiere 'weekday' entero entre 0 y 6.")
            if not p.get("employee_ids"):
                raise ValueError(f"{self.rule_type} requiere al menos un colaborador.")

        elif self.rule_type == "required_start":
            wd = p.get("weekday")
            sm = p.get("start_minute")
            if not isinstance(wd, int) or not (0 <= wd <= 6):
                raise ValueError("required_start requiere 'weekday' entre 0 y 6.")
            if not isinstance(sm, int) or not (0 <= sm < 1440):
                raise ValueError("required_start requiere 'start_minute' válido.")
            if not p.get("employee_ids"):
                raise ValueError("required_start requiere 'employee_ids'.")

        elif self.rule_type == "required_end":
            wd = p.get("weekday")
            em = p.get("end_minute")
            if not isinstance(wd, int) or not (0 <= wd <= 6):
                raise ValueError("required_end requiere 'weekday' entre 0 y 6.")
            if not isinstance(em, int) or not (0 < em <= 2880):
                raise ValueError("required_end requiere 'end_minute' válido.")
            if not p.get("employee_ids"):
                raise ValueError("required_end requiere 'employee_ids'.")

        elif self.rule_type == "allowed_shift_types":
            wd = p.get("weekday")
            types = p.get("types")
            if not isinstance(wd, int) or not (0 <= wd <= 6):
                raise ValueError("allowed_shift_types requiere 'weekday' entre 0 y 6.")
            if (
                not isinstance(types, list)
                or not types
                or not set(types).issubset({"day", "mixed", "night"})
            ):
                raise ValueError("allowed_shift_types requiere 'types' dentro de day/mixed/night.")

        elif self.rule_type == "incompatible_pair":
            emp_ids = p.get("employee_ids", [])
            if not isinstance(emp_ids, list) or len(emp_ids) != 2 or emp_ids[0] == emp_ids[1]:
                raise ValueError(
                    "incompatible_pair requiere exactamente 2 colaboradores distintos."
                )

        elif self.rule_type == "min_rest_between":
            mins = p.get("minutes")
            if not isinstance(mins, int) or mins < 0 or mins > 1440:
                raise ValueError("min_rest_between requiere 'minutes' entre 0 y 1440.")

        elif self.rule_type == "max_consecutive_days":
            days = p.get("days")
            if not isinstance(days, int) or not (1 <= days <= 14):
                raise ValueError("max_consecutive_days requiere 'days' entre 1 y 14.")

        elif self.rule_type == "shift_mix":
            mode = p.get("mode", "classification")
            if mode not in {"classification", "duration"}:
                raise ValueError("shift_mix 'mode' debe ser 'classification' o 'duration'.")

        return self
