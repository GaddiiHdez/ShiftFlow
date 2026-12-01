from datetime import date, timedelta
from typing import Any

from app.domain.shifts import ShiftPolicyConfig, parse_break_segments
from app.domain.snapshot import (
    AbsenceSnapshot,
    AssignmentDTO,
    CoverageSlotSnapshot,
    EmployeeSnapshot,
    PlanningSnapshot,
    RuleSnapshot,
    ShiftTemplateSnapshot,
    TaskSnapshot,
)


def load_snapshot_from_demo_fixture(
    demo_data: dict[str, Any],
    *,
    strict_shift_mix_override: bool | None = None,
) -> PlanningSnapshot:
    """Convierte fixtures/demo.json en un PlanningSnapshot inmutable."""
    branch_info = demo_data["branch"]
    week_start = date.fromisoformat(branch_info["week_start"])
    policy_raw = dict(demo_data["policy"])
    if strict_shift_mix_override is not None:
        policy_raw["strict_shift_mix_enabled"] = strict_shift_mix_override
    policy = ShiftPolicyConfig.from_dict(policy_raw)

    employees = tuple(
        EmployeeSnapshot(
            id=e["id"],
            employee_code=e["id"],
            display_name=e["display_name"],
            primary_area_id=e["area"],
            eligible_area_ids=tuple(e.get("eligible_areas", [e["area"]])),
            contract_type="TC" if int(e["contract_workdays"]) >= 5 else "TP",
            contract_minutes=int(e["contract_minutes"]),
            contract_workdays=int(e["contract_workdays"]),
            contract_rest_days=max(0, 7 - int(e["contract_workdays"])),
            skills=tuple(e.get("skills", [])),
            allowed_weekdays=tuple(int(w) for w in e.get("allowed_weekdays", [])),
            active=True,
        )
        for e in demo_data["employees"]
    )

    templates = tuple(
        ShiftTemplateSnapshot(
            id=st["id"],
            code=st["id"],
            start_minute=int(st["start_minute"]),
            end_minute=int(st["end_minute"]),
            break_segments=tuple(parse_break_segments(st.get("break_segments", []))),
            approved=bool(st.get("approved_for_demo", True)),
            active=True,
        )
        for st in demo_data["shift_templates"]
    )

    coverage = tuple(
        CoverageSlotSnapshot(
            id=f"cov-{idx}",
            area_id=c["area"],
            weekday=int(c["weekday"]),
            specific_date=None,
            start_minute=int(c["start_minute"]),
            end_minute=int(c["end_minute"]),
            minimum=int(c["minimum"]),
            desired=int(c["desired"]),
        )
        for idx, c in enumerate(demo_data["coverage"])
    )

    absences: list[AbsenceSnapshot] = []
    rules: list[RuleSnapshot] = []
    for idx, r in enumerate(demo_data.get("rules", [])):
        rtype = r["type"]
        params = dict(r.get("parameters", {}))
        if rtype == "absence":
            wds = sorted(int(w) for w in params.get("weekdays", []))
            if not wds:
                continue
            for eid in r["employee_ids"]:
                d_from = week_start + timedelta(days=wds[0])
                d_to = week_start + timedelta(days=wds[-1])
                # Si cubre la semana laboral completa del contrato, ajusta todo el objetivo
                adj = 2760 if len(wds) >= 5 else 0
                absences.append(
                    AbsenceSnapshot(
                        id=f"abs-{idx}-{eid}",
                        employee_id=eid,
                        date_from=d_from,
                        date_to=d_to,
                        kind=str(params.get("kind", "approved_absence")),
                        approved=True,
                        target_adjustment_minutes=adj,
                        justified_minutes=len(wds) * 460,
                    )
                )
        else:
            rules.append(
                RuleSnapshot(
                    id=f"rule-{idx}",
                    rule_type=rtype,
                    scope="pair" if rtype == "incompatible_pair" else "employee",
                    parameters={"employee_ids": list(r["employee_ids"]), **params},
                    priority=r.get("priority", "hard"),
                    weight=int(r.get("weight", 10)),
                    enabled=True,
                )
            )

    if policy_raw.get("strict_shift_mix_enabled", False):
        rules.append(
            RuleSnapshot(
                id="rule-shift-mix-321",
                rule_type="shift_mix",
                scope="branch",
                parameters={"mode": "classification", "counts": {"day": 3, "mixed": 2, "night": 1}},
                priority="hard",
                weight=10,
                enabled=True,
            )
        )

    tasks = tuple(
        TaskSnapshot(
            id=t["id"],
            code=t["id"],
            name=t["name"],
            area_id=t["area"],
            skill_id=t.get("skill"),
            exclusive=bool(t.get("exclusive", True)),
            duration_minutes=int(t["duration_minutes"]),
            required_count=int(t.get("required_count_per_day", 1)),
            window_start=int(t["window_start"]),
            window_end=int(t["window_end"]),
            required_shift_start=t.get("required_shift_start"),
            rotation_priority=str(t.get("rotation_priority", "soft")),
        )
        for t in demo_data.get("tasks", [])
    )

    return PlanningSnapshot(
        branch_id="demo-branch",
        timezone=branch_info.get("timezone", "America/Mazatlan"),
        week_start=week_start,
        policy=policy,
        employees=employees,
        shift_templates=templates,
        coverage_requirements=coverage,
        absences=tuple(absences),
        rules=tuple(rules),
        tasks=tasks,
        boundary_data_available=False,
    )


def load_assignments_from_historical_fixture(
    hist_data: dict[str, Any],
) -> list[AssignmentDTO]:
    """Convierte fixtures/historical_schedule.json en una lista de AssignmentDTO."""
    week_start = date.fromisoformat(hist_data["week_start"])
    result: list[AssignmentDTO] = []
    for row in hist_data["assignments"]:
        work_date = week_start + timedelta(days=int(row["weekday"]))
        result.append(
            AssignmentDTO(
                employee_id=row["employee_id"],
                work_date=work_date,
                status=row["status"],
                effective_area_id=row.get("effective_area"),
                start_minute=row.get("start_minute"),
                end_minute=row.get("end_minute"),
            )
        )
    return result
