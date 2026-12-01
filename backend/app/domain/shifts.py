from dataclasses import dataclass
from typing import Literal

ShiftClassification = Literal["day", "mixed", "night"]


@dataclass(frozen=True)
class BreakSegment:
    """Segmento de pausa dentro de un turno, en minutos desde el inicio del día."""

    start_minute: int
    end_minute: int
    paid: bool = False
    counts_for_coverage: bool = False


@dataclass(frozen=True)
class ShiftPolicyConfig:
    """Configuración de jornada laboral usada para clasificar y validar turnos."""

    day_start: int = 360
    night_start: int = 1200
    night_threshold_minutes: int = 210
    day_limit_minutes: int = 480
    mixed_limit_minutes: int = 450
    night_limit_minutes: int = 420
    minimum_rest_between_minutes: int = 480

    @classmethod
    def from_dict(cls, raw: dict | None) -> "ShiftPolicyConfig":
        if not raw:
            return cls()
        limits = raw.get("limits", {})
        return cls(
            day_start=int(raw.get("day_start", 360)),
            night_start=int(raw.get("night_start", 1200)),
            night_threshold_minutes=int(raw.get("night_threshold_minutes", 210)),
            day_limit_minutes=int(limits.get("day", 480)),
            mixed_limit_minutes=int(limits.get("mixed", 450)),
            night_limit_minutes=int(limits.get("night", 420)),
            minimum_rest_between_minutes=int(raw.get("minimum_rest_between_minutes", 480)),
        )


@dataclass(frozen=True)
class ShiftEvaluation:
    """Resultado determinista de evaluar un turno contra una política."""

    gross_minutes: int
    unpaid_break_minutes: int
    computed_minutes: int
    day_minutes: int
    night_minutes: int
    classification: ShiftClassification
    max_allowed_minutes: int
    is_valid: bool
    errors: tuple[str, ...]


def parse_break_segments(raw_breaks: list[dict] | None) -> list[BreakSegment]:
    if not raw_breaks:
        return []
    segments: list[BreakSegment] = []
    for item in raw_breaks:
        segments.append(
            BreakSegment(
                start_minute=int(item["start_minute"]),
                end_minute=int(item["end_minute"]),
                paid=bool(item.get("paid", False)),
                counts_for_coverage=bool(item.get("counts_for_coverage", False)),
            )
        )
    return sorted(segments, key=lambda s: (s.start_minute, s.end_minute))


def validate_break_segments(
    start_minute: int,
    end_minute: int,
    breaks: list[BreakSegment],
) -> list[str]:
    """Valida que las pausas estén contenidas en el turno y no se traslapen."""
    errors: list[str] = []
    ordered = sorted(breaks, key=lambda b: (b.start_minute, b.end_minute))
    prev_end: int | None = None
    for br in ordered:
        if br.end_minute <= br.start_minute:
            errors.append("Cada pausa debe tener fin mayor que inicio.")
        if br.start_minute < start_minute or br.end_minute > end_minute:
            errors.append("Las pausas deben estar dentro del horario del turno.")
        if prev_end is not None and br.start_minute < prev_end:
            errors.append("Las pausas del turno no pueden traslaparse entre sí.")
        prev_end = max(prev_end, br.end_minute) if prev_end is not None else br.end_minute
    return errors


def _subtract_intervals(
    base_start: int,
    base_end: int,
    excluded: list[tuple[int, int]],
) -> list[tuple[int, int]]:
    if not excluded:
        return [(base_start, base_end)]
    result: list[tuple[int, int]] = []
    cursor = base_start
    for ex_start, ex_end in sorted(excluded):
        if ex_end <= cursor:
            continue
        if ex_start >= base_end:
            break
        if ex_start > cursor:
            result.append((cursor, min(ex_start, base_end)))
        cursor = max(cursor, ex_end)
        if cursor >= base_end:
            break
    if cursor < base_end:
        result.append((cursor, base_end))
    return result


def _overlap(a_start: int, a_end: int, b_start: int, b_end: int) -> int:
    return max(0, min(a_end, b_end) - max(a_start, b_start))


def _day_period_minutes(
    intervals: list[tuple[int, int]],
    day_start: int,
    night_start: int,
) -> int:
    """Calcula minutos en periodo diurno considerando posibles cruces hasta 2880."""
    total = 0
    day_windows = [
        (day_start, night_start),
        (1440 + day_start, 1440 + night_start),
    ]
    for s, e in intervals:
        for w_s, w_e in day_windows:
            total += _overlap(s, e, w_s, w_e)
    return total


def evaluate_shift(
    start_minute: int,
    end_minute: int,
    breaks: list[BreakSegment] | None = None,
    policy: ShiftPolicyConfig | None = None,
) -> ShiftEvaluation:
    """Evalúa duración computable, clasificación y cumplimiento de política."""
    cfg = policy or ShiftPolicyConfig()
    break_list = breaks or []
    errors: list[str] = []

    if start_minute < 0 or start_minute >= 1440:
        errors.append("El inicio del turno debe estar entre 00:00 y 23:59.")
    if end_minute <= start_minute:
        errors.append("El fin del turno debe ser posterior al inicio.")
    if end_minute > 2880:
        errors.append("El fin del turno no puede exceder las 48 horas desde el inicio del día.")

    errors.extend(validate_break_segments(start_minute, end_minute, break_list))

    if errors and end_minute <= start_minute:
        return ShiftEvaluation(
            gross_minutes=0,
            unpaid_break_minutes=0,
            computed_minutes=0,
            day_minutes=0,
            night_minutes=0,
            classification="day",
            max_allowed_minutes=cfg.day_limit_minutes,
            is_valid=False,
            errors=tuple(errors),
        )

    gross_minutes = end_minute - start_minute
    unpaid_intervals = [(b.start_minute, b.end_minute) for b in break_list if not b.paid]
    unpaid_break_minutes = sum(e - s for s, e in unpaid_intervals)
    working_intervals = _subtract_intervals(start_minute, end_minute, unpaid_intervals)
    computed_minutes = sum(e - s for s, e in working_intervals)

    day_minutes = _day_period_minutes(working_intervals, cfg.day_start, cfg.night_start)
    night_minutes = computed_minutes - day_minutes

    if night_minutes == 0:
        classification: ShiftClassification = "day"
        max_allowed = cfg.day_limit_minutes
    elif day_minutes == 0 or night_minutes >= cfg.night_threshold_minutes:
        classification = "night"
        max_allowed = cfg.night_limit_minutes
    else:
        classification = "mixed"
        max_allowed = cfg.mixed_limit_minutes

    if computed_minutes <= 0:
        errors.append("La duración computable del turno debe ser mayor a cero.")
    if computed_minutes > max_allowed:
        errors.append(
            f"La jornada {classification} de {computed_minutes} min excede "
            f"el límite de {max_allowed} min."
        )

    return ShiftEvaluation(
        gross_minutes=gross_minutes,
        unpaid_break_minutes=unpaid_break_minutes,
        computed_minutes=computed_minutes,
        day_minutes=day_minutes,
        night_minutes=night_minutes,
        classification=classification,
        max_allowed_minutes=max_allowed,
        is_valid=len(errors) == 0,
        errors=tuple(errors),
    )
