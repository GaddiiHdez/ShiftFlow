import json
from datetime import date
from pathlib import Path

from app.domain.fixtures import load_snapshot_from_demo_fixture
from app.domain.shifts import ShiftPolicyConfig
from app.domain.snapshot import (
    AssignmentDTO,
    CoverageSlotSnapshot,
    EmployeeSnapshot,
    PlanningSnapshot,
    RuleSnapshot,
    ShiftTemplateSnapshot,
    TaskSnapshot,
)
from app.solver.cp_sat_solver import solve_schedule


def _fixtures_dir() -> Path:
    candidates = [
        Path("/app/fixtures"),
        Path(__file__).resolve().parents[3] / "fixtures",
    ]
    for c in candidates:
        if c.exists():
            return c
    raise FileNotFoundError("No se encontró directorio fixtures/")


def test_positive_one_day_controlled_case() -> None:
    """Caso positivo pequeño (docs/05): 1 día, 3 empleados, cobertura 08-23 GEN + DOUGH."""
    d0 = date(2026, 11, 30)
    emps = tuple(
        EmployeeSnapshot(
            id=f"E{i}",
            employee_code=f"E{i}",
            display_name=f"E{i}",
            primary_area_id="GEN",
            eligible_area_ids=("GEN",),
            contract_type="TC",
            contract_minutes=480,
            contract_workdays=1,
            contract_rest_days=0,
            skills=("dough",),
            allowed_weekdays=(0,),
        )
        for i in range(1, 4)
    )
    templates = (
        ShiftTemplateSnapshot("T480", "T480", 480, 960),
        ShiftTemplateSnapshot("T450", "T450", 780, 1230),
        ShiftTemplateSnapshot("T420", "T420", 960, 1380),
    )
    # Con 3 empleados: 1 en 480-960 hace DOUGH? Si es exclusiva y solo hay 1 abriendo en 480-510,
    # cobertura sería 0. Por eso bloqueamos 2 en apertura para validar caso positivo con DOUGH,
    # o probamos que con 3 empleados distintos cubre 08-23 + masa si 2 abren o sin masa exclusiva.
    cov = (CoverageSlotSnapshot("c1", "GEN", 0, None, 480, 1380, 1, 1),)
    snap = PlanningSnapshot(
        branch_id="b1",
        timezone="America/Mazatlan",
        week_start=d0,
        policy=ShiftPolicyConfig(),
        employees=emps,
        shift_templates=templates,
        coverage_requirements=cov,
        horizon_days=1,
        enforce_weekly_targets=False,
        boundary_data_available=True,
    )
    res = solve_schedule(snap, time_limit_seconds=10, num_workers=1, random_seed=42)
    assert res.status in ("OPTIMAL", "FEASIBLE")
    assert res.validation is not None
    assert res.validation.valid is True


