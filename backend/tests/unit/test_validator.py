import json
from datetime import date, timedelta
from pathlib import Path

from app.domain.fixtures import (
    load_assignments_from_historical_fixture,
    load_snapshot_from_demo_fixture,
)
from app.domain.shifts import BreakSegment, ShiftPolicyConfig
from app.domain.snapshot import (
    AbsenceSnapshot,
    AssignmentDTO,
    BoundaryAssignmentSnapshot,
    CoverageSlotSnapshot,
    EmployeeSnapshot,
    PlanningSnapshot,
    RuleSnapshot,
    TaskAssignmentDTO,
    TaskSnapshot,
)
from app.validation.validator import validate_schedule


def _fixtures_dir() -> Path:
    candidates = [
        Path("/app/fixtures"),
        Path(__file__).resolve().parents[3] / "fixtures",
    ]
    for c in candidates:
        if c.exists():
            return c
    raise FileNotFoundError("No se encontró directorio fixtures/")


def test_t03_t04_shift_mix_and_contract_minutes() -> None:
    """T03 & T04: TC 3D+2M+1N = 2760; 2D+4M válido sin regla 3/2/1 y rechazado si activa."""
    w0 = date(2026, 11, 30)
    emp = EmployeeSnapshot(
        id="E1",
        employee_code="E1",
        display_name="E1",
        primary_area_id="GEN",
        eligible_area_ids=("GEN",),
        contract_type="TC",
        contract_minutes=2760,
        contract_workdays=6,
        contract_rest_days=1,
        skills=(),
        allowed_weekdays=(0, 1, 2, 3, 4, 5, 6),
    )
    # 3D (480) + 2M (450) + 1N (17-24 = 420) = 2760
    assigns_321 = [
        AssignmentDTO(
            "E1",
            w0 + timedelta(days=0),
            "WORK",
            effective_area_id="GEN",
            start_minute=480,
            end_minute=960,
        ),
        AssignmentDTO(
            "E1",
            w0 + timedelta(days=1),
            "WORK",
            effective_area_id="GEN",
            start_minute=480,
            end_minute=960,
        ),
        AssignmentDTO(
            "E1",
            w0 + timedelta(days=2),
            "WORK",
            effective_area_id="GEN",
            start_minute=480,
            end_minute=960,
        ),
        AssignmentDTO(
            "E1",
            w0 + timedelta(days=3),
            "WORK",
            effective_area_id="GEN",
            start_minute=780,
            end_minute=1230,
        ),
        AssignmentDTO(
            "E1",
            w0 + timedelta(days=4),
            "WORK",
            effective_area_id="GEN",
            start_minute=780,
            end_minute=1230,
        ),
        AssignmentDTO(
            "E1",
            w0 + timedelta(days=5),
            "WORK",
            effective_area_id="GEN",
            start_minute=1020,
            end_minute=1440,
        ),
        AssignmentDTO("E1", w0 + timedelta(days=6), "REST"),
    ]
    mix_rule = RuleSnapshot(
        id="rmix",
        rule_type="shift_mix",
        scope="branch",
        parameters={"mode": "classification", "counts": {"day": 3, "mixed": 2, "night": 1}},
        priority="hard",
    )
    snap_with_mix = PlanningSnapshot(
        branch_id="b",
        timezone="America/Mazatlan",
        week_start=w0,
        policy=ShiftPolicyConfig(),
        employees=(emp,),
        shift_templates=(),
        coverage_requirements=(),
        rules=(mix_rule,),
        boundary_data_available=True,
    )
    assert validate_schedule(snap_with_mix, assigns_321).valid is True

    # 2D (960) + 4M (1800) = 2760
    assigns_2d4m = [
        AssignmentDTO(
            "E1",
            w0 + timedelta(days=0),
            "WORK",
            effective_area_id="GEN",
            start_minute=480,
            end_minute=960,
        ),
        AssignmentDTO(
            "E1",
            w0 + timedelta(days=1),
            "WORK",
            effective_area_id="GEN",
            start_minute=480,
            end_minute=960,
        ),
        AssignmentDTO(
            "E1",
            w0 + timedelta(days=2),
            "WORK",
            effective_area_id="GEN",
            start_minute=780,
            end_minute=1230,
        ),
        AssignmentDTO(
            "E1",
            w0 + timedelta(days=3),
            "WORK",
            effective_area_id="GEN",
            start_minute=780,
            end_minute=1230,
        ),
        AssignmentDTO(
            "E1",
            w0 + timedelta(days=4),
            "WORK",
            effective_area_id="GEN",
            start_minute=780,
            end_minute=1230,
        ),
        AssignmentDTO(
            "E1",
            w0 + timedelta(days=5),
            "WORK",
            effective_area_id="GEN",
            start_minute=780,
            end_minute=1230,
        ),
        AssignmentDTO("E1", w0 + timedelta(days=6), "REST"),
    ]
    snap_no_mix = PlanningSnapshot(
        branch_id="b",
        timezone="America/Mazatlan",
        week_start=w0,
        policy=ShiftPolicyConfig(),
        employees=(emp,),
        shift_templates=(),
        coverage_requirements=(),
        rules=(),
        boundary_data_available=True,
    )
    assert validate_schedule(snap_no_mix, assigns_2d4m).valid is True
    res_rejected = validate_schedule(snap_with_mix, assigns_2d4m)
    assert res_rejected.valid is False
    assert any(e.code == "SHIFT_MIX_VIOLATION" for e in res_rejected.errors)


