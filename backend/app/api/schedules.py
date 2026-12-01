import uuid
from datetime import UTC, date, datetime
from io import BytesIO

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.models import (
    Area,
    Branch,
    Employee,
    GenerationJob,
    Schedule,
    ScheduleAssignment,
    ShiftTemplate,
    TaskAssignment,
    TaskDefinition,
)
from app.db.session import SessionLocal, get_db
from app.domain.shifts import parse_break_segments
from app.domain.snapshot import AssignmentDTO, TaskAssignmentDTO, ValidationResult
from app.exports.excel_export import export_schedule_to_xlsx
from app.schemas.planning import (
    AssignmentMutationResponse,
    AssignmentPatchRequest,
    AssignmentUpsertRequest,
    CloneScheduleRequest,
    GenerateScheduleRequest,
    GenerationJobResponse,
    PublishScheduleRequest,
    ScheduleAssignmentResponse,
    ScheduleCreate,
    ScheduleResponse,
    SwapAssignmentsRequest,
    TaskAssignmentCreateRequest,
    TaskAssignmentResponse,
    ValidationApiResponse,
)
from app.security.auth import (
    ROLE_RANK,
    AuthContext,
    BranchAccessContext,
    require_branch_access,
    resolve_branch_role,
    verify_csrf,
)
from app.services.audit import record_audit
from app.services.job_worker import process_next_job
from app.services.snapshot_builder import build_planning_snapshot
from app.validation.validator import validate_schedule

router = APIRouter(tags=["schedules"])


def _run_background_job() -> None:
    db = SessionLocal()
    try:
        process_next_job(db)
    finally:
        db.close()


def _serialize_assignment(a: ScheduleAssignment) -> ScheduleAssignmentResponse:
    return ScheduleAssignmentResponse(
        id=a.id,
        employee_id=a.employee_id,
        work_date=a.work_date,
        shift_template_id=a.shift_template_id,
        effective_area_id=a.effective_area_id,
        start_minute=a.start_minute,
        end_minute=a.end_minute,
        breaks=a.breaks,
        status=a.status,
        locked=a.locked,
        task_assignments=[
            TaskAssignmentResponse(
                id=ta.id,
                task_id=ta.task_id,
                start_minute=ta.start_minute,
                end_minute=ta.end_minute,
            )
            for ta in a.task_assignments
        ],
    )


def _serialize_schedule(schedule: Schedule) -> ScheduleResponse:
    return ScheduleResponse(
        id=schedule.id,
        branch_id=schedule.branch_id,
        week_start=schedule.week_start,
        version=schedule.version,
        status=schedule.status,
        parent_id=schedule.parent_id,
        snapshot_hash=schedule.snapshot_hash,
        revision=schedule.revision,
        published_at=schedule.published_at,
        assignments=[_serialize_assignment(a) for a in schedule.assignments],
    )


def _require_schedule_access(
    db: Session,
    auth: AuthContext,
    schedule_id: uuid.UUID,
    min_role: str = "reader",
) -> Schedule:
    schedule = db.scalar(
        select(Schedule)
        .options(
            selectinload(Schedule.assignments).selectinload(ScheduleAssignment.task_assignments)
        )
        .where(Schedule.id == schedule_id)
    )
    if schedule is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tiene acceso a este horario.",
        )

    branch = db.get(Branch, schedule.branch_id)
    role = resolve_branch_role(db, auth.user.id, branch) if branch else None
    if role is None or ROLE_RANK.get(role, 0) < ROLE_RANK[min_role]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permisos insuficientes para este horario.",
        )
    if role == "reader" and schedule.status != "published":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Los lectores solo pueden consultar horarios publicados.",
        )
    return schedule


def _run_validation_for_schedule(db: Session, schedule: Schedule) -> ValidationResult:
    snapshot = build_planning_snapshot(
        db, branch_id=schedule.branch_id, week_start=schedule.week_start, schedule=schedule
    )
    assign_dtos: list[AssignmentDTO] = []
    task_dtos: list[TaskAssignmentDTO] = []
    for a in schedule.assignments:
        assign_dtos.append(
            AssignmentDTO(
                employee_id=str(a.employee_id),
                work_date=a.work_date,
                status=a.status,  # type: ignore[arg-type]
                shift_template_id=str(a.shift_template_id) if a.shift_template_id else None,
                effective_area_id=str(a.effective_area_id) if a.effective_area_id else None,
                start_minute=a.start_minute,
                end_minute=a.end_minute,
                breaks=tuple(parse_break_segments(a.breaks)),
                locked=a.locked,
            )
        )
        for ta in a.task_assignments:
            task_dtos.append(
                TaskAssignmentDTO(
                    employee_id=str(a.employee_id),
                    work_date=a.work_date,
                    task_id=str(ta.task_id),
                    start_minute=ta.start_minute,
                    end_minute=ta.end_minute,
                )
            )
    return validate_schedule(snapshot, assign_dtos, task_dtos)


