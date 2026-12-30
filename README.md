# K5_SC05_F02: duty roster clash checker

Vinmec Hackathon K5, topic F02 (*VCSS – Xếp lịch trực và kiểm tra trùng ca*). All sample data is invented.

## Run

Needs Python 3.11 or newer (tested on 3.14 only).

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
python -m pytest                 # tests
```

## What it checks

- Double bookings
- Too little rest between shifts
- Nurses rostered while on leave
- Shifts with fewer nurses than needed

## Workbook layout

Use **Download the sample workbook** in the app as a template.

| Sheet | Content |
|---|---|
| Roster | Names in column A, dates in row 1, shift codes in the cells. Two shifts in a day: `S+C`. |
| Shifts | Code, start, end, nurses needed |
| Leave | Nurse, date |
| Rules | `Minimum rest hours` and its value |

## Not built yet

- Generating a roster and repairing it after a sick call
- Vietnamese screens
- Rest is not checked against shifts from before the first date in the roster
