"""Screen for the clash checker. Run with: streamlit run app.py"""

from dataclasses import replace

import pandas as pd
import streamlit as st

from roster import check, coverage
from sample import planted_roster
from workbook import RosterError, read_workbook, write_workbook

LABELS = {
    "double_booking": "Double bookings",
    "short_rest": "Short rest",
    "on_leave": "Working on leave",
    "understaffed": "Short-staffed shifts",
}
# Ordered so that the last one wins when a cell has more than one problem.
COLOURS = {"short_rest": "#ffd28a", "double_booking": "#ff9c9c", "on_leave": "#d3b4ff"}


def label(day):
    return f"{day:%a}"[:2] + f" {day:%d/%m}"


def table(frame, styles):
    st.dataframe(
        frame.style.apply(lambda _: styles, axis=None),
        column_config={name: st.column_config.Column(width="small") for name in frame.columns},
        width="stretch",
        height=35 * (len(frame) + 1) + 3,
    )


st.set_page_config(page_title="Roster checker", layout="wide")
st.title("Duty roster clash checker")

with st.sidebar:
    upload = st.file_uploader("Roster workbook (.xlsx)", type="xlsx")
    st.download_button("Download the sample workbook", write_workbook(planted_roster()), "sample_roster.xlsx")

if upload is None:
    roster, source = planted_roster(), "sample"
    st.info("Showing an invented ward with planted mistakes. Upload a workbook to check another roster.")
else:
    try:
        roster, source = read_workbook(upload), upload.file_id
    except RosterError as error:
        st.error(str(error))
        st.stop()

with st.sidebar:
    st.header("Rules")
    min_rest = st.number_input(
        "Minimum rest between shifts (hours)", 0.0, 48.0, float(roster.min_rest_hours), 1.0, key=f"rest-{source}"
    )
    needed = st.data_editor(
        pd.DataFrame({"Shift": [s.code for s in roster.shifts], "Nurses needed": [s.required for s in roster.shifts]}),
        column_config={"Nurses needed": st.column_config.NumberColumn(min_value=0, step=1, required=True)},
        disabled=["Shift"],
        hide_index=True,
        key=f"needed-{source}",
    )
    st.header("Leave")
    st.caption("Add a row when a nurse calls in sick.")
    listed = sorted(roster.leave, key=lambda item: (item[1], item[0]))
    edited = st.data_editor(
        # Explicit types: with no leave, an untyped empty column is read as numbers and the editor refuses it.
        pd.DataFrame(
            {
                "Nurse": pd.Series([n for n, _ in listed], dtype="str"),
                "Date": pd.Series([d for _, d in listed], dtype="date32[pyarrow]"),
            }
        ),
        column_config={
            "Nurse": st.column_config.SelectboxColumn(options=list(roster.nurses), required=True),
            "Date": st.column_config.DateColumn(format="DD/MM/YYYY", required=True),
        },
        num_rows="dynamic",
        hide_index=True,
        key=f"leave-{source}",
    )

roster = replace(
    roster,
    min_rest_hours=min_rest,
    shifts=tuple(replace(s, required=int(n)) for s, n in zip(roster.shifts, needed["Nurses needed"])),
    leave=frozenset((row.Nurse, pd.Timestamp(row.Date).date()) for row in edited.dropna().itertuples()),
)
violations = check(roster)

for column, (kind, title) in zip(st.columns(len(LABELS)), LABELS.items()):
    column.metric(title, sum(v.kind == kind for v in violations))

st.subheader("Roster")
st.caption("Red: double booking. Orange: short rest. Purple: rostered while on leave.")
days = [label(day) for day in roster.days]
cells = pd.DataFrame(
    [
        [
            "+".join(roster.assigned.get((nurse, day), ())) or ("leave" if (nurse, day) in roster.leave else "")
            for day in roster.days
        ]
        for nurse in roster.nurses
    ],
    index=list(roster.nurses),
    columns=days,
)
styles = pd.DataFrame("", index=cells.index, columns=days)
for kind, colour in COLOURS.items():
    for v in violations:
        if v.kind == kind:
            styles.loc[v.nurse, label(v.day)] = f"background-color: {colour}; color: black"
table(cells, styles)

st.subheader("Staffing")
st.caption("Nurses present out of nurses needed. Red: short.")
present = coverage(roster)
staffing = pd.DataFrame(
    [[f"{present[s.code, day]}/{s.required}" for day in roster.days] for s in roster.shifts],
    index=[s.code for s in roster.shifts],
    columns=days,
)
short = pd.DataFrame("", index=staffing.index, columns=days)
for v in violations:
    if v.kind == "understaffed":
        short.loc[v.shift, label(v.day)] = "background-color: #ff9c9c; color: black"
table(staffing, short)

st.subheader(f"Problems to fix ({len(violations)})")
if violations:
    st.dataframe(
        pd.DataFrame(
            [{"Date": label(v.day), "Nurse": v.nurse or "", "Shift": v.shift or "", "Problem": v.detail} for v in violations]
        ),
        hide_index=True,
        width="stretch",
    )
else:
    st.success("No problems found.")