def _to_validation_api(result: ValidationResult, revision: int) -> ValidationApiResponse:
    return ValidationApiResponse(
        valid=result.valid,
        errors=[e.to_dict() for e in result.errors],
        warnings=[w.to_dict() for w in result.warnings],
        metrics=result.metrics,
        revision=revision,
    )


def _apply_assignment_fields(
    db: Session,
    schedule: Schedule,
    assign: ScheduleAssignment,
    payload: AssignmentPatchRequest,
) -> None:
    if payload.status == "WORK":
        tpl: ShiftTemplate | None = None
        if payload.shift_template_id is not None:
            tpl = db.scalar(
                select(ShiftTemplate).where(
                    ShiftTemplate.id == payload.shift_template_id,
                    ShiftTemplate.branch_id == schedule.branch_id,
                )
            )
            if tpl is None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="La plantilla de turno no pertenece a esta sucursal.",
                )
        start_m = (
            payload.start_minute
            if payload.start_minute is not None
            else (tpl.start_minute if tpl else None)
        )
        end_m = (
            payload.end_minute
            if payload.end_minute is not None
            else (tpl.end_minute if tpl else None)
        )
        if start_m is None or end_m is None or end_m <= start_m:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Un turno laboral requiere start_minute < end_minute.",
            )
        if payload.effective_area_id is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Un turno laboral requiere área efectiva.",
            )
        area = db.scalar(
            select(Area).where(
                Area.id == payload.effective_area_id, Area.branch_id == schedule.branch_id
            )
        )
        if area is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="El área efectiva no pertenece a esta sucursal.",
            )
        assign.status = "WORK"
        assign.shift_template_id = tpl.id if tpl else None
        assign.effective_area_id = area.id
        assign.start_minute = start_m
        assign.end_minute = end_m
        assign.breaks = payload.breaks if payload.breaks else (tpl.break_segments if tpl else [])
    else:
        assign.status = payload.status
        assign.shift_template_id = None
        assign.effective_area_id = None
        assign.start_minute = None
        assign.end_minute = None
        assign.breaks = []
    assign.locked = payload.locked


@router.get("/branches/{branch_id}/schedules", response_model=list[ScheduleResponse])
def list_schedules(
    branch_id: uuid.UUID,
    week_start: date | None = Query(default=None),
    db: Session = Depends(get_db),
    ctx: BranchAccessContext = Depends(require_branch_access("reader")),
) -> list[ScheduleResponse]:
    stmt = (
        select(Schedule)
        .options(
            selectinload(Schedule.assignments).selectinload(ScheduleAssignment.task_assignments)
        )
        .where(Schedule.branch_id == branch_id)
    )
    if week_start is not None:
        stmt = stmt.where(Schedule.week_start == week_start)
    if ctx.role == "reader":
        stmt = stmt.where(Schedule.status == "published")
    rows = db.scalars(stmt.order_by(Schedule.week_start.desc(), Schedule.version.desc())).all()
    return [_serialize_schedule(s) for s in rows]


