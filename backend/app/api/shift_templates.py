import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Policy, ShiftTemplate
from app.db.session import get_db
from app.domain.shifts import ShiftPolicyConfig, evaluate_shift, parse_break_segments
from app.schemas.shift_template import (
    BreakSegmentSchema,
    ShiftTemplateCreate,
    ShiftTemplateResponse,
    ShiftTemplateUpdate,
)
from app.security.auth import BranchAccessContext, require_branch_access
from app.services.audit import record_audit

router = APIRouter(prefix="/branches/{branch_id}/shift-templates", tags=["shift-templates"])


def _get_branch_policy_config(db: Session, branch_id: uuid.UUID) -> ShiftPolicyConfig:
    policy = db.scalar(
        select(Policy).where(Policy.branch_id == branch_id).order_by(Policy.version.desc())
    )
    return ShiftPolicyConfig.from_dict(policy.config if policy else None)


def _serialize_shift(template: ShiftTemplate, policy: ShiftPolicyConfig) -> ShiftTemplateResponse:
    breaks = parse_break_segments(template.break_segments)
    evaluation = evaluate_shift(
        template.start_minute,
        template.end_minute,
        breaks=breaks,
        policy=policy,
    )
    return ShiftTemplateResponse(
        id=template.id,
        branch_id=template.branch_id,
        code=template.code,
        name=template.name,
        start_minute=template.start_minute,
        end_minute=template.end_minute,
        break_segments=[
            BreakSegmentSchema(
                start_minute=b.start_minute,
                end_minute=b.end_minute,
                paid=b.paid,
                counts_for_coverage=b.counts_for_coverage,
            )
            for b in breaks
        ],
        approved=template.approved,
        active=template.active,
        valid_from=template.valid_from,
        valid_to=template.valid_to,
        gross_minutes=evaluation.gross_minutes,
        unpaid_break_minutes=evaluation.unpaid_break_minutes,
        computed_minutes=evaluation.computed_minutes,
        day_minutes=evaluation.day_minutes,
        night_minutes=evaluation.night_minutes,
        classification=evaluation.classification,
        max_allowed_minutes=evaluation.max_allowed_minutes,
        is_valid_for_policy=evaluation.is_valid,
        policy_errors=list(evaluation.errors),
    )


@router.get("", response_model=list[ShiftTemplateResponse])
def list_shift_templates(
    branch_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: BranchAccessContext = Depends(require_branch_access("reader")),
) -> list[ShiftTemplateResponse]:
    policy = _get_branch_policy_config(db, branch_id)
    templates = db.scalars(
        select(ShiftTemplate)
        .where(ShiftTemplate.branch_id == branch_id)
        .order_by(ShiftTemplate.start_minute, ShiftTemplate.end_minute)
    ).all()
    return [_serialize_shift(t, policy) for t in templates]


@router.post("", response_model=ShiftTemplateResponse, status_code=status.HTTP_201_CREATED)
def create_shift_template(
    branch_id: uuid.UUID,
    payload: ShiftTemplateCreate,
    db: Session = Depends(get_db),
    ctx: BranchAccessContext = Depends(require_branch_access("manager")),
) -> ShiftTemplateResponse:
    policy = _get_branch_policy_config(db, branch_id)
    raw_breaks = [b.model_dump() for b in payload.break_segments]
    evaluation = evaluate_shift(
        payload.start_minute,
        payload.end_minute,
        breaks=parse_break_segments(raw_breaks),
        policy=policy,
    )
    if not evaluation.is_valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="; ".join(evaluation.errors),
        )

    template = ShiftTemplate(
        branch_id=branch_id,
        code=payload.code.strip().upper(),
        name=payload.name.strip(),
        start_minute=payload.start_minute,
        end_minute=payload.end_minute,
        break_segments=raw_breaks,
        approved=payload.approved,
        active=payload.active,
        valid_from=payload.valid_from,
        valid_to=payload.valid_to,
    )
    db.add(template)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe una plantilla de turno con ese código en la sucursal.",
        ) from exc

    record_audit(
        db,
        branch_id=branch_id,
        actor_id=ctx.user.id,
        action="shift_template.create",
        object_type="shift_template",
        object_id=str(template.id),
        safe_diff={"code": template.code, "classification": evaluation.classification},
    )
    db.commit()
    db.refresh(template)
    return _serialize_shift(template, policy)


@router.patch("/{template_id}", response_model=ShiftTemplateResponse)
def update_shift_template(
    branch_id: uuid.UUID,
    template_id: uuid.UUID,
    payload: ShiftTemplateUpdate,
    db: Session = Depends(get_db),
    ctx: BranchAccessContext = Depends(require_branch_access("manager")),
) -> ShiftTemplateResponse:
    template = db.scalar(
        select(ShiftTemplate).where(
            ShiftTemplate.id == template_id,
            ShiftTemplate.branch_id == branch_id,
        )
    )
    if template is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Plantilla de turno no encontrada.",
        )

    new_start = payload.start_minute if payload.start_minute is not None else template.start_minute
    new_end = payload.end_minute if payload.end_minute is not None else template.end_minute
    new_breaks = (
        [b.model_dump() for b in payload.break_segments]
        if payload.break_segments is not None
        else template.break_segments
    )

    policy = _get_branch_policy_config(db, branch_id)
    evaluation = evaluate_shift(
        new_start,
        new_end,
        breaks=parse_break_segments(new_breaks),
        policy=policy,
    )
    if not evaluation.is_valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="; ".join(evaluation.errors),
        )

    template.start_minute = new_start
    template.end_minute = new_end
    template.break_segments = new_breaks
    if payload.name is not None:
        template.name = payload.name.strip()
    if payload.approved is not None:
        template.approved = payload.approved
    if payload.active is not None:
        template.active = payload.active
    if payload.valid_from is not None:
        template.valid_from = payload.valid_from
    if payload.valid_to is not None:
        template.valid_to = payload.valid_to

    record_audit(
        db,
        branch_id=branch_id,
        actor_id=ctx.user.id,
        action="shift_template.update",
        object_type="shift_template",
        object_id=str(template.id),
        safe_diff={"code": template.code, "active": template.active},
    )
    db.commit()
    db.refresh(template)
    return _serialize_shift(template, policy)
