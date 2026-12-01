from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.db.models import Employee, ShiftTemplate
from app.db.seed import DEV_DEFAULT_PASSWORD, run_seed
from app.db.session import SessionLocal
from app.main import app
from app.security.rate_limit import login_rate_limiter


def _ensure_seeded() -> dict[str, str]:
    db = SessionLocal()
    try:
        first = run_seed(db)
        second = run_seed(db)
        assert first == second
        return second
    finally:
        db.close()


def test_seed_idempotent_and_auth_isolation() -> None:
    """Valida seed idempotente, login, CSRF, rate limit, T21 aislamiento y CRUD en Postgres."""
    login_rate_limiter.reset()
    seeded = _ensure_seeded()
    demo_branch_id = seeded["demo_branch_id"]
    norte_branch_id = seeded["norte_branch_id"]

    client = TestClient(app)

    # 1. Sin sesión -> 401
    assert client.get("/api/v1/auth/me").status_code == 401

    # 2. Login exitoso como gerente
    res = client.post(
        "/api/v1/auth/login",
        json={"email": "gerente@shiftflow.local", "password": DEV_DEFAULT_PASSWORD},
    )
    assert res.status_code == 200
    body = res.json()
    csrf = body["csrf_token"]
    assert len(body["branches"]) == 1
    assert body["branches"][0]["branch_id"] == demo_branch_id

    # 3. T21: gerente no puede acceder a Sucursal Norte -> 403
    assert client.get(f"/api/v1/branches/{norte_branch_id}/employees").status_code == 403

    # 4. Listar empleados de Sucursal Demo -> 18 del fixture
    emps_res = client.get(f"/api/v1/branches/{demo_branch_id}/employees?limit=50")
    assert emps_res.status_code == 200
    assert emps_res.json()["total"] == 18

    # 5. CSRF faltante en mutación -> 403
    positions = client.get(f"/api/v1/branches/{demo_branch_id}/positions").json()
    gen_pos = next(p for p in positions if p["code"] == "POS-GEN")
    no_csrf_res = client.post(
        f"/api/v1/branches/{demo_branch_id}/employees",
        json={
            "employee_code": "TMP99",
            "display_name": "Temporal 99",
            "position_id": gen_pos["id"],
            "contract": {
                "contract_type": "TP",
                "weekly_minutes": 1380,
                "workdays": 3,
                "rest_days": 4,
            },
        },
    )
    assert no_csrf_res.status_code == 403

    # 6. Crear empleado con CSRF válido y verificar persistencia
    create_emp = client.post(
        f"/api/v1/branches/{demo_branch_id}/employees",
        headers={"X-CSRF-Token": csrf},
        json={
            "employee_code": "TMP99",
            "display_name": "Temporal 99",
            "position_id": gen_pos["id"],
            "contract": {
                "contract_type": "TP",
                "weekly_minutes": 1380,
                "workdays": 3,
                "rest_days": 4,
            },
            "allowed_weekdays": [4, 5, 6],
        },
    )
    assert create_emp.status_code == 201
    emp_id = create_emp.json()["id"]
    assert client.get(f"/api/v1/branches/{demo_branch_id}/employees/{emp_id}").status_code == 200

    # 7. T02 vía API: turno 16:00-23:30 rechazado con 422
    bad_shift = client.post(
        f"/api/v1/branches/{demo_branch_id}/shift-templates",
        headers={"X-CSRF-Token": csrf},
        json={
            "code": "BAD-NIGHT",
            "name": "Nocturno excedido",
            "start_minute": 960,
            "end_minute": 1410,
            "break_segments": [],
        },
    )
    assert bad_shift.status_code == 422

    # 8. Logout revoca sesión -> /auth/me devuelve 401
    logout_res = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    assert logout_res.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401

    # 9. Lector no puede mutar -> 403
    reader_client = TestClient(app)
    r_login = reader_client.post(
        "/api/v1/auth/login",
        json={"email": "lector@shiftflow.local", "password": DEV_DEFAULT_PASSWORD},
    )
    assert r_login.status_code == 200
    r_csrf = r_login.json()["csrf_token"]
    r_mutate = reader_client.post(
        f"/api/v1/branches/{demo_branch_id}/shift-templates",
        headers={"X-CSRF-Token": r_csrf},
        json={
            "code": "READER-TRY",
            "name": "Intento lector",
            "start_minute": 480,
            "end_minute": 960,
            "break_segments": [],
        },
    )
    assert r_mutate.status_code == 403

    # 10. Autenticación móvil con X-Client-Type: mobile y Authorization: Bearer
    mobile_client = TestClient(app)
    m_login = mobile_client.post(
        "/api/v1/auth/login",
        headers={"X-Client-Type": "mobile"},
        json={"email": "gerente@shiftflow.local", "password": DEV_DEFAULT_PASSWORD},
    )
    assert m_login.status_code == 200
    m_token = m_login.json()["session_token"]
    assert m_token is not None
    mobile_client.cookies.clear()
    assert (
        mobile_client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {m_token}"}
        ).status_code
        == 200
    )
    assert (
        mobile_client.post(
            "/api/v1/auth/logout", headers={"Authorization": f"Bearer {m_token}"}
        ).status_code
        == 200
    )
    assert (
        mobile_client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {m_token}"}
        ).status_code
        == 401
    )

    # 11. Rate limit en login -> 429 tras 10 intentos fallidos
    for _ in range(10):
        fail_res = reader_client.post(
            "/api/v1/auth/login",
            json={"email": "ratelimit@shiftflow.local", "password": "wrong"},
        )
        assert fail_res.status_code == 401
    blocked_res = reader_client.post(
        "/api/v1/auth/login",
        json={"email": "ratelimit@shiftflow.local", "password": "wrong"},
    )
    assert blocked_res.status_code == 429

    # Limpiar registro temporal de prueba en Postgres
    db = SessionLocal()
    try:
        db.execute(
            delete(Employee).where(
                Employee.branch_id == demo_branch_id,
                Employee.employee_code == "TMP99",
            )
        )
        db.execute(
            delete(ShiftTemplate).where(
                ShiftTemplate.branch_id == demo_branch_id,
                ShiftTemplate.code == "BAD-NIGHT",
            )
        )
        db.commit()
        remaining = db.scalars(select(Employee).where(Employee.branch_id == demo_branch_id)).all()
        assert len(remaining) == 18
    finally:
        db.close()
