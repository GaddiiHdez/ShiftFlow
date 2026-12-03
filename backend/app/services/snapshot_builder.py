import uuid
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.models import (
    Absence,
    Branch,
    ConstraintRule,
    CoverageRequirement,
    Employee,
    EmployeeSkill,
    OperatingHour,
    Policy,
    Schedule,
    ScheduleAssignment,
    ShiftTemplate,
    TaskDefinition,
)
from app.domain.shift_mix import strict_shift_mix_rule
from app.domain.shifts import ShiftPolicyConfig, parse_break_segments
from app.domain.snapshot import (
    AbsenceSnapshot,
    AssignmentDTO,
    BoundaryAssignmentSnapshot,
    CoverageSlotSnapshot,
    EmployeeSnapshot,
    OperatingHourSnapshot,
    PlanningSnapshot,
    RuleSnapshot,
    ShiftTemplateSnapshot,
    TaskSnapshot,
)


def build_planning_snapshot(
    db: Session,
    *,
    branch_id: uuid.UUID,
    week_start: date,
    schedule: Schedule | None = None,
) -> PlanningSnapshot:
    """Construye un PlanningSnapshot inmutable desde el estado persistido en PostgreSQL."""
    branch = db.get(Branch, branch_id)
    if branch is None:
        raise ValueError("Sucursal no encontrada.")

    policy_row = db.scalar(
        select(Policy).where(Policy.branch_id == branch_id).order_by(Policy.version.desc())
    )
    policy_raw = policy_row.config if policy_row else {}
    policy_cfg = ShiftPolicyConfig.from_dict(policy_raw)

    employees_rows = db.scalars(
        select(Employee)
        .options(
            selectinload(Employee.position),
            selectinload(Employee.contracts),
            selectinload(Employee.skill_links).selectinload(EmployeeSkill.skill),
            selectinload(Employee.area_links),
            selectinload(Employee.availabilities),
        )
        .where(Employee.branch_id == branch_id, Employee.active.is_(True))
        .order_by(Employee.employee_code)
    ).all()

    employees: list[EmployeeSnapshot] = []
    for emp in employees_rows:
        active_contract = next((c for c in emp.contracts if c.active), None)
        if active_contract is None:
            continue
        allowed_wds = tuple(
            sorted(
                {
                    a.weekday
                    for a in emp.availabilities
                    if a.weekday is not None and a.specific_date is None and a.available
                }
            )
        )
        employees.append(
            EmployeeSnapshot(
                id=str(emp.id),
                employee_code=emp.employee_code,
                display_name=emp.display_name,
                primary_area_id=str(emp.position.area_id),
                eligible_area_ids=tuple(str(al.area_id) for al in emp.area_links)
                or (str(emp.position.area_id),),
                contract_type=active_contract.contract_type,
                contract_minutes=active_contract.weekly_minutes,
                contract_workdays=active_contract.workdays,
                contract_rest_days=active_contract.rest_days,
                skills=tuple(str(sl.skill_id) for sl in emp.skill_links),
                allowed_weekdays=allowed_wds,
                active=emp.active,
            )
        )

    templates_rows = db.scalars(
        select(ShiftTemplate)
        .where(
            ShiftTemplate.branch_id == branch_id,
            ShiftTemplate.active.is_(True),
            ShiftTemplate.approved.is_(True),
        )
        .order_by(ShiftTemplate.start_minute, ShiftTemplate.end_minute)
    ).all()
    templates = tuple(
        ShiftTemplateSnapshot(
            id=str(t.id),
            code=t.code,
            start_minute=t.start_minute,
            end_minute=t.end_minute,
            break_segments=tuple(parse_break_segments(t.break_segments)),
            approved=t.approved,
            active=t.active,
            valid_from=t.valid_from,
            valid_to=t.valid_to,
        )
        for t in templates_rows
    )

    cov_rows = db.scalars(
        select(CoverageRequirement).where(CoverageRequirement.branch_id == branch_id)
    ).all()
    coverage = tuple(
        CoverageSlotSnapshot(
            id=str(c.id),
            area_id=str(c.area_id),
            weekday=c.weekday,
            specific_date=c.specific_date,
            start_minute=c.start_minute,
            end_minute=c.end_minute,
            minimum=c.minimum,
            desired=c.desired,
        )
        for c in cov_rows
    )

    oh_rows = db.scalars(select(OperatingHour).where(OperatingHour.branch_id == branch_id)).all()
    operating_hours = tuple(
        OperatingHourSnapshot(
            area_id=str(oh.area_id) if oh.area_id else None,
            weekday=oh.weekday,
            specific_date=oh.specific_date,
            start_minute=oh.start_minute,
            end_minute=oh.end_minute,
            closed=oh.closed,
        )
        for oh in oh_rows
    )

    week_end = week_start + timedelta(days=6)
    abs_rows = db.scalars(
        select(Absence).where(
            Absence.branch_id == branch_id,
            Absence.approved.is_(True),
            Absence.date_to >= week_start,
            Absence.date_from <= week_end,
        )
    ).all()
    absences = tuple(
        AbsenceSnapshot(
            id=str(ab.id),
            employee_id=str(ab.employee_id),
            date_from=ab.date_from,
            date_to=ab.date_to,
            kind=ab.kind,
            approved=ab.approved,
            target_adjustment_minutes=ab.target_adjustment_minutes,
            justified_minutes=ab.justified_minutes,
        )
        for ab in abs_rows
    )

    rule_rows = db.scalars(
        select(ConstraintRule).where(
            ConstraintRule.branch_id == branch_id,
            ConstraintRule.enabled.is_(True),
        )
    ).all()
    rules = tuple(
        RuleSnapshot(
            id=str(r.id),
            rule_type=r.rule_type,
            scope=r.scope,
            parameters=r.parameters,
            priority=r.priority,  # type: ignore[arg-type]
            weight=r.weight,
            valid_from=r.valid_from,
            valid_to=r.valid_to,
            enabled=r.enabled,
        )
        for r in rule_rows
    )

    strict_rule = strict_shift_mix_rule(policy_raw, employees)
    if strict_rule is not None:
        rules += (strict_rule,)

    task_rows = db.scalars(
        select(TaskDefinition).where(
            TaskDefinition.branch_id == branch_id,
            TaskDefinition.active.is_(True),
        )
    ).all()
    tasks = tuple(
        TaskSnapshot(
            id=str(t.id),
            code=t.code,
            name=t.name,
            area_id=str(t.area_id),
            skill_id=str(t.skill_id) if t.skill_id else None,
            exclusive=t.exclusive,
            duration_minutes=t.duration_minutes,
            required_count=t.required_count,
            window_start=t.window_start,
            window_end=t.window_end,
            required_shift_start=t.required_shift_start,
            rotation_priority=t.rotation_priority,
        )
        for t in task_rows
    )

    # Buscar asignaciones de semanas adyacentes publicadas para verificar fronteras (T27)
    prev_week = week_start - timedelta(days=7)
    next_week = week_start + timedelta(days=7)
    adj_schedules = db.scalars(
        select(Schedule).where(
            Schedule.branch_id == branch_id,
            Schedule.status == "published",
            Schedule.week_start.in_([prev_week, next_week]),
        )
    ).all()
    boundary_data_available = len(adj_schedules) > 0
    boundary_assigns: list[BoundaryAssignmentSnapshot] = []
    if adj_schedules:
        adj_ids = [s.id for s in adj_schedules]
        adj_rows = db.scalars(
            select(ScheduleAssignment).where(
                ScheduleAssignment.schedule_id.in_(adj_ids),
                ScheduleAssignment.status == "WORK",
                ScheduleAssignment.work_date.in_(
                    [week_start - timedelta(days=1), week_end + timedelta(days=1)]
                ),
            )
        ).all()
        for row in adj_rows:
            if row.start_minute is not None and row.end_minute is not None:
                boundary_assigns.append(
                    BoundaryAssignmentSnapshot(
                        employee_id=str(row.employee_id),
                        work_date=row.work_date,
                        start_minute=row.start_minute,
                        end_minute=row.end_minute,
                        effective_area_id=str(row.effective_area_id or ""),
                    )
                )

    locked: list[AssignmentDTO] = []
    previous: list[AssignmentDTO] = []
    if schedule is not None:
        existing_rows = db.scalars(
            select(ScheduleAssignment).where(ScheduleAssignment.schedule_id == schedule.id)
        ).all()
        for row in existing_rows:
            dto = AssignmentDTO(
                employee_id=str(row.employee_id),
                work_date=row.work_date,
                status=row.status,  # type: ignore[arg-type]
                shift_template_id=str(row.shift_template_id) if row.shift_template_id else None,
                effective_area_id=str(row.effective_area_id) if row.effective_area_id else None,
                start_minute=row.start_minute,
                end_minute=row.end_minute,
                breaks=tuple(parse_break_segments(row.breaks)),
                locked=row.locked,
            )
            previous.append(dto)
            if row.locked:
                locked.append(dto)

    return PlanningSnapshot(
        branch_id=str(branch.id),
        timezone=branch.timezone,
        week_start=week_start,
        policy=policy_cfg,
        employees=tuple(employees),
        shift_templates=templates,
        coverage_requirements=coverage,
        operating_hours=operating_hours,
        absences=absences,
        rules=rules,
        tasks=tasks,
        boundary_assignments=tuple(boundary_assigns),
        boundary_data_available=boundary_data_available,
        locked_assignments=tuple(locked),
        previous_assignments=tuple(previous),
    )
