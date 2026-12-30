"""Read and write the roster workbook. All input checking happens here."""

import io
import re
import unicodedata
from datetime import date, datetime, time

from openpyxl import Workbook, load_workbook
from openpyxl.utils import get_column_letter

from roster import Roster, Shift

ROSTER = "Lịch trực"
SHIFTS = "Ca trực"
LEAVE = "Nghỉ phép"
RULES = "Quy định"
MIN_REST = "Số giờ nghỉ tối thiểu"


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
    raise RosterError(f"{where}: '{_text(value)}' không phải là ngày hợp lệ. Hãy nhập theo mẫu 31/12/2026.")


def _time(value, where: str) -> time:
    if isinstance(value, datetime):
        return value.time()
    if isinstance(value, time):
        return value
    try:
        return datetime.strptime(_text(value), "%H:%M").time()
    except ValueError:
        raise RosterError(f"{where}: '{_text(value)}' không phải là giờ hợp lệ. Hãy nhập theo mẫu 07:30.") from None


def _number(value, where: str, whole: bool = False) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = -1
    if not 0 <= number < 1000 or (whole and number != int(number)):
        kind = "số nguyên" if whole else "số"
        raise RosterError(f"{where}: '{_text(value)}' không hợp lệ. Hãy nhập {kind} từ 0 đến dưới 1000.")
    return int(number) if whole else number


def _sheet(book, name: str):
    if name not in book.sheetnames:
        raise RosterError(f"Thiếu trang tính '{name}'.")
    return book[name]


def _rows(book, name: str, width: int):
    """Yield (row number, values) for the non-blank rows under the header."""
    for number, row in enumerate(_sheet(book, name).iter_rows(min_row=2, values_only=True), start=2):
        values = (list(row) + [None] * width)[:width]
        if any(_text(v) for v in values):
            yield number, values


def read_workbook(source) -> Roster:
    try:
        book = load_workbook(source, data_only=True)
    except Exception as error:  # openpyxl raises many unrelated types for a bad file
        raise RosterError("Không thể mở tệp này. Hãy chọn tệp Excel có định dạng .xlsx.") from error

    shifts = {}
    for n, (code, start, end, required) in _rows(book, SHIFTS, 4):
        code = _text(code).upper()
        if not code or re.search(r"[+,/\s]", code):
            raise RosterError(f"{SHIFTS}!A{n}: Mã ca không được để trống hoặc chứa khoảng trắng, '+', ',' hay '/'.")
        if code in shifts:
            raise RosterError(f"{SHIFTS}!A{n}: Mã ca '{code}' bị trùng.")
        shifts[code] = Shift(
            code,
            _time(start, f"{SHIFTS}!B{n}"),
            _time(end, f"{SHIFTS}!C{n}"),
            _number(required, f"{SHIFTS}!D{n}", whole=True),
        )
    if not shifts:
        raise RosterError(f"{SHIFTS}!A2: Chưa có ca trực. Hãy nhập ít nhất một ca.")

    grid = list(_sheet(book, ROSTER).iter_rows(values_only=True))
    header = grid[0] if grid else ()
    columns = {}
    for index, value in enumerate(header[1:], start=1):
        letter = get_column_letter(index + 1)
        if not _text(value):
            if any(_text(row[index]) for row in grid[1:]):
                raise RosterError(f"{ROSTER}!{letter}1: Cột này có ca trực nhưng thiếu ngày.")
            continue
        day = _date(value, f"{ROSTER}!{letter}1")
        if day in columns:
            raise RosterError(f"{ROSTER}!{letter}1: Ngày {day:%d/%m/%Y} xuất hiện ở hai cột.")
        columns[day] = index
    if not columns:
        raise RosterError(f"{ROSTER}!B1: Hãy nhập ngày ở hàng 1, bắt đầu từ cột B.")
    if (max(columns) - min(columns)).days >= 365:
        first = get_column_letter(columns[min(columns)] + 1)
        last = get_column_letter(columns[max(columns)] + 1)
        raise RosterError(f"{ROSTER}!{first}1 và {last}1: Hai ngày cách nhau từ 365 ngày trở lên.")

    nurses, assigned = [], {}
    for n, row in enumerate(grid[1:], start=2):
        name = _text(row[0])
        if not name:
            if any(_text(v) for v in row[1:]):
                raise RosterError(f"{ROSTER}!A{n}: Hàng này có ca trực nhưng thiếu tên điều dưỡng.")
            continue
        if name not in nurses:
            nurses.append(name)
        for day, index in columns.items():
            codes = [c for c in re.split(r"[+,/\s]+", _text(row[index]).upper()) if c]
            for code in codes:
                if code not in shifts:
                    cell = f"{ROSTER}!{get_column_letter(index + 1)}{n}"
                    raise RosterError(f"{cell}: Không tìm thấy mã ca '{code}' trong trang tính '{SHIFTS}'.")
            if codes:
                # A nurse listed on two rows collects both, so it shows as a double booking.
                assigned[name, day] = assigned.get((name, day), ()) + tuple(codes)
    if not nurses:
        raise RosterError(f"{ROSTER}!A2: Chưa có điều dưỡng. Hãy nhập ít nhất một tên.")

    leave = set()
    for n, (name, day) in _rows(book, LEAVE, 2):
        if _text(name) not in nurses:
            raise RosterError(f"{LEAVE}!A{n}: Không tìm thấy '{_text(name)}' trong trang tính '{ROSTER}'.")
        leave.add((_text(name), _date(day, f"{LEAVE}!B{n}")))

    rules = {_text(key): (n, value) for n, (key, value) in _rows(book, RULES, 2)}
    if MIN_REST not in rules:
        raise RosterError(f"{RULES}!A2: Hãy thêm dòng '{MIN_REST}'.")
    n, value = rules[MIN_REST]

    return Roster(
        tuple(nurses),
        tuple(sorted(columns)),
        tuple(shifts.values()),
        assigned,
        frozenset(leave),
        _number(value, f"{RULES}!B{n}"),
    )


def write_workbook(roster: Roster) -> bytes:
    book = Workbook()

    grid = book.active
    grid.title = ROSTER
    grid.append(["Điều dưỡng", *roster.days])
    for nurse in roster.nurses:
        grid.append([nurse, *("+".join(roster.assigned.get((nurse, day), ())) or None for day in roster.days)])
    grid.freeze_panes = "B2"
    grid.column_dimensions["A"].width = 18
    for index in range(2, len(roster.days) + 2):
        grid.column_dimensions[get_column_letter(index)].width = 11
        grid.cell(1, index).number_format = "dd/mm/yyyy"

    shifts = book.create_sheet(SHIFTS)
    shifts.append(["Mã ca", "Bắt đầu", "Kết thúc", "Số người cần"])
    shifts.column_dimensions["D"].width = 16
    for shift in roster.shifts:
        shifts.append([shift.code, shift.start, shift.end, shift.required])

    leave = book.create_sheet(LEAVE)
    leave.append(["Điều dưỡng", "Ngày"])
    for nurse, day in sorted(roster.leave, key=lambda item: (item[1], item[0])):
        leave.append([nurse, day])
        leave.cell(leave.max_row, 2).number_format = "dd/mm/yyyy"
    leave.column_dimensions["A"].width = 18
    leave.column_dimensions["B"].width = 14

    rules = book.create_sheet(RULES)
    rules.append(["Thiết lập", "Giá trị"])
    rules.append([MIN_REST, roster.min_rest_hours])
    rules.column_dimensions["A"].width = 26

    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()
