import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Area, Position, Skill
from app.db.session import get_db
from app.schemas.branch import (
    AreaCreate,
    AreaResponse,
    AreaUpdate,
    PositionCreate,
    PositionResponse,
    PositionUpdate,
    SkillCreate,
    SkillResponse,
    SkillUpdate,
)
from app.security.auth import BranchAccessContext, require_branch_access

router = APIRouter(prefix="/branches/{branch_id}", tags=["catalog"])


@router.get("/areas", response_model=list[AreaResponse])
def list_areas(
    branch_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: BranchAccessContext = Depends(require_branch_access("reader")),
) -> list[AreaResponse]:
    rows = db.scalars(select(Area).where(Area.branch_id == branch_id).order_by(Area.code)).all()
    return [
        AreaResponse(id=r.id, branch_id=r.branch_id, code=r.code, name=r.name, active=r.active)
        for r in rows
    ]


@router.post("/areas", response_model=AreaResponse, status_code=status.HTTP_201_CREATED)
def create_area(
    branch_id: uuid.UUID,
    payload: AreaCreate,
    db: Session = Depends(get_db),
    _: BranchAccessContext = Depends(require_branch_access("manager")),
) -> AreaResponse:
    area = Area(
        branch_id=branch_id,
        code=payload.code.strip().upper(),
        name=payload.name.strip(),
        active=True,
    )
    db.add(area)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe un área con ese código en la sucursal.",
        ) from exc
    db.refresh(area)
    return AreaResponse(
        id=area.id, branch_id=area.branch_id, code=area.code, name=area.name, active=area.active
    )


@router.patch("/areas/{area_id}", response_model=AreaResponse)
def update_area(
    branch_id: uuid.UUID,
    area_id: uuid.UUID,
    payload: AreaUpdate,
    db: Session = Depends(get_db),
    _: BranchAccessContext = Depends(require_branch_access("manager")),
) -> AreaResponse:
    area = db.scalar(select(Area).where(Area.id == area_id, Area.branch_id == branch_id))
    if area is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Área no encontrada.")
    if payload.name is not None:
        area.name = payload.name.strip()
    if payload.active is not None:
        area.active = payload.active
    db.commit()
    db.refresh(area)
    return AreaResponse(
        id=area.id, branch_id=area.branch_id, code=area.code, name=area.name, active=area.active
    )


@router.get("/positions", response_model=list[PositionResponse])
def list_positions(
    branch_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: BranchAccessContext = Depends(require_branch_access("reader")),
) -> list[PositionResponse]:
    rows = db.scalars(
        select(Position).where(Position.branch_id == branch_id).order_by(Position.code)
    ).all()
    return [
        PositionResponse(
            id=r.id,
            branch_id=r.branch_id,
            area_id=r.area_id,
            code=r.code,
            name=r.name,
            active=r.active,
        )
        for r in rows
    ]


@router.post("/positions", response_model=PositionResponse, status_code=status.HTTP_201_CREATED)
def create_position(
    branch_id: uuid.UUID,
    payload: PositionCreate,
    db: Session = Depends(get_db),
    _: BranchAccessContext = Depends(require_branch_access("manager")),
) -> PositionResponse:
    area = db.scalar(select(Area).where(Area.id == payload.area_id, Area.branch_id == branch_id))
    if area is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="El área indicada no pertenece a esta sucursal.",
        )
    position = Position(
        branch_id=branch_id,
        area_id=area.id,
        code=payload.code.strip().upper(),
        name=payload.name.strip(),
        active=True,
    )
    db.add(position)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe un puesto con ese código en la sucursal.",
        ) from exc
    db.refresh(position)
    return PositionResponse(
        id=position.id,
        branch_id=position.branch_id,
        area_id=position.area_id,
        code=position.code,
        name=position.name,
        active=position.active,
    )


@router.patch("/positions/{position_id}", response_model=PositionResponse)
def update_position(
    branch_id: uuid.UUID,
    position_id: uuid.UUID,
    payload: PositionUpdate,
    db: Session = Depends(get_db),
    _: BranchAccessContext = Depends(require_branch_access("manager")),
) -> PositionResponse:
    position = db.scalar(
        select(Position).where(Position.id == position_id, Position.branch_id == branch_id)
    )
    if position is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Puesto no encontrado.")
    if payload.area_id is not None:
        area = db.scalar(
            select(Area).where(Area.id == payload.area_id, Area.branch_id == branch_id)
        )
        if area is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="El área indicada no pertenece a esta sucursal.",
            )
        position.area_id = area.id
    if payload.name is not None:
        position.name = payload.name.strip()
    if payload.active is not None:
        position.active = payload.active
    db.commit()
    db.refresh(position)
    return PositionResponse(
        id=position.id,
        branch_id=position.branch_id,
        area_id=position.area_id,
        code=position.code,
        name=position.name,
        active=position.active,
    )


@router.get("/skills", response_model=list[SkillResponse])
def list_skills(
    branch_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: BranchAccessContext = Depends(require_branch_access("reader")),
) -> list[SkillResponse]:
    rows = db.scalars(select(Skill).where(Skill.branch_id == branch_id).order_by(Skill.code)).all()
    return [
        SkillResponse(id=r.id, branch_id=r.branch_id, code=r.code, name=r.name, active=r.active)
        for r in rows
    ]


@router.post("/skills", response_model=SkillResponse, status_code=status.HTTP_201_CREATED)
def create_skill(
    branch_id: uuid.UUID,
    payload: SkillCreate,
    db: Session = Depends(get_db),
    _: BranchAccessContext = Depends(require_branch_access("manager")),
) -> SkillResponse:
    skill = Skill(
        branch_id=branch_id,
        code=payload.code.strip().lower(),
        name=payload.name.strip(),
        active=True,
    )
    db.add(skill)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe una habilidad con ese código en la sucursal.",
        ) from exc
    db.refresh(skill)
    return SkillResponse(
        id=skill.id,
        branch_id=skill.branch_id,
        code=skill.code,
        name=skill.name,
        active=skill.active,
    )


@router.patch("/skills/{skill_id}", response_model=SkillResponse)
def update_skill(
    branch_id: uuid.UUID,
    skill_id: uuid.UUID,
    payload: SkillUpdate,
    db: Session = Depends(get_db),
    _: BranchAccessContext = Depends(require_branch_access("manager")),
) -> SkillResponse:
    skill = db.scalar(select(Skill).where(Skill.id == skill_id, Skill.branch_id == branch_id))
    if skill is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Habilidad no encontrada."
        )
    if payload.name is not None:
        skill.name = payload.name.strip()
    if payload.active is not None:
        skill.active = payload.active
    db.commit()
    db.refresh(skill)
    return SkillResponse(
        id=skill.id,
        branch_id=skill.branch_id,
        code=skill.code,
        name=skill.name,
        active=skill.active,
    )
