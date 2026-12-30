"""One-screen Vietnamese UI for the F02 duty roster app.

Run with: streamlit run app.py
"""

from dataclasses import replace
from datetime import date

import pandas as pd
import streamlit as st

import ai
import planning
import sample
from roster import Roster, check, coverage
from workbook import RosterError, read_workbook, write_workbook

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
DAY_NAMES = ("T2", "T3", "T4", "T5", "T6", "T7", "CN")

KIND_LABELS = {
    "double_booking": "Trùng ca",
    "short_rest": "Thiếu nghỉ",
    "on_leave": "Xếp ca ngày nghỉ",
    "understaffed": "Thiếu người",
}
# Ordered so that the last one wins when a cell has more than one problem.
CELL_COLOURS = {
    "short_rest": "#ffd28a",
    "double_booking": "#ff9c9c",
    "on_leave": "#d3b4ff",
}
DOT_COLOURS = {
    "double_booking": "red",
    "understaffed": "red",
    "short_rest": "orange",
    "on_leave": "violet",
}
ROW_HEIGHT = 26  # keeps a ward of about 20 nurses on one screen
SHIFT_COL = "Ca"
NEEDED_COL = "Số người cần"

MSG_NOT_BUILT_GENERATE = "Tính năng tự động tạo lịch trực chưa được xây dựng."
MSG_NOT_BUILT_COVER = "Tính năng gợi ý người trực thay chưa được xây dựng."


def day_label(day: date) -> str:
    return f"{DAY_NAMES[day.weekday()]} {day:%d/%m}"


def day_label_full(day: date) -> str:
    return f"{DAY_NAMES[day.weekday()]} {day:%d/%m/%Y}"


def describe_plan(plan: planning.CoverPlan) -> str:
    """Build a Vietnamese summary from a CoverPlan's Move fields."""
    if not plan.moves:
        return f"Không cần đổi ca: ca vẫn đủ người khi không có {plan.away}."
    parts = [
        f"{move.nurse} vào trực ca {move.after}"
        if move.before is None
        else f"{move.nurse} chuyển từ ca {move.before} sang ca {move.after}"
        for move in plan.moves
    ]
    return "; ".join(parts)


def _init_state() -> None:
    if "history" not in st.session_state:
        st.session_state["history"] = [sample.planted_roster()]
        st.session_state["rev"] = 0
        st.session_state["source_kind"] = "sample"
        st.session_state["last_upload_id"] = None
        st.session_state["uploader_seq"] = 0
        st.session_state["upload_error"] = None
        st.session_state["notice"] = None
        st.session_state["sick_dialog_open"] = False
        st.session_state["sick_dialog_seq"] = 0
        st.session_state["sick_flow"] = None


def _current_roster() -> Roster:
    return st.session_state["history"][-1]


def _push_roster(roster: Roster) -> None:
    st.session_state["history"].append(roster)
    st.session_state["rev"] += 1


def _reset_history(roster: Roster, source_kind: str) -> None:
    st.session_state["history"] = [roster]
    st.session_state["rev"] += 1
    st.session_state["source_kind"] = source_kind
    st.session_state["sick_dialog_open"] = False
    st.session_state["sick_flow"] = None


def _set_notice(kind: str, text: str) -> None:
    st.session_state["notice"] = (kind, text)


def _load_sample() -> None:
    st.session_state["uploader_seq"] += 1
    st.session_state["last_upload_id"] = None
    st.session_state["upload_error"] = None
    _reset_history(sample.planted_roster(), "sample")
    _set_notice("info", "Đã tải lại dữ liệu mẫu.")


def _undo() -> None:
    history = st.session_state["history"]
    if len(history) > 1:
        history.pop()
        st.session_state["rev"] += 1
        st.session_state["notice"] = None