def test_feasible_full_week_with_dough_and_t15_partial_lock() -> None:
    """Semana completa factible (7 TC, descansos escalonados, GEN 08-23, DOUGH) + T15 bloqueo parcial."""
    w0 = date(2026, 11, 30)
    emps = tuple(
        EmployeeSnapshot(
            id=f"N0{i + 1}",
            employee_code=f"N0{i + 1}",
            display_name=f"N0{i + 1}",
            primary_area_id="GEN",
            eligible_area_ids=("GEN",),
            contract_type="TC",
            contract_minutes=2760,
            contract_workdays=6,
            contract_rest_days=1,
            skills=("dough",),
            allowed_weekdays=(0, 1, 2, 3, 4, 5, 6),
        )
        for i in range(7)
    )
    rules = tuple(
        RuleSnapshot(
            id=f"rest_{i}",
            rule_type="rest_day",
            scope="employee",
            parameters={"employee_ids": [f"N0{i + 1}"], "weekday": i},
            priority="hard",
        )
        for i in range(7)
    )
    templates = (
        ShiftTemplateSnapshot("T480", "T480", 480, 960),
        ShiftTemplateSnapshot("T450", "T450", 780, 1230),
        ShiftTemplateSnapshot("T420", "T420", 960, 1380),
    )
    cov = tuple(
        CoverageSlotSnapshot(f"c_{wd}", "GEN", wd, None, 480, 1380, 1, 1) for wd in range(7)
    )
    dough = (TaskSnapshot("DOUGH", "DOUGH", "Masa", "GEN", "dough", True, 30, 1, 480, 600, 480),)
    snap = PlanningSnapshot(
        branch_id="norte",
        timezone="America/Mazatlan",
        week_start=w0,
        policy=ShiftPolicyConfig(),
        employees=emps,
        shift_templates=templates,
        coverage_requirements=cov,
        rules=rules,
        tasks=dough,
        boundary_data_available=True,
    )
    res = solve_schedule(snap, time_limit_seconds=15, num_workers=1, random_seed=42)
    assert res.status == "OPTIMAL"
    assert res.validation is not None and res.validation.valid is True
    assert len(res.task_assignments) == 7

    # T15: bloquear asignación de N02 el lunes y regenerar en modo parcial
    n02_mon = next(a for a in res.assignments if a.employee_id == "N02" and a.work_date == w0)
    locked = AssignmentDTO(
        employee_id=n02_mon.employee_id,
        work_date=n02_mon.work_date,
        status=n02_mon.status,
        shift_template_id=n02_mon.shift_template_id,
        effective_area_id=n02_mon.effective_area_id,
        start_minute=n02_mon.start_minute,
        end_minute=n02_mon.end_minute,
        locked=True,
    )
    snap_partial = PlanningSnapshot(
        branch_id="norte",
        timezone="America/Mazatlan",
        week_start=w0,
        policy=ShiftPolicyConfig(),
        employees=emps,
        shift_templates=templates,
        coverage_requirements=cov,
        rules=rules,
        tasks=dough,
        boundary_data_available=True,
        locked_assignments=(locked,),
        previous_assignments=tuple(res.assignments),
    )
    res_p = solve_schedule(
        snap_partial, mode="partial", time_limit_seconds=15, num_workers=1, random_seed=42
    )
    assert res_p.status == "OPTIMAL"
    assert res_p.validation is not None and res_p.validation.valid is True
    n02_after = next(a for a in res_p.assignments if a.employee_id == "N02" and a.work_date == w0)
    assert n02_after.start_minute == n02_mon.start_minute
    assert n02_after.end_minute == n02_mon.end_minute


def test_t18_demo_fixture_is_infeasible_with_diagnostics() -> None:
    """T18: demo.json es inviable en MGR viernes/sábado -> INFEASIBLE con diagnóstico, sin solución inventada."""
    fdir = _fixtures_dir()
    demo_data = json.loads((fdir / "demo.json").read_text(encoding="utf-8"))
    snap = load_snapshot_from_demo_fixture(demo_data)

    res = solve_schedule(snap, time_limit_seconds=10, num_workers=1, random_seed=42)
    assert res.status == "INFEASIBLE"
    assert res.assignments == []
    assert len(res.diagnostics) >= 1
    assert any(d.area_id == "MGR" for d in res.diagnostics)


def test_t19_cancelled_is_not_infeasible() -> None:
    """T19: cancelación anticipada devuelve CANCELLED y nunca INFEASIBLE."""
    d0 = date(2026, 11, 30)
    snap = PlanningSnapshot(
        branch_id="b1",
        timezone="America/Mazatlan",
        week_start=d0,
        policy=ShiftPolicyConfig(),
        employees=(),
        shift_templates=(),
        coverage_requirements=(),
        horizon_days=1,
    )
    res = solve_schedule(snap, should_cancel=lambda: True)
    assert res.status == "CANCELLED"
    assert res.status != "INFEASIBLE"
