import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import Cookie, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import Branch, Membership, User, UserSession
from app.db.session import get_db

SESSION_COOKIE_NAME = "shiftflow_session"
CSRF_COOKIE_NAME = "shiftflow_csrf"
SESSION_TTL_HOURS = 24 * 7

ROLE_RANK: dict[str, int] = {
    "reader": 1,
    "manager": 2,
    "admin": 3,
}


@dataclass(frozen=True)
class AuthContext:
    user: User
    session: UserSession
    via_bearer: bool = False


@dataclass(frozen=True)
class BranchAccessContext:
    user: User
    branch: Branch
    role: str


@dataclass(frozen=True)
class OrganizationAdminContext:
    user: User
    organization_id: uuid.UUID


def hash_session_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_user_session(db: Session, user: User) -> tuple[str, UserSession]:
    """Crea una sesión persistente con token de sesión y token CSRF."""
    raw_token = secrets.token_urlsafe(48)
    csrf_token = secrets.token_urlsafe(32)
    now = datetime.now(UTC)
    session = UserSession(
        user_id=user.id,
        token_hash=hash_session_token(raw_token),
        csrf_token=csrf_token,
        created_at=now,
        expires_at=now + timedelta(hours=SESSION_TTL_HOURS),
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return raw_token, session


def set_auth_cookies(response: Response, raw_token: str, csrf_token: str) -> None:
    settings = get_settings()
    max_age = SESSION_TTL_HOURS * 3600
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        samesite="lax",
        secure=settings.session_cookie_secure,
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        samesite="lax",
        secure=settings.session_cookie_secure,
        max_age=max_age,
        path="/",
    )


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(key=CSRF_COOKIE_NAME, path="/")


def get_auth_context(
    db: Session = Depends(get_db),
    session_token: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> AuthContext:
    """Obtiene el usuario autenticado desde cookie HttpOnly o token Bearer móvil."""
    raw_token = session_token
    via_bearer = False
    if authorization and authorization.lower().startswith("bearer "):
        raw_token = authorization.split(" ", 1)[1].strip()
        via_bearer = True

    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesión no iniciada o expirada.",
        )

    token_hash = hash_session_token(raw_token)
    now = datetime.now(UTC)
    stmt = (
        select(UserSession, User)
        .join(User, User.id == UserSession.user_id)
        .where(
            UserSession.token_hash == token_hash,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
            User.active.is_(True),
        )
    )
    row = db.execute(stmt).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesión inválida o expirada.",
        )

    user_session, user = row
    return AuthContext(user=user, session=user_session, via_bearer=via_bearer)


def verify_csrf(
    request: Request,
    auth: AuthContext = Depends(get_auth_context),
    csrf_header: str | None = Header(default=None, alias="X-CSRF-Token"),
) -> AuthContext:
    """Exige token CSRF válido en mutaciones autenticadas por cookie."""
    if not auth.via_bearer and request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        if not csrf_header or not secrets.compare_digest(csrf_header, auth.session.csrf_token):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Token CSRF inválido o faltante.",
            )
    return auth


def resolve_branch_role(db: Session, user_id: uuid.UUID, branch: Branch) -> str | None:
    """Calcula el rol efectivo del usuario sobre una sucursal."""
    stmt = select(Membership).where(
        Membership.user_id == user_id,
        Membership.organization_id == branch.organization_id,
    )
    memberships = db.scalars(stmt).all()
    best_role: str | None = None
    best_rank = 0
    for m in memberships:
        applies = (m.branch_id == branch.id) or (m.branch_id is None and m.role == "admin")
        if applies and ROLE_RANK.get(m.role, 0) > best_rank:
            best_role = m.role
            best_rank = ROLE_RANK[m.role]
    return best_role


def require_branch_access(min_role: str = "reader"):
    """Dependencia que valida pertenencia y rol mínimo sobre la sucursal solicitada."""

    def _dependency(
        branch_id: uuid.UUID,
        request: Request,
        db: Session = Depends(get_db),
        auth: AuthContext = Depends(verify_csrf),
    ) -> BranchAccessContext:
        branch = db.get(Branch, branch_id)
        if branch is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No tiene acceso a esta sucursal.",
            )
        role = resolve_branch_role(db, auth.user.id, branch)
        if role is None or ROLE_RANK.get(role, 0) < ROLE_RANK[min_role]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Permisos insuficientes para esta sucursal.",
            )
        return BranchAccessContext(user=auth.user, branch=branch, role=role)

    return _dependency


def get_superadmin_membership(db: Session, user_id: uuid.UUID) -> Membership | None:
    """Devuelve la membresía global de administrador de organización si existe."""
    return db.scalar(
        select(Membership).where(
            Membership.user_id == user_id,
            Membership.branch_id.is_(None),
            Membership.role == "admin",
        )
    )


def require_superadmin(
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(verify_csrf),
) -> OrganizationAdminContext:
    """Exige rol superadmin (administrador global de organización) y CSRF válido."""
    membership = get_superadmin_membership(db, auth.user.id)
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Se requiere rol de superadmin para esta operación.",
        )
    return OrganizationAdminContext(user=auth.user, organization_id=membership.organization_id)
