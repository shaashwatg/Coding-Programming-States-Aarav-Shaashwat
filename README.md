# ServeSync — Volunteer Management for Nonprofits

**FBLA Coding & Programming 2026–2027 · Topic: "Serving the Community: Nonprofit Volunteer Management"**

ServeSync is a standalone desktop application that helps a nonprofit **recruit, organize, and
manage volunteers and community service activities**. Leaders track the recruitment pipeline,
publish service opportunities, schedule shifts, take attendance, and report on participation and
impact. Volunteers sign in to a self-service portal to find shifts, sign up, and see their hours.

> **Build status:** feature-complete and tested: data storage, business rules with Smart Match,
> the desktop interface, customizable reports with CSV/PDF export, *Staffing Studio*
> (Autopilot scheduling, attendance forecast, re-engagement), self-service applications with referrals,
> roles within shifts, certifications and waivers, waitlists, announcements, reminders, calendar files,
> a check-in kiosk with check-out, paper sign-in sheets, hour goals, milestone certificates, impact
> results, verification codes, CSV import, backup and restore, change history, privacy tools, a guided
> tour, the offline *Ask ServeSync* assistant, inclusive profiles and comfort settings, a full
> **English / Español** interface, and a standalone app build.

![ServeSync dashboard](docs/screenshots/dashboard.png)

## How ServeSync addresses the topic

The 2026–27 prompt asks for a program that helps nonprofits *recruit, organize, and manage volunteers
and community service activities*, and that *coordinates volunteers, manages service opportunities,
maintains records, and monitors participation while supporting the needs of both volunteers and
organization leaders*. Each phrase maps to working screens (the same table is in the app under
**Help → How ServeSync addresses the topic**):

| Prompt phrase | Where in ServeSync | How |
|---|---|---|
| **Recruit** volunteers | Sign-in screen (*Become a volunteer*), Dashboard, Volunteers, Reports → Recruitment channels | Anyone can apply and name who invited them; leaders approve applicants, import a spreadsheet, and see which channels and people bring in the most volunteers |
| **Organize** volunteers and activities | Programs, Calendar, Edit roles | Programs hold shifts; a shift can be split into roles with their own sizes and skills; the calendar shows every shift by day |
| **Manage** volunteers | Volunteers, Settings → Change history, Privacy requests | Profiles with skills, availability, access needs, certifications and waivers; approve and archive; see who changed what |
| **Coordinate** volunteers | Smart Match, Staffing Studio, Announce, Tomorrow's reminders, waitlists | Ranks the best people for a shift, drafts two weeks of sign-ups, reaches everyone signed up, gives a call list, refills full shifts |
| **Manage service opportunities** | Programs, shift workspace, Find a shift | Publish, close or reopen programs; one-time or weekly shifts; required certifications; volunteers find shifts that fit them |
| **Maintain records** | Shift roster, check-in kiosk, sign-in sheet, My hours, Settings → Back up | Attendance and hours by roster or kiosk; service records and certificates with verification codes; backup and restore |
| **Monitor participation** | Dashboard, Reports, Staffing Studio → Attendance forecast | Live figures, customizable reports with plain-language insights, and a forecast of shifts that may come up short |
| Needs of **volunteers** | Home, Find a shift, My hours, My profile, Settings | Recommendations that fit their time, skills and access needs; hour goals; certificates; English and Spanish; comfort settings |
| Needs of **leaders** | Dashboard, Ask ServeSync (Ctrl+K), Reports, Verify a record | What needs attention today, answers to plain questions, exports for funders, record verification, all offline |

---

## Quick start

Requires **Python 3.10 or newer** (3.12 recommended). Everything runs offline.

**macOS shortcuts:** double-click `setup_mac.command` once (it does steps 1–4 below and saves its
output to `setup_log.txt`), then double-click **`ServeSync.command`** whenever you want to open the app.
Before a practice run or on competition day, double-click `reset_demo.command` (type YES) so the
demo's dates are current. To make a standalone **ServeSync.app** that runs without Python, double-click `build_mac.command`
(it re-runs the tests first, then builds `dist/ServeSync.app`). On any computer,
`ServeSync --check` (or `python main.py --check`) confirms the app is ready without opening a window.

```bash
# 1. Create an isolated environment (keeps the judging laptop clean)
python -m venv .venv
# Windows:  .venv\Scripts\activate
# macOS:    source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements-dev.txt

# 3. Build the demo database
python devtools.py reset --yes

# 4. Verify everything
python -m pytest          # 651 automated tests, including the interface
python devtools.py summary

# 5. Open the app
python main.py
```

On first launch with an empty database, ServeSync asks whether to load the demo organization or
create your own organization's first administrator account.

### Standalone app (no Python, no internet)

1. Keep the project folder somewhere iCloud doesn't sync, such as `~/Developer`. iCloud's
   *Optimize Mac Storage* can move files online-only, and then the app can't start offline.