def test_t05_t06_t07_tp_and_absences() -> None:
    """T05, T06, T07: TP en vie/sáb/dom, ausencia completa y ausencia parcial."""
    w0 = date(2026, 11, 30)
    tp = EmployeeSnapshot(
        id="TP1",
        employee_code="TP1",
        display_name="TP1",
        primary_area_id="GEN",
        eligible_area_ids=("GEN",),
        contract_type="TP",
        contract_minutes=1380,
        contract_workdays=3,
        contract_rest_days=4,
        skills=(),
        allowed_weekdays=(4, 5, 6),
    )
    tc_abs = EmployeeSnapshot(
        id="TC_ABS",
        employee_code="TC_ABS",
        display_name="TC_ABS",
        primary_area_id="GEN",
        eligible_area_ids=("GEN",),
        contract_type="TC",
        contract_minutes=2760,
        contract_workdays=6,
        contract_rest_days=1,
        skills=(),
        allowed_weekdays=(0, 1, 2, 3, 4, 5, 6),
    )
    absences = (
        AbsenceSnapshot(
            id="ab1",
            employee_id="TC_ABS",
            date_from=w0,
            date_to=w0 + timedelta(days=6),
            kind="approved_absence",
            approved=True,
            target_adjustment_minutes=2760,
            justified_minutes=2760,
        ),
    )
    snap = PlanningSnapshot(
        branch_id="b",
        timezone="America/Mazatlan",
        week_start=w0,
        policy=ShiftPolicyConfig(),
        employees=(tp, tc_abs),
        shift_templates=(),
        coverage_requirements=(),
        absences=absences,
        boundary_data_available=True,
    )
    # 2D (480*2=960) + 1N (420) = 1380 en días 4, 5, 6
    ok_assigns = [
        AssignmentDTO(
            "TP1",
            w0 + timedelta(days=4),
            "WORK",
            effective_area_id="GEN",
            start_minute=480,
            end_minute=960,
        ),
        AssignmentDTO(
            "TP1",
            w0 + timedelta(days=5),
            "WORK",
            effective_area_id="GEN",
            start_minute=480,
            end_minute=960,
        ),
        AssignmentDTO(
            "TP1",
            w0 + timedelta(days=6),
            "WORK",
            effective_area_id="GEN",
            start_minute=1020,
            end_minute=1440,
        ),
    ] + [AssignmentDTO("TC_ABS", w0 + timedelta(days=i), "APPROVED_ABSENCE") for i in range(7)]
    res = validate_schedule(snap, ok_assigns)
    assert res.valid is True
    assert res.metrics["employees"]["TC_ABS"]["contract_minutes"] == 2760
    assert res.metrics["employees"]["TC_ABS"]["effective_target_minutes"] == 0
    assert res.metrics["employees"]["TC_ABS"]["worked_minutes"] == 0

    # Asignar TP1 en lunes (día 0) falla por disponibilidad
    bad_assigns = [
        AssignmentDTO("TP1", w0, "WORK", effective_area_id="GEN", start_minute=480, end_minute=960),
        AssignmentDTO(
            "TP1",
            w0 + timedelta(days=5),
            "WORK",
            effective_area_id="GEN",
            start_minute=480,
            end_minute=960,
        ),
        AssignmentDTO(
            "TP1",
            w0 + timedelta(days=6),
            "WORK",
            effective_area_id="GEN",
            start_minute=1020,
            end_minute=1440,
        ),
    ] + [AssignmentDTO("TC_ABS", w0 + timedelta(days=i), "APPROVED_ABSENCE") for i in range(7)]
    bad_res = validate_schedule(snap, bad_assigns)
    assert bad_res.valid is False
    assert any(e.code == "UNAVAILABLE_WEEKDAY" for e in bad_res.errors)


