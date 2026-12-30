from ai import explain, read_sick_message
from roster import check
from sample import DAYS, NURSES, planted_roster


def test_every_problem_has_a_vietnamese_sentence():
    roster = planted_roster()
    assert [explain(v, roster) for v in check(roster)] == [
        "ĐD 03 bị xếp trùng ca S và C",
        "ĐD 04 chỉ được nghỉ 0 giờ trước ca S, cần 11 giờ",
        "ĐD 01 đang nghỉ phép nhưng vẫn có ca S",
        "Ca S thiếu người, có 5 trên 6",
        "Ca Đ thiếu người, có 5 trên 6",
    ]


def test_without_a_model_a_message_is_not_read():
    assert read_sick_message("ĐD 01 nghỉ ốm mai", NURSES, DAYS[0]) is None
