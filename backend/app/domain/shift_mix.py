from collections.abc import Iterable
from typing import Any

from app.domain.snapshot import EmployeeSnapshot, RuleSnapshot

STRICT_SHIFT_MIX_COUNTS = {"480": 3, "450": 2, "420": 1}
STRICT_WORKDAYS = sum(STRICT_SHIFT_MIX_COUNTS.values())
STRICT_WEEKLY_MINUTES = sum(
    int(minutes) * count for minutes, count in STRICT_SHIFT_MIX_COUNTS.items()
)


def strict_shift_mix_rule(
    policy: dict[str, Any], employees: Iterable[EmployeeSnapshot]
) -> RuleSnapshot | None:
    """Turn the branch policy toggle into the rule consumed by both planner and validator."""
    if policy.get("strict_shift_mix_enabled") is not True:
        return None

    eligible_ids = [
        employee.id
        for employee in employees
        if employee.active
        and employee.contract_type == "TC"
        and employee.contract_workdays == STRICT_WORKDAYS
        and employee.contract_minutes == STRICT_WEEKLY_MINUTES
    ]
    if not eligible_ids:
        return None  # A shift_mix with no employee IDs would apply branch-wide.

    return RuleSnapshot(
        id="policy-strict-shift-mix",
        rule_type="shift_mix",
        scope="branch",
        parameters={
            "mode": "duration",
            "counts": dict(STRICT_SHIFT_MIX_COUNTS),
            "employee_ids": sorted(eligible_ids),
        },
    )