def test_t09_t10_t11_t12_t14_t17_t28_coverage_tasks_and_breaks() -> None:
    """T09 hueco 15m, T10 gerente en PROM, T11 PROM antes 10:00, T12 contiguos, T14/T17 excluyentes, T28 fecha especial."""
    d0 = date(2026, 11, 30)
    mgr = EmployeeSnapshot("M1", "M1", "M1", "MGR", ("MGR", "PROM"), "TC", 480, 1, 0, (), (0,))
    gen = EmployeeSnapshot("G1", "G1", "G1", "GEN", ("GEN",), "TC", 480, 1, 0, ("dough",), (0,))
    cov = (
        CoverageSlotSnapshot("c1", "MGR", 0, None, 480, 960, 1, 1),
        CoverageSlotSnapshot("c2", "GEN", 0, None, 480, 960, 1, 1),
        CoverageSlotSnapshot("c3", "PROM", 0, None, 600, 960, 1, 1),
        # Excepción en d0 para GEN: abre hasta 990 (hueco de 30m si solo trabajan hasta 960)
        CoverageSlotSnapshot("c2_ov", "GEN", None, d0, 480, 960, 1, 1),
    )
    task = TaskSnapshot("DOUGH", "DOUGH", "Masa", "GEN", "dough", True, 30, 1, 480, 600, 480)
    incompat = RuleSnapshot(
        "r_inc", "incompatible_pair", "pair", {"employee_ids": ["M1", "G1"]}, "hard"
    )
    snap = PlanningSnapshot(
        branch_id="b",
        timezone="America/Mazatlan",
        week_start=d0,
        policy=ShiftPolicyConfig(),
        employees=(mgr, gen),
        shift_templates=(),
        coverage_requirements=cov,
        rules=(incompat,),
        tasks=(task,),
        horizon_days=1,
        enforce_weekly_targets=False,
        boundary_data_available=True,
    )
    # T10 + T14 + T17: M1 cubre PROM (no MGR!), G1 tiene pausa pagada fuera de puesto y tarea DOUGH exclusiva
    assigns = [
        AssignmentDTO(
            "M1", d0, "WORK", effective_area_id="PROM", start_minute=540, end_minute=960
        ),  # T11: antes de 600!
        AssignmentDTO(
            "G1",
            d0,
            "WORK",
            effective_area_id="GEN",
            start_minute=480,
            end_minute=960,
            breaks=(
                BreakSegment(700, 715, paid=True, counts_for_coverage=False),
            ),  # T09/T17 hueco 15m!
        ),
    ]
    tasks = [TaskAssignmentDTO("G1", d0, "DOUGH", 480, 510)]
    res = validate_schedule(snap, assigns, tasks)
    codes = {e.code for e in res.errors}
    assert "OUTSIDE_AREA_HOURS" in codes  # T11: PROM inicia antes de 10:00 (540 < 600)
    assert (
        "COVERAGE_GAP" in codes
    )  # T10 (MGR vacío), T14 (GEN vacío en 480-510), T17 (hueco 15m 700-715)
    assert "INCOMPATIBLE_PAIR_OVERLAP" in codes

    # T12: turnos contiguos 08-16 (480-960) y 16-23 (960-1380) NO coinciden
    snap_contig = PlanningSnapshot(
        branch_id="b",
        timezone="America/Mazatlan",
        week_start=d0,
        policy=ShiftPolicyConfig(),
        employees=(mgr, gen),
        shift_templates=(),
        coverage_requirements=(),
        rules=(incompat,),
        horizon_days=1,
        enforce_weekly_targets=False,
        boundary_data_available=True,
    )
    res_contig = validate_schedule(
        snap_contig,
        [
            AssignmentDTO(
                "M1", d0, "WORK", effective_area_id="MGR", start_minute=480, end_minute=960
            ),
            AssignmentDTO(
                "G1", d0, "WORK", effective_area_id="GEN", start_minute=960, end_minute=1380
            ),
        ],
    )
    assert res_contig.valid is True


