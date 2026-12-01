import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.db.models import (
    Area,
    Availability,
    Contract,
    Employee,
    EmployeeArea,
    EmployeeSkill,
    Position,
    Skill,
)
from app.db.session import get_db
from app.schemas.employee import (
    ContractResponse,
    EmployeeCreate,
    EmployeeListResponse,
    EmployeeResponse,
    EmployeeUpdate,
)
from app.security.auth import BranchAccessContext, require_branch_access
from app.services.audit import record_audit

router = APIRouter(prefix="/branches/{branch_id}/employees", tags=["employees"])


def _areas_map(db: Session, branch_id: uuid.UUID) -> dict[uuid.UUID, Area]:
    return {a.id: a for a in db.scalars(select(Area).where(Area.branch_id == branch_id)).all()}


def _load_employee_full(
    db: Session, branch_id: uuid.UUID, employee_id: uuid.UUID
) -> Employee | None:
    stmt = (
        select(Employee)
        .options(
            selectinload(Employee.position),
            selectinload(Employee.contracts),
            selectinload(Employee.skill_links).selectinload(EmployeeSkill.skill),
            selectinload(Employee.area_links),
            selectinload(Employee.availabilities),
        )
        .where(Employee.id == employee_id, Employee.branch_id == branch_id)
    )
    return db.scalar(stmt)


def _serialize_employee(emp: Employee, areas_by_id: dict[uuid.UUID, Area]) -> EmployeeResponse:
    active_contract = next((c for c in emp.contracts if c.active), None)
    primary_area = areas_by_id.get(emp.position.area_id)
    weekdays = sorted(
        {
            a.weekday
            for a in emp.availabilities
            if a.weekday is not None and a.specific_date is None and a.available
        }
    )
    return EmployeeResponse(
        id=emp.id,
        branch_id=emp.branch_id,
        employee_code=emp.employee_code,
        display_name=emp.display_name,
        position_id=emp.position_id,
        position_name=emp.position.name,
        primary_area_id=emp.position.area_id,
        primary_area_code=primary_area.code if primary_area else "",
        primary_area_name=primary_area.name if primary_area else "",
        active=emp.active,
        contract=(
            ContractResponse(
                id=active_contract.id,
                contract_type=active_contract.contract_type,
                weekly_minutes=active_contract.weekly_minutes,
                workdays=active_contract.workdays,
                rest_days=active_contract.rest_days,
                active=active_contract.active,
            )
            if active_contract
            else None
        ),
        skill_ids=[link.skill_id for link in emp.skill_links],
        skill_codes=sorted([link.skill.code for link in emp.skill_links if link.skill]),
        eligible_area_ids=[link.area_id for link in emp.area_links],
        allowed_weekdays=weekdays,
    )


def _validate_branch_refs(
    db: Session,
    branch_id: uuid.UUID,
    *,
    position_id: uuid.UUID | None,
    skill_ids: list[uuid.UUID] | None,
    area_ids: list[uuid.UUID] | None,
) -> Position | None:
    position: Position | None = None
    if position_id is not None:
        position = db.scalar(
            select(Position).where(Position.id == position_id, Position.branch_id == branch_id)
        )
        if position is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="El puesto seleccionado no pertenece a esta sucursal.",
            )

    if skill_ids:
        found_skills = set(
            db.scalars(
                select(Skill.id).where(Skill.branch_id == branch_id, Skill.id.in_(set(skill_ids)))
            ).all()
        )
        if len(found_skills) != len(set(skill_ids)):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Una o más habilidades no pertenecen a esta sucursal.",
            )

    if area_ids:
        found_areas = set(
            db.scalars(
                select(Area.id).where(Area.branch_id == branch_id, Area.id.in_(set(area_ids)))
            ).all()
        )
        if len(found_areas) != len(set(area_ids)):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Una o más áreas elegibles no pertenecen a esta sucursal.",
            )
    return position