@router.post(
    "/branches/{branch_id}/schedules",
    response_model=ScheduleResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_schedule(
    branch_id: uuid.UUID,
    payload: ScheduleCreate,
    db: Session = Depends(get_db),
    _: BranchAccessContext = Depends(require_branch_access("manager")),
) -> ScheduleResponse:
    latest = db.scalar(
        select(Schedule)
        .where(Schedule.branch_id == branch_id, Schedule.week_start == payload.week_start)
        .order_by(Schedule.version.desc())
    )
    next_version = (latest.version + 1) if latest else 1
    snapshot = build_planning_snapshot(db, branch_id=branch_id, week_start=payload.week_start)
    schedule = Schedule(
        branch_id=branch_id,
        week_start=payload.week_start,
        version=next_version,
        status="draft",
        input_snapshot=snapshot.to_dict(),
        snapshot_hash=snapshot.compute_hash(),
        revision=1,
    )
    db.add(schedule)
    db.commit()
    db.refresh(schedule)
    return _serialize_schedule(schedule)


@router.get("/schedules/{schedule_id}", response_model=ScheduleResponse)
def get_schedule(
    schedule_id: uuid.UUID,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(verify_csrf),
) -> ScheduleResponse:
    schedule = _require_schedule_access(db, auth, schedule_id, "reader")
    return _serialize_schedule(schedule)


@router.post("/schedules/{schedule_id}/validate", response_model=ValidationApiResponse)
def validate_schedule_endpoint(
    schedule_id: uuid.UUID,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(verify_csrf),
) -> ValidationApiResponse:
    schedule = _require_schedule_access(db, auth, schedule_id, "manager")
    result = _run_validation_for_schedule(db, schedule)
    return _to_validation_api(result, schedule.revision)


@router.get("/schedules/{schedule_id}/coverage")
def get_schedule_coverage(
    schedule_id: uuid.UUID,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(verify_csrf),
) -> dict[str, object]:
    schedule = _require_schedule_access(db, auth, schedule_id, "reader")
    result = _run_validation_for_schedule(db, schedule)
    return {
        "schedule_id": str(schedule.id),
        "revision": schedule.revision,
        "segments": result.metrics.get("coverage_segments", []),
    }


@router.patch(
    "/schedules/{schedule_id}/assignments/{assignment_id}",
    response_model=AssignmentMutationResponse,
)
def patch_assignment(
    schedule_id: uuid.UUID,
    assignment_id: uuid.UUID,
    payload: AssignmentPatchRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(verify_csrf),
) -> AssignmentMutationResponse:
    schedule = _require_schedule_access(db, auth, schedule_id, "manager")
    if schedule.status != "draft":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Un horario publicado es inmutable; clona un borrador para editarlo.",
        )
    if schedule.revision != payload.expected_revision:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Revisión obsoleta; recarga el horario antes de guardar cambios.",
        )

    assign = next((a for a in schedule.assignments if a.id == assignment_id), None)
    if assign is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Asignación no encontrada."
        )

    _apply_assignment_fields(db, schedule, assign, payload)
    schedule.revision += 1
    db.commit()
    db.refresh(schedule)
    db.refresh(assign)

    val_result = _run_validation_for_schedule(db, schedule)
    return AssignmentMutationResponse(
        assignment=_serialize_assignment(assign),
        validation=_to_validation_api(val_result, schedule.revision),
    )


@router.put("/schedules/{schedule_id}/assignments", response_model=AssignmentMutationResponse)
def upsert_assignment(
    schedule_id: uuid.UUID,
    payload: AssignmentUpsertRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(verify_csrf),
) -> AssignmentMutationResponse:
    schedule = _require_schedule_access(db, auth, schedule_id, "manager")
    if schedule.status != "draft":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Un horario publicado es inmutable; clona un borrador para editarlo.",
        )
    if schedule.revision != payload.expected_revision:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Revisión obsoleta; recarga el horario antes de guardar cambios.",
        )

    emp = db.scalar(
        select(Employee).where(
            Employee.id == payload.employee_id, Employee.branch_id == schedule.branch_id
        )
    )
    if emp is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="El colaborador no pertenece a esta sucursal.",
        )

    assign = next(
        (
            a
            for a in schedule.assignments
            if a.employee_id == payload.employee_id and a.work_date == payload.work_date
        ),
        None,
    )
    if assign is None:
        assign = ScheduleAssignment(
            schedule_id=schedule.id,
            employee_id=payload.employee_id,
            work_date=payload.work_date,
        )
        db.add(assign)
        schedule.assignments.append(assign)

    _apply_assignment_fields(db, schedule, assign, payload)
    schedule.revision += 1
    db.commit()
    db.refresh(schedule)
    db.refresh(assign)

    val_result = _run_validation_for_schedule(db, schedule)
    return AssignmentMutationResponse(
        assignment=_serialize_assignment(assign),
        validation=_to_validation_api(val_result, schedule.revision),
    )