2. Double-click `setup_mac.command` once (it needs internet once, to download the libraries).
3. Double-click `build_mac.command`. It runs every test, then builds `dist/ServeSync.app`.
4. Drag `ServeSync.app` into **Applications**. The first time, right-click it and choose **Open**
   (the app isn't from the App Store, so macOS asks once).
5. With Wi-Fi off, open it, or check it from Terminal:
   `/Applications/ServeSync.app/Contents/MacOS/ServeSync --check`

The app keeps its data in `~/Library/Application Support/ServeSync`, not inside the app, so
rebuilding or replacing the app never touches the data. On Windows, build on a Windows PC with
`pyinstaller servesync.spec`; the app is `dist\ServeSync\ServeSync.exe`.

### Demo sign-ins

All demo accounts use the password **`ServeSync2026!`** (demo data only — change for real use).

| Username        | Role                  | Shows off                                  |
|-----------------|-----------------------|--------------------------------------------|
| `admin`         | Administrator         | Full access, accounts, settings            |
| `coordinator`   | Volunteer Coordinator | Scheduling, attendance, reports            |
| `jordan.rivera` | Volunteer (age 16)    | Minor safeguards and age-restricted shifts |
| `priya.patel`   | Volunteer (adult)     | Self-service portal and service history    |

### Spanish (Español)

Sign in, then choose **Settings → Language / Idioma → Español** (or pick **Español** at the top of
the sign-in screen). Everything switches at once. To see every screen in Spanish without signing
in: `python tools/capture_screens.py screens-es --language es`.

![ServeSync dashboard in Spanish](docs/screenshots/dashboard-es.png)

How the translation works, for anyone adding a feature:

* Code is written in English, and every message on screen is wrapped in `tr("...")` (or
  `tr_n(singular, plural, count)` for plurals). The English text is the message ID.
* Spanish lives in `servesync/locale/es.json`. Run `python tools/messages.py` to see whether any
  message is missing a translation, and `python tools/messages.py --missing` to print them ready
  to fill in. The tests fail if a message has no Spanish or a translation drops a `{placeholder}`.
* Dates and times go through `format_day`, `format_clock` and friends in `servesync/core/i18n.py`.

### Developer commands

| Command                           | What it does                                        |
|-----------------------------------|-----------------------------------------------------|
| `python devtools.py init`         | Create or upgrade the database schema               |
| `python devtools.py seed`         | Load the demo organization into an empty database   |
| `python devtools.py reset --yes`  | Erase and reload demo data (run before presenting!) |
| `python devtools.py summary`      | Print record counts, hours, and dollar impact       |
| `python devtools.py smartmatch`   | Demo Smart Match on the shift that most needs people |
| `... smartmatch --volunteer priya.patel` | Shifts Smart Match recommends for one volunteer |
| `--data-dir PATH` (before command)| Use a different data folder                         |

---

## Working together on GitHub

The project is a normal Git repository, so it can be shared with a teammate on GitHub.

**First time (the person who has the code):**

1. Create an **empty** repository on github.com (no README, no .gitignore, no license; we already have them).
2. In a terminal inside the `servesync` folder:
   ```bash
   git remote add origin https://github.com/YOUR-USERNAME/servesync.git
   git push -u origin main
   ```
   Or, with **GitHub Desktop**: *File → Add Local Repository →* choose the `servesync` folder → **Publish repository**.
3. On GitHub, open **Settings → Collaborators** and invite your partner.

**Your partner:**

```bash
git clone https://github.com/YOUR-USERNAME/servesync.git
cd servesync
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python devtools.py reset --yes
python -m pytest && python main.py
```

**Every day:** `git pull` before you start, then `git add -A && git commit -m "What changed"` and
`git push` when you finish a piece. Run `python -m pytest` before pushing. The database, logs and
build output are listed in `.gitignore`, so each person keeps their own demo data.

---

## Why Python (language selection)

ServeSync's requirements are a standalone desktop program that works offline, keeps related records
safe, runs on the Mac or Windows laptop in front of the judges, and has logic complex enough to need
real tests. Python fits each one:

| Need | How Python meets it |
|---|---|
| Native desktop interface, one code base for macOS and Windows | **PySide6**, the official Python binding for **Qt**, a mature cross-platform GUI framework with model/view tables, an accessibility layer, and a signal-and-slot event system |
| Reliable offline storage | **`sqlite3`** is in the standard library: an embedded **relational database** with **ACID transactions**, foreign keys, and `CHECK` constraints, and no server to install |
| Modular, object-oriented design | Classes, **dataclasses**, **enums**, and **dependency injection** keep models, data access, business rules, and screens in separate layers |
| Correctness in a dynamically typed language | Optional **static type hints**, checked by **mypy** in strict mode, plus **pytest** unit and interface tests and the **ruff** linter |
| Fast iteration | A high-level, **interpreted** language with automatic memory management, so effort goes to rules and usability rather than boilerplate |
| Runs without Python installed | **PyInstaller** bundles the interpreter and libraries into a standalone application |

**Trade-offs against the alternatives.** Java with JavaFX is also cross-platform, but needs more
ceremony for the same data classes. C# with WinForms or WPF is strongest on Windows alone. Electron
(JavaScript) ships a whole browser with each app and would still need a database added. A website
would need a server and internet access, which conference Wi-Fi can't promise. Python's main cost is
raw speed, which doesn't matter here: an organization's records are small, and the slow steps are
database queries and password hashing, which run in compiled code.

### How we chose (selection process)

1. **Requirements first.** From the prompt and the competition rules we listed what the program
   must do: run as a standalone desktop app with no internet, keep related records consistent,
   work on both macOS and Windows judging laptops, offer an accessible interface, and have
   business rules we could test automatically.
2. **Shortlist.** Four stacks could build a desktop app: Python with Qt (PySide6), Java with
   JavaFX, C# with WPF, and JavaScript with Electron.
3. **Weighted scoring.** Each criterion got a weight (3 = must have, 1 = nice to have) and each
   stack a score from 1 to 5:

| Criterion (weight) | Python + Qt | Java + JavaFX | C# + WPF | Electron |
|---|---|---|---|---|
| Embedded offline database (3) | 5: `sqlite3` built in | 4: needs a JDBC driver | 4: needs a NuGet package | 2: native module to compile |
| Same native GUI on macOS and Windows (3) | 5 | 4 | 2: Windows only | 4 |
| Accessibility support for screen readers (2) | 5: Qt accessibility layer | 4 | 5 | 3 |
| Our team's experience (2) | 5 | 3 | 2 | 3 |
| Testing and static type checking (2) | 5: pytest, mypy | 4: JUnit | 4: xUnit | 4: Jest, TypeScript |
| Standalone packaging (1) | 4: PyInstaller | 3: jpackage | 4 | 3: large bundle |
| **Weighted total (out of 65)** | **64** | **49** | **44** | **41** |

4. **Prototype.** Before committing, we built the sign-in screen and one sortable table in PySide6
   to confirm the model/view tables, the stylesheet theming and SQLite worked together.

---

## Architecture

ServeSync uses a **layered architecture**. Each layer depends only on the layers beneath it, so
every piece has one job (Single Responsibility Principle) and can be tested on its own.

```
┌────────────────────────────────────────────────────────────┐
│ ui/        PySide6 screens, dialogs, design system,        │
│            motion, charts, screen-reader announcements     │
├────────────────────────────────────────────────────────────┤
│ services/  Business rules: sign-in, recruitment pipeline,  │
│            scheduling, attendance, Smart Match, reports,   │
│            Ask ServeSync, comfort preferences              │
├────────────────────────────────────────────────────────────┤
│ data/      DataStore facade → Repositories → Database      │
│            (SQL lives only here)                           │
├────────────────────────────────────────────────────────────┤
│ models/    Self-validating domain objects (dataclasses)    │
├────────────────────────────────────────────────────────────┤
│ core/      Errors, validators, password security           │
└────────────────────────────────────────────────────────────┘
```

```
servesync/
├── config.py            Paths (per-user app data), business constants
├── logging_setup.py     Rotating log file — no raw errors ever reach the user
├── core/
│   ├── errors.py        Domain exception hierarchy with user-safe messages
│   ├── validators.py    Syntactic + semantic input validation library
│   ├── security.py      PBKDF2-HMAC-SHA256 password hashing
│   └── i18n.py          English/Spanish: tr(), plurals, language-aware dates and times
├── locale/
│   └── es.json          Spanish translation of every on-screen message
├── models/
│   ├── enums.py         Statuses, roles, categories, day parts, themes
│   ├── volunteer.py     Volunteer + AvailabilitySlot
│   ├── opportunity.py   Opportunity + Shift
│   ├── assignment.py    Sign-up / attendance record
│   ├── account.py       UserAccount (leaders and volunteers)
│   ├── preferences.py   Per-person comfort settings (Appearance), with repair
│   └── read_models.py   Query-shaped views (ShiftOverview, ServiceFact, ...)
└── data/
    ├── database.py      Connection, nested transactions, error translation
    ├── migrations.py    Versioned schema (PRAGMA user_version)
    ├── converters.py    ISO-8601 date/time storage, LIKE escaping
    ├── store.py         DataStore facade (dependency-injection root)
    ├── seed.py          Deterministic, date-relative demo data
    └── repositories/    One repository per aggregate
└── services/
    ├── __init__.py      Services container (composition root)
    ├── session.py       Signed-in Session + role permissions
    ├── clock.py         Injectable clock (real or fixed for tests)
    ├── rules.py         Business rules as pure functions
    ├── auth_service.py          Sign-in, lockout, passwords, accounts
    ├── volunteer_service.py     Profiles + recruitment pipeline
    ├── opportunity_service.py   Programs, shifts, weekly recurrence
    ├── scheduling_service.py    Sign-ups and cancellations
    ├── attendance_service.py    Check-in, no-shows, walk-ins, hours
    ├── matching_service.py      Smart Match recommendation engine (access-aware)
    ├── staffing_service.py      Autopilot, attendance forecast, re-engagement
    ├── settings_service.py      Organization details + per-person comfort settings
    ├── reports/                 model · analytics (pure math) · service · export (CSV, HTML)
    └── assistant/               language (parsing) · knowledge (help search) · service (answers)
└── ui/
    ├── app.py           Start-up, sign-in/sign-out cycle, last-resort error handler
    ├── main_window.py   Sidebar (logo, pages), header (Ask, call to action), shortcuts
    ├── theme.py         Design tokens (3 brand colors), four themes (AAA contrast), 8 px grid, stylesheet
    ├── motion.py        Spring easing; every animation honors Reduce motion
    ├── feedback.py      Screen-reader announcer (live region) and toasts
    ├── report_files.py  Atomic CSV and PDF saving
    ├── assets.py        Bundled fonts and icons (recolored per theme)
    ├── photos.py        Shrinks program photos to under 300 kB
    ├── context.py       Session + event hub shared by every screen
    ├── pages/           Dashboard, Volunteers, Programs, Calendar, Reports, Settings,
    │                    Home, Find a shift, My hours, My profile
    ├── dialogs/         Sign-in, setup, volunteer/program/shift forms, Ask ServeSync,
    │                    shift workspace (roster + Smart Match), help, recent messages
    ├── widgets/         Tables, forms, keyboard-navigable charts, banner, calendar
    └── assets/          Fonts, Lucide icons, logo, license files
tests/                   651 pytest tests (in-memory databases, fixed clock, offscreen UI)
tools/capture_screens.py Renders every screen to PNG (design review, slides; --language es)
tools/messages.py        Lists every on-screen message and any still missing a Spanish translation
tools/make_icon.py       Draws the app icon for the standalone build
servesync.spec           PyInstaller recipe for the standalone app (build_mac.command runs it)
devtools.py              Command-line developer and demo tools
```

### Design patterns used

| Pattern / principle            | Where                         | Why it matters                                   |
|--------------------------------|-------------------------------|--------------------------------------------------|
| Layered architecture           | whole project                 | Change the UI without touching business rules    |
| Repository                     | `data/repositories/`          | All SQL in one tested place                      |
| Facade + dependency injection  | `data/store.py`               | Tests swap in an in-memory database in one line  |
| Self-validating value objects  | `models/`                     | An invalid record can never exist in memory      |
| Command-query separation       | `models/read_models.py`       | Screens get exactly the joined data they need    |
| Schema migrations              | `data/migrations.py`          | Upgrades keep an organization's existing data    |
| Defense in depth               | validators **and** SQL CHECKs | Two independent layers guard every rule          |
| Role-based access control      | `services/session.py`         | Permissions checked in services, not just the UI |
| Pure functions for rules       | `services/rules.py`           | Policies readable in one place, tested instantly |
| Injectable clock               | `services/clock.py`           | Time-based rules tested without waiting          |
| Composition root               | `services/__init__.py`        | One place wires every service together           |
| Model/view                     | `ui/widgets/table.py`         | One sortable, accessible table for every list    |
| Observer (event hub)           | `ui/context.py`               | Every screen refreshes after any change          |
| Pure analytics                 | `services/reports/analytics.py` | Every report figure is unit-tested math        |
| Design tokens                  | `ui/theme.py`                 | One change restyles every screen; contrast tested; no hex values in screens |

---

## User experience design

| Screen | |
|---|---|
| ![Reports](docs/screenshots/reports.png) | ![Ask ServeSync](docs/screenshots/ask.png) |
| ![Smart Match](docs/screenshots/smart-match.png) | ![Find a shift](docs/screenshots/find-a-shift.png) |
| ![Inline validation](docs/screenshots/validation.png) | ![Comfort settings](docs/screenshots/comfort-settings.png) |

### Six principles of great nonprofit design, applied

| Principle | How ServeSync applies it |
|---|---|
| **1. A strong design system** | Three colors with one job each, defined once as tokens: cobalt blue for actions (and, as deep navy, the sidebar that frames the app), warm amber only to mark what needs attention, emerald only for good news (success, open spots, the Smart Match score). One typeface, Figtree, in four weights and one type scale, with Atkinson Hyperlegible available as an Easy-read option. People appear as initials avatars, statuses as worded tags, and shift capacity as spot meters. One icon set (Lucide), with each idea keeping the same icon everywhere |
| **2. Visually pleasing, functional choices** | A calm, flat layout on an 8 px grid: sections separated by space and hairlines, cards only for separate objects, one filled button per screen; readable fonts; click targets at least 44 px tall; Gestalt grouping |
| **3. Regularly updated content** | A dynamic *Happening next* banner (one featured event, never a carousel), a live activity feed, a shift calendar, and impact figures that update as hours are recorded |
| **4. Images and video that build empathy** | Each program can show the organization's own photo, automatically resized under 300 kB; story-video links open only when someone chooses to watch (never autoplay); original category artwork when no photo is added |
| **5. Familiar layout conventions** | Logo top-left, pages in a sidebar that keeps your place visible, one visually distinct call-to-action button in the upper-right (*Add volunteer* for leaders, *Find a shift* for volunteers); the home page leads with the mission statement, impact statistics, and a call to action; a calm callout panel sits at the bottom — no pop-up asks |
| **6. Easy to scan** | Concise home pages; headings, bullet points, and short sentences; deeper detail on inner pages; master-detail layouts keep your place |

The full reasoning behind the colors, type, layout and accessibility choices is in
[docs/design-rationale.md](docs/design-rationale.md).

### User journeys

* **Coordinator, Monday morning:** Dashboard → "5 applicants to review" → Volunteers (already
  filtered) → Approve → back to the dashboard's *Shifts that need people* → open a shift →
  Smart Match → Sign up the top match.
* **Volunteer, finding a shift:** Home → *Recommended for you* → Sign up; or *Find a shift* →
  "Only shifts I can sign up for" → sort by Fit → Sign up. If a shift is unavailable, the reason
  is shown in plain words (too young, already booked, full).

### Accessibility (WCAG 2.2, AAA where it applies to a desktop app)

WCAG is written for web pages; for desktop software, W3C's WCAG2ICT guidance maps each
criterion to native apps. ServeSync targets **AA everywhere and AAA wherever it applies**, and
the color claims are checked by `tests/test_theme.py`, which computes the contrast ratios.

| Need | What ServeSync does | WCAG |
|---|---|---|
| Low vision | Text at 7:1 contrast or better in every theme; High contrast theme; text 85–200% (Ctrl+= / Ctrl+-); nothing clips | 1.4.6 AAA, 1.4.4 |
| Finding controls | Input borders, checkboxes, and focus rings at 3:1 or better; 2–3 px focus outline on everything | 1.4.11, 2.4.13 AAA |
| Motor / tremor | Every target at least 44 × 44 px, growing with text size | 2.5.5 AAA |
| Keyboard only | Every action works without a mouse; charts are navigable with arrow keys; Ctrl+K reaches any page or answer | 2.1.3 AAA |
| Screen readers | Accessible names on every control; changes announced through the platform screen reader without moving focus (polite vs. urgent, merged, never repeated); charts have text summaries and a matching table | 4.1.3, 1.1.1 |
| Vestibular / motion sensitivity | Motion only answers your action; *Reduce motion* removes it entirely | 2.3.3 AAA |
| Dyslexia | Optional Easy-read font (Atkinson Hyperlegible); optional extra letter and word spacing | 1.4.12, 1.4.8 AAA |
| Attention / cognitive load | *Simplified layout* hides secondary panels; plain-language messages; one call to action per screen | 3.1.5 AAA |
| Reading speed | Messages stay 6 s, 20 s, or until closed; pause while hovered; *Recent messages* keeps the last 30 | 2.2.1, 2.2.3 AAA |
| Color vision | Status always has words or a shape; chart values printed on every bar | 1.4.1 |
| Preference everywhere | Comfort settings follow the person's account; *Match my computer* follows the OS dark mode, live | — |

### Inclusion beyond the screen

* **Names and pronouns.** An optional *name they go by* is shown everywhere (the legal name
  appears only on safety records and service-hour records); pronouns are shown only if shared,
  and the assistant uses them ("She has 8 upcoming shifts") — otherwise it uses the person's name.
* **Access needs, never a barrier.** Volunteers may share needs (step-free access, seated tasks,
  near public transit, a quiet space, no out-of-pocket cost, remote); programs list what they
  offer. Smart Match ranks people whose needs a program doesn't list *after* everyone else, with
  the reason shown — nobody is ever hidden or refused. *Find a shift* shows fitting shifts first,
  with one click to see everything.
* **Socioeconomic access.** *No cost* and *near public transit* are first-class filters; volunteers
  without a car or spare money see programs that work for them. Students get a signed
  **service-hours record** PDF for school, scholarships, and job applications.
* **Shared computers.** Each person's settings load at sign-in, so a front-desk laptop works for
  everyone.
* **English and Spanish.** About 42 million people in the U.S. speak Spanish at home (41.8 million in 2019, U.S. Census Bureau), and many
  volunteers and families read it more comfortably. Every screen, message, report, PDF/CSV export,
  help page, date ("sáb 7 nov, 9:00 a. m.") and *Ask ServeSync* answer is available in Spanish.
  Choose **English | Español** on the sign-in screen or in *Settings*; the choice is saved per
  account, switches instantly, and the switch is labeled in both languages so anyone can find it.
  Names, program titles and other records people type stay exactly as entered.

### Reports (customizable output and analysis)

Pick a question (*Volunteer hours, Program impact, Shift attendance, Recruitment channels and referrals, Impact summary,
Certification expiry,* or one
person's *Service hours record*), then a period (presets including *This school year*, or custom
dates), and optionally a program or category. Each report shows four headline figures,
**plain-English insights** (for example, which weekday fills best and which fills least,
how much of the service the top fifth of volunteers gave, and which shifts have already started but
still have attendance to record), a bar
chart, a trend line, and a sortable table. **Columns** chooses what to show; **Export CSV** and
**Save PDF** contain exactly what you see. All five leader reports reconcile to the same total
hours — a test proves it.

### Ask ServeSync (interactive Q&A)

Press **Ctrl+K** and ask in plain English: *Who is free Saturday morning? How is the food pantry
doing? Which shifts need volunteers this week? How many hours has Priya served? How do I export a
report?* It works **fully offline** (conference Wi-Fi is unreliable, and volunteer data should stay
on the computer): questions are normalized and stemmed, dates ("this month", "in October"),
times ("weekday evenings"), people (typo-tolerant: "Pryia" → Priya) and programs are extracted,
and the intent is scored from weighted cue words. Every answer comes from live records, says what
it understood, offers a button to the right page, and suggests follow-ups. Volunteers can only ask
about themselves. Typing a page name instead jumps straight there. It understands **Spanish** too —
*¿Quién está libre el sábado por la mañana?*, *¿Cuántas horas tengo este mes?*, *¿Cómo exporto un
informe?* — with or without accents, and answers in the interface language.

![High contrast at 150% text](docs/screenshots/high-contrast.png)

---

## Data model

```
volunteers ─┬─< volunteer_skills >── skills ──< opportunity_skills >─┬─ opportunities
            ├─< volunteer_availability                               │
            ├── user_accounts (VOLUNTEER role)                       │
            └─< assignments >── shifts >─────────────────────────────┘
```

| Table                    | Purpose                                                        |
|--------------------------|----------------------------------------------------------------|
| `volunteers`             | People, contact info, recruitment status and source            |
| `skills`                 | Shared skill catalogue (case-insensitive, no duplicates)       |
| `volunteer_skills`       | Skills each volunteer has (many-to-many)                       |
| `volunteer_availability` | Weekly availability: weekday × morning/afternoon/evening       |
| `opportunities`          | Programs and events, category, minimum age, status             |
| `opportunity_skills`     | Skills each opportunity needs                                  |
| `shifts`                 | Dated time blocks with a volunteer capacity                    |
| `assignments`            | Sign-ups and attendance outcomes, hours served                 |
| `user_accounts`          | Sign-in identities and roles (hashed passwords only)           |
| `opportunities.story_video_url` | Optional story video link (added in schema version 2)   |
| `volunteers.referred_by`, `hour_goal`, `hour_goal_due` | Who invited a volunteer; their personal goal (schema version 4) |
| `opportunities.impact_unit`, `shifts.impact_amount` | What a program measures; what a shift achieved (schema version 5) |
| `volunteer_certifications`, `opportunity_certifications` | Certifications held, with expiry dates; certifications a program requires (schema version 5) |
| `shift_roles`, `assignments.role_id` | Roles within a shift, each with a capacity and optional skill; the role each sign-up fills (schema version 6). A trigger rejects a role from another shift |
| `waitlist`, `notices` | People waiting for a full shift, oldest first; Home-page notices stored as *what happened*, worded in the reader's language when shown (schema version 6) |
| `volunteer_certifications.kind`, `issued_on` | Certification or waiver, and its issue date (schema version 6) |
| `change_log`, `deletion_requests` | Who changed what and when (codes, not values); volunteers' requests to remove their details, one open request each (schema version 9) |
| `issued_documents` | Every service record and certificate saved as a PDF, by its verification code (schema version 8) |
| `announcements` | A leader's note to one program or one shift (exactly one, enforced by a `CHECK`) (schema version 7) |
| `assignments.checked_in_at`, `checked_out_at` | Kiosk arrival and departure; check-out can't come before check-in (schema version 7) |
| `app_settings`           | Organization name, mission statement, value of a volunteer hour, accessibility |
| `volunteer_participation`| *View:* hours, attendance, no-shows, reliability per volunteer |
| `shift_fill`             | *View:* spots filled per shift                                 |

**Records are never silently lost.** Volunteers, shifts, and opportunities that have sign-up
history cannot be deleted (`ON DELETE RESTRICT`); leaders archive them instead (Inactive / Closed),
so hour totals and reports stay accurate.

---

## Data structures and variable scope

Each kind of data uses the structure that fits how it's used:

| Structure | Where | Why this one |
|---|---|---|
| `@dataclass(frozen=True, slots=True)` | `models/` (for example `Shift`, `ShiftOverview`, `Certification`) | A record can't be changed by accident after it passes validation; `slots` keeps each object small |
| `@dataclass(slots=True)` with validation in `__post_init__` | `models/volunteer.py` `Volunteer` | An invalid volunteer can never exist in memory, because the checks run when the object is built |
| `frozenset[str]` | `Volunteer.skills`, `Opportunity.required_skills`, `required_certifications` | No duplicates, can't change, and "does this person have the skill?" is a fast set lookup |
| `frozenset[AvailabilitySlot]` | `Volunteer.availability` | A set of (weekday, time of day) pairs; "free Saturday morning?" is one membership test |
| `list[...]` | Repository results such as `list[Shift]`, `list[RoleOverview]` | Ordered rows that screens sort, filter and page through |
| `dict[str, str]` | `ValidationError.errors` | Field name → message, so a form shows every problem at once next to the right field |
| `defaultdict` and `Counter` | `services/reports/analytics.py` | Totals per volunteer, week or channel without "is the key there yet?" checks |
| `tuple[...]` | `Palette.chart`, `Palette.factors`, report rows | Fixed-length, read-only series that can't be changed by mistake |
| `Enum` | `VolunteerStatus`, `UserRole`, `Theme`, `Permission` | A status can only be one of its legal values, never a misspelled string |
| `date`, `datetime`, `float`, `int`, `bool` | Every model field | The right type for each value; dates are stored as ISO-8601 text so SQL sorts them correctly |

**Variable scope.** Values live in the narrowest place that needs them: local variables for
calculations inside a function, instance attributes for a service's dependencies or a screen's
widgets, and `UPPER_CASE` constants at module level for fixed values (such as `MIN_TARGET` or
`CODE_ALPHABET`). There are no `global` statements. The only app-wide state is the interface
language (`core/i18n.py`) and the current look (`ui/theme.py`), because every screen needs them
while it draws. Each is one private, typed instance (`_CurrentLanguage`, `_CurrentLook`), changed
only through `set_language()` / `apply_appearance()` and read only through `current_language()`,
`current_palette()` and friends.

---

## Input validation

Every input passes two levels of checks before it can be saved:

| Level         | Question it answers          | Examples                                                                 |
|---------------|------------------------------|--------------------------------------------------------------------------|
| **Syntactic** | Is it shaped correctly?      | Email format, phone digits, `MM/DD/YYYY` dates, whole numbers            |
| **Semantic**  | Does it make sense?          | Birth date not in future; 911 is not an area code; Feb 30 doesn't exist; shift ends after it starts and is ≤ 12 h; minors need a guardian contact; opportunity minimum age can't go below the organization's |

Forms receive **every** problem at once (field → message), so users fix everything in one pass.
The database repeats the critical rules as `CHECK`, `UNIQUE`, and foreign-key constraints.

---

## Business rules (service layer)

| Area         | Rules enforced                                                                          |
|--------------|-----------------------------------------------------------------------------------------|
| Sign-in      | Generic error message; equal timing for unknown users; 5 failures → 15-minute lockout; passwords re-hashed automatically if the cost is raised |
| Roles        | Administrator: everything. Coordinator: volunteers, programs, scheduling, attendance, reports. Volunteer: only their own profile, sign-ups, and hours |
| Pipeline     | Applicant → Active or Inactive; Active ↔ Inactive. Archiving cancels upcoming sign-ups (history kept) |
| Programs     | Draft → Open → Closed (and back to Open). Never back to Draft. Closing cancels upcoming sign-ups |
| Shifts       | Start in the future; frozen once started; capacity ≥ current sign-ups; rescheduling re-checks clashes and ages; weekly recurrence up to 52 weeks |
| Sign-ups     | Volunteer must be Active, old enough on the shift date, and not double-booked; program Open; shift not started or full; an open role must fit their skills; required certifications and waivers must be current on the shift date. Checked under a write lock so the last spot can't be taken twice |
| Roles        | A shift's capacity is always the total of its roles. One to twelve roles, unique names; a role can't shrink below or lose the people in it; a role's skill is required, not just preferred. With several roles, the shift is resized by resizing its roles |
| Waitlist     | Only for a full shift, and only for someone kept out by space alone. When a spot frees up (cancellation, archiving, more room), the longest-waiting person who still qualifies is signed up automatically and gets a Home notice; anyone who no longer qualifies keeps their place. Nobody moves up once the shift starts |
| Attendance   | Only after the shift starts; hours default to and never exceed the shift length; walk-ins allowed (age and clash rules still apply) |

### Smart Match (intelligent feature)

Ranks eligible volunteers for a shift — or open shifts for a volunteer — from 0 to 100, and
explains every score in plain English.

| Factor             | Points | Earned by                                                       |
|--------------------|--------|-----------------------------------------------------------------|
| Availability fit   | 30     | Volunteer listed that weekday and time of day                   |
| Skill fit          | 30     | Share of the program's needed skills the volunteer has          |
| Reliability        | 20     | Attended ÷ (attended + no-shows); newcomers get a neutral 70%   |
| Program experience | 10     | Has served this program before (3+ times = full points)         |
| Fair share         | 10     | Light recent load — spreads opportunities and prevents burnout  |

Hard rules (age, status, double-booking, capacity) are filtered out *before* scoring, using the same
rule the sign-up screen uses. "Recommended for you" shows at most two shifts per program for variety.

### Recruiting, check-in, goals, results, and certifications

| Feature | What it does | Rules worth explaining |
|---|---|---|
| **Become a volunteer** | A public form on the sign-in screen, including *Who invited you?* | It can only create an Applicant, whatever is submitted. Anyone under 18 must give a parent or guardian as their contact. If someone seems to be on file already, the answer never says who |
| **Referrals** | The Recruitment report adds *Referred* and *Top referrer* columns for each channel, a headline count, and a chart of who brings in the most volunteers | Names are typed freely, so "Priya Patel" and "priya  patel" count as one person (case and extra spaces are ignored) |
| **Check-in kiosk** | *Dashboard > Open check-in kiosk* turns a laptop into a full-screen welcome desk: find your name, tap to check in, tap again to check out | Opens 30 minutes before a shift and closes when it ends. Large touch targets, both languages. Shows only a first name and last initial. Hours come from the two times: only time inside the shift counts, rounded to the nearest quarter hour, at least a quarter hour. Only the leader's password closes it |
| **Announcements** | *Announce* on a shift or a program | Everyone signed up for it sees the note on Home (1 to 500 characters; only open programs; not after the shift ends). ServeSync never sends messages itself |
| **Tomorrow's reminders** | *Dashboard > Tomorrow's reminders*: everyone on the next day's shifts with phone, email, program, role and time | Any day can be chosen. *Export CSV* is protected against spreadsheet formula injection |
| **Add to calendar** | Saves any shift as a standard `.ics` file (RFC 5545) for Apple, Google or Outlook calendars | Text is escaped and long lines folded at 75 bytes, as the standard requires; times are local to where the shift happens |
| **Paper sign-in sheet** | *Print sign-in sheet* saves a PDF with each person's name, role and phone, columns for time in, time out and signature, and empty rows for walk-ins | The fallback for a day without the laptop |
| **Hour goals** | A volunteer sets hours and a date on *Home*, then sees a progress bar, the weekly pace needed, and a projected finish date. The kiosk reports progress too | Counts from August 1. The projection uses the pace so far (hours per day since August 1); with no hours yet, it says so instead of guessing. The date must be after today. Only that person or a leader can change it. A finished goal turns emerald |
| **Milestone certificates** | At 25, 50 and 100 hours, *My hours* offers a one-page certificate PDF | Dated by the shift that crossed the milestone. Only reached milestones can be printed |
| **Verification codes** | Every service-hours PDF and certificate carries a code such as `K7Q2-9XFM`; leaders type it into *Reports > Verify a record* | Codes are random (not derived from the data), 8 characters from an alphabet without 0/O/1/I/L, stored with what the document said. Verification shows the person, the hours as issued, and whether that period has since been corrected. Try the demo codes **RVBD-7K2M** (Priya's service record) and **HQ5M-TZPA** (her 50-hour certificate) |
| **Results and impact summary** | A program names what it measures (*families served*); leaders enter the number on the roster when recording attendance; the *Program impact* report shows each program's result, and the *Impact summary* report saves as a one-page PDF for any date range, with *Sections* to choose what it includes | A result can only be recorded after the shift starts. Missing results are reported, never guessed |
| **Certifications and waivers** | A program can require a certification or a signed waiver; leaders record each person's type, issue date and expiry date | A hard rule inside the one shared `signup_blockers` check, so manual sign-up, Smart Match, and Autopilot all enforce it; walk-ins and the kiosk check it too. It must still be valid on the day of the shift. The issue date can't be in the future or after the expiry. Volunteers can't certify themselves. The Dashboard lists what runs out in 30 days; the *Certification expiry* report covers what has expired or runs out within 90 days |
| **Roles within a shift** | *Edit roles* splits a shift into jobs (Registration x4, Water station x12, First aid x2 needing First Aid/CPR) | Volunteers pick a role when they sign up; ServeSync suggests the one that uses their skills. Smart Match and Autopilot place people by skill and never overfill a role. The roster is grouped by role |
| **Waitlist** | *Join waitlist* on a full shift | The next person who qualifies is signed up when a spot opens, and finds a note on Home. Leaders see who is waiting on the roster |

Every result in the demo is sample data calculated from attendance.

### Help built in

| Feature | What it does |
|---|---|
| **How ServeSync addresses the topic** | *Help > How ServeSync addresses the topic* maps each phrase of the FBLA prompt (recruit, organize, manage, coordinate, manage service opportunities, maintain records, monitor participation, the needs of volunteers and of leaders) to the screens that do it |
| **First-run tour** | A short tour for each role (leaders: 8 steps; volunteers: 6) on first sign-in. It's a card in the corner, not a pop-up: the page stays usable, the control it describes is outlined, each step is read aloud by screen readers, and *Skip tour* (or Esc) ends it. *Help > Take the tour* replays it |
| **The ? button** | In the header on every page: what this page is for, in a few lines, with a link to all help topics |
| **Ask ServeSync** | Help articles for every feature, in English and Spanish, found by plain questions (Ctrl+K) |

![First-run tour](docs/screenshots/tour.png)

### Data and trust

| Feature | What it does | Rules worth explaining |
|---|---|---|
| **Import from CSV** | *Volunteers > Import* reads a spreadsheet saved as CSV and previews every row with exactly what to fix (line number and field) | Each row passes the same checks as the volunteer form, plus: no two rows share an email, and nobody already on file is added twice. Nothing is saved until every row is ready; then all rows are saved in one transaction. English or Spanish headings, extra columns skipped (and listed), UTF-8 or Excel's Windows encoding. *Save template* gives the headings |
| **Backup and Restore** | *Settings > Back up* writes one `.zip` with a consistent snapshot of the database (SQLite's online backup), every program photo, and a manifest | *Restore* checks the file first: a ServeSync backup, intact (`PRAGMA integrity_check`), not from a newer version, with the core tables and an active administrator. Older backups are upgraded by the normal migrations. Everyone is signed out afterward |
| **Change history** | *Settings > Change history* (administrators): who changed what, and when, searchable by name or user and filterable by kind of record | Stored as codes (action, record type, field names), so it reads in either language. It names changed fields but never copies their values, so it isn't a second copy of personal data |
| **Privacy** | Volunteers: *My profile > Download my data* (a readable JSON file of everything held about them) and *Request deletion*. Administrators complete or decline requests in *Settings* | Someone with no service history is deleted outright. For anyone else, every personal detail is removed (name, contact, birthday reduced to the year, skills, availability, certifications, sign-in, and their name in the change history) but the hours stay, so totals still add up. One open request per person (a database index) |

### Learned from the market (logged hours, feedback, waivers, confirmations, groups, email)

We compared ServeSync with nine volunteer platforms nonprofits pay for (Digital Cheetah,
VolunteerHub, Galaxy Digital, Better Impact, Bloomerang Volunteer, Volgistics, CERVIS, Track It
Forward, and SignUpGenius) and added the features small organizations rely on that ServeSync was missing. The
full comparison is in [docs/competitive-analysis.md](docs/competitive-analysis.md).

| Feature | Where | Rules |
|---|---|---|
| **Logged hours** | Volunteers: *My profile > Log hours*. Coordinators: *Volunteers > Review logged hours* | For service outside a scheduled shift. Up to 12 hours, already happened, with a description. Volunteers can withdraw a report until it's reviewed; declining needs a reason the volunteer sees; nobody reviews their own. Approved hours count toward the hour goal and the leaderboard. Hours a coordinator enters are approved at once |
| **Shift feedback** | Volunteer Home asks "How did it go?" after a shift; *Programs* shows each program's average and every comment | 1 to 5 plus an optional comment, only from the person who served, for shifts in the last 30 days. Rating again replaces the earlier rating |
| **Liability waiver** | Administrators paste it in *Settings*; volunteers sign before their first sign-up; status on every profile | Signed by typing one's full name (any case or spacing). Required only when volunteers sign *themselves* up, so a coordinator can still schedule someone by phone. Renews after 365 days or whenever the wording changes (a fingerprint of the text is stored with each signature) |
| **Confirmations** | Volunteer Home: *Confirm I'm coming*; the shift roster shows *Confirmed* or *Not yet* | Only your own upcoming sign-up, in the 7 days before it starts |
| **Leaderboard** | Volunteer Home: *Top volunteers this month*; opt in or out in *My profile* | Nobody appears unless they choose to; shown as first name and last initial; active volunteers only; shift hours plus approved logged hours this month |
| **Duplicate program** | *Programs > Duplicate* | Copies every detail into a new Draft named "Copy of ..." so a repeat event takes seconds |
| **Group sign-ups** | Any shift's roster: *Add group* | A team signs up as one entry: name, 2 to 50 people, a contact. Holds one spot per person in one role, so a group must fit the open spots; cancelling gives the spots to the waitlist; attendance credits each member the shift's length, counted in *Hours this month* |
| **Email** | Shift roster: *Email > Everyone signed up* or *Thank everyone who came*; Smart Match: *Invite them by email* | Written in the current language and opened in the coordinator's own mail app, never sent by ServeSync. Volunteers are always in Bcc; repeated addresses are removed; with no mail app, everything is copied to the clipboard |

### Staffing Studio (look ahead, then act)

Smart Match answers "who is best for this shift?" Staffing Studio answers the coordinator's bigger
questions, on one leaders-only page, over the next two weeks.

| Tool | Question | How it works |
|---|---|---|
| **Autopilot** | How do I staff everything at once? | Shares people *across* shifts with a greedy heuristic: the shift with the least slack (strong candidates minus open spots) chooses first. It only drafts people who score 60 or more, are usually free, and have no access gap; drafts at most 2 shifts per person, never overlapping; and takes 2 score points per hour already planned, so work is spread fairly |
| **Attendance forecast** | Which shifts may come up short, even if they look full? | Expected turnout is the sum of each signed-up person's show-up rate (newcomers count as 70%). At least 75% of capacity is *On track*, at least 50% is *Watch*, and less is *At risk*. Always shown in words as well as color |
| **Worth a personal invitation** | Who has quietly stopped coming? | Active volunteers with service history, nothing upcoming, and 45+ days away, most hours first, each with the shift Smart Match rates best for them |

A person stays in charge. Autopilot saves nothing until the coordinator approves; each line says who,
where, and why; any line can be unticked; every sign-up still passes the normal rules; and *Undo last
approval* reverses the batch. If something changed since the draft, that one sign-up is skipped and
explained. ServeSync doesn't send messages, so the coordinator tells each person. The forecast and
thresholds are transparent rules of thumb based on past attendance, not a trained statistical model.

![Staffing Studio](docs/screenshots/staffing.png)

| | |
|---|---|
| ![Roster grouped by role](docs/screenshots/roster-roles.png) | ![Tomorrow's reminders](docs/screenshots/reminders.png) |
| ![CSV import preview](docs/screenshots/import.png) | ![Change history](docs/screenshots/change-history.png) |
| ![How ServeSync addresses the topic](docs/screenshots/topic.png) | ![Sign-in](docs/screenshots/sign-in.png) |

![Check-in kiosk](docs/screenshots/kiosk.png)

![Impact summary](docs/screenshots/impact-summary.png)

---

## How we built it

* **Planning.** We broke the prompt into its phrases (see the table at the top), wrote the user
  journeys for a coordinator and a volunteer, and listed the screens each one needs.
* **Layers first.** The data model and validation came first, then the business rules as services
  with tests, and the interface last, so every screen was built on rules that were already proven.
* **Phases.** The work went in seven phases (visual design, recruit, organize and manage,
  coordinate and monitor, volunteer and leader value, data and trust, instructions and polish).
  Each phase ended with all tests passing, a commit, and screenshots reviewed on light, dark,
  high-contrast and Spanish screens.
* **Version control.** Git and GitHub, with a branch and pull request for each larger piece of
  work, so both teammates could review changes before they reached `main`.
* **Testing.** Every new rule got automated tests; the interface tests click and type into real
  windows. `build_mac.command` refuses to build the app unless every test passes.

### Code conventions

* **Comments.** Every module, class and public function has a docstring that says what it is for
  and, where it isn't obvious, *why* (the rule it enforces or the problem it avoids). Ruff's `D1`
  rules fail the checks if one is missing. Inline comments explain decisions, not syntax.
* **Naming.** PEP 8: `snake_case` functions and variables, `PascalCase` classes, `UPPER_CASE`
  constants, and a leading `_` for anything private to its module or class. Names say what a value
  means (`open_spots`, `hour_goal_due`), not its type.
* **Formatting.** `ruff format` keeps every file in one consistent style; lines are at most 120
  characters.
* **Spelling.** `tests/test_spelling.py` checks every English message on screen against the
  system dictionary, so a typo fails the build.

---

## Quality checks

| Check                    | Result                                     |
|--------------------------|--------------------------------------------|
| `python -m pytest`       | 651 tests pass (business logic in seconds; interface tests drive real windows) |
| Test coverage            | 83% of the whole code base, interface included (`pytest --cov=servesync`) |
| `ruff check .`           | No lint issues                             |
| `mypy` (strict mode)     | No type errors in all 116 files, interface and tests included |
| Docstrings               | Every public module, class and function documented (`ruff` rule `D1`) |
| Spelling                 | Every English message checked against the system dictionary (`tests/test_spelling.py`) |
| Contrast                 | Every text color ≥ 7:1, every boundary ≥ 3:1, in all themes (`tests/test_theme.py`) |
| Standalone build         | `ServeSync --check` passes on the built app with no Python installed |

Run them all: `python -m pytest && ruff check . && mypy`

---

## Where data is stored

ServeSync never writes next to its own program files (which can be read-only once installed).

| System  | Location                                    |
|---------|---------------------------------------------|
| Windows | `%APPDATA%\ServeSync\servesync.db`          |
| macOS   | `~/Library/Application Support/ServeSync/`  |
| Linux   | `~/.local/share/ServeSync/`                 |

Override with the `SERVESYNC_DATA_DIR` environment variable or `--data-dir`. Logs are in the
`logs` subfolder and program photos in the `photos` subfolder.

---

## Third-party software and licenses

| Component                 | Use                          | License                                   |
|---------------------------|------------------------------|-------------------------------------------|
| Python 3 standard library | Language runtime, `sqlite3`, `hashlib` | Python Software Foundation License |
| SQLite                    | Embedded database engine     | Public domain                             |
| PySide6 (Qt for Python)   | Desktop user interface       | LGPL v3 (used unmodified, as a library)   |
| Atkinson Hyperlegible     | Easy-read font option (Braille Institute) | SIL Open Font License 1.1 (`ui/assets/licenses`) |
| Figtree                   | Interface font (The Figtree Project Authors) | SIL Open Font License 1.1 (`ui/assets/licenses`) |
| Lucide icons              | Icon set                     | ISC License (`ui/assets/licenses`)        |
| pytest-qt                 | Interface tests (development only) | MIT                                 |
| PyInstaller               | Builds the standalone app (development only) | GPL v2 with bootloader exception — the built app may be distributed under any license |
| pytest, ruff, mypy        | Testing and code quality (development only)  | MIT                       |

No templates, starter kits or sample projects were used, and no code was copied from other projects; every file was written for ServeSync. The ServeSync logo and all category artwork are original.
No copyrighted images or trademarks are used; program photos are added by each organization.

## Sources

- Independent Sector & Do Good Institute (University of Maryland), *Value of Volunteer Time*,
  released April 21, 2026: national value of $36.14 per volunteer hour (2025 wage data).
  https://independentsector.org/research/value-of-volunteer-time/
- OWASP, *Password Storage Cheat Sheet* (PBKDF2-HMAC-SHA256 at 600,000 iterations).
  https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html
- North American Numbering Plan Administrator — area code and N11 service code rules.
  https://www.nanpa.com/
- U.S. Census Bureau, *Language Use in the United States: 2019* (American Community Survey Reports,
  ACS-50, 2022): 41.8 million people age 5 and older spoke Spanish at home.
  https://www.census.gov/content/dam/Census/library/publications/2022/acs/acs-50.pdf
- W3C, *Web Content Accessibility Guidelines (WCAG) 2.2* and *WCAG2ICT* (applying WCAG to
  non-web software). https://www.w3.org/TR/WCAG22/ and https://www.w3.org/TR/wcag2ict-22/
- OWASP, *CSV Injection* — why exported text cells starting with `=`, `+`, `-`, `@` are escaped.
  https://owasp.org/www-community/attacks/CSV_Injection
- IETF RFC 2606 — `example.org` is reserved for documentation, used for all demo emails.
  Demo phone numbers use the 555-0100 to 555-0199 range reserved for fictional use.

All people, organizations, and addresses in the demo data are fictional.
