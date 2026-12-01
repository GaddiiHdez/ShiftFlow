import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

import ortools
from ortools.sat.python import cp_model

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
from app.domain.shifts import ShiftEvaluation, evaluate_shift
from app.domain.snapshot import (
    AssignmentDTO,
    DiagnosticItem,
    PlanningSnapshot,
    ShiftTemplateSnapshot,
    TaskAssignmentDTO,
    ValidationResult,
)
from app.solver.precheck import run_precheck
from app.validation.validator import validate_schedule


@dataclass(frozen=True)
class SolverRunResult:
    status: str  # OPTIMAL, FEASIBLE, INFEASIBLE, UNKNOWN, MODEL_INVALID, CANCELLED
    assignments: list[AssignmentDTO]
    task_assignments: list[TaskAssignmentDTO]
    validation: ValidationResult | None
    diagnostics: list[DiagnosticItem]
    metrics: dict[str, Any]


class _CancelCallback(cp_model.CpSolverSolutionCallback):
    def __init__(self, should_cancel: Callable[[], bool] | None) -> None:
        super().__init__()
        self._should_cancel = should_cancel
        self.cancelled = False

    def on_solution_callback(self) -> None:
        if self._should_cancel and self._should_cancel():
            self.cancelled = True
            self.StopSearch()


def _slot_starts_for_task(window_start: int, window_end: int, duration: int) -> list[int]:
    starts = list(range(window_start, window_end - duration + 1, 30))
    if not starts and window_start + duration <= window_end:
        starts = [window_start]
    return starts


