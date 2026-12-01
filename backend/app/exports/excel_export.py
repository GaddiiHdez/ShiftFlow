from datetime import date, timedelta
from io import BytesIO
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from app.domain.intervals import format_interval
from app.domain.snapshot import PlanningSnapshot, ValidationResult

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
WEEKDAY_NAMES = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]
STATUS_LABELS = {
    "WORK": "Trabajo",
    "REST": "Descanso",
    "APPROVED_ABSENCE": "Ausencia",
    "SPECIAL_LEAVE": "Permiso esp.",
    "LEAVE": "Permiso",
    "NOT_SCHEDULED": "Sin turno",
}


def sanitize_excel_text(value: str | None) -> str:
    """Neutraliza inyección de fórmulas en celdas de texto (T24)."""
    if value is None:
        return ""
    text = str(value)
    if text.startswith(FORMULA_PREFIXES):
        return f"'{text}"
    return text


def export_schedule_to_xlsx(
    *,
    branch_name: str,
    week_start: date,
    version: int,
    status: str,
    snapshot: PlanningSnapshot,
    assignments_by_emp_date: dict[tuple[str, date], dict[str, Any]],
    areas_by_id: dict[str, str],
    tasks_by_emp_date: dict[tuple[str, date], list[dict[str, Any]]],
    validation: ValidationResult,
) -> bytes:
    """Genera un archivo .xlsx seguro con hojas Horario, Cobertura, Actividades y Validación."""
    wb = Workbook()

    header_fill = PatternFill(start_color="4F46E5", end_color="4F46E5", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    bold_font = Font(bold=True)

    # 1. Hoja Horario
    ws_sched = wb.active
    assert ws_sched is not None
    ws_sched.title = "Horario"

    status_badge = "PUBLICADO" if status == "published" else "BORRADOR"
    ws_sched["A1"] = sanitize_excel_text(f"ShiftFlow — {branch_name}")
    ws_sched["A1"].font = Font(size=14, bold=True)
    ws_sched["A2"] = sanitize_excel_text(
        f"Semana del {week_start.isoformat()} · Versión {version} · Estado: {status_badge}"
    )

    dates = [week_start + timedelta(days=i) for i in range(7)]
    headers = (
        ["Código", "Colaborador", "Área base"]
        + [f"{WEEKDAY_NAMES[d.weekday()]} {d.strftime('%d/%m')}" for d in dates]
        + ["Objetivo (min)", "Programado (min)", "Diferencia (min)"]
    )
    row_idx = 4
    for col_idx, title in enumerate(headers, start=1):
        cell = ws_sched.cell(row=row_idx, column=col_idx, value=sanitize_excel_text(title))
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    emp_metrics = validation.metrics.get("employees", {})
    first_data_row = 5
    for emp in snapshot.employees:
        row_idx += 1
        ws_sched.cell(row=row_idx, column=1, value=sanitize_excel_text(emp.employee_code))
        ws_sched.cell(row=row_idx, column=2, value=sanitize_excel_text(emp.display_name))
        ws_sched.cell(
            row=row_idx,
            column=3,
            value=sanitize_excel_text(areas_by_id.get(emp.primary_area_id, emp.primary_area_id)),
        )
        for d_idx, d in enumerate(dates):
            cell_val = "Sin turno"
            a = assignments_by_emp_date.get((emp.id, d))
            if a:
                if (
                    a["status"] == "WORK"
                    and a["start_minute"] is not None
                    and a["end_minute"] is not None
                ):
                    area_lbl = areas_by_id.get(a.get("effective_area_id") or "", "")
                    interval_txt = format_interval(a["start_minute"], a["end_minute"])
                    t_list = tasks_by_emp_date.get((emp.id, d), [])
                    task_txt = f" [{', '.join(t['name'] for t in t_list)}]" if t_list else ""
                    lock_txt = " [Fijo]" if a.get("locked") else ""
                    cell_val = f"{interval_txt} ({area_lbl}){task_txt}{lock_txt}"
                else:
                    cell_val = STATUS_LABELS.get(a["status"], a["status"])
            ws_sched.cell(row=row_idx, column=4 + d_idx, value=sanitize_excel_text(cell_val))

        m = emp_metrics.get(emp.id, {})
        target_m = int(m.get("effective_target_minutes", emp.contract_minutes))
        worked_m = int(m.get("worked_minutes", 0))
        ws_sched.cell(row=row_idx, column=11, value=target_m)
        ws_sched.cell(row=row_idx, column=12, value=worked_m)
        ws_sched.cell(row=row_idx, column=13, value=f"=L{row_idx}-K{row_idx}")

    last_data_row = row_idx
    if last_data_row >= first_data_row:
        total_row = last_data_row + 1
        ws_sched.cell(row=total_row, column=1, value="TOTAL").font = bold_font
        ws_sched.cell(
            row=total_row, column=11, value=f"=SUM(K{first_data_row}:K{last_data_row})"
        ).font = bold_font
        ws_sched.cell(
            row=total_row, column=12, value=f"=SUM(L{first_data_row}:L{last_data_row})"
        ).font = bold_font
        ws_sched.cell(
            row=total_row, column=13, value=f"=SUM(M{first_data_row}:M{last_data_row})"
        ).font = bold_font

    # 2. Hoja Cobertura
    ws_cov = wb.create_sheet("Cobertura")
    cov_headers = ["Fecha", "Área", "Inicio", "Fin", "Presentes", "Mínimo", "Deseado", "Estado"]
    for col_idx, title in enumerate(cov_headers, start=1):
        cell = ws_cov.cell(row=1, column=col_idx, value=sanitize_excel_text(title))
        cell.fill = header_fill
        cell.font = header_font

    for idx, seg in enumerate(validation.metrics.get("coverage_segments", []), start=2):
        area_lbl = areas_by_id.get(seg["area_id"], seg["area_id"])
        status_seg = "Déficit" if seg["present"] < seg["minimum"] else "OK"
        ws_cov.cell(row=idx, column=1, value=sanitize_excel_text(seg["date"]))
        ws_cov.cell(row=idx, column=2, value=sanitize_excel_text(area_lbl))
        ws_cov.cell(
            row=idx,
            column=3,
            value=sanitize_excel_text(
                format_interval(seg["start_minute"], seg["end_minute"]).split("-")[0]
            ),
        )
        ws_cov.cell(
            row=idx,
            column=4,
            value=sanitize_excel_text(
                format_interval(seg["start_minute"], seg["end_minute"]).split("-")[1]
            ),
        )
        ws_cov.cell(row=idx, column=5, value=int(seg["present"]))
        ws_cov.cell(row=idx, column=6, value=int(seg["minimum"]))
        ws_cov.cell(row=idx, column=7, value=int(seg["desired"]))
        ws_cov.cell(row=idx, column=8, value=sanitize_excel_text(status_seg))

    # 3. Hoja Actividades
    ws_tasks = wb.create_sheet("Actividades")
    task_headers = ["Fecha", "Colaborador", "Actividad", "Horario"]
    for col_idx, title in enumerate(task_headers, start=1):
        cell = ws_tasks.cell(row=1, column=col_idx, value=sanitize_excel_text(title))
        cell.fill = header_fill
        cell.font = header_font

    emp_name_map = {e.id: f"{e.employee_code} - {e.display_name}" for e in snapshot.employees}
    t_row = 2
    for (eid, d), items in sorted(
        tasks_by_emp_date.items(), key=lambda item: (item[0][1], item[0][0])
    ):
        for item in items:
            ws_tasks.cell(row=t_row, column=1, value=sanitize_excel_text(d.isoformat()))
            ws_tasks.cell(
                row=t_row, column=2, value=sanitize_excel_text(emp_name_map.get(eid, eid))
            )
            ws_tasks.cell(row=t_row, column=3, value=sanitize_excel_text(item["name"]))
            ws_tasks.cell(
                row=t_row,
                column=4,
                value=sanitize_excel_text(
                    format_interval(item["start_minute"], item["end_minute"])
                ),
            )
            t_row += 1

    # 4. Hoja Validación
    ws_val = wb.create_sheet("Validación")
    val_headers = ["Severidad", "Código", "Fecha", "Mensaje"]
    for col_idx, title in enumerate(val_headers, start=1):
        cell = ws_val.cell(row=1, column=col_idx, value=sanitize_excel_text(title))
        cell.fill = header_fill
        cell.font = header_font

    v_row = 2
    for diag in [*validation.errors, *validation.warnings]:
        ws_val.cell(row=v_row, column=1, value=sanitize_excel_text(diag.severity.upper()))
        ws_val.cell(row=v_row, column=2, value=sanitize_excel_text(diag.code))
        ws_val.cell(
            row=v_row,
            column=3,
            value=sanitize_excel_text(diag.work_date.isoformat() if diag.work_date else ""),
        )
        ws_val.cell(row=v_row, column=4, value=sanitize_excel_text(diag.message))
        v_row += 1

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
