import csv
import io
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Area, Availability, Contract, Employee, EmployeeArea, Position
from app.db.session import get_db
from app.security.auth import BranchAccessContext, require_branch_access
from app.services.audit import record_audit

router = APIRouter(prefix="/branches/{branch_id}/imports/employees", tags=["imports"])

MAX_CSV_BYTES = 1_048_576  # 1 MB


class CsvImportRequest(BaseModel):
    csv_text: str = Field(min_length=1, max_length=MAX_CSV_BYTES)


class CsvPreviewRow(BaseModel):
    row_number: int
    employee_code: str
    display_name: str
    position_code: str
    contract_type: str
    weekly_minutes: int
    workdays: int
    valid: bool
    errors: list[str]


class CsvPreviewResponse(BaseModel):
    valid_count: int
    error_count: int
    rows: list[CsvPreviewRow]


class CsvCommitResponse(BaseModel):
    imported_count: int
    skipped_count: int


def _parse_and_validate_csv(
    db: Session, branch_id: uuid.UUID, csv_text: str
) -> tuple[list[CsvPreviewRow], dict[str, Position], set[str]]:
    if len(csv_text.encode("utf-8")) > MAX_CSV_BYTES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="El archivo CSV supera el límite de 1 MB.",
        )

    positions = {
        p.code.upper(): p
        for p in db.scalars(select(Position).where(Position.branch_id == branch_id)).all()
    }
    existing_codes = set(
        db.scalars(select(Employee.employee_code).where(Employee.branch_id == branch_id)).all()
    )

    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    required_cols = {
        "employee_code",
        "display_name",
        "position_code",
        "contract_type",
        "weekly_minutes",
        "workdays",
    }
    if not reader.fieldnames or not required_cols.issubset(set(reader.fieldnames)):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"El CSV debe incluir columnas: {', '.join(sorted(required_cols))}",
        )

    rows: list[CsvPreviewRow] = []
    seen_codes: set[str] = set()
    for idx, raw in enumerate(reader, start=2):
        errs: list[str] = []
        code = (raw.get("employee_code") or "").strip().upper()
        name = (raw.get("display_name") or "").strip()
        pos_code = (raw.get("position_code") or "").strip().upper()
        ctype = (raw.get("contract_type") or "").strip().upper()
        try:
            w_mins = int(raw.get("weekly_minutes") or 0)
            wdays = int(raw.get("workdays") or 0)
        except ValueError:
            w_mins, wdays = 0, 0
            errs.append("weekly_minutes y workdays deben ser enteros.")

        if not code:
            errs.append("Falta employee_code.")
        elif code in existing_codes or code in seen_codes:
            errs.append(f"El código {code} ya existe o está duplicado.")
        seen_codes.add(code)

        if not name:
            errs.append("Falta display_name.")
        if pos_code not in positions:
            errs.append(f"Puesto desconocido: {pos_code}.")
        if ctype not in {"TC", "TP"}:
            errs.append("contract_type debe ser TC o TP.")
        if w_mins < 0 or wdays < 0 or wdays > 7:
            errs.append("Horas o días de contrato fuera de rango.")

        rows.append(
            CsvPreviewRow(
                row_number=idx,
                employee_code=code,
                display_name=name,
                position_code=pos_code,
                contract_type=ctype,
                weekly_minutes=w_mins,
                workdays=wdays,
                valid=len(errs) == 0,
                errors=errs,
            )
        )
    return rows, positions, existing_codes


@router.post("/preview", response_model=CsvPreviewResponse)
def preview_employee_import(
    branch_id: uuid.UUID,
    payload: CsvImportRequest,
    db: Session = Depends(get_db),
    _: BranchAccessContext = Depends(require_branch_access("manager")),
) -> CsvPreviewResponse:
    rows, _, _ = _parse_and_validate_csv(db, branch_id, payload.csv_text)
    valid_count = sum(1 for r in rows if r.valid)
    return CsvPreviewResponse(
        valid_count=valid_count,
        error_count=len(rows) - valid_count,
        rows=rows,
    )


@router.post("/commit", response_model=CsvCommitResponse)
def commit_employee_import(
    branch_id: uuid.UUID,
    payload: CsvImportRequest,
    db: Session = Depends(get_db),
    ctx: BranchAccessContext = Depends(require_branch_access("manager")),
) -> CsvCommitResponse:
    rows, positions, _ = _parse_and_validate_csv(db, branch_id, payload.csv_text)
    imported = 0
    skipped = 0
    areas = {a.id: a for a in db.scalars(select(Area).where(Area.branch_id == branch_id)).all()}
    for row in rows:
        if not row.valid:
            skipped += 1
            continue
        pos = positions[row.position_code]
        emp = Employee(
            branch_id=branch_id,
            employee_code=row.employee_code,
            display_name=row.display_name,
            position_id=pos.id,
            active=True,
        )
        db.add(emp)
        db.flush()
        db.add(
            Contract(
                employee_id=emp.id,
                contract_type=row.contract_type,
                weekly_minutes=row.weekly_minutes,
                workdays=row.workdays,
                rest_days=max(0, 7 - row.workdays),
                active=True,
            )
        )
        if pos.area_id in areas:
            db.add(EmployeeArea(employee_id=emp.id, area_id=pos.area_id))
        for wd in range(7):
            db.add(
                Availability(
                    employee_id=emp.id,
                    weekday=wd,
                    start_minute=0,
                    end_minute=1440,
                    available=True,
                )
            )
        imported += 1

    record_audit(
        db,
        branch_id=branch_id,
        actor_id=ctx.user.id,
        action="employees.csv_import",
        object_type="branch",
        object_id=str(branch_id),
        safe_diff={"imported": imported, "skipped": skipped},
    )
    db.commit()
    return CsvCommitResponse(imported_count=imported, skipped_count=skipped)
