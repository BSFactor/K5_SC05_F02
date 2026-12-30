"""Changes to a roster: cover for an absent nurse, and building a whole roster.

The screen calls these. Keep the signatures stable.
"""

from dataclasses import dataclass, replace
from datetime import date

from roster import Roster, Violation, check, coverage


@dataclass(frozen=True)
class Move:
    nurse: str
    before: str | None  # shift code held that day, None for a day off
    after: str


@dataclass(frozen=True)
class CoverPlan:
    away: str
    day: date
    moves: tuple[Move, ...]  # empty when the shift stays staffed without the away nurse


def apply_plan(roster: Roster, plan: CoverPlan) -> Roster:
    """Return the roster with the plan carried out. The input is not changed.

    The away nurse is added to leave for that day and loses that day's shifts.
    Each move sets that nurse's shifts on that day to (move.after,).
    Raise ValueError if a nurse in a move does not currently hold move.before that day.
    """
    away = (plan.away, plan.day)
    assigned = roster.assigned.copy()
    for move in plan.moves:
        key = (move.nurse, plan.day)
        held = roster.assigned.get(key, ())
        matches = not held if move.before is None else move.before in held
        if not matches:
            raise ValueError(f"Lịch trực của {move.nurse} ngày {plan.day:%d/%m/%Y} đã thay đổi.")
        assigned[key] = (move.after,)
    assigned.pop(away, None)
    return replace(roster, assigned=assigned, leave=roster.leave | {away})


def new_violations(before: Roster, after: Roster) -> list[Violation]:
    """Problems that `after` has and `before` does not. Empty means the change is safe to offer.

    Two violations are the same problem when kind, day, nurse and shift match. A problem
    still counts as new when it got worse: fewer nurses on a short-staffed shift, or less rest.
    """
    def key(v: Violation):
        return v.kind, v.day, v.nurse, v.shift

    previous = {key(v): v for v in check(before)}
    problems = check(after)
    if not previous or not problems:
        return problems

    old_counts, new_counts = coverage(before), coverage(after)
    added = []
    for problem in problems:
        old = previous.get(key(problem))
        if old is None:
            added.append(problem)
        elif problem.kind == "short_rest" and problem.rest_hours < old.rest_hours:
            added.append(problem)
        elif problem.kind == "understaffed":
            shift = (problem.shift, problem.day)
            if new_counts[shift] < old_counts[shift]:
                added.append(problem)
    return added


def suggest_cover(roster: Roster, away: str, day: date) -> list[CoverPlan]:
    """Ways to cover `away` on `day`, best first, each adding no new problem. Not built: needs a spec.

    The screen calls this after adding (away, day) to roster.leave.
    """
    raise NotImplementedError


def generate(roster: Roster) -> Roster:
    """A roster filled from nurses, days, shifts, leave and the rest rule. Not built: needs a spec."""
    raise NotImplementedError
