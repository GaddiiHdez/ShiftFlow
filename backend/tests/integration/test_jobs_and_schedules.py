from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.db.models import GenerationJob, Schedule
from app.db.seed import DEV_DEFAULT_PASSWORD, run_seed
from app.db.session import SessionLocal
from app.main import app
from app.services.job_worker import process_next_job


def test_schedule_generate_validate_and_t22_stale_revision() -> None:
    """Flujo real Postgres: crear semana en Sucursal Norte -> generar job -> validar -> T22 revisión concurrente."""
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

    week_str = "2026-12-07"
    # Limpiar posibles corridas previas de esa semana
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
        db.commit()
    finally:
        db.close()

    # 1. Crear borrador
    sched_res = client.post(
        f"/api/v1/branches/{norte_id}/schedules",
        headers={"X-CSRF-Token": csrf},
        json={"week_start": week_str},
    )
    assert sched_res.status_code == 201
    sched = sched_res.json()
    sched_id = sched["id"]
    assert sched["revision"] == 1

    # 2. Encolar generación (auto_process=False para procesar determinísticamente en test)
    gen_res = client.post(
        f"/api/v1/schedules/{sched_id}/generate",
        headers={"X-CSRF-Token": csrf},
        json={
            "mode": "full",
            "expected_revision": 1,
            "time_limit_seconds": 15,
            "auto_process": False,
        },
    )
    assert gen_res.status_code == 202
    job_id = gen_res.json()["id"]

    # Procesar job en worker persistente
    db = SessionLocal()
    try:
        processed = process_next_job(db)
        assert processed is not None
        assert str(processed.id) == job_id
        assert processed.status == "completed"
    finally:
        db.close()

    # 3. Validar horario guardado desde API
    val_res = client.post(
        f"/api/v1/schedules/{sched_id}/validate",
        headers={"X-CSRF-Token": csrf},
    )
    assert val_res.status_code == 200
    val_body = val_res.json()
    assert val_body["valid"] is True
    assert val_body["revision"] == 2

    # 4. T22: encolar job con expected_revision=2, incrementar revision concurrentemente, verificar candidate_unapplied
    gen2_res = client.post(
        f"/api/v1/schedules/{sched_id}/generate",
        headers={"X-CSRF-Token": csrf},
        json={
            "mode": "full",
            "expected_revision": 2,
            "time_limit_seconds": 15,
            "auto_process": False,
        },
    )
    assert gen2_res.status_code == 202
    job2_id = gen2_res.json()["id"]

    db = SessionLocal()
    try:
        s_row = db.get(Schedule, sched_id)
        assert s_row is not None
        s_row.revision = 99
        db.commit()

        processed2 = process_next_job(db)
        assert processed2 is not None
        assert str(processed2.id) == job2_id
        assert processed2.status == "candidate_unapplied"
        assert processed2.result_payload is not None

        db.refresh(s_row)
        assert s_row.revision == 99
    finally:
        db.close()

    # 5. T21: gerente de Sucursal Demo no puede acceder al horario ni job de Sucursal Norte
    mgr_client = TestClient(app)
    mgr_client.post(
        "/api/v1/auth/login",
        json={"email": "gerente@shiftflow.local", "password": DEV_DEFAULT_PASSWORD},
    )
    assert mgr_client.get(f"/api/v1/schedules/{sched_id}").status_code == 403
    assert mgr_client.get(f"/api/v1/jobs/{job_id}").status_code == 403

    # Limpieza final
    db = SessionLocal()
    try:
        db.execute(delete(GenerationJob).where(GenerationJob.schedule_id == sched_id))
        db.execute(delete(Schedule).where(Schedule.id == sched_id))
        db.commit()
    finally:
        db.close()
