"""Roster model and clash checker. No file or screen code here."""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

KINDS = ("double_booking", "short_rest", "on_leave", "understaffed")


@dataclass(frozen=True)
class Shift:
    code: str
    start: time
    end: time  # at or before the start means it ends the next day
    required: int  # nurses needed on this shift every day

    def interval(self, day: date) -> tuple[datetime, datetime]:
        start, end = datetime.combine(day, self.start), datetime.combine(day, self.end)
        return start, end if end > start else end + timedelta(days=1)


@dataclass(frozen=True)
class Roster:
    nurses: tuple[str, ...]
    days: tuple[date, ...]  # ascending
    shifts: tuple[Shift, ...]
    assigned: dict[tuple[str, date], tuple[str, ...]]  # shift codes; no entry is a day off
    leave: frozenset[tuple[str, date]]
    min_rest_hours: float


@dataclass(frozen=True)
class Violation:
    kind: str  # one of KINDS
    day: date
    nurse: str | None
    shift: str | None
    detail: str
    rest_hours: float | None = None  # short_rest only; negative means overlap


def coverage(roster: Roster) -> dict[tuple[str, date], int]:
    """Nurses who can actually attend each (shift code, day)."""
    return {
        (shift.code, day): sum(
            shift.code in roster.assigned.get((nurse, day), ()) and (nurse, day) not in roster.leave
            for nurse in roster.nurses
        )
        for shift in roster.shifts
        for day in roster.days
    }


def check(roster: Roster) -> list[Violation]:
    found = []
    shifts = {shift.code: shift for shift in roster.shifts}

    for nurse in roster.nurses:
        busy_until = None
        for day in roster.days:
            codes = roster.assigned.get((nurse, day), ())
            if not codes:
                continue
            names = " and ".join(codes)
            if len(codes) > 1:
                found.append(Violation("double_booking", day, nurse, None, f"Booked for {names} on the same day"))
            if (nurse, day) in roster.leave:
                found.append(Violation("on_leave", day, nurse, None, f"Rostered for {names} while on leave"))

            spans = [(*shifts[code].interval(day), code) for code in codes]
            first_start, _, first_code = min(spans)
            if busy_until is not None:
                rest = (first_start - busy_until).total_seconds() / 3600
                if rest < roster.min_rest_hours:
                    detail = (
                        f"{rest:g} h rest before {first_code}, {roster.min_rest_hours:g} h needed"
                        if rest >= 0
                        else f"{first_code} starts before the previous shift ends"
                    )
                    found.append(Violation("short_rest", day, nurse, first_code, detail, rest))
            latest_end = max(end for _, end, _ in spans)
            busy_until = latest_end if busy_until is None else max(busy_until, latest_end)

    present = coverage(roster)
    for day in roster.days:
        for shift in roster.shifts:
            count = present[shift.code, day]
            if count < shift.required:
                detail = f"{count} of {shift.required} nurses on {shift.code}"
                found.append(Violation("understaffed", day, None, shift.code, detail))

    return sorted(found, key=lambda v: (v.day, KINDS.index(v.kind), v.nurse or "", v.shift or ""))
