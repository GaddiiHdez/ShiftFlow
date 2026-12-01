import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Branch, Membership, Policy
from app.db.session import get_db
from app.domain.shifts import ShiftPolicyConfig
from app.schemas.branch import (
    BranchCreate,
    BranchResponse,
    BranchUpdate,
    PolicyResponse,
    PolicyUpdate,
)
from app.security.auth import (
    AuthContext,
    BranchAccessContext,
    require_branch_access,
    resolve_branch_role,
    verify_csrf,
)
from app.services.audit import record_audit

router = APIRouter(prefix="/branches", tags=["branches"])


def _default_policy_config() -> dict:
    return {
        "day_start": 360,
        "night_start": 1200,
        "night_threshold_minutes": 210,
        "limits": {"day": 480, "mixed": 450, "night": 420},
        "minimum_rest_between_minutes": 480,
        "review_required": True,
        "strict_shift_mix_enabled": False,
    }


@router.get("", response_model=list[BranchResponse])
def list_branches(
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(verify_csrf),
) -> list[BranchResponse]:
    """Lista las sucursales autorizadas para el usuario actual."""
    org_ids = set(
        db.scalars(
            select(Membership.organization_id).where(Membership.user_id == auth.user.id)
        ).all()
    )
    if not org_ids:
        return []
    branches = db.scalars(
        select(Branch).where(Branch.organization_id.in_(org_ids)).order_by(Branch.name)
    ).all()
    items: list[BranchResponse] = []
    for branch in branches:
        role = resolve_branch_role(db, auth.user.id, branch)
        if role is not None:
            items.append(
                BranchResponse(
                    id=branch.id,
                    organization_id=branch.organization_id,
                    name=branch.name,
                    timezone=branch.timezone,
                    locale=branch.locale,
                    active=branch.active,
                    role=role,
                )
            )
    return items


@router.post("", response_model=BranchResponse, status_code=status.HTTP_201_CREATED)
def create_branch(
    payload: BranchCreate,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(verify_csrf),
) -> BranchResponse:
    """Crea una sucursal en la organización donde el usuario es administrador global."""
    admin_membership = db.scalar(
        select(Membership).where(
            Membership.user_id == auth.user.id,
            Membership.branch_id.is_(None),
            Membership.role == "admin",
        )
    )
    if admin_membership is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo un administrador de organización puede crear sucursales.",
        )

    branch = Branch(
        organization_id=admin_membership.organization_id,
        name=payload.name.strip(),
        timezone=payload.timezone,
        locale=payload.locale,
        active=True,
    )
    db.add(branch)
    db.flush()

    policy = Policy(
        branch_id=branch.id,
        version=1,
        effective_from=date.today(),
        config=_default_policy_config(),
        review_required=True,
        approved_by=None,
    )
    db.add(policy)
    record_audit(
        db,
        branch_id=branch.id,
        actor_id=auth.user.id,
        action="branch.create",
        object_type="branch",
        object_id=str(branch.id),
        safe_diff={"name": branch.name, "timezone": branch.timezone},
    )
    db.commit()
    db.refresh(branch)
    return BranchResponse(
        id=branch.id,
        organization_id=branch.organization_id,
        name=branch.name,
        timezone=branch.timezone,
        locale=branch.locale,
        active=branch.active,
        role="admin",
    )


@router.get("/{branch_id}", response_model=BranchResponse)
def get_branch(
    ctx: BranchAccessContext = Depends(require_branch_access("reader")),
) -> BranchResponse:
    return BranchResponse(
        id=ctx.branch.id,
        organization_id=ctx.branch.organization_id,
        name=ctx.branch.name,
        timezone=ctx.branch.timezone,
        locale=ctx.branch.locale,
        active=ctx.branch.active,
        role=ctx.role,
    )


@router.patch("/{branch_id}", response_model=BranchResponse)
def update_branch(
    payload: BranchUpdate,
    db: Session = Depends(get_db),
    ctx: BranchAccessContext = Depends(require_branch_access("admin")),
) -> BranchResponse:
    branch = ctx.branch
    changes: dict[str, object] = {}
    if payload.name is not None:
        branch.name = payload.name.strip()
        changes["name"] = branch.name
    if payload.timezone is not None:
        branch.timezone = payload.timezone
        changes["timezone"] = branch.timezone
    if payload.locale is not None:
        branch.locale = payload.locale
        changes["locale"] = branch.locale
    if payload.active is not None:
        branch.active = payload.active
        changes["active"] = branch.active

    record_audit(
        db,
        branch_id=branch.id,
        actor_id=ctx.user.id,
        action="branch.update",
        object_type="branch",
        object_id=str(branch.id),
        safe_diff=changes,
    )
    db.commit()
    db.refresh(branch)
    return BranchResponse(
        id=branch.id,
        organization_id=branch.organization_id,
        name=branch.name,
        timezone=branch.timezone,
        locale=branch.locale,
        active=branch.active,
        role=ctx.role,
    )


@router.get("/{branch_id}/policy", response_model=PolicyResponse)
def get_branch_policy(
    branch_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: BranchAccessContext = Depends(require_branch_access("reader")),
) -> PolicyResponse:
    policy = db.scalar(
        select(Policy).where(Policy.branch_id == branch_id).order_by(Policy.version.desc())
    )
    if policy is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No hay política configurada para la sucursal.",
        )
    return PolicyResponse(
        id=policy.id,
        branch_id=policy.branch_id,
        version=policy.version,
        effective_from=policy.effective_from,
        config=policy.config,
        review_required=policy.review_required,
    )


@router.patch("/{branch_id}/policy", response_model=PolicyResponse)
def update_branch_policy(
    branch_id: uuid.UUID,
    payload: PolicyUpdate,
    db: Session = Depends(get_db),
    ctx: BranchAccessContext = Depends(require_branch_access("admin")),
) -> PolicyResponse:
    # Validar que config sea interpretable como ShiftPolicyConfig
    try:
        ShiftPolicyConfig.from_dict(payload.config)
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Configuración de política inválida: {exc}",
        ) from exc

    latest = db.scalar(
        select(Policy).where(Policy.branch_id == branch_id).order_by(Policy.version.desc())
    )
    next_version = (latest.version + 1) if latest else 1
    new_policy = Policy(
        branch_id=branch_id,
        version=next_version,
        effective_from=payload.effective_from or date.today(),
        config=payload.config,
        review_required=(
            payload.review_required
            if payload.review_required is not None
            else bool(payload.config.get("review_required", False))
        ),
        approved_by=ctx.user.id,
    )
    db.add(new_policy)
    record_audit(
        db,
        branch_id=branch_id,
        actor_id=ctx.user.id,
        action="policy.version_create",
        object_type="policy",
        object_id=str(next_version),
        safe_diff={"version": next_version, "review_required": new_policy.review_required},
    )
    db.commit()
    db.refresh(new_policy)
    return PolicyResponse(
        id=new_policy.id,
        branch_id=new_policy.branch_id,
        version=new_policy.version,
        effective_from=new_policy.effective_from,
        config=new_policy.config,
        review_required=new_policy.review_required,
    )