def solve_schedule(
    snapshot: PlanningSnapshot,
    *,
    mode: str = "full",
    time_limit_seconds: int = 30,
    num_workers: int = 1,
    random_seed: int = 42,
    should_cancel: Callable[[], bool] | None = None,
) -> SolverRunResult:
    """Resuelve el horario semanal con OR-Tools CP-SAT y validación independiente obligatoria."""
    t0 = time.monotonic()
    input_hash = snapshot.compute_hash()
    ortools_ver = getattr(ortools, "__version__", "unknown")

    if should_cancel and should_cancel():
        return SolverRunResult(
            status="CANCELLED",
            assignments=[],
            task_assignments=[],
            validation=None,
            diagnostics=[],
            metrics={"ortools_version": ortools_ver, "input_hash": input_hash, "wall_time_ms": 0},
        )

    pre_diags = run_precheck(snapshot)
    if pre_diags:
        elapsed = int((time.monotonic() - t0) * 1000)
        return SolverRunResult(
            status="INFEASIBLE",
            assignments=[],
            task_assignments=[],
            validation=None,
            diagnostics=pre_diags,
            metrics={
                "ortools_version": ortools_ver,
                "input_hash": input_hash,
                "seed": random_seed,
                "workers": num_workers,
                "wall_time_ms": elapsed,
                "stage": "precheck",
            },
        )

    horizon_dates = snapshot.horizon_dates()
    emp_by_id = {e.id: e for e in snapshot.employees}

    # Precalcular evaluaciones de plantillas válidas
    tpl_evals: dict[str, ShiftEvaluation] = {}
    valid_templates: list[ShiftTemplateSnapshot] = []
    for tpl in snapshot.shift_templates:
        if not tpl.approved or not tpl.active:
            continue
        ev = evaluate_shift(
            tpl.start_minute,
            tpl.end_minute,
            breaks=list(tpl.break_segments),
            policy=snapshot.policy,
        )
        if ev.is_valid:
            tpl_evals[tpl.id] = ev
            valid_templates.append(tpl)

    # Indexar reglas aplicables
    rest_rules: dict[tuple[str, date], str] = {}
    req_work_rules: dict[tuple[str, date], str] = {}
    req_start_rules: dict[tuple[str, date], tuple[int, str]] = {}
    req_end_rules: dict[tuple[str, date], tuple[int, str]] = {}
    allowed_types_rules: dict[tuple[str, date], tuple[set[str], str]] = {}
    incompat_hard: list[tuple[str, str, str]] = []
    incompat_soft: list[tuple[str, str, int, str]] = []
    shift_mix_rules: list[Any] = []
    max_consec_rules: list[Any] = []
    min_rest = snapshot.policy.minimum_rest_between_minutes

    for r in snapshot.rules:
        if not r.enabled:
            continue
        p = r.parameters
        if r.rule_type == "min_rest_between" and r.priority == "hard":
            min_rest = max(min_rest, int(p.get("minutes", min_rest)))
        elif r.rule_type == "rest_day" and r.priority == "hard":
            wd = int(p["weekday"])
            for d in horizon_dates:
                if d.weekday() == wd and rule_applies_on_date(r, d):
                    for eid in p.get("employee_ids", []):
                        rest_rules[(eid, d)] = r.id
        elif r.rule_type == "required_work" and r.priority == "hard":
            wd = int(p["weekday"])
            for d in horizon_dates:
                if d.weekday() == wd and rule_applies_on_date(r, d):
                    for eid in p.get("employee_ids", []):
                        req_work_rules[(eid, d)] = r.id
        elif r.rule_type == "required_start" and r.priority == "hard":
            wd = int(p["weekday"])
            sm = int(p["start_minute"])
            for d in horizon_dates:
                if d.weekday() == wd and rule_applies_on_date(r, d):
                    for eid in p.get("employee_ids", []):
                        req_start_rules[(eid, d)] = (sm, r.id)
        elif r.rule_type == "required_end" and r.priority == "hard":
            wd = int(p["weekday"])
            em = int(p["end_minute"])
            for d in horizon_dates:
                if d.weekday() == wd and rule_applies_on_date(r, d):
                    for eid in p.get("employee_ids", []):
                        req_end_rules[(eid, d)] = (em, r.id)
        elif r.rule_type == "allowed_shift_types" and r.priority == "hard":
            wd = int(p["weekday"])
            types = set(p.get("types", []))
            for d in horizon_dates:
                if d.weekday() == wd and rule_applies_on_date(r, d):
                    for eid in p.get("employee_ids", []):
                        allowed_types_rules[(eid, d)] = (types, r.id)
        elif r.rule_type == "incompatible_pair":
            eids = p.get("employee_ids", [])
            if len(eids) == 2:
                if r.priority == "hard":
                    incompat_hard.append((eids[0], eids[1], r.id))
                else:
                    incompat_soft.append((eids[0], eids[1], r.weight, r.id))
        elif r.rule_type == "shift_mix":
            shift_mix_rules.append(r)
        elif r.rule_type == "max_consecutive_days" and r.priority == "hard":
            max_consec_rules.append(r)

    locks_map = {(lk.employee_id, lk.work_date): lk for lk in snapshot.locked_assignments}
    prev_map = {(pv.employee_id, pv.work_date): pv for pv in snapshot.previous_assignments}

    def _build_model(use_assumptions: bool = False):
        model = cp_model.CpModel()
        x: dict[tuple[str, date, str, str], cp_model.IntVar] = {}
        x_by_emp_day: dict[
            tuple[str, date], list[tuple[cp_model.IntVar, ShiftTemplateSnapshot, str]]
        ] = defaultdict(list)
        cand_info: dict[tuple[str, date, str, str], tuple[int, int, ShiftTemplateSnapshot]] = {}

        # Precalcular bandas operativas por (date, area)
        area_bounds: dict[tuple[date, str], tuple[int, int]] = {}
        for d in horizon_dates:
            day_cov = active_coverage_for_date(snapshot.coverage_requirements, d)
            cov_by_a = defaultdict(list)
            for c in day_cov:
                cov_by_a[c.area_id].append(c)
            for a_id, slots in cov_by_a.items():
                area_bounds[(d, a_id)] = (
                    min(s.start_minute for s in slots),
                    max(s.end_minute for s in slots),
                )

        # Variables x[e, d, t, r]
        for emp in snapshot.employees:
            if not emp.active:
                continue
            abs_dates = absence_status_by_date(emp.id, snapshot.absences, horizon_dates)
            target_m = effective_target_minutes(emp, snapshot.absences, horizon_dates)
            if snapshot.enforce_weekly_targets and target_m == 0:
                continue

            for d in horizon_dates:
                if d in abs_dates or (emp.id, d) in rest_rules:
                    continue
                if d.weekday() not in emp.allowed_weekdays:
                    continue

                lock = locks_map.get((emp.id, d))
                if lock and lock.status != "WORK":
                    continue

                for area_id in emp.eligible_area_ids:
                    if lock and lock.effective_area_id and area_id != lock.effective_area_id:
                        continue
                    oh_list = active_operating_hours_for_date(snapshot.operating_hours, area_id, d)
                    if oh_list and any(oh.closed for oh in oh_list):
                        continue
                    bounds = area_bounds.get((d, area_id))

                    for tpl in valid_templates:
                        if tpl.valid_from and d < tpl.valid_from:
                            continue
                        if tpl.valid_to and d > tpl.valid_to:
                            continue
                        if lock:
                            if (
                                lock.start_minute is not None
                                and tpl.start_minute != lock.start_minute
                            ) or (
                                lock.end_minute is not None and tpl.end_minute != lock.end_minute
                            ):
                                continue
                        if oh_list:
                            if not any(
                                tpl.start_minute >= oh.start_minute
                                and tpl.end_minute <= oh.end_minute
                                for oh in oh_list
                                if not oh.closed
                            ):
                                continue
                        elif bounds is not None:
                            if tpl.start_minute < bounds[0] or tpl.end_minute > bounds[1]:
                                continue

                        if (emp.id, d) in req_start_rules:
                            if tpl.start_minute != req_start_rules[(emp.id, d)][0]:
                                continue
                        if (emp.id, d) in req_end_rules:
                            if tpl.end_minute != req_end_rules[(emp.id, d)][0]:
                                continue
                        if (emp.id, d) in allowed_types_rules:
                            if (
                                tpl_evals[tpl.id].classification
                                not in allowed_types_rules[(emp.id, d)][0]
                            ):
                                continue

                        var = model.new_bool_var(f"x_{emp.id}_{d.isoformat()}_{tpl.id}_{area_id}")
                        key = (emp.id, d, tpl.id, area_id)
                        x[key] = var
                        x_by_emp_day[(emp.id, d)].append((var, tpl, area_id))
                        s_utc = to_utc_minutes(d, tpl.start_minute, snapshot.timezone)
                        e_utc = to_utc_minutes(d, tpl.end_minute, snapshot.timezone)
                        cand_info[key] = (s_utc, e_utc, tpl)

        assumptions: dict[cp_model.IntVar, DiagnosticItem] = {}

        def _add_enforced(ct: Any, diag: DiagnosticItem | None = None) -> None:
            if use_assumptions and diag is not None:
                lit = model.new_bool_var(f"assume_{len(assumptions)}")
                assumptions[lit] = diag
                model.add(ct).only_enforce_if(lit)
            else:
                model.add(ct)

        # Máximo 1 asignación diaria + required_work / lock WORK
        for emp in snapshot.employees:
            if not emp.active:
                continue
            for d in horizon_dates:
                cands = x_by_emp_day.get((emp.id, d), [])
                vars_day = [v for v, _, _ in cands]
                if len(vars_day) > 1:
                    model.add(sum(vars_day) <= 1)
                lock = locks_map.get((emp.id, d))
                if lock and lock.status == "WORK":
                    _add_enforced(
                        sum(vars_day) == 1,
                        DiagnosticItem(
                            code="LOCK_UNSATISFIABLE",
                            severity="error",
                            rule_id=None,
                            employee_ids=(emp.id,),
                            area_id=lock.effective_area_id,
                            work_date=d,
                            interval=None,
                            message=f"No se pudo respetar el bloqueo de {emp.employee_code} el {d}.",
                        ),
                    )
                elif (emp.id, d) in req_work_rules:
                    _add_enforced(
                        sum(vars_day) == 1,
                        DiagnosticItem(
                            code="REQUIRED_WORK_UNSATISFIABLE",
                            severity="error",
                            rule_id=req_work_rules[(emp.id, d)],
                            employee_ids=(emp.id,),
                            area_id=None,
                            work_date=d,
                            interval=None,
                            message=f"No fue posible asignar turno obligatorio a {emp.employee_code} el {d}.",
                        ),
                    )

        # Horas semanales y días laborales
        if snapshot.enforce_weekly_targets:
            for emp in snapshot.employees:
                if not emp.active:
                    continue
                target_m = effective_target_minutes(emp, snapshot.absences, horizon_dates)
                if target_m == 0:
                    continue
                emp_vars_mins = [
                    (v, tpl_evals[tpl.id].computed_minutes)
                    for d in horizon_dates
                    for v, tpl, _ in x_by_emp_day.get((emp.id, d), [])
                ]
                _add_enforced(
                    sum(v * mins for v, mins in emp_vars_mins) == target_m,
                    DiagnosticItem(
                        code="WEEKLY_HOURS_UNSATISFIABLE",
                        severity="error",
                        rule_id=None,
                        employee_ids=(emp.id,),
                        area_id=emp.primary_area_id,
                        work_date=None,
                        interval=None,
                        message=f"No es posible alcanzar {target_m} min semanales para {emp.employee_code} "
                        "con los turnos y restricciones disponibles.",
                    ),
                )
                abs_dates = absence_status_by_date(emp.id, snapshot.absences, horizon_dates)
                if not abs_dates:
                    _add_enforced(
                        sum(v for v, _ in emp_vars_mins) == emp.contract_workdays,
                        DiagnosticItem(
                            code="WORKDAYS_UNSATISFIABLE",
                            severity="error",
                            rule_id=None,
                            employee_ids=(emp.id,),
                            area_id=emp.primary_area_id,
                            work_date=None,
                            interval=None,
                            message=f"{emp.employee_code} no alcanza exactamente {emp.contract_workdays} días laborales.",
                        ),
                    )

        # Reglas shift_mix
        for r in shift_mix_rules:
            if r.priority != "hard":
                continue
            p = r.parameters
            mix_mode = p.get("mode", "classification")
            req_counts = {str(k): int(v) for k, v in p.get("counts", {}).items()}
            scope_emps = list(p.get("employee_ids", [])) or [
                e.id for e in snapshot.employees if e.active
            ]
            for eid in scope_emps:
                emp_obj = emp_by_id.get(eid)
                if emp_obj is None or emp_obj.contract_workdays < sum(req_counts.values()):
                    continue
                if absence_status_by_date(eid, snapshot.absences, horizon_dates):
                    continue
                for key_val, req_cnt in req_counts.items():
                    matching = []
                    for d in horizon_dates:
                        for v, tpl, _ in x_by_emp_day.get((eid, d), []):
                            ev = tpl_evals[tpl.id]
                            actual_key = (
                                str(ev.computed_minutes)
                                if mix_mode == "duration"
                                else ev.classification
                            )
                            if actual_key == key_val:
                                matching.append(v)
                    _add_enforced(
                        sum(matching) == req_cnt,
                        DiagnosticItem(
                            code="SHIFT_MIX_UNSATISFIABLE",
                            severity="error",
                            rule_id=r.id,
                            employee_ids=(eid,),
                            area_id=None,
                            work_date=None,
                            interval=None,
                            message=f"{emp_obj.employee_code} no puede cumplir la composición de turnos {req_counts}.",
                        ),
                    )

        # Descanso interjornada mínimo (incluyendo semanas limítrofes)
        for emp in snapshot.employees:
            if not emp.active:
                continue
            # Contra asignaciones limítrofes
            emp_bounds = [b for b in snapshot.boundary_assignments if b.employee_id == emp.id]
            for d in horizon_dates:
                for v, tpl, area_id in x_by_emp_day.get((emp.id, d), []):
                    s_utc, e_utc, _ = cand_info[(emp.id, d, tpl.id, area_id)]
                    for ba in emp_bounds:
                        bs = to_utc_minutes(ba.work_date, ba.start_minute, snapshot.timezone)
                        be = to_utc_minutes(ba.work_date, ba.end_minute, snapshot.timezone)
                        gap_after = s_utc - be
                        gap_before = bs - e_utc
                        if (
                            (be <= s_utc and gap_after < min_rest)
                            or (e_utc <= bs and gap_before < min_rest)
                            or (min(e_utc, be) > max(s_utc, bs))
                        ):
                            model.add(v == 0)

            # Entre días consecutivos del horizonte
            for idx in range(len(horizon_dates) - 1):
                d1, d2 = horizon_dates[idx], horizon_dates[idx + 1]
                for v1, t1, a1 in x_by_emp_day.get((emp.id, d1), []):
                    _, e1_utc, _ = cand_info[(emp.id, d1, t1.id, a1)]
                    for v2, t2, a2 in x_by_emp_day.get((emp.id, d2), []):
                        s2_utc, _, _ = cand_info[(emp.id, d2, t2.id, a2)]
                        if s2_utc - e1_utc < min_rest:
                            _add_enforced(
                                v1 + v2 <= 1,
                                DiagnosticItem(
                                    code="MIN_REST_CONFLICT",
                                    severity="error",
                                    rule_id=None,
                                    employee_ids=(emp.id,),
                                    area_id=None,
                                    work_date=d2,
                                    interval=None,
                                    message=f"Descanso menor a {min_rest} min entre {d1} y {d2} para {emp.employee_code}.",
                                ),
                            )

        # Max días consecutivos
        for r in max_consec_rules:
            max_days = int(r.parameters["days"])
            scope_emps = list(r.parameters.get("employee_ids", [])) or [
                e.id for e in snapshot.employees if e.active
            ]
            for eid in scope_emps:
                day_worked_vars: list[cp_model.LinearExpr] = []
                for d in horizon_dates:
                    cands = x_by_emp_day.get((eid, d), [])
                    day_worked_vars.append(sum(v for v, _, _ in cands) if cands else 0)
                win = max_days + 1
                for start_i in range(0, max(0, len(horizon_dates) - win + 1)):
                    _add_enforced(
                        sum(day_worked_vars[start_i : start_i + win]) <= max_days,
                        DiagnosticItem(
                            code="MAX_CONSECUTIVE_DAYS_CONFLICT",
                            severity="error",
                            rule_id=r.id,
                            employee_ids=(eid,),
                            area_id=None,
                            work_date=horizon_dates[start_i],
                            interval=None,
                            message=f"{eid} excede {max_days} días consecutivos.",
                        ),
                    )

        # Incompatibilidades duras y blandas
        for e1, e2, rid in incompat_hard:
            for d1 in horizon_dates:
                for v1, t1, a1 in x_by_emp_day.get((e1, d1), []):
                    s1, e1_m, _ = cand_info[(e1, d1, t1.id, a1)]
                    for d2 in (d1 - timedelta(days=1), d1, d1 + timedelta(days=1)):
                        for v2, t2, a2 in x_by_emp_day.get((e2, d2), []):
                            s2, e2_m, _ = cand_info[(e2, d2, t2.id, a2)]
                            if min(e1_m, e2_m) > max(s1, s2):
                                _add_enforced(
                                    v1 + v2 <= 1,
                                    DiagnosticItem(
                                        code="INCOMPATIBLE_PAIR_CONFLICT",
                                        severity="error",
                                        rule_id=rid,
                                        employee_ids=(e1, e2),
                                        area_id=None,
                                        work_date=d1,
                                        interval=None,
                                        message=f"Incompatibilidad dura entre {e1} y {e2} el {d1}.",
                                    ),
                                )

        soft_penalties: list[cp_model.LinearExpr] = []
        for e1, e2, weight, _rid in incompat_soft:
            for d1 in horizon_dates:
                for v1, t1, a1 in x_by_emp_day.get((e1, d1), []):
                    s1, e1_m, _ = cand_info[(e1, d1, t1.id, a1)]
                    for d2 in (d1 - timedelta(days=1), d1, d1 + timedelta(days=1)):
                        for v2, t2, a2 in x_by_emp_day.get((e2, d2), []):
                            s2, e2_m, _ = cand_info[(e2, d2, t2.id, a2)]
                            overlap = min(e1_m, e2_m) - max(s1, s2)
                            if overlap > 0:
                                both = model.new_bool_var(
                                    f"inc_{e1}_{d1}_{t1.id}_{e2}_{d2}_{t2.id}"
                                )
                                model.add_bool_and([v1, v2]).only_enforce_if(both)
                                model.add_bool_or([v1.Not(), v2.Not()]).only_enforce_if(both.Not())
                                soft_penalties.append(both * (weight * overlap))

        # Tareas diarias y variables y[e, d, task_id, start]
        y: dict[tuple[str, date, str, int], cp_model.IntVar] = {}
        y_by_emp_day: dict[tuple[str, date], list[tuple[cp_model.IntVar, int, int, Any]]] = (
            defaultdict(list)
        )

        for d in horizon_dates:
            for task in snapshot.tasks:
                slots = _slot_starts_for_task(
                    task.window_start, task.window_end, task.duration_minutes
                )
                task_vars_day: list[cp_model.IntVar] = []
                for emp in snapshot.employees:
                    if not emp.active:
                        continue
                    if task.skill_id and task.skill_id not in emp.skills:
                        continue
                    eligible_cands = [
                        (v, tpl)
                        for v, tpl, area_id in x_by_emp_day.get((emp.id, d), [])
                        if area_id == task.area_id
                        and (
                            task.required_shift_start is None
                            or tpl.start_minute == task.required_shift_start
                        )
                    ]
                    if not eligible_cands:
                        continue
                    for s_min in slots:
                        e_min = s_min + task.duration_minutes
                        covering_vars = [
                            v
                            for v, tpl in eligible_cands
                            if tpl.start_minute <= s_min
                            and tpl.end_minute >= e_min
                            and all(
                                b.end_minute <= s_min or b.start_minute >= e_min
                                for b in tpl.break_segments
                            )
                        ]
                        if not covering_vars:
                            continue
                        yv = model.new_bool_var(f"y_{emp.id}_{d.isoformat()}_{task.id}_{s_min}")
                        model.add(yv <= sum(covering_vars))
                        y[(emp.id, d, task.id, s_min)] = yv
                        y_by_emp_day[(emp.id, d)].append((yv, s_min, e_min, task))
                        task_vars_day.append(yv)

                _add_enforced(
                    sum(task_vars_day) == task.required_count,
                    DiagnosticItem(
                        code="TASK_UNSATISFIABLE",
                        severity="error",
                        rule_id=None,
                        employee_ids=(),
                        area_id=task.area_id,
                        work_date=d,
                        interval=format_interval(task.window_start, task.window_end),
                        message=f"No hay personal habilitado suficiente para la tarea {task.name} el {d}.",
                    ),
                )

        # Evitar tareas simultáneas por persona/día
        for (_eid, _d), t_entries in y_by_emp_day.items():
            for i in range(len(t_entries)):
                y1, s1, e1, _ = t_entries[i]
                for j in range(i + 1, len(t_entries)):
                    y2, s2, e2, _ = t_entries[j]
                    if min(e1, e2) > max(s1, s2):
                        model.add(y1 + y2 <= 1)

        # Rotación blanda de tareas
        for task in snapshot.tasks:
            if task.rotation_priority == "soft":
                eligible_emps = [
                    e.id
                    for e in snapshot.employees
                    if e.active and (not task.skill_id or task.skill_id in e.skills)
                ]
                if len(eligible_emps) > 1:
                    counts = []
                    for eid in eligible_emps:
                        evars = [
                            yv
                            for (e_k, _d, t_k, _s), yv in y.items()
                            if e_k == eid and t_k == task.id
                        ]
                        if evars:
                            cvar = model.new_int_var(0, len(horizon_dates), f"tcnt_{task.id}_{eid}")
                            model.add(cvar == sum(evars))
                            counts.append(cvar)
                    if len(counts) > 1:
                        mx = model.new_int_var(0, len(horizon_dates), f"tmax_{task.id}")
                        mn = model.new_int_var(0, len(horizon_dates), f"tmn_{task.id}")
                        model.add_max_equality(mx, counts)
                        model.add_min_equality(mn, counts)
                        soft_penalties.append((mx - mn) * 20)

        # Cobertura por Event-Point Sweep exacto
        for d in horizon_dates:
            day_cov = active_coverage_for_date(snapshot.coverage_requirements, d)
            by_area_slots = defaultdict(list)
            for slot in day_cov:
                by_area_slots[slot.area_id].append(slot)

            for area_id, slots in sorted(by_area_slots.items()):
                pts: set[int] = set()
                for slot in slots:
                    pts.add(slot.start_minute)
                    pts.add(slot.end_minute)

                area_cands: list[tuple[cp_model.IntVar, list[tuple[int, int]], str]] = []
                for emp in snapshot.employees:
                    for v, tpl, c_area in x_by_emp_day.get((emp.id, d), []):
                        if c_area != area_id:
                            continue
                        wins = working_coverage_intervals(
                            tpl.start_minute, tpl.end_minute, tpl.break_segments, []
                        )
                        area_cands.append((v, wins, emp.id))
                        for ws, we in wins:
                            pts.add(ws)
                            pts.add(we)

                excl_tasks_area: list[tuple[cp_model.IntVar, int, int]] = []
                for (_eid, td), entries in y_by_emp_day.items():
                    if td != d:
                        continue
                    for yv, ts, te, tobj in entries:
                        if tobj.exclusive and tobj.area_id == area_id:
                            excl_tasks_area.append((yv, ts, te))
                            pts.add(ts)
                            pts.add(te)

                sorted_pts = sorted(pts)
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

                    present_vars = [
                        v
                        for v, wins, _ in area_cands
                        if any(ws <= p0 and we >= p1 for ws, we in wins)
                    ]
                    excl_vars = [yv for yv, ts, te in excl_tasks_area if ts <= p0 and te >= p1]
                    net_present = sum(present_vars) - sum(excl_vars)

                    if req_min > 0:
                        _add_enforced(
                            net_present >= req_min,
                            DiagnosticItem(
                                code="COVERAGE_UNSATISFIABLE",
                                severity="error",
                                rule_id=None,
                                employee_ids=(),
                                area_id=area_id,
                                work_date=d,
                                interval=format_interval(p0, p1),
                                message=(
                                    f"No se pudo cubrir el mínimo ({req_min}) en área {area_id} "
                                    f"el {d} en {format_interval(p0, p1)}."
                                ),
                            ),
                        )
                    if req_des > req_min:
                        deficit = model.new_int_var(
                            0, req_des, f"def_{area_id}_{d.isoformat()}_{p0}_{p1}"
                        )
                        model.add(net_present + deficit >= req_des)
                        soft_penalties.append(deficit * 100)

        # Cambios respecto a horario previo (regeneración parcial)
        change_exprs: list[cp_model.LinearExpr] = []
        if mode == "partial" and prev_map:
            for emp in snapshot.employees:
                if not emp.active:
                    continue
                for d in horizon_dates:
                    prev = prev_map.get((emp.id, d))
                    cands = x_by_emp_day.get((emp.id, d), [])
                    if prev and prev.status == "WORK":
                        same_var = [
                            v
                            for v, tpl, area_id in cands
                            if area_id == prev.effective_area_id
                            and tpl.start_minute == prev.start_minute
                            and tpl.end_minute == prev.end_minute
                        ]
                        if same_var:
                            change_exprs.append(1 - same_var[0])
                        else:
                            change_exprs.append(1)
                    else:
                        if cands:
                            change_exprs.append(sum(v for v, _, _ in cands))

        return model, x, y, cand_info, soft_penalties, change_exprs, assumptions

    # Construcción principal
    model, x, y, cand_info, soft_penalties, change_exprs, _ = _build_model(use_assumptions=False)
    solver = cp_model.CpSolver()
    solver.parameters.random_seed = random_seed
    solver.parameters.num_search_workers = num_workers

    # Etapa 1 lexicográfica: minimizar cambios en modo parcial
    if mode == "partial" and change_exprs:
        model.minimize(sum(change_exprs))
        solver.parameters.max_time_in_seconds = max(1.0, time_limit_seconds * 0.5)
        cb1 = _CancelCallback(should_cancel)
        status1 = solver.solve(model, cb1)
        if cb1.cancelled:
            return SolverRunResult(
                status="CANCELLED",
                assignments=[],
                task_assignments=[],
                validation=None,
                diagnostics=[],
                metrics={
                    "ortools_version": ortools_ver,
                    "input_hash": input_hash,
                    "wall_time_ms": int((time.monotonic() - t0) * 1000),
                },
            )
        if status1 in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            best_changes = int(round(solver.objective_value))
            model.add(sum(change_exprs) <= best_changes)
            # Pasar hint a etapa 2
            for var in x.values():
                model.add_hint(var, solver.value(var))
            for var in y.values():
                model.add_hint(var, solver.value(var))

    # Etapa 2: optimizar cobertura deseada, rotación y penalizaciones soft
    if soft_penalties:
        model.minimize(sum(soft_penalties))
    elif mode != "partial" or not change_exprs:
        model.minimize(0)

    remaining_budget = max(0.5, float(time_limit_seconds) - (time.monotonic() - t0))
    solver.parameters.max_time_in_seconds = remaining_budget
    cb = _CancelCallback(should_cancel)
    status_code = solver.solve(model, cb)
    wall_ms = int((time.monotonic() - t0) * 1000)

    if cb.cancelled:
        return SolverRunResult(
            status="CANCELLED",
            assignments=[],
            task_assignments=[],
            validation=None,
            diagnostics=[],
            metrics={
                "ortools_version": ortools_ver,
                "input_hash": input_hash,
                "wall_time_ms": wall_ms,
            },
        )

    status_name = solver.status_name(status_code)

    if status_code == cp_model.INFEASIBLE:
        # Pasada diagnóstica sin objetivo para extraer núcleo suficiente
        diag_model, _, _, _, _, _, assumptions = _build_model(use_assumptions=True)
        diag_model.add_assumptions(list(assumptions.keys()))
        diag_solver = cp_model.CpSolver()
        diag_solver.parameters.max_time_in_seconds = min(5.0, float(time_limit_seconds))
        diag_solver.parameters.num_search_workers = 1
        diag_status = diag_solver.solve(diag_model)
        diags: list[DiagnosticItem] = []
        if diag_status == cp_model.INFEASIBLE:
            core_lits = diag_solver.sufficient_assumptions_for_infeasibility()
            lit_by_idx = {lit.index: diag for lit, diag in assumptions.items()}
            for lit_idx in core_lits:
                if lit_idx in lit_by_idx:
                    diags.append(lit_by_idx[lit_idx])
        if not diags:
            diags.append(
                DiagnosticItem(
                    code="INFEASIBLE_NO_CORE",
                    severity="error",
                    rule_id=None,
                    employee_ids=(),
                    area_id=None,
                    work_date=None,
                    interval=None,
                    message="La combinación actual de reglas, horas y cobertura es imposible de satisfacer.",
                    suggestions=(
                        "Revisa descansos obligatorios, ausencias y mínimos de cobertura.",
                    ),
                )
            )
        return SolverRunResult(
            status="INFEASIBLE",
            assignments=[],
            task_assignments=[],
            validation=None,
            diagnostics=diags,
            metrics={
                "ortools_version": ortools_ver,
                "input_hash": input_hash,
                "seed": random_seed,
                "workers": num_workers,
                "wall_time_ms": int((time.monotonic() - t0) * 1000),
                "core_size": len(diags),
            },
        )

    if status_code not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        # UNKNOWN / MODEL_INVALID: nunca etiquetar como imposible
        return SolverRunResult(
            status=status_name,
            assignments=[],
            task_assignments=[],
            validation=None,
            diagnostics=[
                DiagnosticItem(
                    code=f"SOLVER_{status_name}",
                    severity="warning",
                    rule_id=None,
                    employee_ids=(),
                    area_id=None,
                    work_date=None,
                    interval=None,
                    message=f"El motor finalizó con estado {status_name} sin solución comprobada.",
                )
            ],
            metrics={
                "ortools_version": ortools_ver,
                "input_hash": input_hash,
                "seed": random_seed,
                "workers": num_workers,
                "wall_time_ms": wall_ms,
            },
        )

    # Extraer asignaciones de la solución y validar independientemente
    chosen_by_emp_date: dict[tuple[str, date], AssignmentDTO] = {}
    for (eid, d, tpl_id, area_id), var in x.items():
        if solver.value(var) == 1:
            _, _, tpl = cand_info[(eid, d, tpl_id, area_id)]
            lock = locks_map.get((eid, d))
            chosen_by_emp_date[(eid, d)] = AssignmentDTO(
                employee_id=eid,
                work_date=d,
                status="WORK",
                shift_template_id=tpl.id,
                effective_area_id=area_id,
                start_minute=tpl.start_minute,
                end_minute=tpl.end_minute,
                breaks=tpl.break_segments,
                locked=bool(lock),
            )

    full_assignments: list[AssignmentDTO] = []
    for emp in snapshot.employees:
        if not emp.active:
            continue
        abs_dates = absence_status_by_date(emp.id, snapshot.absences, horizon_dates)
        for d in horizon_dates:
            if (emp.id, d) in chosen_by_emp_date:
                full_assignments.append(chosen_by_emp_date[(emp.id, d)])
            elif d in abs_dates:
                full_assignments.append(
                    AssignmentDTO(
                        employee_id=emp.id,
                        work_date=d,
                        status=abs_dates[d],  # type: ignore[arg-type]
                        locked=bool(locks_map.get((emp.id, d))),
                    )
                )
            elif (emp.id, d) in rest_rules or emp.contract_type == "TC":
                full_assignments.append(
                    AssignmentDTO(
                        employee_id=emp.id,
                        work_date=d,
                        status="REST",
                        locked=bool(locks_map.get((emp.id, d))),
                    )
                )
            else:
                full_assignments.append(
                    AssignmentDTO(
                        employee_id=emp.id,
                        work_date=d,
                        status="NOT_SCHEDULED",
                        locked=bool(locks_map.get((emp.id, d))),
                    )
                )

    task_assigns: list[TaskAssignmentDTO] = []
    task_dur = {t.id: t.duration_minutes for t in snapshot.tasks}
    for (eid, d, tid, s_min), yv in y.items():
        if solver.value(yv) == 1:
            task_assigns.append(
                TaskAssignmentDTO(
                    employee_id=eid,
                    work_date=d,
                    task_id=tid,
                    start_minute=s_min,
                    end_minute=s_min + task_dur[tid],
                )
            )

    validation = validate_schedule(snapshot, full_assignments, task_assigns)
    metrics = {
        "ortools_version": ortools_ver,
        "input_hash": input_hash,
        "seed": random_seed,
        "workers": num_workers,
        "wall_time_ms": wall_ms,
        "objective_value": solver.objective_value,
        "best_objective_bound": solver.best_objective_bound,
        "validation_valid": validation.valid,
    }
    if not validation.valid:
        return SolverRunResult(
            status="MODEL_INVALID",
            assignments=[],
            task_assignments=[],
            validation=validation,
            diagnostics=list(validation.errors),
            metrics=metrics,
        )

    return SolverRunResult(
        status=status_name,
        assignments=full_assignments,
        task_assignments=task_assigns,
        validation=validation,
        diagnostics=[],
        metrics=metrics,
    )
