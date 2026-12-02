import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import Branch, Membership, Organization, User, UserSession
from app.db.session import get_db
from app.schemas.admin import (
    AdminUserCreate,
    AdminUserMembershipResponse,
    AdminUserResponse,
    AdminUserUpdate,
    BranchRoleAssignment,
    OrganizationResponse,
    OrganizationUpdate,
)
from app.security.auth import (
    AuthContext,
    OrganizationAdminContext,
    require_superadmin,
    verify_csrf,
)
from app.security.passwords import hash_password
from app.services.audit import record_audit

router = APIRouter(tags=["admin"])


def _serialize_admin_user(
    db: Session,
    user: User,
    organization_id: uuid.UUID,
) -> AdminUserResponse:
    rows = db.execute(
        select(Membership, Branch.name)
        .outerjoin(Branch, Branch.id == Membership.branch_id)
        .where(
            Membership.user_id == user.id,
            Membership.organization_id == organization_id,
        )
        .order_by(Membership.branch_id.is_(None).desc(), Branch.name)
    ).all()
    memberships = [
        AdminUserMembershipResponse(
            id=membership.id,
            branch_id=membership.branch_id,
            branch_name=branch_name,
            role=membership.role,
        )
        for membership, branch_name in rows
    ]
    is_superadmin = any(m.branch_id is None and m.role == "admin" for m in memberships)
    return AdminUserResponse(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        active=user.active,
        is_superadmin=is_superadmin,
        memberships=memberships,
    )


def _sync_user_memberships(
    db: Session,
    *,
    user_id: uuid.UUID,
    organization_id: uuid.UUID,
    is_superadmin: bool,
    branch_roles: list[BranchRoleAssignment],
) -> None:
    dedup_branches: dict[uuid.UUID, str] = {
        assignment.branch_id: assignment.role for assignment in branch_roles
    }
    if dedup_branches:
        valid_branch_ids = set(
            db.scalars(
                select(Branch.id).where(
                    Branch.organization_id == organization_id,
                    Branch.id.in_(dedup_branches.keys()),
                )
            ).all()
        )
        if valid_branch_ids != set(dedup_branches.keys()):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Una o más sucursales seleccionadas no pertenecen a la organización.",
            )

    db.execute(
        delete(Membership).where(
            Membership.user_id == user_id,
            Membership.organization_id == organization_id,
        )
    )
    if is_superadmin:
        db.add(
            Membership(
                user_id=user_id,
                organization_id=organization_id,
                branch_id=None,
                role="admin",
            )
        )
    for branch_id, role in dedup_branches.items():
        db.add(
            Membership(
                user_id=user_id,
                organization_id=organization_id,
                branch_id=branch_id,
                role=role,
            )
        )


@router.get("/organization", response_model=OrganizationResponse)
def get_organization(
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(verify_csrf),
) -> OrganizationResponse:
    """Devuelve la organización asociada al usuario autenticado."""
    org_id = db.scalar(
        select(Membership.organization_id)
        .where(Membership.user_id == auth.user.id)
        .order_by(Membership.branch_id.is_(None).desc())
    )
    org = db.get(Organization, org_id) if org_id is not None else None
    if org is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organización no encontrada.",
        )
    return OrganizationResponse(
        id=org.id,
        name=org.name,
        subtitle=org.subtitle,
        brand_color=org.brand_color,
    )


@router.patch("/organization", response_model=OrganizationResponse)
def update_organization(
    payload: OrganizationUpdate,
    db: Session = Depends(get_db),
    ctx: OrganizationAdminContext = Depends(require_superadmin),
) -> OrganizationResponse:
    """Personaliza el nombre, subtítulo y color de marca de la empresa."""
    org = db.get(Organization, ctx.organization_id)
    if org is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organización no encontrada.",
        )

    changes: dict[str, object] = {}
    if payload.name is not None:
        org.name = payload.name.strip()
        changes["name"] = org.name
    if payload.subtitle is not None:
        cleaned_sub = payload.subtitle.strip()
        org.subtitle = cleaned_sub if cleaned_sub else None
        changes["subtitle"] = org.subtitle
    if payload.brand_color is not None:
        org.brand_color = payload.brand_color
        changes["brand_color"] = org.brand_color

    record_audit(
        db,
        branch_id=None,
        actor_id=ctx.user.id,
        action="organization.update",
        object_type="organization",
        object_id=str(org.id),
        safe_diff=changes,
    )
    db.commit()
    db.refresh(org)
    return OrganizationResponse(
        id=org.id,
        name=org.name,
        subtitle=org.subtitle,
        brand_color=org.brand_color,
    )


