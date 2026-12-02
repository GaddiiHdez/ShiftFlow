from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Branch, Membership, Organization, User
from app.db.session import get_db
from app.schemas.auth import AuthorizedBranchSummary, AuthUserResponse, LoginRequest
from app.security.auth import (
    AuthContext,
    clear_auth_cookies,
    create_user_session,
    get_auth_context,
    get_superadmin_membership,
    resolve_branch_role,
    set_auth_cookies,
    verify_csrf,
)
from app.security.passwords import verify_password
from app.security.rate_limit import login_rate_limiter

router = APIRouter(prefix="/auth", tags=["auth"])


def _get_authorized_branches(db: Session, user: User) -> list[AuthorizedBranchSummary]:
    org_ids = db.scalars(
        select(Membership.organization_id).where(Membership.user_id == user.id)
    ).all()
    if not org_ids:
        return []
    branches = db.scalars(
        select(Branch)
        .where(Branch.organization_id.in_(set(org_ids)), Branch.active.is_(True))
        .order_by(Branch.name)
    ).all()
    summaries: list[AuthorizedBranchSummary] = []
    for branch in branches:
        role = resolve_branch_role(db, user.id, branch)
        if role is not None:
            summaries.append(
                AuthorizedBranchSummary(
                    branch_id=branch.id,
                    organization_id=branch.organization_id,
                    name=branch.name,
                    timezone=branch.timezone,
                    locale=branch.locale,
                    role=role,
                )
            )
    return summaries


def _build_auth_user_response(
    db: Session,
    *,
    user: User,
    csrf_token: str,
    session_token: str | None = None,
) -> AuthUserResponse:
    superadmin_membership = get_superadmin_membership(db, user.id)
    org_id = superadmin_membership.organization_id if superadmin_membership else None
    if org_id is None:
        org_id = db.scalar(select(Membership.organization_id).where(Membership.user_id == user.id))
    org = db.get(Organization, org_id) if org_id is not None else None
    return AuthUserResponse(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        csrf_token=csrf_token,
        session_token=session_token,
        is_superadmin=superadmin_membership is not None,
        organization_id=org.id if org else None,
        organization_name=org.name if org else None,
        organization_subtitle=org.subtitle if org else None,
        organization_brand_color=org.brand_color if org else "#4F46E5",
        branches=_get_authorized_branches(db, user),
    )


@router.post("/login", response_model=AuthUserResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    client_type: str | None = Header(default=None, alias="X-Client-Type"),
) -> AuthUserResponse:
    """Inicia sesión con correo y contraseña y emite cookies HttpOnly + CSRF."""
    client_ip = request.client.host if request.client else "unknown"
    normalized_email = payload.email.strip().lower()
    rate_key = f"{client_ip}:{normalized_email}"

    if login_rate_limiter.is_blocked(rate_key):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Demasiados intentos fallidos. Intenta de nuevo en unos minutos.",
        )

    user = db.scalar(select(User).where(User.email == normalized_email))
    if user is None or not user.active or not verify_password(payload.password, user.password_hash):
        login_rate_limiter.record_failure(rate_key)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales inválidas.",
        )

    login_rate_limiter.clear(rate_key)
    raw_token, user_session = create_user_session(db, user)
    set_auth_cookies(response, raw_token, user_session.csrf_token)

    return _build_auth_user_response(
        db,
        user=user,
        csrf_token=user_session.csrf_token,
        session_token=raw_token if (client_type or "").lower() == "mobile" else None,
    )


@router.post("/logout")
def logout(
    response: Response,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(verify_csrf),
) -> dict[str, str]:
    """Revoca la sesión actual y limpia las cookies."""
    auth.session.revoked_at = datetime.now(UTC)
    db.add(auth.session)
    db.commit()
    clear_auth_cookies(response)
    return {"status": "logged_out"}


@router.get("/me", response_model=AuthUserResponse)
def me(
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(get_auth_context),
) -> AuthUserResponse:
    """Devuelve el usuario autenticado, su token CSRF y sus sucursales autorizadas."""
    return _build_auth_user_response(
        db,
        user=auth.user,
        csrf_token=auth.session.csrf_token,
    )
