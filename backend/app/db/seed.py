import json
from datetime import date
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import (
    Absence,
    Area,
    Availability,
    Branch,
    ConstraintRule,
    Contract,
    CoverageRequirement,
    Employee,
    EmployeeArea,
    EmployeeSkill,
    Membership,
    Organization,
    Policy,
    Position,
    ShiftTemplate,
    Skill,
    TaskDefinition,
    User,
)
from app.db.session import SessionLocal
from app.security.passwords import hash_password

AREA_NAMES = {
    "PROM": "Promotoría",
    "GEN": "Operación General",
    "QUALITY": "Calidad",
    "MGR": "Gerencia",
    "CLEAN": "Limpieza",
}

POSITION_NAMES = {
    "PROM": "Promotor",
    "GEN": "Colaborador General",
    "QUALITY": "Inspector de Calidad",
    "MGR": "Gerente de Turno",
    "CLEAN": "Auxiliar de Limpieza",
}

SKILL_NAMES = {
    "dough": "Elaboración de masa",
}

DEV_DEFAULT_PASSWORD = "ShiftFlowDemo123!"


def _resolve_demo_fixture_path() -> Path:
    candidates = [
        Path("/app/fixtures/demo.json"),
        Path(__file__).resolve().parents[3] / "fixtures" / "demo.json",
    ]
    for path in candidates:
        if path.exists():
            return path
    raise FileNotFoundError("No se encontró fixtures/demo.json para ejecutar el seed.")


def _format_minute(minute: int) -> str:
    h, m = divmod(minute, 60)
    return f"{h:02d}:{m:02d}"


