from dataclasses import replace

import pytest

from planning import CoverPlan, Move, apply_plan, new_violations
from roster import check
from sample import DAYS, clean_roster, planted_roster


def test_apply_plan_replaces_shifts_and_preserves_the_original():
    roster = planted_roster()
    plan = CoverPlan("ĐD 03", DAYS[0], (Move("ĐD 01", "S", "C"), Move("ĐD 07", None, "S")))

    updated = apply_plan(roster, plan)

    assert roster == planted_roster()
    expected = roster.assigned.copy()
    del expected["ĐD 03", DAYS[0]]
    expected["ĐD 01", DAYS[0]] = ("C",)
    expected["ĐD 07", DAYS[0]] = ("S",)
    assert updated == replace(roster, assigned=expected, leave=roster.leave | {("ĐD 03", DAYS[0])})


@pytest.mark.parametrize("nurse, before", [("ĐD 02", "C"), ("ĐD 02", None), ("ĐD 07", "S")])
def test_apply_plan_rejects_a_stale_move(nurse, before):
    roster = clean_roster()
    with pytest.raises(ValueError):
        apply_plan(roster, CoverPlan("ĐD 01", DAYS[0], (Move(nurse, before, "Đ"),)))
    assert roster == clean_roster()


def test_cover_after_a_night_shift_adds_a_rest_problem():
    roster = clean_roster()
    updated = apply_plan(roster, CoverPlan("ĐD 01", DAYS[1], (Move("ĐD 06", None, "S"),)))
    problem, = new_violations(roster, updated)
    assert (problem.kind, problem.day, problem.nurse, problem.shift) == ("short_rest", DAYS[1], "ĐD 06", "S")


def test_less_rest_worsens_an_existing_problem():
    base = clean_roster()
    shifts = tuple(replace(shift, required=0) for shift in base.shifts)
    morning = ("ĐD 01", DAYS[1])
    previous = ("ĐD 01", DAYS[0])
    evening = replace(base, shifts=shifts, assigned={previous: ("C",), morning: ("S",)})
    night = replace(evening, assigned={previous: ("Đ",), morning: ("S",)})

    problem, = new_violations(evening, night)
    assert problem.kind == "short_rest" and problem.rest_hours == 0
    assert new_violations(night, evening) == []


def test_only_worsening_a_shortage_counts_as_new():
    one_short = apply_plan(clean_roster(), CoverPlan("ĐD 01", DAYS[0], ()))
    two_short = apply_plan(one_short, CoverPlan("ĐD 02", DAYS[0], ()))

    assert new_violations(two_short, one_short) == []
    assert new_violations(one_short, one_short) == []
    shortage, = new_violations(one_short, two_short)
    assert shortage.kind == "understaffed"
    assert [shortage] == check(two_short)