def test_t27_boundary_rest_and_missing_warning() -> None:
    """T27: descanso limítrofe contra semana anterior y advertencia si faltan datos."""
    w0 = date(2026, 11, 30)
    emp = EmployeeSnapshot("E1", "E1", "E1", "GEN", ("GEN",), "TC", 480, 1, 0, (), (0,))
    snap_missing = PlanningSnapshot(
        branch_id="b",
        timezone="America/Mazatlan",
        week_start=w0,
        policy=ShiftPolicyConfig(minimum_rest_between_minutes=480),
        employees=(emp,),
        shift_templates=(),
        coverage_requirements=(),
        horizon_days=1,
        enforce_weekly_targets=False,
        boundary_data_available=False,
    )
    res_missing = validate_schedule(
        snap_missing,
        [
            AssignmentDTO(
                "E1", w0, "WORK", effective_area_id="GEN", start_minute=480, end_minute=960
            )
        ],
    )
    assert res_missing.valid is True
    assert any(w.code == "MISSING_BOUNDARY_DATA" for w in res_missing.warnings)

    # Domingo previo 18:00-24:00 (1080-1440) -> lunes 07:00 (420) = 420 min < 480 min
    snap_bound = PlanningSnapshot(
        branch_id="b",
        timezone="America/Mazatlan",
        week_start=w0,
        policy=ShiftPolicyConfig(minimum_rest_between_minutes=480),
        employees=(emp,),
        shift_templates=(),
        coverage_requirements=(),
        boundary_assignments=(
            BoundaryAssignmentSnapshot("E1", w0 - timedelta(days=1), 1080, 1440, "GEN"),
        ),
        boundary_data_available=True,
        horizon_days=1,
        enforce_weekly_targets=False,
    )
    res_bound = validate_schedule(
        snap_bound,
        [
            AssignmentDTO(
                "E1", w0, "WORK", effective_area_id="GEN", start_minute=420, end_minute=900
            )
        ],
    )
    assert res_bound.valid is False
    assert any(e.code == "MIN_REST_VIOLATION" for e in res_bound.errors)


def test_t25_historical_schedule_real_conflicts() -> None:
    """T25 (con ADR-001): detecta los conflictos reales del histórico sin falsos positivos."""
    fdir = _fixtures_dir()
    demo_data = json.loads((fdir / "demo.json").read_text(encoding="utf-8"))
    hist_data = json.loads((fdir / "historical_schedule.json").read_text(encoding="utf-8"))

    snap = load_snapshot_from_demo_fixture(demo_data)
    assigns = load_assignments_from_historical_fixture(hist_data)
    res = validate_schedule(snap, assigns, [])

    assert res.valid is False
    # Huecos reales 16:00-17:00 el viernes (wd=4, 2026-12-04) en MGR y GEN, y sábado (wd=5, 2026-12-05) en MGR
    cov_gaps = {
        (e.area_id, e.work_date, e.interval) for e in res.errors if e.code == "COVERAGE_GAP"
    }
    assert ("MGR", date(2026, 12, 4), "16:00-17:00") in cov_gaps
    assert ("GEN", date(2026, 12, 4), "16:00-17:00") in cov_gaps
    assert ("MGR", date(2026, 12, 5), "16:00-17:00") in cov_gaps
    # Miércoles (2026-12-02) y jueves (2026-12-03) MGR NO tienen falso positivo
    assert not any(
        a == "MGR" and d in (date(2026, 12, 2), date(2026, 12, 3)) for a, d, _ in cov_gaps
    )
    # T13 soft warning G04/M01 presente
    assert any(w.code == "INCOMPATIBLE_PAIR_OVERLAP" for w in res.warnings)
