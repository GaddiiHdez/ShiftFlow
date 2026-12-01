from datetime import date
from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import delete, select

from app.db.models import Employee, GenerationJob, Schedule
from app.db.seed import DEV_DEFAULT_PASSWORD, run_seed
from app.db.session import SessionLocal
from app.main import app
from app.services.job_worker import process_next_job


def test_phase3_edit_publish_clone_csv_and_excel_security() -> None:
    """T20, T22, T23, T24 e importación CSV contra PostgreSQL real."""
    db = SessionLocal()
    try:
        seeded = run_seed(db)
        norte_id = seeded["norte_branch_id"]
    finally:
        db.close()

    client = TestClient(app)
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@shiftflow.local", "password": DEV_DEFAULT_PASSWORD},
    )
    assert login.status_code == 200
    csrf = login.json()["csrf_token"]

    week_str = "2026-12-14"
    db = SessionLocal()
    try:
        old_scheds = db.scalars(
            select(Schedule).where(
                Schedule.branch_id == norte_id,
                Schedule.week_start == date.fromisoformat(week_str),
            )
        ).all()
        for s in old_scheds:
            db.execute(delete(GenerationJob).where(GenerationJob.schedule_id == s.id))
            db.delete(s)
        db.execute(
            delete(Employee).where(
                Employee.branch_id == norte_id,
                Employee.employee_code.in_(["CSV01", "=1+1"]),
            )
        )
        db.commit()
    finally:
        db.close()

    # 1. Crear horario y generar solución válida en Sucursal Norte
    sched = client.post(
        f"/api/v1/branches/{norte_id}/schedules",
        headers={"X-CSRF-Token": csrf},
        json={"week_start": week_str},
    ).json()
    sched_id = sched["id"]

    job = client.post(
        f"/api/v1/schedules/{sched_id}/generate",
        headers={"X-CSRF-Token": csrf},
        json={
            "mode": "full",
            "expected_revision": 1,
            "time_limit_seconds": 15,
            "auto_process": False,
        },
    ).json()

    db = SessionLocal()
    try:
        processed = process_next_job(db)
        assert processed is not None and processed.status == "completed"
        assert str(processed.id) == job["id"]
    finally:
        db.close()

    sched_full = client.get(f"/api/v1/schedules/{sched_id}").json()
    rev = sched_full["revision"]
    first_assign = next(a for a in sched_full["assignments"] if a["status"] == "WORK")

    # 2. T20: edición manual inválida persiste en borrador pero bloquea publicación con 422
    bad_patch = client.patch(
        f"/api/v1/schedules/{sched_id}/assignments/{first_assign['id']}",
        headers={"X-CSRF-Token": csrf},
        json={
            "expected_revision": rev,
            "status": "REST",
            "locked": True,
        },
    )
    assert bad_patch.status_code == 200
    assert bad_patch.json()["validation"]["valid"] is False
    new_rev = bad_patch.json()["validation"]["revision"]

    pub_fail = client.post(
        f"/api/v1/schedules/{sched_id}/publish",
        headers={"X-CSRF-Token": csrf},
        json={"expected_revision": new_rev},
    )
    assert pub_fail.status_code == 422

    # 3. T22: revisión obsoleta devuelve 409
    stale_patch = client.patch(
        f"/api/v1/schedules/{sched_id}/assignments/{first_assign['id']}",
        headers={"X-CSRF-Token": csrf},
        json={"expected_revision": rev, "status": "REST", "locked": False},
    )
    assert stale_patch.status_code == 409

    # 4. Restaurar turno válido y publicar (T23)
    restore_patch = client.patch(
        f"/api/v1/schedules/{sched_id}/assignments/{first_assign['id']}",
        headers={"X-CSRF-Token": csrf},
        json={
            "expected_revision": new_rev,
            "status": first_assign["status"],
            "shift_template_id": first_assign["shift_template_id"],
            "effective_area_id": first_assign["effective_area_id"],
            "start_minute": first_assign["start_minute"],
            "end_minute": first_assign["end_minute"],
            "locked": False,
        },
    )
    assert restore_patch.status_code == 200
    assert restore_patch.json()["validation"]["valid"] is True
    pub_rev = restore_patch.json()["validation"]["revision"]

    pub_ok = client.post(
        f"/api/v1/schedules/{sched_id}/publish",
        headers={"X-CSRF-Token": csrf},
        json={"expected_revision": pub_rev},
    )
    assert pub_ok.status_code == 200
    assert pub_ok.json()["status"] == "published"

    # Publicado es inmutable -> 409
    immut = client.patch(
        f"/api/v1/schedules/{sched_id}/assignments/{first_assign['id']}",
        headers={"X-CSRF-Token": csrf},
        json={"expected_revision": pub_ok.json()["revision"], "status": "REST"},
    )
    assert immut.status_code == 409

    # Clonar horario publicado a nuevo borrador
    cloned = client.post(
        f"/api/v1/schedules/{sched_id}/clone",
        headers={"X-CSRF-Token": csrf},
        json={},
    )
    assert cloned.status_code == 201
    assert cloned.json()["status"] == "draft"
    cloned_id = cloned.json()["id"]

    # 5. CSV import preview + commit incluyendo nombre peligroso '=1+1' para probar T24 Excel
    csv_body = (
        "employee_code,display_name,position_code,contract_type,weekly_minutes,workdays\n"
        "CSV01,Empleado CSV,POS-GEN,TP,0,0\n"
        '"=1+1","=1+1",POS-GEN,TP,0,0\n'
    )
    prev_res = client.post(
        f"/api/v1/branches/{norte_id}/imports/employees/preview",
        headers={"X-CSRF-Token": csrf},
        json={"csv_text": csv_body},
    )
    assert prev_res.status_code == 200
    assert prev_res.json()["valid_count"] == 2

    comm_res = client.post(
        f"/api/v1/branches/{norte_id}/imports/employees/commit",
        headers={"X-CSRF-Token": csrf},
        json={"csv_text": csv_body},
    )
    assert comm_res.status_code == 200
    assert comm_res.json()["imported_count"] == 2

    # 6. T24: exportar Excel y verificar con openpyxl + neutralización '=1+1'
    xlsx_res = client.get(f"/api/v1/schedules/{sched_id}/export.xlsx")
    assert xlsx_res.status_code == 200
    wb = load_workbook(BytesIO(xlsx_res.content), data_only=False)
    assert set(wb.sheetnames) == {"Horario", "Cobertura", "Actividades", "Validación"}
    ws = wb["Horario"]
    names = [ws.cell(row=r, column=2).value for r in range(5, ws.max_row + 1)]
    assert "'=1+1" in names
    for r in range(5, ws.max_row + 1):
        val = ws.cell(row=r, column=2).value
        if val == "'=1+1":
            assert ws.cell(row=r, column=2).data_type == "s"

    # Limpieza
    db = SessionLocal()
    try:
        db.execute(
            delete(GenerationJob).where(GenerationJob.schedule_id.in_([sched_id, cloned_id]))
        )
        db.execute(delete(Schedule).where(Schedule.id.in_([sched_id, cloned_id])))
        db.execute(
            delete(Employee).where(
                Employee.branch_id == norte_id,
                Employee.employee_code.in_(["CSV01", "=1+1"]),
            )
        )
        db.commit()
    finally:
        db.close()
