"""An invented ward: a clean roster, and the same roster with planted mistakes."""

from dataclasses import replace
from datetime import date, time, timedelta

from roster import Roster, Shift

SHIFTS = (
    Shift("S", time(7), time(14), 6),  # sáng
    Shift("C", time(14), time(21), 6),  # chiều
    Shift("Đ", time(21), time(7), 6),  # đêm
)
CYCLE = ("S", "S", "C", "C", "Đ", "Đ", None, None)
DAYS = tuple(date(2027, 1, 4) + timedelta(days=i) for i in range(14))
NURSES = tuple(f"Nurse {i:02}" for i in range(1, 25))


def clean_roster() -> Roster:
    """Each nurse rotates through CYCLE, so every shift has exactly six nurses."""
    assigned = {
        (nurse, day): (CYCLE[(i + d) % len(CYCLE)],)
        for i, nurse in enumerate(NURSES)
        for d, day in enumerate(DAYS)
        if CYCLE[(i + d) % len(CYCLE)]
    }
    return Roster(NURSES, DAYS, SHIFTS, assigned, frozenset(), min_rest_hours=11)


def planted_roster() -> Roster:
    clean = clean_roster()
    assigned = dict(clean.assigned)
    assigned["Nurse 03", DAYS[0]] = ("S", "C")  # double booking
    assigned["Nurse 04", DAYS[3]] = ("S",)  # morning straight after a night
    del assigned["Nurse 03", DAYS[10]]  # leaves a night shift one short
    leave = frozenset({("Nurse 01", DAYS[8])})  # still rostered that morning
    return replace(clean, assigned=assigned, leave=leave)
