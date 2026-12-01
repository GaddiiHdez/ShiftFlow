from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.domain.shifts import BreakSegment, _subtract_intervals
from app.domain.snapshot import (
    AbsenceSnapshot,
    CoverageSlotSnapshot,
    EmployeeSnapshot,
    OperatingHourSnapshot,
    RuleSnapshot,
)


def to_utc_minutes(local_date: date, minute_of_day: int, tz_name: str) -> int:
    """Convierte (fecha local, minuto del día) a minutos enteros UTC para fronteras y DST."""
    days_offset, rem_minute = divmod(minute_of_day, 1440)
    target_date = local_date + timedelta(days=days_offset)
    hour, minute = divmod(rem_minute, 60)
    local_dt = datetime.combine(
        target_date, time(hour=hour, minute=minute), tzinfo=ZoneInfo(tz_name)
    )
    utc_dt = local_dt.astimezone(UTC)
    return int(utc_dt.timestamp() // 60)


def format_interval(start_minute: int, end_minute: int) -> str:
    def _fmt(m: int) -> str:
        d, rem = divmod(m, 1440)
        h, mins = divmod(rem, 60)
        return f"{h:02d}:{mins:02d}" + (f"+{d}d" if d > 0 else "")

    return f"{_fmt(start_minute)}-{_fmt(end_minute)}"


def rule_applies_on_date(rule: RuleSnapshot, target_date: date) -> bool:
    if not rule.enabled:
        return False
    if rule.valid_from is not None and target_date < rule.valid_from:
        return False
    if rule.valid_to is not None and target_date > rule.valid_to:
        return False
    return True


def effective_target_minutes(
    employee: EmployeeSnapshot,
    absences: tuple[AbsenceSnapshot, ...],
    horizon_dates: list[date],
) -> int:
    """Calcula objetivo efectivo semanal sin modificar el contrato original."""
    if not horizon_dates:
        return 0
    h_start, h_end = horizon_dates[0], horizon_dates[-1]
    adjustment = 0
    for ab in absences:
        if ab.employee_id != employee.id or not ab.approved:
            continue
        if ab.date_to >= h_start and ab.date_from <= h_end:
            adjustment += ab.target_adjustment_minutes
    return max(0, employee.contract_minutes - adjustment)


def absence_status_by_date(
    employee_id: str,
    absences: tuple[AbsenceSnapshot, ...],
    horizon_dates: list[date],
) -> dict[date, str]:
    result: dict[date, str] = {}
    for ab in absences:
        if ab.employee_id != employee_id or not ab.approved:
            continue
        for d in horizon_dates:
            if ab.date_from <= d <= ab.date_to:
                kind = ab.kind.upper()
                if kind == "SPECIAL_LEAVE":
                    result[d] = "SPECIAL_LEAVE"
                elif kind == "LEAVE":
                    result[d] = "LEAVE"
                else:
                    result[d] = "APPROVED_ABSENCE"
    return result


def active_coverage_for_date(
    coverage: tuple[CoverageSlotSnapshot, ...],
    target_date: date,
) -> list[CoverageSlotSnapshot]:
    """Aplica excepciones por fecha sobre patrón semanal por área."""
    by_area_specific: dict[str, list[CoverageSlotSnapshot]] = {}
    by_area_weekday: dict[str, list[CoverageSlotSnapshot]] = {}
    wd = target_date.weekday()
    for slot in coverage:
        if slot.specific_date == target_date:
            by_area_specific.setdefault(slot.area_id, []).append(slot)
        elif slot.specific_date is None and slot.weekday == wd:
            by_area_weekday.setdefault(slot.area_id, []).append(slot)

    all_areas = set(by_area_specific.keys()) | set(by_area_weekday.keys())
    selected: list[CoverageSlotSnapshot] = []
    for area_id in sorted(all_areas):
        if area_id in by_area_specific:
            selected.extend(by_area_specific[area_id])
        else:
            selected.extend(by_area_weekday.get(area_id, []))
    return selected


def active_operating_hours_for_date(
    operating_hours: tuple[OperatingHourSnapshot, ...],
    area_id: str,
    target_date: date,
) -> list[OperatingHourSnapshot]:
    """Obtiene horario operativo vigente (prioriza fecha específica y área específica)."""
    specific_area = [
        oh for oh in operating_hours if oh.specific_date == target_date and oh.area_id == area_id
    ]
    if specific_area:
        return specific_area
    specific_branch = [
        oh for oh in operating_hours if oh.specific_date == target_date and oh.area_id is None
    ]
    if specific_branch:
        return specific_branch
    wd = target_date.weekday()
    wd_area = [
        oh
        for oh in operating_hours
        if oh.specific_date is None and oh.weekday == wd and oh.area_id == area_id
    ]
    if wd_area:
        return wd_area
    return [
        oh
        for oh in operating_hours
        if oh.specific_date is None and oh.weekday == wd and oh.area_id is None
    ]


def working_coverage_intervals(
    start_minute: int,
    end_minute: int,
    breaks: tuple[BreakSegment, ...],
    exclusive_tasks: list[tuple[int, int]],
) -> list[tuple[int, int]]:
    """Devuelve intervalos en que el colaborador aporta cobertura efectiva en su área."""
    excluded: list[tuple[int, int]] = [
        (b.start_minute, b.end_minute) for b in breaks if not b.counts_for_coverage
    ]
    excluded.extend(exclusive_tasks)
    return _subtract_intervals(start_minute, end_minute, excluded)
