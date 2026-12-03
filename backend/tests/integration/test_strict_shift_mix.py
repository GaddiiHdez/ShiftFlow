from collections import Counter
from datetime import date
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.db.models import (
    Area,
    Availability,
    Branch,
    Contract,
    Employee,
    Membership,
    Organization,
    Position,
    ShiftTemplate,
    User,
)
from app.db.session import SessionLocal
from app.main import app
from app.security.passwords import hash_password
from app.services.job_worker import process_next_job


def _add[T](db: Session, row: T) -> T:
    db.add(row)
    db.flush()
    return row


def _add_template(db: Session, branch_id: UUID, code: str, start: int, end: int) -> None:
    db.add(
        ShiftTemplate(branch_id=branch_id, code=code, name=code, start_minute=start, end_minute=end)
    )


def test_saved_strict_shift_mix_controls_generation_validation_and_publish() -> None:
    password = "synthetic-test-shiftmix"
    email = f"shiftmix-{uuid4().hex}@shiftflow.local"
    week = date(2026, 12, 7)
    with SessionLocal.begin() as db:
        org = _add(db, Organization(name="Mezcla de turnos (pruebas)"))
        user = _add(
            db, User(email=email, password_hash=hash_password(password), display_name="Admin")
        )
        branch = _add(db, Branch(organization_id=org.id, name="Sucursal de prueba"))
        db.add(Membership(user_id=user.id, organization_id=org.id, role="admin"))
        area = _add(db, Area(branch_id=branch.id, code="GEN", name="General"))
        position = _add(
            db, Position(branch_id=branch.id, area_id=area.id, code="GEN", name="General")
        )
        employee = _add(
            db,
            Employee(
                branch_id=branch.id, position_id=position.id, employee_code="E1", display_name="E1"
            ),
        )
        db.add(
            Contract(
                employee_id=employee.id,
                contract_type="TC",
                weekly_minutes=2760,
                workdays=6,
                rest_days=1,
            )
        )
        db.add_all(
            Availability(employee_id=employee.id, weekday=weekday, available=True)
            for weekday in range(7)
        )
        _add_template(db, branch.id, "8h", 480, 960)
        _add_template(db, branch.id, "7.5h", 780, 1230)
        org_id, branch_id, user_id = org.id, branch.id, user.id

    try:
        with TestClient(app) as client:
            login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
            assert login.status_code == 200, login.text
            headers = {"X-CSRF-Token": login.json()["csrf_token"]}
            branch_url = f"/api/v1/branches/{branch_id}"

            def set_strict_mix(enabled: bool) -> None:
                response = client.patch(
                    f"{branch_url}/policy",
                    json={
                        "effective_from": week.isoformat(),
                        "config": {"strict_shift_mix_enabled": enabled},
                    },
                    headers=headers,
                )
                assert response.status_code == 200, response.text
                assert response.json()["config"]["strict_shift_mix_enabled"] is enabled

            set_strict_mix(False)
            created = client.post(
                f"{branch_url}/schedules", json={"week_start": week.isoformat()}, headers=headers
            )
            assert created.status_code == 201, created.text
            schedule_url = f"/api/v1/schedules/{created.json()['id']}"

            def current_schedule() -> dict:
                response = client.get(schedule_url)
                assert response.status_code == 200, response.text
                return response.json()

            def generate() -> dict:
                job = client.post(
                    f"{schedule_url}/generate",
                    json={
                        "expected_revision": current_schedule()["revision"],
                        "auto_process": False,
                    },
                    headers=headers,
                )
                assert job.status_code == 202, job.text
                with SessionLocal() as db:
                    processed = process_next_job(db)
                    assert processed is not None and str(processed.id) == job.json()["id"]
                response = client.get(f"/api/v1/jobs/{job.json()['id']}")
                assert response.status_code == 200, response.text
                return response.json()

            def durations() -> Counter[int]:
                return Counter(
                    assignment["end_minute"] - assignment["start_minute"]
                    for assignment in current_schedule()["assignments"]
                    if assignment["status"] == "WORK"
                )

            def validate() -> dict:
                response = client.post(f"{schedule_url}/validate", headers=headers)
                assert response.status_code == 200, response.text
                return response.json()

            def publish() -> Response:
                return client.post(
                    f"{schedule_url}/publish",
                    json={"expected_revision": current_schedule()["revision"]},
                    headers=headers,
                )

            assert generate()["status"] == "completed"
            assert durations() == {480: 2, 450: 4}
            assert validate()["valid"]

            set_strict_mix(True)
            invalid = validate()
            assert not invalid["valid"]
            assert "SHIFT_MIX_VIOLATION" in {e["code"] for e in invalid["errors"]}
            assert publish().status_code == 422
            assert generate()["solver_metrics"]["solver_status"] == "INFEASIBLE"

            # El turno 16–23 dura 7 h, aunque la política demo lo clasifica como mixto.
            with SessionLocal.begin() as db:
                _add_template(db, branch_id, "7h", 960, 1380)

            assert generate()["status"] == "completed"
            assert durations() == {480: 3, 450: 2, 420: 1}
            assert validate()["valid"]
            assert publish().status_code == 200
    finally:
        with SessionLocal.begin() as db:
            db.execute(delete(Organization).where(Organization.id == org_id))
            db.execute(delete(User).where(User.id == user_id))
