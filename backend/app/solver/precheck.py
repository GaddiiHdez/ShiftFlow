from collections import defaultdict
from datetime import date

from app.domain.intervals import (
    absence_status_by_date,
    active_coverage_for_date,
    active_operating_hours_for_date,
    effective_target_minutes,
    format_interval,
    rule_applies_on_date,
)
from app.domain.shifts import evaluate_shift
from app.domain.snapshot import DiagnosticItem, PlanningSnapshot


def run_precheck(snapshot: PlanningSnapshot) -> list[DiagnosticItem]:
    """Detecta inviabilidades estructurales obvias antes de invocar CP-SAT."""
    diagnostics: list[DiagnosticItem] = []
    horizon_dates = snapshot.horizon_dates()
    emp_by_id = {e.id: e for e in snapshot.employees}

    valid_templates = [
        t
        for t in snapshot.shift_templates
        if t.approved
        and t.active
        and evaluate_shift(
            t.start_minute, t.end_minute, breaks=list(t.break_segments), policy=snapshot.policy
        ).is_valid
    ]

    if not valid_templates and snapshot.coverage_requirements:
        diagnostics.append(
            DiagnosticItem(
                code="NO_VALID_SHIFT_TEMPLATES",
                severity="error",
                rule_id=None,
                employee_ids=(),
                area_id=None,
                work_date=None,
                interval=None,
                message="No existen plantillas de turno aprobadas y válidas bajo la política actual.",
                suggestions=("Aprueba al menos una plantilla de turno válida.",),
            )
        )
        return diagnostics

    # 1. Revisar descansos obligatorios por día
    rest_days_by_emp: dict[str, set[date]] = defaultdict(set)
    for r in snapshot.rules:
        if r.enabled and r.rule_type == "rest_day" and r.priority == "hard":
            wd = int(r.parameters["weekday"])
            for d in horizon_dates:
                if d.weekday() == wd and rule_applies_on_date(r, d):
                    for eid in r.parameters.get("employee_ids", []):
                        rest_days_by_emp[eid].add(d)

    # 2. Revisar bloqueos contradictorios (T15)
    seen_locks: dict[tuple[str, date], str] = {}
    for lock in snapshot.locked_assignments:
        key = (lock.employee_id, lock.work_date)
        if key in seen_locks:
            diagnostics.append(
                DiagnosticItem(
                    code="CONFLICTING_LOCKS",
                    severity="error",
                    rule_id=None,
                    employee_ids=(lock.employee_id,),
                    area_id=lock.effective_area_id,
                    work_date=lock.work_date,
                    interval=None,
                    message=f"Existen múltiples bloqueos contradictorios para {lock.employee_id} el {lock.work_date}.",
                )
            )
            continue
        seen_locks[key] = lock.status
        emp = emp_by_id.get(lock.employee_id)
        if emp is None or not emp.active:
            diagnostics.append(
                DiagnosticItem(
                    code="LOCK_UNKNOWN_OR_INACTIVE_EMPLOYEE",
                    severity="error",
                    rule_id=None,
                    employee_ids=(lock.employee_id,),
                    area_id=lock.effective_area_id,
                    work_date=lock.work_date,
                    interval=None,
                    message=f"Bloqueo sobre colaborador inactivo o inexistente ({lock.employee_id}).",
                )
            )
            continue
        if lock.status == "WORK":
            if lock.work_date in rest_days_by_emp.get(emp.id, set()):
                diagnostics.append(
                    DiagnosticItem(
                        code="LOCK_ON_REST_DAY",
                        severity="error",
                        rule_id=None,
                        employee_ids=(emp.id,),
                        area_id=lock.effective_area_id,
                        work_date=lock.work_date,
                        interval=None,
                        message=f"Bloqueo laboral para {emp.employee_code} el {lock.work_date} "
                        "contradice su descanso obligatorio.",
                    )
                )
            abs_dates = absence_status_by_date(emp.id, snapshot.absences, horizon_dates)
            if lock.work_date in abs_dates:
                diagnostics.append(
                    DiagnosticItem(
                        code="LOCK_ON_ABSENCE",
                        severity="error",
                        rule_id=None,
                        employee_ids=(emp.id,),
                        area_id=lock.effective_area_id,
                        work_date=lock.work_date,
                        interval=None,
                        message=f"Bloqueo laboral para {emp.employee_code} el {lock.work_date} "
                        "contradice una ausencia aprobada.",
                    )
                )
            if lock.effective_area_id and lock.effective_area_id not in emp.eligible_area_ids:
                diagnostics.append(
                    DiagnosticItem(
                        code="LOCK_INELIGIBLE_AREA",
                        severity="error",
                        rule_id=None,
                        employee_ids=(emp.id,),
                        area_id=lock.effective_area_id,
                        work_date=lock.work_date,
                        interval=None,
                        message=f"Bloqueo asigna a {emp.employee_code} al área {lock.effective_area_id} sin habilitación.",
                    )
                )

    # 3. Capacidad diaria por área (detecta déficit estructural, p.ej. 2 gerentes para 16h continuas)
    max_tpl_duration = max(
        (
            evaluate_shift(
                t.start_minute,
                t.end_minute,
                breaks=list(t.break_segments),
                policy=snapshot.policy,
            ).computed_minutes
            for t in valid_templates
        ),
        default=0,
    )

    for d in horizon_dates:
        day_cov = active_coverage_for_date(snapshot.coverage_requirements, d)
        by_area: dict[str, list] = defaultdict(list)
        for slot in day_cov:
            if slot.minimum > 0:
                by_area[slot.area_id].append(slot)

        for area_id, slots in sorted(by_area.items()):
            area_min_open = min(s.start_minute for s in slots)
            area_max_close = max(s.end_minute for s in slots)
            oh_list = active_operating_hours_for_date(snapshot.operating_hours, area_id, d)
            if oh_list and any(oh.closed for oh in oh_list):
                diagnostics.append(
                    DiagnosticItem(
                        code="AREA_CLOSED_WITH_COVERAGE",
                        severity="error",
                        rule_id=None,
                        employee_ids=(),
                        area_id=area_id,
                        work_date=d,
                        interval=format_interval(area_min_open, area_max_close),
                        message=f"El área {area_id} aparece cerrada el {d} pero exige cobertura.",
                    )
                )
                continue

            eligible_available = [
                e
                for e in snapshot.employees
                if e.active
                and area_id in e.eligible_area_ids
                and d.weekday() in e.allowed_weekdays
                and d not in rest_days_by_emp.get(e.id, set())
                and d not in absence_status_by_date(e.id, snapshot.absences, horizon_dates)
                and effective_target_minutes(e, snapshot.absences, horizon_dates) > 0
            ]

            area_templates = [
                t
                for t in valid_templates
                if t.start_minute >= area_min_open and t.end_minute <= area_max_close
            ]
            if not area_templates:
                diagnostics.append(
                    DiagnosticItem(
                        code="NO_TEMPLATES_IN_AREA_WINDOW",
                        severity="error",
                        rule_id=None,
                        employee_ids=(),
                        area_id=area_id,
                        work_date=d,
                        interval=format_interval(area_min_open, area_max_close),
                        message=f"No hay turnos válidos dentro de la ventana {format_interval(area_min_open, area_max_close)} "
                        f"para {area_id} el {d}.",
                    )
                )
                continue

            # Calcular demanda mínima en persona-minutos sobre la unión de slots
            pts = sorted({s.start_minute for s in slots} | {s.end_minute for s in slots})
            required_person_minutes = 0
            for i in range(len(pts) - 1):
                p0, p1 = pts[i], pts[i + 1]
                req = max(
                    (s.minimum for s in slots if s.start_minute < p1 and s.end_minute > p0),
                    default=0,
                )
                required_person_minutes += req * (p1 - p0)

            top_durs = sorted([t.end_minute - t.start_minute for t in area_templates], reverse=True)
            max_single_day_capacity = (
                sum(top_durs[: len(eligible_available)])
                if len(eligible_available) <= len(top_durs)
                else len(eligible_available) * max_tpl_duration
            )
            # Cota superior realista cuando todos pueden tomar el turno más largo permitido
            upper_bound = len(eligible_available) * (top_durs[0] if top_durs else 0)
            if upper_bound < required_person_minutes:
                diagnostics.append(
                    DiagnosticItem(
                        code="INSUFFICIENT_AREA_CAPACITY",
                        severity="error",
                        rule_id=None,
                        employee_ids=tuple(e.id for e in eligible_available),
                        area_id=area_id,
                        work_date=d,
                        interval=format_interval(area_min_open, area_max_close),
                        message=(
                            f"Capacidad insuficiente en área {area_id} el {d}: "
                            f"{len(eligible_available)} colaboradores disponibles aportan como máximo "
                            f"{upper_bound} min para cubrir {required_person_minutes} min requeridos."
                        ),
                        suggestions=(
                            "Reasignar descansos obligatorios o habilitar un colaborador de respaldo.",
                        ),
                    )
                )
                continue

            # Verificar cobertura continua cuando req=1 y hay exactamente 2 personas disponibles
            if len(eligible_available) == 2 and all(s.minimum == 1 for s in slots):
                can_cover_2 = False
                for t1 in area_templates:
                    for t2 in area_templates:
                        if (
                            t1.start_minute <= area_min_open
                            and t2.end_minute >= area_max_close
                            and t1.end_minute >= t2.start_minute
                        ):
                            can_cover_2 = True
                            break
                    if can_cover_2:
                        break
                if not can_cover_2 and max_single_day_capacity >= 0:
                    diagnostics.append(
                        DiagnosticItem(
                            code="CONTINUOUS_COVERAGE_IMPOSSIBLE_2_STAFF",
                            severity="error",
                            rule_id=None,
                            employee_ids=tuple(e.id for e in eligible_available),
                            area_id=area_id,
                            work_date=d,
                            interval=format_interval(area_min_open, area_max_close),
                            message=(
                                f"En área {area_id} el {d} solo hay 2 colaboradores disponibles; "
                                f"ningún par de turnos válidos cubre continuamente "
                                f"{format_interval(area_min_open, area_max_close)} sin hueco."
                            ),
                            suggestions=(
                                "Mover el descanso de un colaborador a otro día o habilitar un tercer respaldo.",
                            ),
                        )
                    )

    return diagnostics
