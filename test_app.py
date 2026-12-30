import pytest
from streamlit.testing.v1 import AppTest

import ai
import planning
import sample
from planning import CoverPlan, Move
from sample import DAYS, clean_roster


def _visible_text(app: AppTest) -> str:
    parts = [el.value for el in app.markdown]
    parts += [el.value for el in app.info]
    parts += [el.value for el in app.success]
    parts += [el.value for el in app.warning]
    parts += [el.value for el in app.error]
    parts += [el.value for el in app.subheader]
    return "\n".join(parts)


def _unbuilt(*args):
    raise NotImplementedError


def _button(app: AppTest, label: str):
    return next(b for b in app.button if b.label == label)


def test_sample_shows_five_vietnamese_problems_and_follows_rest_rule():
    app = AppTest.from_file("app.py", default_timeout=30).run()
    assert not app.exception
    assert [m.value for m in app.metric] == ["1", "1", "1", "2"]
    assert "Vấn đề (5)" in _visible_text(app)
    expected_sentences = [
        "ĐD 03 bị xếp trùng ca S và C",
        "ĐD 04 chỉ được nghỉ 0 giờ trước ca S, cần 11 giờ",
        "ĐD 01 đang nghỉ phép nhưng vẫn có ca S",
        "Ca S thiếu người, có 5 trên 6",
        "Ca Đ thiếu người, có 5 trên 6",
    ]
    text = _visible_text(app)
    for sentence in expected_sentences:
        assert sentence in text

    # Changing minimum rest removes the short-rest problem.
    app.number_input[0].set_value(0.0).run()
    assert [m.value for m in app.metric] == ["1", "0", "1", "2"]
    assert "Vấn đề (4)" in _visible_text(app)
    assert "ĐD 04 chỉ được nghỉ 0 giờ trước ca S, cần 11 giờ" not in _visible_text(app)

    # Undoing restores 11 h and the 5 problems; a plain rerun must not re-apply 0.0.
    _button(app, "Hoàn tác").click().run()
    assert [m.value for m in app.metric] == ["1", "1", "1", "2"]
    assert app.number_input[0].value == 11.0
    app.run()
    assert [m.value for m in app.metric] == ["1", "1", "1", "2"]
    assert app.number_input[0].value == 11.0


def test_roster_with_no_leave_renders(monkeypatch):
    monkeypatch.setattr(sample, "planted_roster", clean_roster)
    app = AppTest.from_file("app.py", default_timeout=30).run()
    assert not app.exception
    assert [m.value for m in app.metric] == ["0", "0", "0", "0"]
    assert "Không có vấn đề nào." in _visible_text(app)


def test_unbuilt_generate_shows_message(monkeypatch):
    monkeypatch.setattr(planning, "generate", _unbuilt)
    app = AppTest.from_file("app.py", default_timeout=30).run()
    _button(app, "Tạo lịch").click().run()
    assert not app.exception
    assert "chưa được xây dựng" in _visible_text(app)


def test_sick_call_fallback_and_unbuilt_suggest_cover(monkeypatch):
    monkeypatch.setattr(planning, "suggest_cover", _unbuilt)
    monkeypatch.setattr(ai, "read_sick_message", lambda text, nurses, today: None)
    app = AppTest.from_file("app.py", default_timeout=30).run()
    _button(app, "Báo nghỉ ốm").click().run()
    assert not app.exception

    # Typing a message falls back to dropdowns when ai.read_sick_message returns None.
    app.text_input[0].set_value("ĐD 02 nghỉ ốm hôm nay").run()
    assert not app.exception
    assert "Chưa đọc được thông tin từ tin nhắn" in _visible_text(app)
    assert len(app.selectbox) == 2

    # Choose ĐD 02 on day 0 (works shift S on the sample roster).
    app.selectbox[0].select("ĐD 02").run()
    app.selectbox[1].select(DAYS[0]).run()
    _button(app, "Xác nhận nghỉ").click().run()
    assert not app.exception

    # Leave was added (new on_leave + short-staffed violations visible on screen).
    text = _visible_text(app)
    assert "Đã ghi nhận" in text
    assert "ĐD 02" in text
    assert "chưa được xây dựng" in text
    assert "ĐD 02 đang nghỉ phép nhưng vẫn có ca S" in text

    # Close dialog and undo the sick call.
    _button(app, "Đóng").click().run()
    assert not app.exception
    assert "ĐD 02 đang nghỉ phép nhưng vẫn có ca S" in _visible_text(app)
    _button(app, "Hoàn tác").click().run()
    assert "ĐD 02 đang nghỉ phép nhưng vẫn có ca S" not in _visible_text(app)
    assert [m.value for m in app.metric] == ["1", "1", "1", "2"]