@router.get("/admin/users", response_model=list[AdminUserResponse])
def list_admin_users(
    db: Session = Depends(get_db),
    ctx: OrganizationAdminContext = Depends(require_superadmin),
) -> list[AdminUserResponse]:
    """Lista los usuarios y roles asignados dentro de la organización."""
    user_ids = db.scalars(
        select(Membership.user_id)
        .where(Membership.organization_id == ctx.organization_id)
        .distinct()
    ).all()
    if not user_ids:
        return []
    users = db.scalars(
        select(User).where(User.id.in_(user_ids)).order_by(User.display_name, User.email)
    ).all()
    return [_serialize_admin_user(db, u, ctx.organization_id) for u in users]


@router.post("/admin/users", response_model=AdminUserResponse, status_code=status.HTTP_201_CREATED)
def create_admin_user(
    payload: AdminUserCreate,
    db: Session = Depends(get_db),
    ctx: OrganizationAdminContext = Depends(require_superadmin),
) -> AdminUserResponse:
    """Crea un usuario con contraseña Argon2id y asigna sus roles por empresa o sucursal."""
    if not payload.is_superadmin and not payload.branch_roles:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Asigna el rol de superadmin o al menos un rol en una sucursal.",
        )

    existing = db.scalar(select(User).where(User.email == payload.email))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe un usuario registrado con ese correo electrónico.",
        )

    user = User(
        email=payload.email,
        display_name=payload.display_name.strip(),
        password_hash=hash_password(payload.password),
        active=True,
    )
    db.add(user)
    db.flush()

    _sync_user_memberships(
        db,
        user_id=user.id,
        organization_id=ctx.organization_id,
        is_superadmin=payload.is_superadmin,
        branch_roles=payload.branch_roles,
    )
    record_audit(
        db,
        branch_id=None,
        actor_id=ctx.user.id,
        action="admin.user_create",
        object_type="user",
        object_id=str(user.id),
        safe_diff={
            "is_superadmin": payload.is_superadmin,
            "branches_count": len(payload.branch_roles),
        },
    )
    db.commit()
    db.refresh(user)
    return _serialize_admin_user(db, user, ctx.organization_id)


@router.patch("/admin/users/{user_id}", response_model=AdminUserResponse)
def update_admin_user(
    user_id: uuid.UUID,
    payload: AdminUserUpdate,
    db: Session = Depends(get_db),
    ctx: OrganizationAdminContext = Depends(require_superadmin),
) -> AdminUserResponse:
    """Actualiza datos, estado, contraseña o roles de un usuario de la organización."""
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado.")

    org_membership = db.scalar(
        select(Membership.id).where(
            Membership.user_id == user.id,
            Membership.organization_id == ctx.organization_id,
        )
    )
    if org_membership is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuario no pertenece a tu organización.",
        )

    if user.id == ctx.user.id:
        if payload.active is False:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No puedes desactivar tu propia cuenta de superadmin.",
            )
        if payload.is_superadmin is False:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No puedes retirar tu propio rol de superadmin.",
            )

    if payload.email is not None and payload.email != user.email:
        conflict = db.scalar(select(User).where(User.email == payload.email, User.id != user.id))
        if conflict is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Ya existe otro usuario con ese correo electrónico.",
            )
        user.email = payload.email

    if payload.display_name is not None:
        user.display_name = payload.display_name.strip()

    if payload.password is not None:
        user.password_hash = hash_password(payload.password)

    if payload.active is not None:
        user.active = payload.active
        if not payload.active:
            active_sessions = db.scalars(
                select(UserSession).where(
                    UserSession.user_id == user.id,
                    UserSession.revoked_at.is_(None),
                )
            ).all()
            now = datetime.now(UTC)
            for s in active_sessions:
                s.revoked_at = now

    if payload.is_superadmin is not None or payload.branch_roles is not None:
        current = _serialize_admin_user(db, user, ctx.organization_id)
        next_superadmin = (
            payload.is_superadmin if payload.is_superadmin is not None else current.is_superadmin
        )
        next_branch_roles = (
            payload.branch_roles
            if payload.branch_roles is not None
            else [
                BranchRoleAssignment(branch_id=m.branch_id, role=m.role)  # type: ignore[arg-type]
                for m in current.memberships
                if m.branch_id is not None
            ]
        )
        if not next_superadmin and not next_branch_roles:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="El usuario debe conservar el rol de superadmin o al menos una sucursal.",
            )
        _sync_user_memberships(
            db,
            user_id=user.id,
            organization_id=ctx.organization_id,
            is_superadmin=next_superadmin,
            branch_roles=next_branch_roles,
        )

    record_audit(
        db,
        branch_id=None,
        actor_id=ctx.user.id,
        action="admin.user_update",
        object_type="user",
        object_id=str(user.id),
        safe_diff={"active": user.active},
    )
    db.commit()
    db.refresh(user)
    return _serialize_admin_user(db, user, ctx.organization_id)
