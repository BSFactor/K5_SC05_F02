from dataclasses import replace
from datetime import time
from io import BytesIO

import pytest
from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

import sample
from roster import Shift, check, coverage
from sample import DAYS, clean_roster, planted_roster
from workbook import RosterError, read_workbook, write_workbook

PLANTED = {
    ("double_booking", DAYS[0], "Nurse 03", None),
    ("short_rest", DAYS[3], "Nurse 04", "S"),
    ("on_leave", DAYS[8], "Nurse 01", None),
    ("understaffed", DAYS[8], None, "S"),  # because Nurse 01 is away
    ("understaffed", DAYS[10], None, "Đ"),
}


def keys(roster):
    return [(v.kind, v.day, v.nurse, v.shift) for v in check(roster)]


def edited(sheet, cell, value):
    book = load_workbook(BytesIO(write_workbook(clean_roster())))
    book[sheet][cell] = value
    buffer = BytesIO()
    book.save(buffer)
    buffer.seek(0)
    return buffer


def test_clean_roster_has_no_problems():
    assert check(clean_roster()) == []


def test_every_planted_mistake_is_found_and_nothing_else():
    found = keys(planted_roster())
    assert set(found) == PLANTED and len(found) == len(PLANTED)


def test_workbook_round_trip_keeps_the_roster():
    for original in (clean_roster(), planted_roster()):
        assert read_workbook(BytesIO(write_workbook(original))) == original


def test_rest_limit_is_the_boundary():
    # Morning 07-14 after evening 14-21 gives exactly 10 hours.
    roster = replace(clean_roster(), assigned={("Nurse 01", DAYS[0]): ("C",), ("Nurse 01", DAYS[1]): ("S",)})
    rest = lambda hours: [v for v in check(replace(roster, min_rest_hours=hours)) if v.kind == "short_rest"]
    assert rest(10) == []
    assert len(rest(11)) == 1


def test_rest_counts_from_a_long_shift_that_started_first():
    long_duty = Shift("T", time(7), time(7), 0)
    base = clean_roster()
    roster = replace(
        base,
        shifts=(*base.shifts, long_duty),
        assigned={("Nurse 01", DAYS[0]): ("T", "C"), ("Nurse 01", DAYS[1]): ("S",)},
    )
    assert ("short_rest", DAYS[1], "Nurse 01", "S") in keys(roster)


def test_a_sick_call_leaves_the_shift_short():
    roster = replace(clean_roster(), leave=frozenset({("Nurse 01", DAYS[0])}))
    assert coverage(roster)["S", DAYS[0]] == 5
    assert keys(roster) == [("on_leave", DAYS[0], "Nurse 01", None), ("understaffed", DAYS[0], None, "S")]


def test_a_nurse_listed_twice_is_a_double_booking():
    # Row 26 repeats Nurse 01, who already works the first morning.
    book = load_workbook(edited("Roster", "A26", "Nurse 01"))
    book["Roster"]["B26"] = "C"
    buffer = BytesIO()
    book.save(buffer)
    buffer.seek(0)
    assert ("double_booking", DAYS[0], "Nurse 01", None) in keys(read_workbook(buffer))


@pytest.mark.parametrize(
    "sheet, cell, value, message",
    [
        ("Roster", "C2", "X", "Roster!C2: 'X' is not a shift code"),
        ("Roster", "B1", "soon", "Roster!B1: 'soon' is not a date"),
        ("Roster", "B1", "04/01/2025", "covers a year or more"),
        ("Shifts", "D2", 2.5, "Shifts!D2"),
        ("Shifts", "B2", "7am", "Shifts!B2: '7am' is not a time"),
        ("Leave", "A2", "Nobody", "Leave!A2: 'Nobody' is not on the 'Roster' sheet"),
        ("Rules", "B2", "many", "Rules!B2"),
    ],
)
def test_bad_input_names_the_cell(sheet, cell, value, message):
    with pytest.raises(RosterError, match=message):
        read_workbook(edited(sheet, cell, value))


def test_a_file_that_is_not_a_workbook_is_refused():
    with pytest.raises(RosterError, match="could not be opened"):
        read_workbook(BytesIO(b"not a workbook"))


def test_screen_shows_the_counts_and_follows_the_rest_rule():
    app = AppTest.from_file("app.py", default_timeout=30).run()
    assert not app.exception
    assert [m.value for m in app.metric] == ["1", "1", "1", "2"]
    app.number_input[0].set_value(0.0).run()
    assert [m.value for m in app.metric] == ["1", "0", "1", "2"]


def test_screen_handles_a_roster_with_no_leave(monkeypatch):
    monkeypatch.setattr(sample, "planted_roster", clean_roster)
    app = AppTest.from_file("app.py", default_timeout=30).run()
    assert not app.exception
    assert [m.value for m in app.metric] == ["0", "0", "0", "0"]