@router.post("/schedules/{schedule_id}/swap", response_model=ValidationApiResponse)
def swap_assignments(
    schedule_id: uuid.UUID,
    payload: SwapAssignmentsRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(verify_csrf),
) -> ValidationApiResponse:
    schedule = _require_schedule_access(db, auth, schedule_id, "manager")
    if schedule.status != "draft":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Un horario publicado es inmutable."
        )
    if schedule.revision != payload.expected_revision:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Revisión obsoleta.")

    a1 = next(
        (
            a
            for a in schedule.assignments
            if a.employee_id == payload.employee_a_id and a.work_date == payload.work_date
        ),
        None,
    )
    a2 = next(
        (
            a
            for a in schedule.assignments
            if a.employee_id == payload.employee_b_id and a.work_date == payload.work_date
        ),
        None,
    )
    if a1 is None or a2 is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ambos colaboradores deben tener una asignación en esa fecha.",
        )

    fields = (
        "status",
        "shift_template_id",
        "effective_area_id",
        "start_minute",
        "end_minute",
        "breaks",
    )
    for f in fields:
        v1 = getattr(a1, f)
        v2 = getattr(a2, f)
        setattr(a1, f, v2)
        setattr(a2, f, v1)

    schedule.revision += 1
    db.commit()
    db.refresh(schedule)
    val_result = _run_validation_for_schedule(db, schedule)
    return _to_validation_api(val_result, schedule.revision)


@router.post(
    "/schedules/{schedule_id}/task-assignments",
    response_model=TaskAssignmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_task_assignment(
    schedule_id: uuid.UUID,
    payload: TaskAssignmentCreateRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(verify_csrf),
) -> TaskAssignmentResponse:
    schedule = _require_schedule_access(db, auth, schedule_id, "manager")
    if schedule.status != "draft" or schedule.revision != payload.expected_revision:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El borrador no es editable o tiene revisión obsoleta.",
        )
    sa = next((a for a in schedule.assignments if a.id == payload.schedule_assignment_id), None)
    if sa is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Asignación no encontrada."
        )
    task = db.scalar(
        select(TaskDefinition).where(
            TaskDefinition.id == payload.task_id, TaskDefinition.branch_id == schedule.branch_id
        )
    )
    if task is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="La actividad no pertenece a esta sucursal.",
        )
    ta = TaskAssignment(
        schedule_assignment_id=sa.id,
        task_id=task.id,
        start_minute=payload.start_minute,
        end_minute=payload.end_minute,
    )
    db.add(ta)
    schedule.revision += 1
    db.commit()
    db.refresh(ta)
    return TaskAssignmentResponse(
        id=ta.id, task_id=ta.task_id, start_minute=ta.start_minute, end_minute=ta.end_minute
    )


@router.delete(
    "/schedules/{schedule_id}/task-assignments/{task_assignment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_task_assignment(
    schedule_id: uuid.UUID,
    task_assignment_id: uuid.UUID,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(verify_csrf),
) -> None:
    schedule = _require_schedule_access(db, auth, schedule_id, "manager")
    if schedule.status != "draft":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Un horario publicado es inmutable."
        )
    ta = next(
        (t for a in schedule.assignments for t in a.task_assignments if t.id == task_assignment_id),
        None,
    )
    if ta is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Asignación de tarea no encontrada."
        )
    db.delete(ta)
    schedule.revision += 1
    db.commit()


@router.post("/schedules/{schedule_id}/publish", response_model=ScheduleResponse)
def publish_schedule(
    schedule_id: uuid.UUID,
    payload: PublishScheduleRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(verify_csrf),
) -> ScheduleResponse:
    schedule = _require_schedule_access(db, auth, schedule_id, "manager")
    if schedule.status != "draft":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Solo se pueden publicar borradores."
        )
    if schedule.revision != payload.expected_revision:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Revisión obsoleta; recarga el borrador antes de publicar.",
        )

    val_result = _run_validation_for_schedule(db, schedule)
    if not val_result.valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": "No se puede publicar un horario con errores de validación.",
                "errors": [e.to_dict() for e in val_result.errors],
            },
        )

    prev_published = db.scalars(
        select(Schedule).where(
            Schedule.branch_id == schedule.branch_id,
            Schedule.week_start == schedule.week_start,
            Schedule.status == "published",
            Schedule.id != schedule.id,
        )
    ).all()
    for old_pub in prev_published:
        old_pub.status = "superseded"
    db.flush()

    snapshot = build_planning_snapshot(
        db, branch_id=schedule.branch_id, week_start=schedule.week_start, schedule=schedule
    )
    schedule.input_snapshot = snapshot.to_dict()
    schedule.snapshot_hash = snapshot.compute_hash()
    schedule.status = "published"
    schedule.published_at = datetime.now(UTC)
    schedule.published_by = auth.user.id
    schedule.revision += 1

    record_audit(
        db,
        branch_id=schedule.branch_id,
        actor_id=auth.user.id,
        action="schedule.publish",
        object_type="schedule",
        object_id=str(schedule.id),
        safe_diff={"week_start": schedule.week_start.isoformat(), "version": schedule.version},
    )
    db.commit()
    db.refresh(schedule)
    return _serialize_schedule(schedule)


