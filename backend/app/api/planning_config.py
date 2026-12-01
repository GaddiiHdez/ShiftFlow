import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import (
    Absence,
    Area,
    ConstraintRule,
    CoverageRequirement,
    Employee,
    OperatingHour,
    Skill,
    TaskDefinition,
)
from app.db.session import get_db
from app.schemas.planning import (
    AbsenceCreate,
    AbsenceResponse,
    CoverageCreate,
    CoverageResponse,
    OperatingHourCreate,
    OperatingHourResponse,
    RuleCreate,
    RuleResponse,
    TaskCreate,
    TaskResponse,
)
from app.security.auth import BranchAccessContext, require_branch_access

router = APIRouter(prefix="/branches/{branch_id}", tags=["planning-config"])


@router.get("/coverage", response_model=list[CoverageResponse])
def list_coverage(
    branch_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: BranchAccessContext = Depends(require_branch_access("reader")),
) -> list[CoverageResponse]:
    rows = db.scalars(
        select(CoverageRequirement).where(CoverageRequirement.branch_id == branch_id)
    ).all()
    return [
        CoverageResponse(
            id=r.id,
            branch_id=r.branch_id,
            area_id=r.area_id,
            weekday=r.weekday,
            specific_date=r.specific_date,
            start_minute=r.start_minute,
            end_minute=r.end_minute,
            minimum=r.minimum,
            desired=r.desired,
        )
        for r in rows
    ]