def test_sick_call_parsed_message_shows_confirmation(monkeypatch):
    monkeypatch.setattr(ai, "read_sick_message", lambda text, nurses, today: ("ĐD 02", DAYS[0]))
    app = AppTest.from_file("app.py", default_timeout=30).run()
    _button(app, "Báo nghỉ ốm").click().run()
    app.text_input[0].set_value("ĐD 02 ốm 04/01").run()
    assert not app.exception
    text = _visible_text(app)
    assert "Đã đọc từ tin nhắn" in text
    assert "ĐD 02" in text
    assert "04/01/2027" in text

    _button(app, "Xác nhận nghỉ").click().run()
    assert not app.exception
    assert "ĐD 02 đang nghỉ phép nhưng vẫn có ca S" in _visible_text(app)


def test_sick_call_choose_cover_option_and_undo(monkeypatch):
    chosen = CoverPlan(
        away="ĐD 02",
        day=DAYS[0],
        moves=(
            Move(nurse="ĐD 04", before="C", after="S"),
            Move(nurse="ĐD 07", before=None, after="C"),
        ),
    )

    def fake_suggest_cover(roster, away, day):
        assert away == "ĐD 02"
        assert day == DAYS[0]
        assert (away, day) in roster.leave
        return [chosen]

    monkeypatch.setattr(planning, "suggest_cover", fake_suggest_cover)

    app = AppTest.from_file("app.py", default_timeout=30).run()
    _button(app, "Báo nghỉ ốm").click().run()
    app.selectbox[0].select("ĐD 02").run()
    app.selectbox[1].select(DAYS[0]).run()
    _button(app, "Xác nhận nghỉ").click().run()
    assert not app.exception

    text = _visible_text(app)
    assert "ĐD 04 chuyển từ ca C sang ca S" in text
    assert "ĐD 07 vào trực ca C" in text

    # Apply the plan.
    _button(app, "Chọn phương án này").click().run()
    assert not app.exception
    assert "Đã áp dụng phương án trực thay" in _visible_text(app)
    assert "ĐD 02 đang nghỉ phép nhưng vẫn có ca S" not in _visible_text(app)
    assert [m.value for m in app.metric] == ["1", "1", "1", "2"]

    # First undo reverts only the applied cover plan (leave remains).
    _button(app, "Hoàn tác").click().run()
    assert not app.exception
    assert "ĐD 02 đang nghỉ phép nhưng vẫn có ca S" in _visible_text(app)

    # Second undo reverts the leave addition back to the original 5 problems.
    _button(app, "Hoàn tác").click().run()
    assert not app.exception
    assert "ĐD 02 đang nghỉ phép nhưng vẫn có ca S" not in _visible_text(app)
    assert [m.value for m in app.metric] == ["1", "1", "1", "2"]


def test_a_plan_that_breaks_a_rule_is_not_offered(monkeypatch):
    # ĐD 06 works the night before, so a morning shift leaves them no rest.
    bad = CoverPlan(away="ĐD 01", day=DAYS[1], moves=(Move(nurse="ĐD 06", before=None, after="S"),))
    monkeypatch.setattr(planning, "suggest_cover", lambda roster, away, day: [bad])

    app = AppTest.from_file("app.py", default_timeout=30).run()
    _button(app, "Báo nghỉ ốm").click().run()
    app.selectbox[0].select("ĐD 01").run()
    app.selectbox[1].select(DAYS[1]).run()
    _button(app, "Xác nhận nghỉ").click().run()
    assert not app.exception
    assert "ĐD 06 vào trực ca S" not in _visible_text(app)
    assert "Không tìm thấy phương án trực thay hợp lệ" in _visible_text(app)


@pytest.mark.parametrize(
    "result, message",
    [(sample.clean_roster, "Đã tạo lịch trực mới"), (sample.planted_roster, "còn 5 vấn đề")],
)
def test_a_generated_roster_is_only_called_good_when_it_has_no_problems(monkeypatch, result, message):
    monkeypatch.setattr(planning, "generate", lambda roster: result())
    app = AppTest.from_file("app.py", default_timeout=30).run()
    _button(app, "Tạo lịch").click().run()
    assert not app.exception
    assert message in _visible_text(app)