@router.get("", response_model=EmployeeListResponse)
def list_employees(
    branch_id: uuid.UUID,
    search: str | None = Query(default=None, max_length=120),
    area_id: uuid.UUID | None = Query(default=None),
    active: bool | None = Query(default=None),
    contract_type: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _: BranchAccessContext = Depends(require_branch_access("reader")),
) -> EmployeeListResponse:
    base_stmt = select(Employee).where(Employee.branch_id == branch_id)
    if active is not None:
        base_stmt = base_stmt.where(Employee.active.is_(active))
    if search:
        term = f"%{search.strip()}%"
        base_stmt = base_stmt.where(
            or_(Employee.display_name.ilike(term), Employee.employee_code.ilike(term))
        )
    if area_id is not None:
        base_stmt = base_stmt.join(Position, Position.id == Employee.position_id).where(
            Position.area_id == area_id
        )
    if contract_type is not None:
        base_stmt = base_stmt.join(Contract, Contract.employee_id == Employee.id).where(
            Contract.active.is_(True),
            Contract.contract_type == contract_type,
        )

    total = db.scalar(select(func.count()).select_from(base_stmt.subquery())) or 0
    rows = db.scalars(
        base_stmt.options(
            selectinload(Employee.position),
            selectinload(Employee.contracts),
            selectinload(Employee.skill_links).selectinload(EmployeeSkill.skill),
            selectinload(Employee.area_links),
            selectinload(Employee.availabilities),
        )
        .order_by(Employee.employee_code)
        .limit(limit)
        .offset(offset)
    ).all()

    areas = db.scalars(select(Area).where(Area.branch_id == branch_id)).all()
    areas_by_id = {a.id: a for a in areas}
    return EmployeeListResponse(
        items=[_serialize_employee(emp, areas_by_id) for emp in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=EmployeeResponse, status_code=status.HTTP_201_CREATED)
def create_employee(
    branch_id: uuid.UUID,
    payload: EmployeeCreate,
    db: Session = Depends(get_db),
    ctx: BranchAccessContext = Depends(require_branch_access("manager")),
) -> EmployeeResponse:
    position = _validate_branch_refs(
        db,
        branch_id,
        position_id=payload.position_id,
        skill_ids=payload.skill_ids,
        area_ids=payload.eligible_area_ids,
    )
    assert position is not None

    for wd in payload.allowed_weekdays:
        if wd < 0 or wd > 6:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Los días de disponibilidad deben estar entre 0 (lunes) y 6 (domingo).",
            )

    emp = Employee(
        branch_id=branch_id,
        employee_code=payload.employee_code.strip().upper(),
        display_name=payload.display_name.strip(),
        position_id=position.id,
        active=payload.active,
    )
    db.add(emp)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe un colaborador con ese código en la sucursal.",
        ) from exc

    db.add(
        Contract(
            employee_id=emp.id,
            contract_type=payload.contract.contract_type,
            weekly_minutes=payload.contract.weekly_minutes,
            workdays=payload.contract.workdays,
            rest_days=payload.contract.rest_days,
            active=True,
        )
    )

    for skill_id in set(payload.skill_ids):
        db.add(EmployeeSkill(employee_id=emp.id, skill_id=skill_id))

    area_ids = set(payload.eligible_area_ids) or {position.area_id}
    for area_id in area_ids:
        db.add(EmployeeArea(employee_id=emp.id, area_id=area_id))

    for wd in sorted(set(payload.allowed_weekdays)):
        db.add(
            Availability(
                employee_id=emp.id,
                weekday=wd,
                start_minute=0,
                end_minute=1440,
                available=True,
            )
        )

    record_audit(
        db,
        branch_id=branch_id,
        actor_id=ctx.user.id,
        action="employee.create",
        object_type="employee",
        object_id=str(emp.id),
        safe_diff={"employee_code": emp.employee_code, "active": emp.active},
    )
    db.commit()

    loaded = _load_employee_full(db, branch_id, emp.id)
    assert loaded is not None
    areas_by_id = _areas_map(db, branch_id)
    return _serialize_employee(loaded, areas_by_id)


@router.get("/{employee_id}", response_model=EmployeeResponse)
def get_employee(
    branch_id: uuid.UUID,
    employee_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: BranchAccessContext = Depends(require_branch_access("reader")),
) -> EmployeeResponse:
    emp = _load_employee_full(db, branch_id, employee_id)
    if emp is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Colaborador no encontrado."
        )
    areas_by_id = _areas_map(db, branch_id)
    return _serialize_employee(emp, areas_by_id)


@router.patch("/{employee_id}", response_model=EmployeeResponse)
def update_employee(
    branch_id: uuid.UUID,
    employee_id: uuid.UUID,
    payload: EmployeeUpdate,
    db: Session = Depends(get_db),
    ctx: BranchAccessContext = Depends(require_branch_access("manager")),
) -> EmployeeResponse:
    emp = _load_employee_full(db, branch_id, employee_id)
    if emp is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Colaborador no encontrado."
        )

    _validate_branch_refs(
        db,
        branch_id,
        position_id=payload.position_id,
        skill_ids=payload.skill_ids,
        area_ids=payload.eligible_area_ids,
    )

    if payload.display_name is not None:
        emp.display_name = payload.display_name.strip()
    if payload.position_id is not None:
        emp.position_id = payload.position_id
    if payload.active is not None:
        emp.active = payload.active

    if payload.contract is not None:
        for old_contract in emp.contracts:
            old_contract.active = False
        db.add(
            Contract(
                employee_id=emp.id,
                contract_type=payload.contract.contract_type,
                weekly_minutes=payload.contract.weekly_minutes,
                workdays=payload.contract.workdays,
                rest_days=payload.contract.rest_days,
                active=True,
            )
        )

    if payload.skill_ids is not None:
        emp.skill_links.clear()
        db.flush()
        for skill_id in set(payload.skill_ids):
            emp.skill_links.append(EmployeeSkill(employee_id=emp.id, skill_id=skill_id))

    if payload.eligible_area_ids is not None:
        emp.area_links.clear()
        db.flush()
        for area_id in set(payload.eligible_area_ids):
            emp.area_links.append(EmployeeArea(employee_id=emp.id, area_id=area_id))

    if payload.allowed_weekdays is not None:
        for wd in payload.allowed_weekdays:
            if wd < 0 or wd > 6:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Los días de disponibilidad deben estar entre 0 y 6.",
                )
        emp.availabilities = [
            a for a in emp.availabilities if not (a.weekday is not None and a.specific_date is None)
        ]
        db.flush()
        for wd in sorted(set(payload.allowed_weekdays)):
            emp.availabilities.append(
                Availability(
                    employee_id=emp.id,
                    weekday=wd,
                    start_minute=0,
                    end_minute=1440,
                    available=True,
                )
            )

    record_audit(
        db,
        branch_id=branch_id,
        actor_id=ctx.user.id,
        action="employee.update",
        object_type="employee",
        object_id=str(emp.id),
        safe_diff={"active": emp.active},
    )
    db.commit()

    loaded = _load_employee_full(db, branch_id, emp.id)
    assert loaded is not None
    areas_by_id = _areas_map(db, branch_id)
    return _serialize_employee(loaded, areas_by_id)
