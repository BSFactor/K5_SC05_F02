"""Read and write the roster workbook. All input checking happens here."""

import io
import re
import unicodedata
from datetime import date, datetime, time

from openpyxl import Workbook, load_workbook
from openpyxl.utils import get_column_letter

from roster import Roster, Shift

MIN_REST = "Minimum rest hours"


class RosterError(ValueError):
    """A problem in the uploaded file, worded for the person who made it."""


def _text(value) -> str:
    return unicodedata.normalize("NFC", str(value)).strip() if value is not None else ""


def _date(value, where: str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    for pattern in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(_text(value), pattern).date()
        except ValueError:
            pass
    raise RosterError(f"{where}: '{_text(value)}' is not a date. Use dd/mm/yyyy.")


def _time(value, where: str) -> time:
    if isinstance(value, datetime):
        return value.time()
    if isinstance(value, time):
        return value
    try:
        return datetime.strptime(_text(value), "%H:%M").time()
    except ValueError:
        raise RosterError(f"{where}: '{_text(value)}' is not a time. Use hh:mm.") from None


def _number(value, where: str, whole: bool = False) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = -1
    if not 0 <= number < 1000 or (whole and number != int(number)):
        kind = "a whole number" if whole else "a number"
        raise RosterError(f"{where}: '{_text(value)}' is not {kind} of 0 or more.")
    return int(number) if whole else number


def _rows(book, name: str, width: int):
    """Yield (row number, values) for the non-blank rows under the header."""
    if name not in book.sheetnames:
        raise RosterError(f"The '{name}' sheet is missing.")
    for number, row in enumerate(book[name].iter_rows(min_row=2, values_only=True), start=2):
        values = (list(row) + [None] * width)[:width]
        if any(_text(v) for v in values):
            yield number, values


def read_workbook(source) -> Roster:
    try:
        book = load_workbook(source, data_only=True)
    except Exception as error:  # openpyxl raises many unrelated types for a bad file
        raise RosterError("This file could not be opened as an .xlsx workbook.") from error

    shifts = {}
    for n, (code, start, end, required) in _rows(book, "Shifts", 4):
        code = _text(code).upper()
        if not code or re.search(r"[+,/\s]", code):
            raise RosterError(f"Shifts!A{n}: a shift code cannot be empty or contain spaces, '+', ',' or '/'.")
        if code in shifts:
            raise RosterError(f"Shifts!A{n}: shift '{code}' is listed twice.")
        shifts[code] = Shift(
            code, _time(start, f"Shifts!B{n}"), _time(end, f"Shifts!C{n}"), _number(required, f"Shifts!D{n}", whole=True)
        )
    if not shifts:
        raise RosterError("The 'Shifts' sheet has no shifts.")

    if "Roster" not in book.sheetnames:
        raise RosterError("The 'Roster' sheet is missing.")
    grid = list(book["Roster"].iter_rows(values_only=True))
    header = grid[0] if grid else ()
    columns = {}
    for index, value in enumerate(header[1:], start=1):
        letter = get_column_letter(index + 1)
        if not _text(value):
            if any(_text(row[index]) for row in grid[1:]):
                raise RosterError(f"Roster!{letter}1: this column has shifts but no date.")
            continue
        day = _date(value, f"Roster!{letter}1")
        if day in columns:
            raise RosterError(f"Roster!{letter}1: {day:%d/%m/%Y} appears in two columns.")
        columns[day] = index
    if not columns:
        raise RosterError("The 'Roster' sheet needs dates in row 1, starting in column B.")
    if (max(columns) - min(columns)).days >= 365:
        raise RosterError("The 'Roster' sheet covers a year or more. Check the dates in row 1.")

    nurses, assigned = [], {}
    for n, row in enumerate(grid[1:], start=2):
        name = _text(row[0])
        if not name:
            if any(_text(v) for v in row[1:]):
                raise RosterError(f"Roster!A{n}: this row has shifts but no nurse name.")
            continue
        if name not in nurses:
            nurses.append(name)
        for day, index in columns.items():
            codes = [c for c in re.split(r"[+,/\s]+", _text(row[index]).upper()) if c]
            for code in codes:
                if code not in shifts:
                    cell = f"Roster!{get_column_letter(index + 1)}{n}"
                    raise RosterError(f"{cell}: '{code}' is not a shift code on the 'Shifts' sheet.")
            if codes:
                # A nurse listed on two rows collects both, so it shows as a double booking.
                assigned[name, day] = assigned.get((name, day), ()) + tuple(codes)
    if not nurses:
        raise RosterError("The 'Roster' sheet has no nurses.")

    leave = set()
    for n, (name, day) in _rows(book, "Leave", 2):
        if _text(name) not in nurses:
            raise RosterError(f"Leave!A{n}: '{_text(name)}' is not on the 'Roster' sheet.")
        leave.add((_text(name), _date(day, f"Leave!B{n}")))

    rules = {_text(key): (n, value) for n, (key, value) in _rows(book, "Rules", 2)}
    if MIN_REST not in rules:
        raise RosterError(f"The 'Rules' sheet needs a row named '{MIN_REST}'.")
    n, value = rules[MIN_REST]

    return Roster(
        tuple(nurses),
        tuple(sorted(columns)),
        tuple(shifts.values()),
        assigned,
        frozenset(leave),
        _number(value, f"Rules!B{n}"),
    )


def write_workbook(roster: Roster) -> bytes:
    book = Workbook()

    grid = book.active
    grid.title = "Roster"
    grid.append(["Nurse", *roster.days])
    for nurse in roster.nurses:
        grid.append([nurse, *("+".join(roster.assigned.get((nurse, day), ())) or None for day in roster.days)])
    grid.freeze_panes = "B2"
    grid.column_dimensions["A"].width = 18
    for index in range(2, len(roster.days) + 2):
        grid.column_dimensions[get_column_letter(index)].width = 11
        grid.cell(1, index).number_format = "dd/mm/yyyy"

    shifts = book.create_sheet("Shifts")
    shifts.append(["Code", "Start", "End", "Nurses needed"])
    for shift in roster.shifts:
        shifts.append([shift.code, shift.start, shift.end, shift.required])

    leave = book.create_sheet("Leave")
    leave.append(["Nurse", "Date"])
    for nurse, day in sorted(roster.leave, key=lambda item: (item[1], item[0])):
        leave.append([nurse, day])
        leave.cell(leave.max_row, 2).number_format = "dd/mm/yyyy"
    leave.column_dimensions["A"].width = 18
    leave.column_dimensions["B"].width = 14

    rules = book.create_sheet("Rules")
    rules.append(["Setting", "Value"])
    rules.append([MIN_REST, roster.min_rest_hours])
    rules.column_dimensions["A"].width = 22

    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()