@router.post("/coverage", response_model=CoverageResponse, status_code=status.HTTP_201_CREATED)
def create_coverage(
    branch_id: uuid.UUID,
    payload: CoverageCreate,
    db: Session = Depends(get_db),
    _: BranchAccessContext = Depends(require_branch_access("manager")),
) -> CoverageResponse:
    area = db.scalar(select(Area).where(Area.id == payload.area_id, Area.branch_id == branch_id))
    if area is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="El área indicada no pertenece a esta sucursal.",
        )
    row = CoverageRequirement(
        branch_id=branch_id,
        area_id=area.id,
        weekday=payload.weekday,
        specific_date=payload.specific_date,
        start_minute=payload.start_minute,
        end_minute=payload.end_minute,
        minimum=payload.minimum,
        desired=payload.desired,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return CoverageResponse(
        id=row.id,
        branch_id=row.branch_id,
        area_id=row.area_id,
        weekday=row.weekday,
        specific_date=row.specific_date,
        start_minute=row.start_minute,
        end_minute=row.end_minute,
        minimum=row.minimum,
        desired=row.desired,
    )


@router.delete("/coverage/{coverage_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_coverage(
    branch_id: uuid.UUID,
    coverage_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: BranchAccessContext = Depends(require_branch_access("manager")),
) -> None:
    row = db.scalar(
        select(CoverageRequirement).where(
            CoverageRequirement.id == coverage_id,
            CoverageRequirement.branch_id == branch_id,
        )
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Cobertura no encontrada."
        )
    db.delete(row)
    db.commit()


@router.get("/operating-hours", response_model=list[OperatingHourResponse])
def list_operating_hours(
    branch_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: BranchAccessContext = Depends(require_branch_access("reader")),
) -> list[OperatingHourResponse]:
    rows = db.scalars(select(OperatingHour).where(OperatingHour.branch_id == branch_id)).all()
    return [
        OperatingHourResponse(
            id=r.id,
            branch_id=r.branch_id,
            area_id=r.area_id,
            weekday=r.weekday,
            specific_date=r.specific_date,
            start_minute=r.start_minute,
            end_minute=r.end_minute,
            closed=r.closed,
        )
        for r in rows
    ]


@router.post(
    "/operating-hours", response_model=OperatingHourResponse, status_code=status.HTTP_201_CREATED
)
def create_operating_hour(
    branch_id: uuid.UUID,
    payload: OperatingHourCreate,
    db: Session = Depends(get_db),
    _: BranchAccessContext = Depends(require_branch_access("manager")),
) -> OperatingHourResponse:
    if payload.area_id is not None:
        area = db.scalar(
            select(Area).where(Area.id == payload.area_id, Area.branch_id == branch_id)
        )
        if area is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="El área no pertenece a esta sucursal.",
            )
    row = OperatingHour(
        branch_id=branch_id,
        area_id=payload.area_id,
        weekday=payload.weekday,
        specific_date=payload.specific_date,
        start_minute=payload.start_minute,
        end_minute=payload.end_minute,
        closed=payload.closed,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return OperatingHourResponse(
        id=row.id,
        branch_id=row.branch_id,
        area_id=row.area_id,
        weekday=row.weekday,
        specific_date=row.specific_date,
        start_minute=row.start_minute,
        end_minute=row.end_minute,
        closed=row.closed,
    )


@router.get("/absences", response_model=list[AbsenceResponse])
def list_absences(
    branch_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: BranchAccessContext = Depends(require_branch_access("reader")),
) -> list[AbsenceResponse]:
    rows = db.scalars(
        select(Absence).where(Absence.branch_id == branch_id).order_by(Absence.date_from)
    ).all()
    hide_note = ctx.role == "reader"
    return [
        AbsenceResponse(
            id=r.id,
            branch_id=r.branch_id,
            employee_id=r.employee_id,
            date_from=r.date_from,
            date_to=r.date_to,
            kind=r.kind,
            approved=r.approved,
            target_adjustment_minutes=r.target_adjustment_minutes,
            justified_minutes=r.justified_minutes,
            restricted_note=None if hide_note else r.restricted_note,
        )
        for r in rows
    ]


@router.post("/absences", response_model=AbsenceResponse, status_code=status.HTTP_201_CREATED)
def create_absence(
    branch_id: uuid.UUID,
    payload: AbsenceCreate,
    db: Session = Depends(get_db),
    _: BranchAccessContext = Depends(require_branch_access("manager")),
) -> AbsenceResponse:
    emp = db.scalar(
        select(Employee).where(Employee.id == payload.employee_id, Employee.branch_id == branch_id)
    )
    if emp is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="El colaborador no pertenece a esta sucursal.",
        )
    row = Absence(
        branch_id=branch_id,
        employee_id=emp.id,
        date_from=payload.date_from,
        date_to=payload.date_to,
        kind=payload.kind,
        approved=payload.approved,
        target_adjustment_minutes=payload.target_adjustment_minutes,
        justified_minutes=payload.justified_minutes,
        restricted_note=payload.restricted_note,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return AbsenceResponse(
        id=row.id,
        branch_id=row.branch_id,
        employee_id=row.employee_id,
        date_from=row.date_from,
        date_to=row.date_to,
        kind=row.kind,
        approved=row.approved,
        target_adjustment_minutes=row.target_adjustment_minutes,
        justified_minutes=row.justified_minutes,
        restricted_note=row.restricted_note,
    )


@router.delete("/absences/{absence_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_absence(
    branch_id: uuid.UUID,
    absence_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: BranchAccessContext = Depends(require_branch_access("manager")),
) -> None:
    row = db.scalar(select(Absence).where(Absence.id == absence_id, Absence.branch_id == branch_id))
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ausencia no encontrada.")
    db.delete(row)
    db.commit()


@router.get("/rules", response_model=list[RuleResponse])
def list_rules(
    branch_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: BranchAccessContext = Depends(require_branch_access("reader")),
) -> list[RuleResponse]:
    rows = db.scalars(select(ConstraintRule).where(ConstraintRule.branch_id == branch_id)).all()
    return [
        RuleResponse(
            id=r.id,
            branch_id=r.branch_id,
            rule_type=r.rule_type,
            scope=r.scope,
            parameters=r.parameters,
            priority=r.priority,
            weight=r.weight,
            valid_from=r.valid_from,
            valid_to=r.valid_to,
            enabled=r.enabled,
            version=r.version,
        )
        for r in rows
    ]


@router.post("/rules", response_model=RuleResponse, status_code=status.HTTP_201_CREATED)
def create_rule(
    branch_id: uuid.UUID,
    payload: RuleCreate,
    db: Session = Depends(get_db),
    _: BranchAccessContext = Depends(require_branch_access("manager")),
) -> RuleResponse:
    row = ConstraintRule(
        branch_id=branch_id,
        rule_type=payload.rule_type,
        scope=payload.scope,
        parameters=payload.parameters,
        priority=payload.priority,
        weight=payload.weight,
        valid_from=payload.valid_from,
        valid_to=payload.valid_to,
        enabled=payload.enabled,
        version=1,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return RuleResponse(
        id=row.id,
        branch_id=row.branch_id,
        rule_type=row.rule_type,
        scope=row.scope,
        parameters=row.parameters,
        priority=row.priority,
        weight=row.weight,
        valid_from=row.valid_from,
        valid_to=row.valid_to,
        enabled=row.enabled,
        version=row.version,
    )


@router.delete("/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_rule(
    branch_id: uuid.UUID,
    rule_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: BranchAccessContext = Depends(require_branch_access("manager")),
) -> None:
    row = db.scalar(
        select(ConstraintRule).where(
            ConstraintRule.id == rule_id, ConstraintRule.branch_id == branch_id
        )
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Regla no encontrada.")
    db.delete(row)
    db.commit()


@router.get("/tasks", response_model=list[TaskResponse])
def list_tasks(
    branch_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: BranchAccessContext = Depends(require_branch_access("reader")),
) -> list[TaskResponse]:
    rows = db.scalars(select(TaskDefinition).where(TaskDefinition.branch_id == branch_id)).all()
    return [
        TaskResponse(
            id=r.id,
            branch_id=r.branch_id,
            code=r.code,
            name=r.name,
            area_id=r.area_id,
            skill_id=r.skill_id,
            exclusive=r.exclusive,
            duration_minutes=r.duration_minutes,
            required_count=r.required_count,
            window_start=r.window_start,
            window_end=r.window_end,
            required_shift_start=r.required_shift_start,
            rotation_priority=r.rotation_priority,
            active=r.active,
        )
        for r in rows
    ]


@router.post("/tasks", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
def create_task(
    branch_id: uuid.UUID,
    payload: TaskCreate,
    db: Session = Depends(get_db),
    _: BranchAccessContext = Depends(require_branch_access("manager")),
) -> TaskResponse:
    area = db.scalar(select(Area).where(Area.id == payload.area_id, Area.branch_id == branch_id))
    if area is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="El área no pertenece a esta sucursal.",
        )
    if payload.skill_id is not None:
        skill = db.scalar(
            select(Skill).where(Skill.id == payload.skill_id, Skill.branch_id == branch_id)
        )
        if skill is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="La habilidad no pertenece a esta sucursal.",
            )
    row = TaskDefinition(
        branch_id=branch_id,
        code=payload.code.strip().upper(),
        name=payload.name.strip(),
        area_id=area.id,
        skill_id=payload.skill_id,
        exclusive=payload.exclusive,
        duration_minutes=payload.duration_minutes,
        required_count=payload.required_count,
        window_start=payload.window_start,
        window_end=payload.window_end,
        required_shift_start=payload.required_shift_start,
        rotation_priority=payload.rotation_priority,
        active=True,
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe una tarea con ese código en la sucursal.",
        ) from exc
    db.refresh(row)
    return TaskResponse(
        id=row.id,
        branch_id=row.branch_id,
        code=row.code,
        name=row.name,
        area_id=row.area_id,
        skill_id=row.skill_id,
        exclusive=row.exclusive,
        duration_minutes=row.duration_minutes,
        required_count=row.required_count,
        window_start=row.window_start,
        window_end=row.window_end,
        required_shift_start=row.required_shift_start,
        rotation_priority=row.rotation_priority,
        active=row.active,
    )
