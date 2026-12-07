# Prompt template: a new page or a new project

A ready prompt for asking Claude Code (or another AI coding assistant) to build a new page in this project, or a new
project in the same style. Part 1 is where you write the features. Parts 2 to 5 stay as they are: the rules every page
follows, when the assistant must stop and come back to you (for example when something looks corrupted), how it works,
and what "done" means.

**How to use**
1. Copy everything between the two COPY lines below.
2. A new page: open a new Claude Code chat in this project's folder. A new project: open it in a new, empty folder.
3. Paste, then fill in part 1: replace every `[...]` and delete the lines that do not apply.
4. Send. The assistant first answers with a plan and its questions, and starts only after you reply "go".

---------------------------------------- COPY FROM HERE ----------------------------------------

# Task: build what part 1 describes, following parts 2 to 5.

## 1. What to build (my features)

Kind: [a new page in this project | a new project]
Name, English / Arabic: [...] / [...]
A new project only: the reference project to copy the structure, security and VM kit from: [the folder of Capability
Portfolio Command on this PC]; its VM port: [8083] (8080, 8081 and 8082 are taken by the other apps)

Purpose, in one or two sentences:
[...]

Who uses it and what each can do (view / add / change / archive / manage settings):
- [role]: [...]
- [role]: [...]
Who sees which records: [everyone sees all | each department sees only its own]

The records it keeps (one line per field: name - kind - required or optional - example):
[record, e.g. Training course]
- [field] - [text | number | date | choice from a list | yes/no | file] - [required | optional] - [example]

Screens and features:
- [e.g. a list with search, filters (status, department) and an Excel export]
- [e.g. a form to add and change a record, with a PDF upload]
- [e.g. dashboard figures (total, by status, overdue), each one opening the records it counts]
- [e.g. import from Excel; a monthly scheduled report]

Rules and calculations (how each status or figure is worked out):
- [...]

Leave unchanged (existing pages, data or behaviour):
- [...]

Example files: [none | their names]

## 2. Rules (always)
- First read CLAUDE.md and the "Handover" section of README.md (for a new project: the reference project's) and follow
  them. Where they are more specific than this list, they win.
- Air-gapped network: nothing may need the internet when the app is installed or runs: no CDN, no online fonts or
  APIs, no e-mail, no downloads. Third-party files are vendored; Python packages install offline from wheels.
- The same stack as the reference: Flask + SQLAlchemy backend (API under /api/v1), plain JavaScript ES modules (no
  framework, no bundler), SQLite for the demo and Oracle for production. Every schema change is a new numbered script
  in both db/sqlite and db/oracle, plus its grant line in db/oracle/runtime-grants.sql. Never edit a script that was
  already applied; never create tables with create_all().
- Security on the server, never only in the screen: permissions through the helpers in backend/app/security/auth.py;
  records outside a user's scope answer 404; every action is logged in ACTION_LOG (never the typed values or
  passwords); records are created, changed and archived through services/crud.py (version check and audit row).
  Archive, never delete.
- Every figure is computed from the records, never typed in, and opens exactly the records it counts.
- Business rules (statuses, thresholds, weights) are settings with defaults, not values written into the code.
- Secrets (.env, app.env, ldap.env, keys, SETTINGS_KEY, passwords) are never committed, printed, logged or put in the
  kit.
- English and Arabic: every label in frontend/js/labels.js has its Arabic twin under the same key in
  frontend/js/i18n/ar/index.js; records carry nameEn/nameAr; the layout works right-to-left (CSS logical
  properties); Western digits; dates dd/mm/yyyy. No inline scripts and no style="" attributes (Content Security
  Policy).
- Match the existing code style. Every change comes with tests.
- A new project also gets: local sign-in now and the company directory (LDAP) later from Settings, a break-glass
  administrator, demo accounts (mock.*) in the demo only, and a kit folder for the VM built like cpc-kit
  (scripts/update_kit.ps1) on the port in part 1.

## 3. Stop and come back to me
Stop, change nothing more, and tell me what you found, where (file and line) and what you suggest, when:
- Something looks corrupted: a file that will not open or is cut short, broken characters, merge-conflict markers, a
  database that will not open or fails its integrity check, a checksum that does not match. Do not repair it by
  deleting, overwriting or recreating it.
- A step could lose or damage existing data: changing or removing a column or table, converting existing values,
  resetting or re-seeding a database, deleting files.
- A feature would need the internet, or a package that is not in the wheelhouse.
- Part 1 is unclear, or conflicts with part 2 or with an existing feature. Ask; do not guess.
- A test fails and the fix is not obvious, or passing would need an existing test weakened, skipped or deleted.
- The work would touch sign-in, permissions, the action log or secrets beyond what part 1 asks.
- You are about to delete or overwrite something you did not create in this task.

## 4. How to work
1. Read the files named in part 2's first rule, and the code of the nearest existing page.
2. Before changing anything, answer with a short plan: the screens, the records and their fields, who can do what,
   the figures and how they are counted, the files you will add or change, the database scripts, and your questions.
   Wait for my "go".
3. Build in small steps and run the tests after each one:
   powershell -ExecutionPolicy Bypass -File scripts\run_tests.ps1    (the test suite and the frontend check)
4. Try it in the running app (scripts\run_dev.ps1, http://127.0.0.1:8770): in English and in Arabic, as an
   administrator and as a view-only user.

## 5. Done means
- Every test and the frontend check pass: show me the last lines of the output.
- The "Handover" section of README.md says what was added.
- A short summary: what changed (the files), how I try it, and what the VM needs: a new database script for the DBA
  (Oracle only); then the kit rebuilt on this PC (scripts\update_kit.ps1), its contents copied over the kit folder on
  the VM, and there: sudo bash app.sh backup, sudo bash install.sh, sudo bash app.sh check.
- Anything not done, or that you are unsure of, said plainly.

---------------------------------------- COPY TO HERE ----------------------------------------

## Example of part 1, filled in

Kind: a new page in this project
Name, English / Arabic: Training courses / الدورات التدريبية

Purpose: record the courses each department runs and how many attended, to see training coverage per capability.

Who uses it: system administrators and department heads add and change; everyone else views. Each department sees
only its own.

Records: Training course
- title - text - required - UAV maintenance level 1
- department - choice from a list - required - Group 2
- start date - date - required - 05/01/2027
- attendees - number - optional - 12
- certificate - file (PDF) - optional

Screens and features:
- a list with search and a department filter, and an Excel export
- a form to add and change a course
- on the dashboard: "courses this year" and "attendees this year", each opening its courses

Rules: a course is "overdue" when its start date has passed and it has no attendees.

Leave unchanged: the existing dashboard figures.