def _upsert_user(db: Session, *, email: str, display_name: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(
            email=email,
            display_name=display_name,
            password_hash=hash_password(password),
            active=True,
        )
        db.add(user)
        db.flush()
    return user


def _ensure_membership(
    db: Session,
    *,
    user_id,
    organization_id,
    branch_id,
    role: str,
) -> None:
    existing = db.scalar(
        select(Membership).where(
            Membership.user_id == user_id,
            Membership.organization_id == organization_id,
            Membership.branch_id == branch_id if branch_id else Membership.branch_id.is_(None),
        )
    )
    if existing is None:
        db.add(
            Membership(
                user_id=user_id,
                organization_id=organization_id,
                branch_id=branch_id,
                role=role,
            )
        )


def run_seed(db: Session) -> dict[str, str]:
    """Carga datos sintéticos iniciales de forma idempotente (bloqueado en producción)."""
    settings = get_settings()
    if settings.app_env.lower() == "production":
        raise RuntimeError("El seed de demostración no puede ejecutarse en APP_ENV=production.")

    fixture = json.loads(_resolve_demo_fixture_path().read_text(encoding="utf-8"))

    org = db.scalar(select(Organization).where(Organization.name == "Organización Demo ShiftFlow"))
    if org is None:
        org = Organization(name="Organización Demo ShiftFlow")
        db.add(org)
        db.flush()

    branch_data = fixture["branch"]
    demo_branch = db.scalar(
        select(Branch).where(
            Branch.organization_id == org.id,
            Branch.name == branch_data["name"],
        )
    )
    if demo_branch is None:
        demo_branch = Branch(
            organization_id=org.id,
            name=branch_data["name"],
            timezone=branch_data.get("timezone", "America/Mazatlan"),
            locale="es-MX",
            active=True,
        )
        db.add(demo_branch)
        db.flush()

    norte_branch = db.scalar(
        select(Branch).where(
            Branch.organization_id == org.id,
            Branch.name == "Sucursal Norte",
        )
    )
    if norte_branch is None:
        norte_branch = Branch(
            organization_id=org.id,
            name="Sucursal Norte",
            timezone="America/Mazatlan",
            locale="es-MX",
            active=True,
        )
        db.add(norte_branch)
        db.flush()

    # Políticas iniciales
    for br in (demo_branch, norte_branch):
        policy = db.scalar(select(Policy).where(Policy.branch_id == br.id, Policy.version == 1))
        if policy is None:
            db.add(
                Policy(
                    branch_id=br.id,
                    version=1,
                    effective_from=date.fromisoformat(branch_data.get("week_start", "2026-11-30")),
                    config=fixture["policy"],
                    review_required=bool(fixture["policy"].get("review_required", True)),
                )
            )

    # Áreas y puestos en Sucursal Demo
    areas_by_code: dict[str, Area] = {}
    positions_by_area: dict[str, Position] = {}
    for code, label in AREA_NAMES.items():
        area = db.scalar(select(Area).where(Area.branch_id == demo_branch.id, Area.code == code))
        if area is None:
            area = Area(branch_id=demo_branch.id, code=code, name=label, active=True)
            db.add(area)
            db.flush()
        areas_by_code[code] = area

        pos_code = f"POS-{code}"
        pos = db.scalar(
            select(Position).where(Position.branch_id == demo_branch.id, Position.code == pos_code)
        )
        if pos is None:
            pos = Position(
                branch_id=demo_branch.id,
                area_id=area.id,
                code=pos_code,
                name=POSITION_NAMES[code],
                active=True,
            )
            db.add(pos)
            db.flush()
        positions_by_area[code] = pos

    # Área base en Sucursal Norte para pruebas multi-sucursal
    norte_area = db.scalar(
        select(Area).where(Area.branch_id == norte_branch.id, Area.code == "GEN")
    )
    if norte_area is None:
        norte_area = Area(
            branch_id=norte_branch.id, code="GEN", name="Operación General", active=True
        )
        db.add(norte_area)
        db.flush()
    norte_pos = db.scalar(
        select(Position).where(Position.branch_id == norte_branch.id, Position.code == "POS-GEN")
    )
    if norte_pos is None:
        norte_pos = Position(
            branch_id=norte_branch.id,
            area_id=norte_area.id,
            code="POS-GEN",
            name="Colaborador General",
            active=True,
        )
        db.add(norte_pos)
        db.flush()

    # Habilidades
    skills_by_code: dict[str, Skill] = {}
    for code, label in SKILL_NAMES.items():
        skill = db.scalar(
            select(Skill).where(Skill.branch_id == demo_branch.id, Skill.code == code)
        )
        if skill is None:
            skill = Skill(branch_id=demo_branch.id, code=code, name=label, active=True)
            db.add(skill)
            db.flush()
        skills_by_code[code] = skill

    # Empleados sintéticos de demo.json
    for emp_data in fixture["employees"]:
        code = emp_data["id"]
        emp = db.scalar(
            select(Employee).where(
                Employee.branch_id == demo_branch.id,
                Employee.employee_code == code,
            )
        )
        if emp is None:
            primary_area_code = emp_data["area"]
            emp = Employee(
                branch_id=demo_branch.id,
                employee_code=code,
                display_name=emp_data["display_name"],
                position_id=positions_by_area[primary_area_code].id,
                active=True,
            )
            db.add(emp)
            db.flush()

            workdays = int(emp_data["contract_workdays"])
            contract_type = "TC" if workdays >= 5 else "TP"
            db.add(
                Contract(
                    employee_id=emp.id,
                    contract_type=contract_type,
                    weekly_minutes=int(emp_data["contract_minutes"]),
                    workdays=workdays,
                    rest_days=max(0, 7 - workdays),
                    active=True,
                )
            )
            for skill_code in emp_data.get("skills", []):
                if skill_code in skills_by_code:
                    db.add(
                        EmployeeSkill(employee_id=emp.id, skill_id=skills_by_code[skill_code].id)
                    )
            for area_code in emp_data.get("eligible_areas", [primary_area_code]):
                if area_code in areas_by_code:
                    db.add(EmployeeArea(employee_id=emp.id, area_id=areas_by_code[area_code].id))
            for wd in emp_data.get("allowed_weekdays", []):
                db.add(
                    Availability(
                        employee_id=emp.id,
                        weekday=int(wd),
                        start_minute=0,
                        end_minute=1440,
                        available=True,
                    )
                )

    # Plantillas de turno
    for st_data in fixture["shift_templates"]:
        st_code = st_data["id"]
        existing_st = db.scalar(
            select(ShiftTemplate).where(
                ShiftTemplate.branch_id == demo_branch.id,
                ShiftTemplate.code == st_code,
            )
        )
        if existing_st is None:
            start_m = int(st_data["start_minute"])
            end_m = int(st_data["end_minute"])
            db.add(
                ShiftTemplate(
                    branch_id=demo_branch.id,
                    code=st_code,
                    name=f"Turno {_format_minute(start_m)} - {_format_minute(end_m)}",
                    start_minute=start_m,
                    end_minute=end_m,
                    break_segments=st_data.get("break_segments", []),
                    approved=bool(st_data.get("approved_for_demo", True)),
                    active=True,
                )
            )

    # Cobertura, reglas, ausencias y tareas de Sucursal Demo
    demo_emps_by_code = {
        e.employee_code: e
        for e in db.scalars(select(Employee).where(Employee.branch_id == demo_branch.id)).all()
    }
    if (
        db.scalar(
            select(CoverageRequirement.id).where(CoverageRequirement.branch_id == demo_branch.id)
        )
        is None
    ):
        for cov in fixture["coverage"]:
            area_obj = areas_by_code[cov["area"]]
            db.add(
                CoverageRequirement(
                    branch_id=demo_branch.id,
                    area_id=area_obj.id,
                    weekday=int(cov["weekday"]),
                    start_minute=int(cov["start_minute"]),
                    end_minute=int(cov["end_minute"]),
                    minimum=int(cov["minimum"]),
                    desired=int(cov["desired"]),
                )
            )

    week_start_date = date.fromisoformat(branch_data.get("week_start", "2026-11-30"))
    if (
        db.scalar(select(ConstraintRule.id).where(ConstraintRule.branch_id == demo_branch.id))
        is None
        and db.scalar(select(Absence.id).where(Absence.branch_id == demo_branch.id)) is None
    ):
        from datetime import timedelta

        for rule in fixture["rules"]:
            emp_uuids = [str(demo_emps_by_code[eid].id) for eid in rule["employee_ids"]]
            rtype = rule["type"]
            params = dict(rule.get("parameters", {}))
            if rtype == "absence":
                for emp_code in rule["employee_ids"]:
                    emp_obj = demo_emps_by_code[emp_code]
                    wds = sorted(int(w) for w in params.get("weekdays", []))
                    if not wds:
                        continue
                    d_from = week_start_date + timedelta(days=wds[0])
                    d_to = week_start_date + timedelta(days=wds[-1])
                    db.add(
                        Absence(
                            branch_id=demo_branch.id,
                            employee_id=emp_obj.id,
                            date_from=d_from,
                            date_to=d_to,
                            kind=str(params.get("kind", "approved_absence")),
                            approved=True,
                            target_adjustment_minutes=2760 if len(wds) >= 5 else 0,
                            justified_minutes=len(wds) * 460,
                        )
                    )
            else:
                scope = "pair" if rtype == "incompatible_pair" else "employee"
                db.add(
                    ConstraintRule(
                        branch_id=demo_branch.id,
                        rule_type=rtype,
                        scope=scope,
                        parameters={"employee_ids": emp_uuids, **params},
                        priority=rule.get("priority", "hard"),
                        weight=int(rule.get("weight", 10)),
                        enabled=True,
                    )
                )

    for task_data in fixture.get("tasks", []):
        if (
            db.scalar(
                select(TaskDefinition).where(
                    TaskDefinition.branch_id == demo_branch.id,
                    TaskDefinition.code == task_data["id"],
                )
            )
            is None
        ):
            skill_obj = skills_by_code.get(task_data.get("skill", ""))
            db.add(
                TaskDefinition(
                    branch_id=demo_branch.id,
                    code=task_data["id"],
                    name=task_data["name"],
                    area_id=areas_by_code[task_data["area"]].id,
                    skill_id=skill_obj.id if skill_obj else None,
                    exclusive=bool(task_data.get("exclusive", True)),
                    duration_minutes=int(task_data["duration_minutes"]),
                    required_count=int(task_data.get("required_count_per_day", 1)),
                    window_start=int(task_data["window_start"]),
                    window_end=int(task_data["window_end"]),
                    required_shift_start=task_data.get("required_shift_start"),
                    rotation_priority=str(task_data.get("rotation_priority", "soft")),
                    active=True,
                )
            )

    # Escenario factible completo en Sucursal Norte (7 TC, turnos 08-16/13-20:30/16-23, DOUGH)
    norte_skill = db.scalar(
        select(Skill).where(Skill.branch_id == norte_branch.id, Skill.code == "dough")
    )
    if norte_skill is None:
        norte_skill = Skill(
            branch_id=norte_branch.id,
            code="dough",
            name="Elaboración de masa",
            active=True,
        )
        db.add(norte_skill)
        db.flush()

    norte_shifts = [
        ("T480-960", 480, 960),
        ("T780-1230", 780, 1230),
        ("T960-1380", 960, 1380),
    ]
    for scode, smin, emin in norte_shifts:
        if (
            db.scalar(
                select(ShiftTemplate).where(
                    ShiftTemplate.branch_id == norte_branch.id,
                    ShiftTemplate.code == scode,
                )
            )
            is None
        ):
            db.add(
                ShiftTemplate(
                    branch_id=norte_branch.id,
                    code=scode,
                    name=f"Turno {_format_minute(smin)} - {_format_minute(emin)}",
                    start_minute=smin,
                    end_minute=emin,
                    break_segments=[],
                    approved=True,
                    active=True,
                )
            )

    for idx in range(7):
        ecode = f"N0{idx + 1}"
        n_emp = db.scalar(
            select(Employee).where(
                Employee.branch_id == norte_branch.id,
                Employee.employee_code == ecode,
            )
        )
        if n_emp is None:
            n_emp = Employee(
                branch_id=norte_branch.id,
                employee_code=ecode,
                display_name=ecode,
                position_id=norte_pos.id,
                active=True,
            )
            db.add(n_emp)
            db.flush()
            db.add(
                Contract(
                    employee_id=n_emp.id,
                    contract_type="TC",
                    weekly_minutes=2760,
                    workdays=6,
                    rest_days=1,
                    active=True,
                )
            )
            db.add(EmployeeSkill(employee_id=n_emp.id, skill_id=norte_skill.id))
            db.add(EmployeeArea(employee_id=n_emp.id, area_id=norte_area.id))
            for wd in range(7):
                db.add(
                    Availability(
                        employee_id=n_emp.id,
                        weekday=wd,
                        start_minute=0,
                        end_minute=1440,
                        available=True,
                    )
                )
            db.add(
                ConstraintRule(
                    branch_id=norte_branch.id,
                    rule_type="rest_day",
                    scope="employee",
                    parameters={"employee_ids": [str(n_emp.id)], "weekday": idx},
                    priority="hard",
                    weight=10,
                    enabled=True,
                )
            )

    if (
        db.scalar(
            select(CoverageRequirement.id).where(CoverageRequirement.branch_id == norte_branch.id)
        )
        is None
    ):
        for wd in range(7):
            db.add(
                CoverageRequirement(
                    branch_id=norte_branch.id,
                    area_id=norte_area.id,
                    weekday=wd,
                    start_minute=480,
                    end_minute=1380,
                    minimum=1,
                    desired=1,
                )
            )

    if (
        db.scalar(
            select(TaskDefinition).where(
                TaskDefinition.branch_id == norte_branch.id,
                TaskDefinition.code == "DOUGH",
            )
        )
        is None
    ):
        db.add(
            TaskDefinition(
                branch_id=norte_branch.id,
                code="DOUGH",
                name="Masa",
                area_id=norte_area.id,
                skill_id=norte_skill.id,
                exclusive=True,
                duration_minutes=30,
                required_count=1,
                window_start=480,
                window_end=600,
                required_shift_start=480,
                rotation_priority="soft",
                active=True,
            )
        )

    # Usuarios locales de desarrollo
    admin_user = _upsert_user(
        db,
        email="admin@shiftflow.local",
        display_name="Administrador Demo",
        password=DEV_DEFAULT_PASSWORD,
    )
    manager_user = _upsert_user(
        db,
        email="gerente@shiftflow.local",
        display_name="Gerente Demo",
        password=DEV_DEFAULT_PASSWORD,
    )
    reader_user = _upsert_user(
        db,
        email="lector@shiftflow.local",
        display_name="Lector Demo",
        password=DEV_DEFAULT_PASSWORD,
    )

    _ensure_membership(
        db, user_id=admin_user.id, organization_id=org.id, branch_id=None, role="admin"
    )
    _ensure_membership(
        db,
        user_id=manager_user.id,
        organization_id=org.id,
        branch_id=demo_branch.id,
        role="manager",
    )
    _ensure_membership(
        db,
        user_id=reader_user.id,
        organization_id=org.id,
        branch_id=demo_branch.id,
        role="reader",
    )

    db.commit()
    return {
        "organization_id": str(org.id),
        "demo_branch_id": str(demo_branch.id),
        "norte_branch_id": str(norte_branch.id),
    }


def main() -> None:
    db = SessionLocal()
    try:
        result = run_seed(db)
        print("Seed ejecutado correctamente:", result)
    finally:
        db.close()


if __name__ == "__main__":
    main()