@router.post(
    "/schedules/{schedule_id}/clone",
    response_model=ScheduleResponse,
    status_code=status.HTTP_201_CREATED,
)
def clone_schedule(
    schedule_id: uuid.UUID,
    payload: CloneScheduleRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(verify_csrf),
) -> ScheduleResponse:
    src = _require_schedule_access(db, auth, schedule_id, "manager")
    target_week = payload.target_week_start or src.week_start
    day_delta = target_week - src.week_start

    latest = db.scalar(
        select(Schedule)
        .where(Schedule.branch_id == src.branch_id, Schedule.week_start == target_week)
        .order_by(Schedule.version.desc())
    )
    next_version = (latest.version + 1) if latest else 1
    fresh_snap = build_planning_snapshot(db, branch_id=src.branch_id, week_start=target_week)

    cloned = Schedule(
        branch_id=src.branch_id,
        week_start=target_week,
        version=next_version,
        status="draft",
        parent_id=src.id,
        input_snapshot=fresh_snap.to_dict(),
        snapshot_hash=fresh_snap.compute_hash(),
        revision=1,
    )
    db.add(cloned)
    db.flush()

    for a in src.assignments:
        new_a = ScheduleAssignment(
            schedule_id=cloned.id,
            employee_id=a.employee_id,
            work_date=a.work_date + day_delta,
            shift_template_id=a.shift_template_id,
            effective_area_id=a.effective_area_id,
            start_minute=a.start_minute,
            end_minute=a.end_minute,
            breaks=a.breaks,
            status=a.status,
            locked=a.locked,
        )
        db.add(new_a)
        db.flush()
        for ta in a.task_assignments:
            db.add(
                TaskAssignment(
                    schedule_assignment_id=new_a.id,
                    task_id=ta.task_id,
                    start_minute=ta.start_minute,
                    end_minute=ta.end_minute,
                )
            )

    record_audit(
        db,
        branch_id=src.branch_id,
        actor_id=auth.user.id,
        action="schedule.clone",
        object_type="schedule",
        object_id=str(cloned.id),
        safe_diff={"source_id": str(src.id), "target_week": target_week.isoformat()},
    )
    db.commit()
    loaded = _require_schedule_access(db, auth, cloned.id, "manager")
    return _serialize_schedule(loaded)


