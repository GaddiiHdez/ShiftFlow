import uuid

from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.db.bootstrap import run_bootstrap
from app.db.models import Organization, User
from app.db.seed import DEV_DEFAULT_PASSWORD, run_seed
from app.db.session import SessionLocal
from app.main import app
from app.security.passwords import hash_password
from app.security.rate_limit import login_rate_limiter


def test_superadmin_org_branches_and_user_management() -> None:
    """Valida permisos superadmin, personalización de empresa/sucursal y gestión de usuarios."""
    login_rate_limiter.reset()
    tag = uuid.uuid4().hex[:6]
    admin_email = f"superadmin.{tag}@shiftflow.local"
    admin_pwd = f"Super{tag}!"
    created_email = f"supervisor.{tag}@shiftflow.local"
    mgr_email = f"gerente.{tag}@shiftflow.local"

    db = SessionLocal()
    org_id: str | None = None
    try:
        run_seed(db)
        boot = run_bootstrap(
            db,
            org_name=f"Empresa Test {tag}",
            branch_name=f"Matriz {tag}",
            admin_email=admin_email,
            admin_password=admin_pwd,
        )
        org_id = boot["organization_id"]
        # Agregar un usuario gerente de la misma organización para validar rechazo 403
        mgr = User(
            email=mgr_email,
            display_name="Gerente Test",
            password_hash=hash_password(DEV_DEFAULT_PASSWORD),
            active=True,
        )
        db.add(mgr)
        db.flush()
        from app.db.models import Membership

        db.add(
            Membership(
                user_id=mgr.id,
                organization_id=uuid.UUID(org_id),
                branch_id=uuid.UUID(boot["branch_id"]),
                role="manager",
            )
        )
        db.commit()

        client = TestClient(app)

        # 1. Usuario gerente no puede usar endpoints exclusivos de superadmin
        mgr_login = client.post(
            "/api/v1/auth/login",
            json={"email": mgr_email, "password": DEV_DEFAULT_PASSWORD},
        )
        assert mgr_login.status_code == 200
        mgr_body = mgr_login.json()
        assert mgr_body["is_superadmin"] is False
        assert (
            client.patch(
                "/api/v1/organization",
                headers={"X-CSRF-Token": mgr_body["csrf_token"]},
                json={"name": "Intento No Autorizado"},
            ).status_code
            == 403
        )
        assert client.get("/api/v1/admin/users").status_code == 403

        # 2. Login como superadmin (admin global de organización)
        admin_login = client.post(
            "/api/v1/auth/login",
            json={"email": admin_email, "password": admin_pwd},
        )
        assert admin_login.status_code == 200
        admin_body = admin_login.json()
        assert admin_body["is_superadmin"] is True
        assert admin_body["organization_id"] == org_id
        csrf = admin_body["csrf_token"]

        # 3. Personalizar empresa
        org_patch = client.patch(
            "/api/v1/organization",
            headers={"X-CSRF-Token": csrf},
            json={
                "name": f"Grupo ShiftFlow {tag}",
                "subtitle": "Control Operativo Nacional",
                "brand_color": "#0F766E",
            },
        )
        assert org_patch.status_code == 200
        assert org_patch.json()["name"] == f"Grupo ShiftFlow {tag}"
        assert org_patch.json()["brand_color"] == "#0F766E"

        me_res = client.get("/api/v1/auth/me")
        assert me_res.status_code == 200
        assert me_res.json()["organization_name"] == f"Grupo ShiftFlow {tag}"
        assert me_res.json()["organization_brand_color"] == "#0F766E"

        # 4. Crear nueva sucursal
        new_branch = client.post(
            "/api/v1/branches",
            headers={"X-CSRF-Token": csrf},
            json={
                "name": f"Sucursal Pacífico {tag}",
                "timezone": "America/Mazatlan",
                "locale": "es-MX",
            },
        )
        assert new_branch.status_code == 201
        branch_id = new_branch.json()["id"]

        # 5. Crear usuario gerente asignado a la nueva sucursal (contraseña 9 caracteres)
        create_user = client.post(
            "/api/v1/admin/users",
            headers={"X-CSRF-Token": csrf},
            json={
                "email": created_email,
                "display_name": "Supervisor Pacífico",
                "password": "Clave9Chr",
                "is_superadmin": False,
                "branch_roles": [{"branch_id": branch_id, "role": "manager"}],
            },
        )
        assert create_user.status_code == 201
        created_user = create_user.json()
        assert created_user["email"] == created_email
        assert created_user["is_superadmin"] is False
        assert len(created_user["memberships"]) == 1
        assert created_user["memberships"][0]["role"] == "manager"

        # 6. Verificar listado, actualización de rol y protección anti-autobloqueo
        users_list = client.get("/api/v1/admin/users")
        assert users_list.status_code == 200
        assert any(u["email"] == created_email for u in users_list.json())

        self_disable = client.patch(
            f"/api/v1/admin/users/{admin_body['id']}",
            headers={"X-CSRF-Token": csrf},
            json={"active": False},
        )
        assert self_disable.status_code == 400

        promote = client.patch(
            f"/api/v1/admin/users/{created_user['id']}",
            headers={"X-CSRF-Token": csrf},
            json={"branch_roles": [{"branch_id": branch_id, "role": "reader"}]},
        )
        assert promote.status_code == 200
        assert promote.json()["memberships"][0]["role"] == "reader"
    finally:
        if org_id is not None:
            db.execute(delete(Organization).where(Organization.id == uuid.UUID(org_id)))
        db.execute(delete(User).where(User.email.in_([admin_email, created_email, mgr_email])))
        db.commit()
        db.close()