def _on_rest_change() -> None:
    rev = st.session_state["rev"]
    raw = st.session_state.get(f"rest-{rev}")
    if raw is None:
        return
    value = float(raw)
    current = _current_roster()
    if value != current.min_rest_hours:
        _push_roster(replace(current, min_rest_hours=value))
        st.session_state["notice"] = None


def _on_needed_change() -> None:
    rev = st.session_state["rev"]
    state = st.session_state.get(f"needed-{rev}") or {}
    edited_rows = state.get("edited_rows", {})
    if not edited_rows:
        return
    current = _current_roster()
    new_shifts = list(current.shifts)
    changed = False
    for row_idx, changes in edited_rows.items():
        raw = changes.get(NEEDED_COL)
        if raw is None:
            continue
        idx = int(row_idx)
        value = max(0, int(raw))
        if 0 <= idx < len(new_shifts) and new_shifts[idx].required != value:
            new_shifts[idx] = replace(new_shifts[idx], required=value)
            changed = True
    if changed:
        _push_roster(replace(current, shifts=tuple(new_shifts)))
        st.session_state["notice"] = None


def _generate_roster() -> None:
    current = _current_roster()
    try:
        generated = planning.generate(current)
    except NotImplementedError:
        _set_notice("info", MSG_NOT_BUILT_GENERATE)
        return
    _push_roster(generated)
    left = len(check(generated))
    if left:
        _set_notice("warning", f"Chưa tạo được lịch trực hợp lệ, còn {left} vấn đề.")
    else:
        _set_notice("success", "Đã tạo lịch trực mới.")


def _open_sick_dialog() -> None:
    st.session_state["sick_dialog_seq"] += 1
    st.session_state["sick_dialog_open"] = True
    st.session_state["sick_flow"] = {
        "stage": "input",
        "parsed": None,
        "parse_note": None,
        "nurse": None,
        "day": None,
        "cover_state": None,
        "plans": [],
        "error": None,
    }


def _close_sick_dialog() -> None:
    st.session_state["sick_dialog_open"] = False
    st.session_state["sick_flow"] = None


def _parse_sick_message() -> None:
    flow = st.session_state["sick_flow"]
    dialog_id = st.session_state["sick_dialog_seq"]
    text = (st.session_state.get(f"sick-msg-{dialog_id}") or "").strip()
    if not text:
        flow["parsed"] = None
        flow["parse_note"] = None
        return
    current = _current_roster()
    result = ai.read_sick_message(text, current.nurses, date.today())
    if result is None:
        flow["parsed"] = None
        flow["parse_note"] = "unrecognized"
        return
    nurse, day = result
    if nurse in current.nurses and day in current.days:
        flow["parsed"] = (nurse, day)
        flow["parse_note"] = "ok"
    else:
        flow["parsed"] = None
        flow["parse_note"] = "out_of_scope"


def _clear_parsed_sick_message() -> None:
    flow = st.session_state["sick_flow"]
    flow["parsed"] = None
    flow["parse_note"] = None


def _confirm_sick_call() -> None:
    flow = st.session_state["sick_flow"]
    dialog_id = st.session_state["sick_dialog_seq"]
    current = _current_roster()
    if flow["parsed"] is not None:
        nurse, day = flow["parsed"]
    else:
        nurse = st.session_state.get(f"sick-nurse-{dialog_id}") or current.nurses[0]
        day = st.session_state.get(f"sick-day-{dialog_id}") or current.days[0]

    if (nurse, day) not in current.leave:
        current = replace(current, leave=current.leave | {(nurse, day)})
        _push_roster(current)
        st.session_state["notice"] = None

    flow["stage"] = "cover"
    flow["nurse"] = nurse
    flow["day"] = day
    flow["error"] = None
    try:
        plans = planning.suggest_cover(current, nurse, day)
    except NotImplementedError:
        flow["cover_state"] = "not_built"
        flow["plans"] = []
    else:
        flow["cover_state"] = "ok"
        # The rule checker decides what may be shown, whatever suggest_cover returns.
        flow["plans"] = [
            plan for plan in plans if not planning.new_violations(current, planning.apply_plan(current, plan))
        ]


