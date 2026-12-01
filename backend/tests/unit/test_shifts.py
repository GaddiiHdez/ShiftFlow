from app.domain.shifts import BreakSegment, ShiftPolicyConfig, evaluate_shift


def test_t01_shift_durations_and_classification() -> None:
    """T01 (con ADR-001): 16:00-23:00 tiene 180 min nocturnos (< 210), es mixto 420 min."""
    policy = ShiftPolicyConfig()
    cases = [
        (480, 960, 480, "day", True),  # 08:00-16:00
        (780, 1230, 450, "mixed", True),  # 13:00-20:30
        (930, 1380, 450, "mixed", True),  # 15:30-23:00
        (960, 1380, 420, "mixed", True),  # 16:00-23:00 (180m nocturnos < 210m)
        (1020, 1440, 420, "night", True),  # 17:00-00:00 (240m nocturnos >= 210m)
    ]
    for start, end, expected_mins, expected_cls, expected_valid in cases:
        ev = evaluate_shift(start, end, policy=policy)
        assert ev.computed_minutes == expected_mins
        assert ev.classification == expected_cls
        assert ev.is_valid is expected_valid


def test_t02_night_shift_exceeding_420_is_rejected() -> None:
    """T02: 16:00-23:30 tiene 210 min nocturnos -> nocturna 450 min -> inválida."""
    ev = evaluate_shift(960, 1410, policy=ShiftPolicyConfig())
    assert ev.classification == "night"
    assert ev.computed_minutes == 450
    assert ev.is_valid is False
    assert any("420" in err for err in ev.errors)


def test_t16_midnight_end_positive_duration() -> None:
    """T16: turno que termina a las 00:00 (1440) tiene duración positiva."""
    ev = evaluate_shift(1020, 1440)
    assert ev.computed_minutes == 420
    assert ev.day_minutes == 180
    assert ev.night_minutes == 240
    assert ev.is_valid is True


def test_t17_breaks_unpaid_vs_paid() -> None:
    """T17: pausa no pagada resta minutos computables; pausa pagada no resta."""
    unpaid = [BreakSegment(start_minute=720, end_minute=750, paid=False, counts_for_coverage=False)]
    ev_unpaid = evaluate_shift(480, 990, breaks=unpaid)
    assert ev_unpaid.gross_minutes == 510
    assert ev_unpaid.unpaid_break_minutes == 30
    assert ev_unpaid.computed_minutes == 480
    assert ev_unpaid.is_valid is True

    paid = [BreakSegment(start_minute=720, end_minute=750, paid=True, counts_for_coverage=False)]
    ev_paid = evaluate_shift(480, 960, breaks=paid)
    assert ev_paid.computed_minutes == 480
    assert ev_paid.is_valid is True

    overlapping = [
        BreakSegment(start_minute=700, end_minute=740, paid=False),
        BreakSegment(start_minute=730, end_minute=760, paid=False),
    ]
    ev_bad = evaluate_shift(480, 960, breaks=overlapping)
    assert ev_bad.is_valid is False
