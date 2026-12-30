from dataclasses import replace
from datetime import time
from io import BytesIO

import pytest
from openpyxl import load_workbook
from roster import Shift, check, coverage
from sample import DAYS, clean_roster, planted_roster
from workbook import RosterError, read_workbook, write_workbook

PLANTED = {
    ("double_booking", DAYS[0], "ĐD 03", None),
    ("short_rest", DAYS[3], "ĐD 04", "S"),
    ("on_leave", DAYS[8], "ĐD 01", None),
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


def test_workbook_uses_vietnamese_sheet_names_and_labels():
    book = load_workbook(BytesIO(write_workbook(clean_roster())))
    assert book.sheetnames == ["Lịch trực", "Ca trực", "Nghỉ phép", "Quy định"]
    assert book["Lịch trực"]["A1"].value == "Điều dưỡng"
    assert [cell.value for cell in book["Ca trực"][1]] == ["Mã ca", "Bắt đầu", "Kết thúc", "Số người cần"]
    assert [cell.value for cell in book["Nghỉ phép"][1]] == ["Điều dưỡng", "Ngày"]
    assert [cell.value for cell in book["Quy định"][1]] == ["Thiết lập", "Giá trị"]
    assert book["Quy định"]["A2"].value == "Số giờ nghỉ tối thiểu"


def test_english_sheet_names_are_rejected():
    book = load_workbook(BytesIO(write_workbook(clean_roster())))
    book["Lịch trực"].title = "Roster"
    buffer = BytesIO()
    book.save(buffer)
    buffer.seek(0)
    with pytest.raises(RosterError, match="Thiếu trang tính 'Lịch trực'"):
        read_workbook(buffer)


def test_rest_limit_is_the_boundary():
    # Morning 07-14 after evening 14-21 gives exactly 10 hours.
    roster = replace(clean_roster(), assigned={("ĐD 01", DAYS[0]): ("C",), ("ĐD 01", DAYS[1]): ("S",)})
    rest = lambda hours: [v for v in check(replace(roster, min_rest_hours=hours)) if v.kind == "short_rest"]
    assert rest(10) == []
    assert len(rest(11)) == 1


def test_rest_counts_from_a_long_shift_that_started_first():
    long_duty = Shift("T", time(7), time(7), 0)
    base = clean_roster()
    roster = replace(
        base,
        shifts=(*base.shifts, long_duty),
        assigned={("ĐD 01", DAYS[0]): ("T", "C"), ("ĐD 01", DAYS[1]): ("S",)},
    )
    assert ("short_rest", DAYS[1], "ĐD 01", "S") in keys(roster)


def test_a_sick_call_leaves_the_shift_short():
    roster = replace(clean_roster(), leave=frozenset({("ĐD 01", DAYS[0])}))
    assert coverage(roster)["S", DAYS[0]] == 5
    assert keys(roster) == [("on_leave", DAYS[0], "ĐD 01", None), ("understaffed", DAYS[0], None, "S")]


def test_a_nurse_listed_twice_is_a_double_booking():
    # Row 26 repeats Nurse 01, who already works the first morning.
    book = load_workbook(edited("Lịch trực", "A26", "ĐD 01"))
    book["Lịch trực"]["B26"] = "C"
    buffer = BytesIO()
    book.save(buffer)
    buffer.seek(0)
    assert ("double_booking", DAYS[0], "ĐD 01", None) in keys(read_workbook(buffer))


@pytest.mark.parametrize(
    "sheet, cell, value, message",
    [
        ("Lịch trực", "C2", "X", "Lịch trực!C2: Không tìm thấy mã ca 'X' trong trang tính 'Ca trực'"),
        ("Lịch trực", "B1", "soon", "Lịch trực!B1: 'soon' không phải là ngày hợp lệ"),
        ("Lịch trực", "B1", "04/01/2025", "Lịch trực!B1 và O1: Hai ngày cách nhau từ 365 ngày trở lên"),
        ("Ca trực", "D2", 2.5, "Ca trực!D2: '2.5' không hợp lệ. Hãy nhập số nguyên"),
        ("Ca trực", "B2", "7am", "Ca trực!B2: '7am' không phải là giờ hợp lệ"),
        ("Nghỉ phép", "A2", "Nobody", "Nghỉ phép!A2: Không tìm thấy 'Nobody' trong trang tính 'Lịch trực'"),
        ("Quy định", "A2", "Minimum rest hours", "Quy định!A2: Hãy thêm dòng 'Số giờ nghỉ tối thiểu'"),
        ("Quy định", "B2", "many", "Quy định!B2: 'many' không hợp lệ. Hãy nhập số"),
    ],
)
def test_bad_input_names_the_cell(sheet, cell, value, message):
    with pytest.raises(RosterError, match=message):
        read_workbook(edited(sheet, cell, value))


def test_a_file_that_is_not_a_workbook_is_refused():
    with pytest.raises(RosterError, match="Không thể mở tệp này"):
        read_workbook(BytesIO(b"not a workbook"))
