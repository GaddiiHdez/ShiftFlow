import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import (
    GenerationJob,
    Schedule,
    ScheduleAssignment,
    TaskAssignment,
)
from app.domain.snapshot import AssignmentDTO, TaskAssignmentDTO
from app.services.audit import record_audit
from app.services.snapshot_builder import build_planning_snapshot
from app.solver.cp_sat_solver import SolverRunResult, solve_schedule


def _serialize_result_payload(result: SolverRunResult) -> dict[str, Any]:
    return {
        "solver_status": result.status,
        "assignments": [
            {
                "employee_id": a.employee_id,
                "work_date": a.work_date.isoformat(),
                "status": a.status,
                "shift_template_id": a.shift_template_id,
                "effective_area_id": a.effective_area_id,
                "start_minute": a.start_minute,
                "end_minute": a.end_minute,
                "breaks": [
                    {
                        "start_minute": b.start_minute,
                        "end_minute": b.end_minute,
                        "paid": b.paid,
                        "counts_for_coverage": b.counts_for_coverage,
                    }
                    for b in a.breaks
                ],
                "locked": a.locked,
            }
            for a in result.assignments
        ],
        "task_assignments": [
            {
                "employee_id": ta.employee_id,
                "work_date": ta.work_date.isoformat(),
                "task_id": ta.task_id,
                "start_minute": ta.start_minute,
                "end_minute": ta.end_minute,
            }
            for ta in result.task_assignments
        ],
        "validation_valid": result.validation.valid if result.validation else False,
    }


def apply_solver_solution_to_schedule(
    db: Session,
    *,
    schedule: Schedule,
    assignments: list[AssignmentDTO],
    task_assignments: list[TaskAssignmentDTO],
) -> None:
    """Reemplaza asignaciones del borrador y aumenta su revisión."""
    db.execute(delete(ScheduleAssignment).where(ScheduleAssignment.schedule_id == schedule.id))
    db.flush()

    sa_by_emp_date: dict[tuple[str, object], ScheduleAssignment] = {}
    for a in assignments:
        sa = ScheduleAssignment(
            schedule_id=schedule.id,
            employee_id=uuid.UUID(a.employee_id),
            work_date=a.work_date,
            shift_template_id=uuid.UUID(a.shift_template_id) if a.shift_template_id else None,
            effective_area_id=uuid.UUID(a.effective_area_id) if a.effective_area_id else None,
            start_minute=a.start_minute,
            end_minute=a.end_minute,
            breaks=[
                {
                    "start_minute": b.start_minute,
                    "end_minute": b.end_minute,
                    "paid": b.paid,
                    "counts_for_coverage": b.counts_for_coverage,
                }
                for b in a.breaks
            ],
            status=a.status,
            locked=a.locked,
        )
        db.add(sa)
        sa_by_emp_date[(a.employee_id, a.work_date)] = sa

    db.flush()
    for ta in task_assignments:
        sa_row = sa_by_emp_date.get((ta.employee_id, ta.work_date))
        if sa_row is not None:
            db.add(
                TaskAssignment(
                    schedule_assignment_id=sa_row.id,
                    task_id=uuid.UUID(ta.task_id),
                    start_minute=ta.start_minute,
                    end_minute=ta.end_minute,
                )
            )

    schedule.revision += 1


def process_next_job(db: Session, *, random_seed: int = 42) -> GenerationJob | None:
    """Reclama transaccionalmente el siguiente job pendiente (o expirado) y lo ejecuta."""
    now = datetime.now(UTC)
    stmt = (
        select(GenerationJob)
        .where(
            or_(
                GenerationJob.status == "pending",
                (GenerationJob.status == "running") & (GenerationJob.lease_expires_at < now),
            )
        )
        .order_by(GenerationJob.created_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    job = db.scalar(stmt)
    if job is None:
        return None

    job.status = "running"
    job.started_at = now
    job.lease_expires_at = now + timedelta(seconds=max(60, job.time_limit_seconds + 30))
    db.commit()
    db.refresh(job)

    schedule = db.get(Schedule, job.schedule_id)
    if schedule is None or schedule.status != "draft":
        job.status = "failed"
        job.finished_at = datetime.now(UTC)
        job.diagnostics = [
            {
                "code": "SCHEDULE_NOT_EDITABLE",
                "severity": "error",
                "message": "El horario ya no existe o no es un borrador editable.",
            }
        ]
        db.commit()
        return job

    snapshot = build_planning_snapshot(
        db,
        branch_id=job.branch_id,
        week_start=schedule.week_start,
        schedule=schedule,
    )
    schedule.input_snapshot = snapshot.to_dict()
    schedule.snapshot_hash = snapshot.compute_hash()
    db.commit()

    def _is_cancelled() -> bool:
        db.refresh(job, attribute_names=["cancel_requested"])
        return bool(job.cancel_requested)

    settings = get_settings()
    result = solve_schedule(
        snapshot,
        mode=job.mode,
        time_limit_seconds=job.time_limit_seconds,
        num_workers=settings.solver_default_workers,
        random_seed=random_seed,
        should_cancel=_is_cancelled,
    )

    job.finished_at = datetime.now(UTC)
    job.solver_metrics = {**result.metrics, "solver_status": result.status}
    job.diagnostics = [d.to_dict() for d in result.diagnostics]

    if result.status == "CANCELLED":
        job.status = "cancelled"
        db.commit()
        return job

    if result.status not in ("OPTIMAL", "FEASIBLE") or not (
        result.validation and result.validation.valid
    ):
        job.status = "failed"
        db.commit()
        return job

    payload = _serialize_result_payload(result)
    job.result_payload = payload

    # Control optimista (T22): verificar que la revisión no cambió mientras resolvía
    db.refresh(schedule)
    if schedule.revision != job.expected_revision or schedule.status != "draft":
        job.status = "candidate_unapplied"
        job.diagnostics = [
            {
                "code": "STALE_REVISION_CANDIDATE",
                "severity": "warning",
                "message": (
                    "El borrador fue modificado mientras se generaba el horario; "
                    "el resultado se guardó como candidato sin sobrescribir cambios."
                ),
            }
        ]
        db.commit()
        return job

    apply_solver_solution_to_schedule(
        db,
        schedule=schedule,
        assignments=result.assignments,
        task_assignments=result.task_assignments,
    )
    job.status = "completed"
    record_audit(
        db,
        branch_id=job.branch_id,
        actor_id=job.created_by,
        action="schedule.generate_applied",
        object_type="schedule",
        object_id=str(schedule.id),
        safe_diff={"job_id": str(job.id), "solver_status": result.status, "mode": job.mode},
    )
    db.commit()
    db.refresh(job)
    return job