def _apply_cover_plan(index: int) -> None:
    flow = st.session_state["sick_flow"]
    plan = flow["plans"][index]
    current = _current_roster()
    try:
        updated = planning.apply_plan(current, plan)
    except ValueError as error:
        flow["error"] = str(error)
        return
    _push_roster(updated)
    _close_sick_dialog()
    _set_notice("success", f"Đã áp dụng phương án trực thay: {describe_plan(plan)}")


@st.dialog("Báo nghỉ ốm", width="large", on_dismiss=_close_sick_dialog)
def _render_sick_dialog() -> None:
    flow = st.session_state.get("sick_flow")
    if flow is None:
        _close_sick_dialog()
        return

    current = _current_roster()
    dialog_id = st.session_state["sick_dialog_seq"]

    if flow["stage"] == "input":
        st.caption("Nhập tin nhắn báo nghỉ hoặc chọn điều dưỡng và ngày nghỉ bên dưới.")
        msg_col, btn_col = st.columns([4, 1], vertical_alignment="bottom")
        with msg_col:
            st.text_input(
                "Tin nhắn báo nghỉ",
                placeholder="Ví dụ: ĐD 01 nghỉ ốm ngày 05/01",
                key=f"sick-msg-{dialog_id}",
                on_change=_parse_sick_message,
            )
        with btn_col:
            st.button(
                "Đọc tin nhắn",
                key=f"sick-parse-{dialog_id}",
                width="stretch",
                on_click=_parse_sick_message,
            )

        if flow["parsed"] is not None:
            nurse, day = flow["parsed"]
            st.info(
                f"Đã đọc từ tin nhắn: **{nurse}** nghỉ ngày **{day_label_full(day)}**. "
                "Vui lòng kiểm tra trước khi xác nhận."
            )
            st.button(
                "Chọn lại thủ công",
                key=f"sick-reselect-{dialog_id}",
                on_click=_clear_parsed_sick_message,
            )
        else:
            if flow["parse_note"] == "unrecognized":
                st.info("Chưa đọc được thông tin từ tin nhắn. Vui lòng chọn điều dưỡng và ngày bên dưới.")
            elif flow["parse_note"] == "out_of_scope":
                st.warning(
                    "Thông tin đọc được không thuộc danh sách điều dưỡng hoặc khoảng ngày hiện tại. "
                    "Vui lòng chọn bên dưới."
                )
            pick_nurse, pick_day = st.columns(2)
            with pick_nurse:
                st.selectbox("Điều dưỡng", options=list(current.nurses), key=f"sick-nurse-{dialog_id}")
            with pick_day:
                st.selectbox(
                    "Ngày nghỉ",
                    options=list(current.days),
                    format_func=day_label_full,
                    key=f"sick-day-{dialog_id}",
                )

        action_confirm, action_close = st.columns([2, 1])
        with action_confirm:
            if st.button(
                "Xác nhận nghỉ",
                type="primary",
                key=f"sick-confirm-{dialog_id}",
                width="stretch",
            ):
                _confirm_sick_call()
                st.rerun()
        with action_close:
            if st.button("Đóng", key=f"sick-cancel-{dialog_id}", width="stretch"):
                _close_sick_dialog()
                st.rerun()
        return

    nurse, day = flow["nurse"], flow["day"]
    st.success(f"Đã ghi nhận **{nurse}** nghỉ phép ngày **{day_label_full(day)}**.")
    if flow["error"]:
        st.error(flow["error"])

    st.subheader("Phương án trực thay")
    if flow["cover_state"] == "not_built":
        st.info(MSG_NOT_BUILT_COVER)
    elif not flow["plans"]:
        if not current.assigned.get((nurse, day), ()):
            st.info(f"{nurse} không có ca trực ngày {day_label(day)}. Không cần tìm người trực thay.")
        else:
            st.warning("Không tìm thấy phương án trực thay hợp lệ theo quy tắc hiện tại.")
    else:
        for idx, plan in enumerate(flow["plans"]):
            with st.container(border=True):
                summary = describe_plan(plan)
                st.markdown(f"**Phương án {idx + 1}** · {len(plan.moves)} người thay đổi")
                st.write(summary)
                if st.button(
                    "Chọn phương án này",
                    type="primary" if idx == 0 else "secondary",
                    key=f"sick-apply-{dialog_id}-{idx}",
                ):
                    _apply_cover_plan(idx)
                    st.rerun()

    if st.button("Đóng", key=f"sick-done-{dialog_id}"):
        _close_sick_dialog()
        st.rerun()