@router.get("/schedules/{schedule_id}/export.xlsx")
def export_schedule_excel(
    schedule_id: uuid.UUID,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(verify_csrf),
) -> StreamingResponse:
    schedule = _require_schedule_access(db, auth, schedule_id, "reader")
    branch = db.get(Branch, schedule.branch_id)
    assert branch is not None
    snapshot = build_planning_snapshot(
        db, branch_id=schedule.branch_id, week_start=schedule.week_start, schedule=schedule
    )
    val_result = _run_validation_for_schedule(db, schedule)

    areas_by_id = {
        str(a.id): a.name
        for a in db.scalars(select(Area).where(Area.branch_id == schedule.branch_id)).all()
    }
    task_names = {
        str(t.id): t.name
        for t in db.scalars(
            select(TaskDefinition).where(TaskDefinition.branch_id == schedule.branch_id)
        ).all()
    }

    assigns_map: dict[tuple[str, date], dict[str, object]] = {}
    tasks_map: dict[tuple[str, date], list[dict[str, object]]] = {}
    for a in schedule.assignments:
        key = (str(a.employee_id), a.work_date)
        assigns_map[key] = {
            "status": a.status,
            "effective_area_id": str(a.effective_area_id) if a.effective_area_id else None,
            "start_minute": a.start_minute,
            "end_minute": a.end_minute,
            "locked": a.locked,
        }
        if a.task_assignments:
            tasks_map[key] = [
                {
                    "name": task_names.get(str(ta.task_id), str(ta.task_id)),
                    "start_minute": ta.start_minute,
                    "end_minute": ta.end_minute,
                }
                for ta in a.task_assignments
            ]

    xlsx_bytes = export_schedule_to_xlsx(
        branch_name=branch.name,
        week_start=schedule.week_start,
        version=schedule.version,
        status=schedule.status,
        snapshot=snapshot,
        assignments_by_emp_date=assigns_map,
        areas_by_id=areas_by_id,
        tasks_by_emp_date=tasks_map,
        validation=val_result,
    )
    filename = f"shiftflow_{schedule.week_start.isoformat()}_v{schedule.version}.xlsx"
    return StreamingResponse(
        BytesIO(xlsx_bytes),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post(
    "/schedules/{schedule_id}/generate",
    response_model=GenerationJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def generate_schedule(
    schedule_id: uuid.UUID,
    payload: GenerateScheduleRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(verify_csrf),
) -> GenerationJobResponse:
    schedule = _require_schedule_access(db, auth, schedule_id, "manager")
    if schedule.status != "draft":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Solo se pueden generar horarios en estado borrador.",
        )
    if schedule.revision != payload.expected_revision:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El borrador fue modificado (revisión obsoleta).",
        )

    snapshot = build_planning_snapshot(
        db, branch_id=schedule.branch_id, week_start=schedule.week_start, schedule=schedule
    )
    job = GenerationJob(
        branch_id=schedule.branch_id,
        schedule_id=schedule.id,
        created_by=auth.user.id,
        mode=payload.mode,
        expected_revision=payload.expected_revision,
        time_limit_seconds=payload.time_limit_seconds,
        status="pending",
        request_snapshot=snapshot.to_dict(),
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    if payload.auto_process:
        background_tasks.add_task(_run_background_job)

    return GenerationJobResponse(
        id=job.id,
        branch_id=job.branch_id,
        schedule_id=job.schedule_id,
        mode=job.mode,
        expected_revision=job.expected_revision,
        time_limit_seconds=job.time_limit_seconds,
        status=job.status,
        cancel_requested=job.cancel_requested,
        diagnostics=job.diagnostics,
        solver_metrics=job.solver_metrics,
        result_payload=job.result_payload,
        started_at=job.started_at,
        finished_at=job.finished_at,
    )


@router.get("/jobs/{job_id}", response_model=GenerationJobResponse)
def get_job(
    job_id: uuid.UUID,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(verify_csrf),
) -> GenerationJobResponse:
    job = db.get(GenerationJob, job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="No tiene acceso a este trabajo."
        )

    branch = db.get(Branch, job.branch_id)
    role = resolve_branch_role(db, auth.user.id, branch) if branch else None
    if role is None or ROLE_RANK.get(role, 0) < ROLE_RANK["manager"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permisos insuficientes para consultar este trabajo.",
        )
    return GenerationJobResponse(
        id=job.id,
        branch_id=job.branch_id,
        schedule_id=job.schedule_id,
        mode=job.mode,
        expected_revision=job.expected_revision,
        time_limit_seconds=job.time_limit_seconds,
        status=job.status,
        cancel_requested=job.cancel_requested,
        diagnostics=job.diagnostics,
        solver_metrics=job.solver_metrics,
        result_payload=job.result_payload,
        started_at=job.started_at,
        finished_at=job.finished_at,
    )


@router.post("/jobs/{job_id}/cancel", response_model=GenerationJobResponse)
def cancel_job(
    job_id: uuid.UUID,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(verify_csrf),
) -> GenerationJobResponse:
    job = db.get(GenerationJob, job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="No tiene acceso a este trabajo."
        )

    branch = db.get(Branch, job.branch_id)
    role = resolve_branch_role(db, auth.user.id, branch) if branch else None
    if role is None or ROLE_RANK.get(role, 0) < ROLE_RANK["manager"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permisos insuficientes para cancelar este trabajo.",
        )
    job.cancel_requested = True
    if job.status == "pending":
        job.status = "cancelled"
    db.commit()
    db.refresh(job)
    return GenerationJobResponse(
        id=job.id,
        branch_id=job.branch_id,
        schedule_id=job.schedule_id,
        mode=job.mode,
        expected_revision=job.expected_revision,
        time_limit_seconds=job.time_limit_seconds,
        status=job.status,
        cancel_requested=job.cancel_requested,
        diagnostics=job.diagnostics,
        solver_metrics=job.solver_metrics,
        result_payload=job.result_payload,
        started_at=job.started_at,
        finished_at=job.finished_at,
    )
