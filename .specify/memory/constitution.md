# VCSS Duty Roster (K5_SC05_F02) Constitution

## Core Principles

### I. Demo First

Work is built only if judges will see it on the demo path. The demo path is: load or generate
a roster, see its problems, handle a sick call, export to Excel. Correct rule checking MUST NOT
be traded for speed, and the tests in Principle VII count as part of the work they cover.

Rationale: the goal is a neat demo for judges in a few days.

### II. One Checker Decides

Every suggested change and every generated roster MUST go through the same rule checker before
the screen shows it. A suggested change MUST add no new violation. A generated roster MUST have
none. If no valid result exists, the app MUST say what is short and MUST NOT present an invalid
result as valid.

Rationale: an app that proposes a shift breaking its own rest rule loses the judges' trust.

### III. People Decide

The app suggests. The head nurse chooses. An existing roster MUST NOT change unless a person
picks that change, and every suggestion MUST show why it is allowed.

Rationale: the head nurse answers for the roster.

### IV. The Demo Works Offline

The app MAY run offline on a laptop or online. Every step of the demo path MUST work with no
internet. When a model call fails or there is no connection, the app MUST fall back to dropdowns
and fixed sentences.

Rationale: bad venue wifi must not stop the demo.

### V. AI Explains and Code Decides

A model MAY explain problems and suggestions, and MAY turn a typed sick message into a name and
date. A person MUST confirm what it read. A model MUST NOT decide rules, rosters, or whether a
change is valid. Staff names MUST be replaced with codes before anything is sent to a model.

Rationale: rule results must be repeatable, and judges may ask where staff data goes.

### VI. Invented Data Only

The repository and the demo MUST use invented data. Real names and real hospital rosters MUST NOT
appear. The organisers' pain-point and user-story files MUST stay out of git. API keys MUST live
in `.env` and MUST NOT be committed.

Rationale: the repository is public.

### VII. Rule Code Is Tested

The checker, sick-call repair, roster generator, and Excel reading MUST have tests. Tests MUST
pass before each commit and before a branch is merged. Screens are checked by clicking through
them. Test-first is not required.

Rationale: a wrong rule result is the costliest mistake, and screen tests cost more than they
return in this time frame.

## Technical Constraints

- The app uses Python, Streamlit, openpyxl, and OR-Tools.
- The app has no database and no logins.
- Text on screen MUST be in Vietnamese.
- Code, commit messages, and specs MUST be in English.

## Development Workflow

- Two or more people push code, using Claude Code or Codex.
- Each feature gets one short branch. Its author merges it once tests pass. No review is
  required.
- Coding agents MUST commit and push only when a person asks.
- Sick-call repair, roster generation, and AI features MUST go through specify, plan, and tasks
  before code. Small fixes go straight to code.

## Governance

This constitution overrides other practices in this project. Anyone on the team may propose a
change. It takes effect once one other teammate agrees.

Versions follow semantic versioning. Removing or redefining a principle is a major change.
Adding or materially expanding one is a minor change. Wording fixes are patch changes.

The author of a plan or branch MUST check it against these principles before merging.

**Version**: 1.0.0 | **Ratified**: 2026-12-30 | **Last Amended**: 2026-12-30