def _render_styled_table(frame: pd.DataFrame, styles: pd.DataFrame, max_height: int | None = None) -> None:
    height = ROW_HEIGHT * (len(frame) + 1) + 3
    if max_height is not None:
        height = min(height, max_height)
    st.dataframe(
        frame.style.apply(lambda _: styles, axis=None),
        column_config={name: st.column_config.Column(width=60, alignment="center") for name in frame.columns},
        width="stretch",
        height=height,
        row_height=ROW_HEIGHT,
    )


def _handle_upload(upload) -> None:
    if upload is None:
        if st.session_state["last_upload_id"] is not None:
            st.session_state["last_upload_id"] = None
            st.session_state["upload_error"] = None
        return
    if upload.file_id == st.session_state["last_upload_id"]:
        return
    st.session_state["last_upload_id"] = upload.file_id
    try:
        loaded = read_workbook(upload)
    except RosterError as error:
        st.session_state["upload_error"] = str(error)
        return
    st.session_state["upload_error"] = None
    _reset_history(loaded, "upload")
    _set_notice("success", f"Đã tải tệp {upload.name}.")


st.set_page_config(page_title="Kiểm tra & xếp lịch trực", layout="wide", initial_sidebar_state="collapsed")
_init_state()

current = _current_roster()
rev = st.session_state["rev"]
history_len = len(st.session_state["history"])

# Top toolbar (Layout A)
title_slot = st.empty()

with st.container(horizontal=True, vertical_alignment="center"):
    with st.popover("Tải lên Excel"):
        upload = st.file_uploader(
            "Tệp lịch trực (.xlsx)",
            type="xlsx",
            key=f"uploader-{st.session_state['uploader_seq']}",
        )
        st.button("Dùng dữ liệu mẫu", width="stretch", on_click=_load_sample)

    _handle_upload(upload)
    current = _current_roster()
    rev = st.session_state["rev"]
    history_len = len(st.session_state["history"])

    st.button("Tạo lịch", type="primary", on_click=_generate_roster)
    st.button("Báo nghỉ ốm", on_click=_open_sick_dialog)
    st.button(
        "Hoàn tác",
        disabled=history_len <= 1,
        help=f"Quay lại trạng thái trước ({history_len - 1} bước)",
        on_click=_undo,
    )
    st.download_button(
        "Xuất Excel",
        data=write_workbook(current),
        file_name="lich_truc.xlsx",
        mime=XLSX_MIME,
    )
    st.download_button(
        "Tải tệp mẫu",
        data=write_workbook(sample.planted_roster()),
        file_name="lich_truc_mau.xlsx",
        mime=XLSX_MIME,
        key="toolbar-sample-download",
    )

date_range = f"{current.days[0]:%d/%m} – {current.days[-1]:%d/%m/%Y}"
title_slot.subheader(f"Lịch trực khoa ({date_range})")

if st.session_state["upload_error"]:
    st.error(st.session_state["upload_error"])

notice = st.session_state["notice"]
if notice:
    kind, text = notice
    if kind == "success":
        st.success(text)
    elif kind == "warning":
        st.warning(text)
    elif kind == "error":
        st.error(text)
    else:
        st.info(text)
