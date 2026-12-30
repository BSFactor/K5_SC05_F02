"""Words for the screen. These are the offline fallbacks. Model calls are not built: they need a spec."""

from datetime import date

from roster import Roster, Violation, coverage


def explain(violation: Violation, roster: Roster) -> str:
    """One Vietnamese sentence for a problem found by check(roster). The screen shows the date."""
    nurse, day, code = violation.nurse, violation.day, violation.shift
    held = roster.assigned.get((nurse, day), ())
    if violation.kind == "double_booking":
        return f"{nurse} bị xếp trùng ca {' và '.join(held)}"
    if violation.kind == "on_leave":
        return f"{nurse} đang nghỉ phép nhưng vẫn có ca {' và '.join(held)}"
    if violation.kind == "short_rest":
        if violation.rest_hours < 0:
            return f"{nurse} có ca {code} bắt đầu khi ca trước chưa kết thúc"
        return f"{nurse} chỉ được nghỉ {violation.rest_hours:g} giờ trước ca {code}, cần {roster.min_rest_hours:g} giờ"
    needed = next(shift.required for shift in roster.shifts if shift.code == code)
    return f"Ca {code} thiếu người, có {coverage(roster)[code, day]} trên {needed}"


def read_sick_message(text: str, nurses: tuple[str, ...], today: date) -> tuple[str, date] | None:
    """Who is away and when, read from a typed message. None means the screen uses its dropdowns."""
    return None
