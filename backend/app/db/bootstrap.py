import os
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Area, Branch, Membership, Organization, Policy, Position, User
from app.db.session import SessionLocal
from app.security.passwords import hash_password


def run_bootstrap(
    db: Session,
    *,
    org_name: str,
    branch_name: str,
    admin_email: str,
    admin_password: str,
    timezone_name: str = "America/Mazatlan",
) -> dict[str, str]:
    """Inicializa organización, sucursal base y administrador de forma idempotente en producción."""
    if len(admin_password) < 12:
        raise ValueError("BOOTSTRAP_ADMIN_PASSWORD debe tener al menos 12 caracteres.")

    normalized_email = admin_email.strip().lower()
    org = db.scalar(select(Organization).where(Organization.name == org_name))
    if org is None:
        org = Organization(name=org_name)
        db.add(org)
        db.flush()

    branch = db.scalar(
        select(Branch).where(Branch.organization_id == org.id, Branch.name == branch_name)
    )
    if branch is None:
        branch = Branch(
            organization_id=org.id,
            name=branch_name,
            timezone=timezone_name,
            locale="es-MX",
            active=True,
        )
        db.add(branch)
        db.flush()

        db.add(
            Policy(
                branch_id=branch.id,
                version=1,
                effective_from=date.today(),
                config={
                    "day_start": 360,
                    "night_start": 1200,
                    "night_threshold_minutes": 210,
                    "limits": {"day": 480, "mixed": 450, "night": 420},
                    "minimum_rest_between_minutes": 480,
                    "review_required": True,
                    "strict_shift_mix_enabled": False,
                },
                review_required=True,
            )
        )
        for code, area_name, pos_name in [
            ("GEN", "Operación General", "Colaborador General"),
            ("MGR", "Gerencia", "Gerente de Turno"),
            ("PROM", "Promotoría", "Promotor"),
        ]:
            area = Area(branch_id=branch.id, code=code, name=area_name, active=True)
            db.add(area)
            db.flush()
            db.add(
                Position(
                    branch_id=branch.id,
                    area_id=area.id,
                    code=f"POS-{code}",
                    name=pos_name,
                    active=True,
                )
            )

    user = db.scalar(select(User).where(User.email == normalized_email))
    if user is None:
        user = User(
            email=normalized_email,
            display_name="Administrador",
            password_hash=hash_password(admin_password),
            active=True,
        )
        db.add(user)
        db.flush()

    membership = db.scalar(
        select(Membership).where(
            Membership.user_id == user.id,
            Membership.organization_id == org.id,
            Membership.branch_id.is_(None),
        )
    )
    if membership is None:
        db.add(
            Membership(
                user_id=user.id,
                organization_id=org.id,
                branch_id=None,
                role="admin",
            )
        )

    db.commit()
    return {
        "organization_id": str(org.id),
        "branch_id": str(branch.id),
        "admin_user_id": str(user.id),
    }


def main() -> None:
    org_name = os.environ.get("BOOTSTRAP_ORG_NAME", "Mi Empresa").strip()
    branch_name = os.environ.get("BOOTSTRAP_BRANCH_NAME", "Sucursal Principal").strip()
    admin_email = os.environ["BOOTSTRAP_ADMIN_EMAIL"]
    admin_password = os.environ["BOOTSTRAP_ADMIN_PASSWORD"]
    tz = os.environ.get("BOOTSTRAP_TIMEZONE", "America/Mazatlan").strip()

    db = SessionLocal()
    try:
        res = run_bootstrap(
            db,
            org_name=org_name,
            branch_name=branch_name,
            admin_email=admin_email,
            admin_password=admin_password,
            timezone_name=tz,
        )
        print("Bootstrap completado:", res)
    finally:
        db.close()


if __name__ == "__main__":
    main()