elif st.session_state["source_kind"] == "sample":
    st.caption("Đang hiển thị lịch trực mẫu (dữ liệu tự tạo để minh họa). Tải lên tệp Excel để kiểm tra lịch khác.")

# Sidebar: rules only
with st.sidebar:
    st.header("Quy tắc")
    st.number_input(
        "Giờ nghỉ tối thiểu giữa hai ca",
        min_value=0.0,
        max_value=48.0,
        value=float(current.min_rest_hours),
        step=1.0,
        key=f"rest-{rev}",
        on_change=_on_rest_change,
    )
    st.caption("Số điều dưỡng cần cho mỗi ca trong ngày:")
    st.data_editor(
        pd.DataFrame(
            {
                SHIFT_COL: [s.code for s in current.shifts],
                NEEDED_COL: [s.required for s in current.shifts],
            }
        ),
        column_config={NEEDED_COL: st.column_config.NumberColumn(min_value=0, step=1, required=True)},
        disabled=[SHIFT_COL],
        hide_index=True,
        key=f"needed-{rev}",
        on_change=_on_needed_change,
    )
    st.divider()
    st.caption(f"Số bước đã lưu: {history_len}")

violations = check(current)

for column, (kind, title) in zip(st.columns(len(KIND_LABELS)), KIND_LABELS.items()):
    column.metric(title, sum(v.kind == kind for v in violations))

# Main area: roster grid + staffing on the left, problem panel on the right
grid_col, panel_col = st.columns([3.0, 1.0], gap="medium")

day_cols = [day_label(day) for day in current.days]

with grid_col:
    with st.container(border=True):
        st.subheader("Lịch trực")
        st.caption("Đỏ: trùng ca · Cam: thiếu giờ nghỉ · Tím: xếp ca khi đang nghỉ phép · Nghỉ: nghỉ phép.")
        cells = pd.DataFrame(
            [
                [
                    "+".join(current.assigned.get((nurse, day), ()))
                    or ("Nghỉ" if (nurse, day) in current.leave else "")
                    for day in current.days
                ]
                for nurse in current.nurses
            ],
            index=list(current.nurses),
            columns=day_cols,
        )
        styles = pd.DataFrame("", index=cells.index, columns=day_cols)
        for kind, colour in CELL_COLOURS.items():
            for v in violations:
                if v.kind == kind and v.nurse is not None:
                    styles.loc[v.nurse, day_label(v.day)] = f"background-color: {colour}; color: #1c2330"
        _render_styled_table(cells, styles)

        st.subheader("Quân số theo ca")
        st.caption("Số điều dưỡng đi làm / số cần thiết. Ô đỏ: thiếu người.")
        present = coverage(current)
        staffing = pd.DataFrame(
            [[f"{present[s.code, day]}/{s.required}" for day in current.days] for s in current.shifts],
            index=[f"Ca {s.code}" for s in current.shifts],
            columns=day_cols,
        )
        short = pd.DataFrame("", index=staffing.index, columns=day_cols)
        for v in violations:
            if v.kind == "understaffed" and v.shift is not None:
                short.loc[f"Ca {v.shift}", day_label(v.day)] = "background-color: #ff9c9c; color: #1c2330"
        _render_styled_table(staffing, short)

with panel_col:
    with st.container(border=True):
        if violations:
            st.subheader(f"Vấn đề ({len(violations)})")
            for v in violations:
                dot = DOT_COLOURS[v.kind]
                with st.container(border=True):
                    st.markdown(f":{dot}[●] **{day_label(v.day)}** · {KIND_LABELS[v.kind]}")
                    st.write(ai.explain(v, current))
        else:
            st.subheader("Vấn đề (0)")
            st.success("Không có vấn đề nào.")

if st.session_state["sick_dialog_open"]:
    _render_sick_dialog()
