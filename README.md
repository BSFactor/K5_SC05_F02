# K5_SC05_F02: duty roster app

Vinmec Hackathon K5, topic F02 (*VCSS – Xếp lịch trực và kiểm tra trùng ca*). Screens are in
Vietnamese. All sample data is invented.

## Run

Needs Python 3.11 or newer (tested on 3.11 and 3.14).

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
python -m pytest                 # tests
```

## What works

- Open the sample ward or an Excel roster.
- See double bookings, too little rest, nurses rostered while on leave, and short-staffed shifts.
- Record a sick call, change the rules, undo, and export to Excel.

## Not built yet

| Feature | Where it goes |
|---|---|
| Sick-call suggestions | `planning.suggest_cover` |
| Roster generation | `planning.generate` |
| AI explanations and reading a typed message | `ai.py` |

Each of these goes through specify, plan and tasks before code. See
`.specify/memory/constitution.md`.

Rest is not checked against shifts from before the first date in the roster.

## Who owns what

One owner per file, so two people do not edit the same one.

| Role | Files |
|---|---|
| Frontend | `app.py`, `test_app.py`, `.streamlit/` |
| Backend | `roster.py`, `planning.py`, `workbook.py`, `sample.py`, `requirements.txt`, `test_roster.py`, `test_planning.py` |
| AI (Product Manager) | `ai.py`, `test_ai.py` |

## How the parts connect

The screen calls these. Keep the signatures stable.

```python
planning.suggest_cover(roster, away, day) -> list[CoverPlan]   # best first
planning.apply_plan(roster, plan) -> Roster
planning.new_violations(before, after) -> list[Violation]      # empty means safe to offer
planning.generate(roster) -> Roster
ai.explain(violation, roster) -> str                           # one Vietnamese sentence
ai.read_sick_message(text, nurses, today) -> (nurse, day) | None
```

- The screen adds `(away, day)` to the leave list before it calls `suggest_cover`.
- The screen shows only the plans that pass `new_violations`.
- Screen tests stub the unbuilt functions, so building one does not break them.

## Workbook layout

Use **Tải tệp mẫu** in the app as a template.

| Sheet | Content |
|---|---|
| Lịch trực | Names in column A, dates in row 1, shift codes in the cells. Two shifts in a day: `S+C`. |
| Ca trực | Mã ca, Bắt đầu, Kết thúc, Số người cần |
| Nghỉ phép | Điều dưỡng, Ngày |
| Quy định | `Số giờ nghỉ tối thiểu` and its value |
