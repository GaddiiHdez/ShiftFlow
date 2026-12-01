from collections import Counter, defaultdict
from datetime import date, timedelta
from typing import Any

from app.domain.intervals import (
    absence_status_by_date,
    active_coverage_for_date,
    active_operating_hours_for_date,
    effective_target_minutes,
    format_interval,
    rule_applies_on_date,
    to_utc_minutes,
    working_coverage_intervals,
)
from app.domain.shifts import evaluate_shift
from app.domain.snapshot import (
    AssignmentDTO,
    DiagnosticItem,
    PlanningSnapshot,
    TaskAssignmentDTO,
    ValidationResult,
)


def _diag(
    code: str,
    message: str,
    *,
    severity: str = "error",
    rule_id: str | None = None,
    employee_ids: tuple[str, ...] = (),
    area_id: str | None = None,
    work_date: date | None = None,
    interval: str | None = None,
    suggestions: tuple[str, ...] = (),
) -> DiagnosticItem:
    return DiagnosticItem(
        code=code,
        severity="warning" if severity == "warning" else "error",
        rule_id=rule_id,
        employee_ids=employee_ids,
        area_id=area_id,
        work_date=work_date,
        interval=interval,
        message=message,
        suggestions=suggestions,
    )


def validate_schedule(
    snapshot: PlanningSnapshot,
    assignments: list[AssignmentDTO],
    task_assignments: list[TaskAssignmentDTO] | None = None,
) -> ValidationResult:
    """Valida independientemente un horario recomputando intervalos y reglas sin confiar en el solver."""
    errors: list[DiagnosticItem] = []
    warnings: list[DiagnosticItem] = []

    task_assigns = task_assignments or []
    horizon_dates = snapshot.horizon_dates()
    horizon_set = set(horizon_dates)
    emp_by_id = {e.id: e for e in snapshot.employees}

    # Advertencia si faltan datos de semanas adyacentes (T27)
    if not snapshot.boundary_data_available:
        warnings.append(
            _diag(
                "MISSING_BOUNDARY_DATA",
                "No hay datos de la semana anterior o siguiente; el descanso y solapamiento "
                "limítrofe entre semanas no pudo verificarse por completo.",
                severity="warning",
            )
        )

    # 1. Indexar asignaciones por (empleado, fecha) y detectar duplicados diarios
    by_emp_date: dict[tuple[str, date], AssignmentDTO] = {}
    work_by_emp: dict[str, list[AssignmentDTO]] = defaultdict(list)
    for a in assignments:
        if a.work_date not in horizon_set:
            continue
        key = (a.employee_id, a.work_date)
        if key in by_emp_date:
            errors.append(
                _diag(
                    "DUPLICATE_DAILY_ASSIGNMENT",
                    f"El colaborador {a.employee_id} tiene más de una asignación el {a.work_date}.",
                    employee_ids=(a.employee_id,),
                    work_date=a.work_date,
                )
            )
            continue
        by_emp_date[key] = a
        if a.status == "WORK":
            work_by_emp[a.employee_id].append(a)

    # Indexar tareas por (empleado, fecha) y por (fecha, tarea)
    tasks_by_emp_date: dict[tuple[str, date], list[TaskAssignmentDTO]] = defaultdict(list)
    tasks_by_date_id: dict[tuple[date, str], list[TaskAssignmentDTO]] = defaultdict(list)
    for ta in task_assigns:
        if ta.work_date not in horizon_set:
            continue
        tasks_by_emp_date[(ta.employee_id, ta.work_date)].append(ta)
        tasks_by_date_id[(ta.work_date, ta.task_id)].append(ta)

    # 2. Validar asignaciones bloqueadas exactas (T15)
    for lock in snapshot.locked_assignments:
        actual = by_emp_date.get((lock.employee_id, lock.work_date))
        if (
            actual is None
            or actual.status != lock.status
            or actual.effective_area_id != lock.effective_area_id
            or actual.start_minute != lock.start_minute
            or actual.end_minute != lock.end_minute
        ):
            errors.append(
                _diag(
                    "LOCKED_ASSIGNMENT_MODIFIED",
                    f"La asignación bloqueada de {lock.employee_id} el {lock.work_date} "
                    "no coincide con el bloqueo configurado.",
                    employee_ids=(lock.employee_id,),
                    area_id=lock.effective_area_id,
                    work_date=lock.work_date,
                )
            )

    # 3. Validar cada asignación laboral: jornada, área elegible, disponibilidad, horarios operativos
    shift_evals: dict[tuple[str, date], Any] = {}
    for a in assignments:
        if a.work_date not in horizon_set or a.status != "WORK":
            continue
        emp = emp_by_id.get(a.employee_id)
        if emp is None:
            errors.append(
                _diag(
                    "UNKNOWN_EMPLOYEE",
                    f"Asignación para colaborador desconocido {a.employee_id}.",
                    employee_ids=(a.employee_id,),
                    work_date=a.work_date,
                )
            )
            continue
        if a.start_minute is None or a.end_minute is None:
            errors.append(
                _diag(
                    "INVALID_WORK_INTERVAL",
                    f"Turno sin horario válido para {emp.employee_code} el {a.work_date}.",
                    employee_ids=(emp.id,),
                    work_date=a.work_date,
                )
            )
            continue

        ev = evaluate_shift(
            a.start_minute,
            a.end_minute,
            breaks=list(a.breaks),
            policy=snapshot.policy,
        )
        shift_evals[(emp.id, a.work_date)] = ev
        if not ev.is_valid:
            errors.append(
                _diag(
                    "POLICY_SHIFT_LIMIT_VIOLATION",
                    f"{emp.employee_code} ({a.work_date}): {'; '.join(ev.errors)}",
                    employee_ids=(emp.id,),
                    area_id=a.effective_area_id,
                    work_date=a.work_date,
                    interval=format_interval(a.start_minute, a.end_minute),
                )
            )

        if not a.effective_area_id or a.effective_area_id not in emp.eligible_area_ids:
            errors.append(
                _diag(
                    "INELIGIBLE_AREA",
                    f"{emp.employee_code} no está habilitado para el área {a.effective_area_id}.",
                    employee_ids=(emp.id,),
                    area_id=a.effective_area_id,
                    work_date=a.work_date,
                )
            )

        wd = a.work_date.weekday()
        if wd not in emp.allowed_weekdays:
            errors.append(
                _diag(
                    "UNAVAILABLE_WEEKDAY",
                    f"{emp.employee_code} no tiene disponibilidad los días {wd} ({a.work_date}).",
                    employee_ids=(emp.id,),
                    work_date=a.work_date,
                )
            )

        # Horarios operativos si existen
        if a.effective_area_id:
            oh_list = active_operating_hours_for_date(
                snapshot.operating_hours, a.effective_area_id, a.work_date
            )
            if oh_list:
                if any(oh.closed for oh in oh_list) or not any(
                    a.start_minute >= oh.start_minute and a.end_minute <= oh.end_minute
                    for oh in oh_list
                    if not oh.closed
                ):
                    errors.append(
                        _diag(
                            "OUTSIDE_OPERATING_HOURS",
                            f"El turno de {emp.employee_code} ({format_interval(a.start_minute, a.end_minute)}) "
                            f"excede el horario operativo de {a.effective_area_id} el {a.work_date}.",
                            employee_ids=(emp.id,),
                            area_id=a.effective_area_id,
                            work_date=a.work_date,
                            interval=format_interval(a.start_minute, a.end_minute),
                        )
                    )
            else:
                # Si no hay operating_hours explícitos pero hay coverage para esa área/día,
                # validar que no exceda el cierre ni entre antes de la apertura de esa área.
                cov_area_day = [
                    c
                    for c in active_coverage_for_date(snapshot.coverage_requirements, a.work_date)
                    if c.area_id == a.effective_area_id
                ]
                if cov_area_day:
                    min_open = min(c.start_minute for c in cov_area_day)
                    max_close = max(c.end_minute for c in cov_area_day)
                    if a.start_minute < min_open or a.end_minute > max_close:
                        errors.append(
                            _diag(
                                "OUTSIDE_AREA_HOURS",
                                f"El turno de {emp.employee_code} ({format_interval(a.start_minute, a.end_minute)}) "
                                f"excede la banda operativa {format_interval(min_open, max_close)} de "
                                f"{a.effective_area_id} el {a.work_date}.",
                                employee_ids=(emp.id,),
                                area_id=a.effective_area_id,
                                work_date=a.work_date,
                                interval=format_interval(a.start_minute, a.end_minute),
                            )
                        )

    # 4. Horas semanales, días laborales, ausencias y descanso interjornada (por colaborador)
    emp_hours_metrics: dict[str, dict[str, int]] = {}
    min_rest = snapshot.policy.minimum_rest_between_minutes
    # Permitir regla min_rest_between específica por sucursal
    for r in snapshot.rules:
        if r.enabled and r.rule_type == "min_rest_between" and r.priority == "hard":
            min_rest = max(min_rest, int(r.parameters.get("minutes", min_rest)))

    for emp in snapshot.employees:
        if not emp.active:
            continue
        abs_dates = absence_status_by_date(emp.id, snapshot.absences, horizon_dates)
        target_minutes = effective_target_minutes(emp, snapshot.absences, horizon_dates)
        worked_assigns = sorted(work_by_emp.get(emp.id, []), key=lambda x: x.work_date)
        worked_minutes = sum(
            shift_evals[(emp.id, a.work_date)].computed_minutes
            for a in worked_assigns
            if (emp.id, a.work_date) in shift_evals
        )
        worked_days = len(worked_assigns)

        emp_hours_metrics[emp.id] = {
            "contract_minutes": emp.contract_minutes,
            "effective_target_minutes": target_minutes,
            "worked_minutes": worked_minutes,
            "diff_minutes": worked_minutes - target_minutes,
            "worked_days": worked_days,
        }

        # Validar ausencia: no asignar WORK en días de ausencia aprobada (T06)
        for abs_d in abs_dates:
            actual = by_emp_date.get((emp.id, abs_d))
            if actual and actual.status == "WORK":
                errors.append(
                    _diag(
                        "WORK_DURING_ABSENCE",
                        f"{emp.employee_code} tiene ausencia aprobada el {abs_d} y fue programado.",
                        employee_ids=(emp.id,),
                        work_date=abs_d,
                    )
                )

        if snapshot.enforce_weekly_targets:
            if worked_minutes != target_minutes:
                errors.append(
                    _diag(
                        "WEEKLY_MINUTES_MISMATCH",
                        f"{emp.employee_code}: programados {worked_minutes} min vs objetivo "
                        f"efectivo {target_minutes} min.",
                        employee_ids=(emp.id,),
                    )
                )
            # Días de trabajo y descanso si no hubo ausencias parciales/completas que reduzcan días
            if not abs_dates and worked_days != emp.contract_workdays:
                errors.append(
                    _diag(
                        "WORKDAYS_MISMATCH",
                        f"{emp.employee_code}: trabajó {worked_days} días vs contrato "
                        f"{emp.contract_workdays} días.",
                        employee_ids=(emp.id,),
                    )
                )

        # Verificar descanso mínimo interjornada incluyendo semana anterior/siguiente (T08, T27)
        intervals_utc: list[tuple[int, int, date, str]] = []
        for a in worked_assigns:
            if a.start_minute is not None and a.end_minute is not None:
                s_utc = to_utc_minutes(a.work_date, a.start_minute, snapshot.timezone)
                e_utc = to_utc_minutes(a.work_date, a.end_minute, snapshot.timezone)
                intervals_utc.append(
                    (s_utc, e_utc, a.work_date, format_interval(a.start_minute, a.end_minute))
                )
        for ba in snapshot.boundary_assignments:
            if ba.employee_id == emp.id:
                s_utc = to_utc_minutes(ba.work_date, ba.start_minute, snapshot.timezone)
                e_utc = to_utc_minutes(ba.work_date, ba.end_minute, snapshot.timezone)
                intervals_utc.append(
                    (s_utc, e_utc, ba.work_date, format_interval(ba.start_minute, ba.end_minute))
                )
        intervals_utc.sort(key=lambda item: item[0])
        for idx in range(len(intervals_utc) - 1):
            _, end_prev, d_prev, fmt_prev = intervals_utc[idx]
            start_next, _, d_next, fmt_next = intervals_utc[idx + 1]
            rest_gap = start_next - end_prev
            if rest_gap < min_rest:
                errors.append(
                    _diag(
                        "MIN_REST_VIOLATION",
                        f"{emp.employee_code}: descanso de {rest_gap} min entre {d_prev} "
                        f"({fmt_prev}) y {d_next} ({fmt_next}) es menor al mínimo {min_rest} min.",
                        employee_ids=(emp.id,),
                        work_date=d_next,
                    )
                )

    # 5. Validar reglas tipadas (rest_day, required_work, required_start/end, allowed_shift_types,
    #    shift_mix, max_consecutive_days, incompatible_pair)
    for r in snapshot.rules:
        if not r.enabled:
            continue
        p = r.parameters
        target_emps = list(p.get("employee_ids", []))

        if r.rule_type == "rest_day":
            wd = int(p["weekday"])
            for d in horizon_dates:
                if d.weekday() != wd or not rule_applies_on_date(r, d):
                    continue
                for eid in target_emps:
                    actual = by_emp_date.get((eid, d))
                    if actual and actual.status == "WORK":
                        errors.append(
                            _diag(
                                "REST_DAY_VIOLATION",
                                f"{eid} tiene descanso obligatorio el {d} y fue asignado a trabajar.",
                                rule_id=r.id,
                                employee_ids=(eid,),
                                work_date=d,
                            )
                        )

        elif r.rule_type == "required_work":
            wd = int(p["weekday"])
            for d in horizon_dates:
                if d.weekday() != wd or not rule_applies_on_date(r, d):
                    continue
                for eid in target_emps:
                    actual = by_emp_date.get((eid, d))
                    if actual is None or actual.status != "WORK":
                        errors.append(
                            _diag(
                                "REQUIRED_WORK_VIOLATION",
                                f"{eid} debe trabajar obligatoriamente el {d}.",
                                rule_id=r.id,
                                employee_ids=(eid,),
                                work_date=d,
                            )
                        )

        elif r.rule_type == "required_start":
            wd = int(p["weekday"])
            req_start = int(p["start_minute"])
            for d in horizon_dates:
                if d.weekday() != wd or not rule_applies_on_date(r, d):
                    continue
                for eid in target_emps:
                    actual = by_emp_date.get((eid, d))
                    if (
                        actual is None
                        or actual.status != "WORK"
                        or actual.start_minute != req_start
                    ):
                        errors.append(
                            _diag(
                                "REQUIRED_START_VIOLATION",
                                f"{eid} debe iniciar a las {req_start // 60:02d}:{req_start % 60:02d} el {d}.",
                                rule_id=r.id,
                                employee_ids=(eid,),
                                work_date=d,
                            )
                        )

        elif r.rule_type == "required_end":
            wd = int(p["weekday"])
            req_end = int(p["end_minute"])
            for d in horizon_dates:
                if d.weekday() != wd or not rule_applies_on_date(r, d):
                    continue
                for eid in target_emps:
                    actual = by_emp_date.get((eid, d))
                    if actual is None or actual.status != "WORK" or actual.end_minute != req_end:
                        errors.append(
                            _diag(
                                "REQUIRED_END_VIOLATION",
                                f"{eid} debe terminar al minuto {req_end} el {d}.",
                                rule_id=r.id,
                                employee_ids=(eid,),
                                work_date=d,
                            )
                        )

        elif r.rule_type == "allowed_shift_types":
            wd = int(p["weekday"])
            allowed = set(p.get("types", []))
            for d in horizon_dates:
                if d.weekday() != wd or not rule_applies_on_date(r, d):
                    continue
                for eid in target_emps:
                    actual = by_emp_date.get((eid, d))
                    if actual and actual.status == "WORK" and (eid, d) in shift_evals:
                        cls = shift_evals[(eid, d)].classification
                        if cls not in allowed:
                            errors.append(
                                _diag(
                                    "ALLOWED_SHIFT_TYPE_VIOLATION",
                                    f"{eid} el {d} tiene turno {cls}; permitidos: {sorted(allowed)}.",
                                    rule_id=r.id,
                                    employee_ids=(eid,),
                                    work_date=d,
                                )
                            )

        elif r.rule_type == "shift_mix":
            mode = p.get("mode", "classification")
            req_counts = {str(k): int(v) for k, v in p.get("counts", {}).items()}
            scope_emps = (
                target_emps if target_emps else [e.id for e in snapshot.employees if e.active]
            )
            for eid in scope_emps:
                emp_obj = emp_by_id.get(eid)
                if emp_obj is None or emp_obj.contract_workdays < sum(req_counts.values()):
                    continue
                if absence_status_by_date(eid, snapshot.absences, horizon_dates):
                    continue
                if mode == "duration":
                    actual_counts = Counter(
                        str(shift_evals[(eid, a.work_date)].computed_minutes)
                        for a in work_by_emp.get(eid, [])
                        if (eid, a.work_date) in shift_evals
                    )
                else:
                    actual_counts = Counter(
                        shift_evals[(eid, a.work_date)].classification
                        for a in work_by_emp.get(eid, [])
                        if (eid, a.work_date) in shift_evals
                    )
                if any(actual_counts.get(k, 0) != v for k, v in req_counts.items()):
                    item = _diag(
                        "SHIFT_MIX_VIOLATION",
                        f"{eid}: composición {dict(actual_counts)} no cumple regla {req_counts}.",
                        severity="error" if r.priority == "hard" else "warning",
                        rule_id=r.id,
                        employee_ids=(eid,),
                    )
                    (errors if r.priority == "hard" else warnings).append(item)

        elif r.rule_type == "max_consecutive_days":
            max_days = int(p["days"])
            scope_emps = (
                target_emps if target_emps else [e.id for e in snapshot.employees if e.active]
            )
            for eid in scope_emps:
                worked_dates = sorted(
                    [a.work_date for a in work_by_emp.get(eid, [])]
                    + [
                        ba.work_date
                        for ba in snapshot.boundary_assignments
                        if ba.employee_id == eid
                    ]
                )
                streak = 0
                prev_d: date | None = None
                for d in worked_dates:
                    if prev_d is not None and (d - prev_d) == timedelta(days=1):
                        streak += 1
                    else:
                        streak = 1
                    prev_d = d
                    if streak > max_days:
                        errors.append(
                            _diag(
                                "MAX_CONSECUTIVE_DAYS_VIOLATION",
                                f"{eid} supera {max_days} días consecutivos de trabajo el {d}.",
                                rule_id=r.id,
                                employee_ids=(eid,),
                                work_date=d,
                            )
                        )
                        break

        elif r.rule_type == "incompatible_pair" and len(target_emps) == 2:
            e1, e2 = target_emps[0], target_emps[1]
            list1 = work_by_emp.get(e1, []) + [
                ba for ba in snapshot.boundary_assignments if ba.employee_id == e1
            ]
            list2 = work_by_emp.get(e2, []) + [
                ba for ba in snapshot.boundary_assignments if ba.employee_id == e2
            ]
            for a1 in list1:
                if a1.start_minute is None or a1.end_minute is None:
                    continue
                s1 = to_utc_minutes(a1.work_date, a1.start_minute, snapshot.timezone)
                e1_m = to_utc_minutes(a1.work_date, a1.end_minute, snapshot.timezone)
                for a2 in list2:
                    if a2.start_minute is None or a2.end_minute is None:
                        continue
                    s2 = to_utc_minutes(a2.work_date, a2.start_minute, snapshot.timezone)
                    e2_m = to_utc_minutes(a2.work_date, a2.end_minute, snapshot.timezone)
                    overlap = min(e1_m, e2_m) - max(s1, s2)
                    if overlap > 0:
                        sev = "error" if r.priority == "hard" else "warning"
                        msg = (
                            f"Coincidencia incompatible entre {e1} y {e2} ({overlap} min) "
                            f"el {a1.work_date}."
                        )
                        item = _diag(
                            "INCOMPATIBLE_PAIR_OVERLAP",
                            msg,
                            severity=sev,
                            rule_id=r.id,
                            employee_ids=(e1, e2),
                            work_date=a1.work_date,
                        )
                        (errors if sev == "error" else warnings).append(item)

    # 6. Validar tareas diarias (T14) y extraer intervalos exclusivos para descontar de cobertura
    exclusive_intervals_by_emp_date: dict[tuple[str, date], list[tuple[int, int]]] = defaultdict(
        list
    )
    for d in horizon_dates:
        for task in snapshot.tasks:
            assigned_list = tasks_by_date_id.get((d, task.id), [])
            if len(assigned_list) != task.required_count:
                errors.append(
                    _diag(
                        "TASK_COUNT_MISMATCH",
                        f"La tarea {task.name} el {d} tiene {len(assigned_list)} asignados; "
                        f"se requieren {task.required_count}.",
                        area_id=task.area_id,
                        work_date=d,
                        suggestions=("Asigna un colaborador habilitado adicional en apertura.",),
                    )
                )
            for ta in assigned_list:
                emp = emp_by_id.get(ta.employee_id)
                shift = by_emp_date.get((ta.employee_id, d))
                if emp is None or shift is None or shift.status != "WORK":
                    errors.append(
                        _diag(
                            "TASK_ASSIGNEE_NOT_WORKING",
                            f"{ta.employee_id} no tiene turno laboral activo para {task.name} el {d}.",
                            employee_ids=(ta.employee_id,),
                            area_id=task.area_id,
                            work_date=d,
                        )
                    )
                    continue
                if shift.effective_area_id != task.area_id:
                    errors.append(
                        _diag(
                            "TASK_WRONG_AREA",
                            f"{emp.employee_code} no está asignado al área {task.area_id} para {task.name}.",
                            employee_ids=(emp.id,),
                            area_id=task.area_id,
                            work_date=d,
                        )
                    )
                if task.skill_id and task.skill_id not in emp.skills:
                    errors.append(
                        _diag(
                            "TASK_SKILL_MISSING",
                            f"{emp.employee_code} no cuenta con la habilidad requerida para {task.name}.",
                            employee_ids=(emp.id,),
                            area_id=task.area_id,
                            work_date=d,
                        )
                    )
                if (
                    task.required_shift_start is not None
                    and shift.start_minute != task.required_shift_start
                ):
                    errors.append(
                        _diag(
                            "TASK_SHIFT_START_MISMATCH",
                            f"{emp.employee_code} no inicia al minuto {task.required_shift_start} para {task.name}.",
                            employee_ids=(emp.id,),
                            area_id=task.area_id,
                            work_date=d,
                        )
                    )
                if (
                    ta.start_minute < task.window_start
                    or ta.end_minute > task.window_end
                    or (ta.end_minute - ta.start_minute) != task.duration_minutes
                    or shift.start_minute is None
                    or shift.end_minute is None
                    or ta.start_minute < shift.start_minute
                    or ta.end_minute > shift.end_minute
                ):
                    errors.append(
                        _diag(
                            "TASK_WINDOW_INVALID",
                            f"El intervalo de {task.name} ({format_interval(ta.start_minute, ta.end_minute)}) "
                            f"es inválido para {emp.employee_code} el {d}.",
                            employee_ids=(emp.id,),
                            area_id=task.area_id,
                            work_date=d,
                        )
                    )
                if task.exclusive:
                    exclusive_intervals_by_emp_date[(ta.employee_id, d)].append(
                        (ta.start_minute, ta.end_minute)
                    )

    # Validar no doble asignación de tareas simultáneas por persona/día
    for (eid, d), tlist in tasks_by_emp_date.items():
        ordered = sorted(tlist, key=lambda x: (x.start_minute, x.end_minute))
        for idx in range(len(ordered) - 1):
            if ordered[idx + 1].start_minute < ordered[idx].end_minute:
                errors.append(
                    _diag(
                        "TASK_OVERLAP",
                        f"{eid} tiene tareas solapadas el {d}.",
                        employee_ids=(eid,),
                        work_date=d,
                    )
                )

    # 7. Cobertura por área y puntos de evento exactos (T09, T10, T11, T14, T17, T28)
    coverage_summary: list[dict[str, Any]] = []
    for d in horizon_dates:
        day_cov = active_coverage_for_date(snapshot.coverage_requirements, d)
        by_area: dict[str, list[Any]] = defaultdict(list)
        for slot in day_cov:
            by_area[slot.area_id].append(slot)

        for area_id, slots in sorted(by_area.items()):
            area_shifts = [
                a
                for a in assignments
                if a.work_date == d
                and a.status == "WORK"
                and a.effective_area_id == area_id
                and a.start_minute is not None
                and a.end_minute is not None
            ]
            effective_windows: list[tuple[str, list[tuple[int, int]]]] = []
            points: set[int] = set()
            for slot in slots:
                points.add(slot.start_minute)
                points.add(slot.end_minute)
            for a in area_shifts:
                assert a.start_minute is not None and a.end_minute is not None
                excl = exclusive_intervals_by_emp_date.get((a.employee_id, d), [])
                wins = working_coverage_intervals(a.start_minute, a.end_minute, a.breaks, excl)
                effective_windows.append((a.employee_id, wins))
                for ws, we in wins:
                    points.add(ws)
                    points.add(we)

            sorted_pts = sorted(points)
            for idx in range(len(sorted_pts) - 1):
                p0, p1 = sorted_pts[idx], sorted_pts[idx + 1]
                req_min = max(
                    (s.minimum for s in slots if s.start_minute < p1 and s.end_minute > p0),
                    default=0,
                )
                req_des = max(
                    (s.desired for s in slots if s.start_minute < p1 and s.end_minute > p0),
                    default=0,
                )
                if req_min == 0 and req_des == 0:
                    continue
                present = sum(
                    1
                    for _, wins in effective_windows
                    if any(ws <= p0 and we >= p1 for ws, we in wins)
                )
                coverage_summary.append(
                    {
                        "date": d.isoformat(),
                        "area_id": area_id,
                        "start_minute": p0,
                        "end_minute": p1,
                        "minimum": req_min,
                        "desired": req_des,
                        "present": present,
                    }
                )
                if present < req_min:
                    errors.append(
                        _diag(
                            "COVERAGE_GAP",
                            f"Déficit de cobertura en área {area_id} el {d} en "
                            f"{format_interval(p0, p1)}: presentes {present} < mínimo {req_min}.",
                            area_id=area_id,
                            work_date=d,
                            interval=format_interval(p0, p1),
                        )
                    )
                elif present < req_des:
                    warnings.append(
                        _diag(
                            "DESIRED_COVERAGE_GAP",
                            f"Cobertura por debajo de deseada en {area_id} el {d} en "
                            f"{format_interval(p0, p1)}: presentes {present} < deseado {req_des}.",
                            severity="warning",
                            area_id=area_id,
                            work_date=d,
                            interval=format_interval(p0, p1),
                        )
                    )

    metrics = {
        "error_count": len(errors),
        "warning_count": len(warnings),
        "employees": emp_hours_metrics,
        "coverage_segments": coverage_summary,
    }
    return ValidationResult(
        valid=len(errors) == 0,
        errors=tuple(errors),
        warnings=tuple(warnings),
        metrics=metrics,
    )
