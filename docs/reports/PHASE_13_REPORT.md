# Phase 13 report: Personalized Student Command Center

Project: D:\Globify. Implemented 13 Dec 2026; corrected 13 Dec 2026 (read-only pages, see section 0). Only Phase 13 was implemented.

## 0. Corrections after review

- **Reminder delivery removed from the dashboard GET request.** `student.dashboard` used to call
  `reminders.deliver_for()` once a day when the page was opened (this came from Phase 10). It no longer does.
  Reminders are sent by the existing scheduled command `flask send-reminders` (`services/reminders.py`, unchanged).
  The Deadline Center's own delivery on opening was not changed, because it is outside Phase 13.
- **The three Phase 13 pages are read-only.** The dashboard, My next steps and My journey now use
  `_profile_to_read()`: a student without a profile row sees an empty profile, and no row is created
  (other student pages still use `_profile()`, which creates one, as before). The unused `reminders` import was removed.
- **Tests added** that listen to every SQL statement while the pages are opened and fail on any INSERT, UPDATE or
  DELETE; that opening the pages sends no reminder while `send_reminders()` still sends it once; and that a missing
  profile is not created. I checked these tests catch the problem by putting the reminder call back temporarily: they failed, as they should.
- README updated (section 9 lists the changes).

## 1. Features implemented

- **Dashboard rebuilt as the command center** (`/student/dashboard`), with a jump menu to each section.
- **Personalized welcome**: the student's name, the current journey stage (worked out from records) and the next action.
- **Eight overview cards**: saved universities, programs and scholarships; upcoming deadlines (past the date or due within
  30 days); applications in progress; pending documents (listed but not uploaded, or changes requested); visa status;
  arrival status. Each card is a count of real records and links to the module that owns it.
- **My next steps** (top 6 on the dashboard; full list at `/student/next-steps`, filterable by priority). Each step has a
  title, explanation, reason, priority (Critical, High, Medium, Low), deadline when there is one, status, and a link to
  the page where it is done. Sources:
  - dated items due within 30 days (past or within 7 days: Critical; within 14: High; otherwise Medium)
  - missing preferences and academic details
  - the requirement checker's actions (more than 2 "check the official page" actions become one step)
  - documents an adviser asked to change
  - application statuses (ready to submit, documents pending, interview) and saved programs with no tracked application
  - scholarships listed for the student's destination and level
  - the budget plan (missing, funding gap, incomplete)
  - proof of funds after an acceptance or with an open visa case
  - the visa checklist and incomplete visa records
  - the arrival plan (accommodation, late tasks, open tasks)

  Finished work is never listed. A step whose linked task (same `source_key`) is done is hidden. Each step appears once
  (an application with a dated target date is not listed again as "submit"). Urgent steps come first. A student with no
  preferences and nothing saved is asked only to complete the profile.
- **Application tracker**: built only from tracked `Application` rows, never from saved universities. Shows university, program,
  country, status (each existing status mapped to a label, nothing added), deadline (the student's target date or a
  verified official date), last updated, pending requirements and next action.
- **Journey timeline** (dashboard and `/student/journey`): 14 stages, each Not started, In progress, Completed or Needs attention,
  with the record behind it (for example "Preferred: Germany." or "1 target date passed before sending.").
- **Deadline alerts** from the Deadline Center: past the date, within 7 days, within 30 days, then later scholarship,
  application and other dates. Each date appears in one group only. It uses the Deadline Center's `local_today()` timezone handling.
- **Recommendations**: scholarships from the Scholarship Intelligence rules, always "Potential match" (never "eligible"),
  with reasons; universities and programs that match the profile preferences, each with a reason, and no invented rankings or fees.
  Saved and tracked items are left out.
- **Financial readiness**: the Budget Planner's first-year result for the latest plan. Without enough data it shows exactly
  "Not enough information to calculate financial readiness." No percentage is invented.
- **Eligibility readiness**: from the requirement checker, with confirmed and unverified rows, student-reported information
  and potential concerns. The existing "does not guarantee admission or funding" wording stays.
- **Visa readiness**: from the Visa Center: the case status as the student recorded it, documents ready vs required, and the next date
  and appointment. Approval is never assumed.
- **Arrival preparation** by area (accommodation, travel, airport, transport, banking, SIM, insurance, documents,
  local info), from the student's own arrival checklist.
- **Notifications**: the existing in-app notifications and unread count (read only).
- **Saved items**: universities, programs and scholarships from the shortlist.
- **Progress figures** (6): journey stages completed out of 14, profile fields, applications sent, core document types
  uploaded, visa documents ready, and arrival tasks done. Each shows "X of Y" and how it is counted. A figure without a total shows no
  percentage. The journey figure is not an average of the others.
- **Sidebar**: "My next steps" and "My journey" added under Overview.
- The layout works on desktop, tablet and phone (the tracker becomes cards), every section has an empty state, and there are no placeholder links.

## 2. Integrations (existing services reused, no duplicates)

`services/command_center.py` only reads, through: `deadlines` (student_items, local_today, dashboard_summary),
`requirements` (student_report), `documents` (coverage), `budget` + `exchange.latest()` (plans_of, calculate, awards_of),
`visa` (cases_of, case_guide, checklist, progress, important_dates, next_dates), `arrival` (plans_of, entries_of,
progress, days_until, accommodation_status, upcoming, suggestions), `scholarship_hub` (potential_matches,
card_matches, card_facts), `shortlist`, `roadmap` (completed_keys), `notification_service` (recent, unread_count),
`applications` (SUBMITTED_OR_LATER). No new models, services that copy existing logic, or tables.

## 3. New files

- `app/services/command_center.py`
- `app/templates/student/next_steps.html`
- `app/templates/student/journey.html`
- `app/templates/macros/command_center.html`
- `app/static/css/command_center.css`
- `tests/test_command_center.py`
- `tests/test_command_center_pages.py`

## 4. Modified files

- `app/routes/student.py`: the dashboard uses the command center and no longer sends reminders. Two new routes,
  `_profile_to_read()`, and 5 imports that became unused were removed.
- `app/navigation.py`: two sidebar links.
- `app/templates/student/dashboard.html`: rewritten as the command center. Existing sections kept: requirements
  summary, scholarships panel, tasks, documents and appointments.
- `README.md`: new "Student Command Center" section (including "Read-only pages"), corrected reminder wording in the
  Deadline Center section, test count and project structure.

## 5. Database changes and migration

None. No tables or columns were added and no migration was created. `instance\globify.db` was not touched, so no backup was needed.

## 6. Routes

| Route | Name | Access | Notes |
|---|---|---|---|
| `GET /student/dashboard` | `student.dashboard` | students only | rebuilt; no writes |
| `GET /student/next-steps` | `student.next_steps` | students only | new; optional `?priority=critical,high,medium,low` (anything else is ignored) |
| `GET /student/journey` | `student.journey` | students only | new; no writes |

## 7. Security checks

- All three routes sit on the student blueprint (`restrict_blueprint(bp, Role.STUDENT)`). If not signed in, they redirect to login. Experts and
  admins get 403, and inactive accounts can't open them (tested).
- Every query is filtered by `current_user.id`. Tests check that another student's applications, tasks, saved items and
  notifications never appear.
- The pages only accept GET, so there are no forms to protect with CSRF. The existing POST endpoints they link to keep their CSRF protection. The `priority`
  parameter is checked against a fixed list.
- The pages make no database writes (tested at the SQL level). Admin and expert areas are unchanged (tested).

## 8. Tests

- `tests/test_command_center.py` (32 tests): empty states for a new student, no invented percentages, priority by date, ordering, completed
  work removed, done tasks hide steps, no duplicates, program and university names, saved items vs applications,
  missing and rejected documents, tracker statuses, data isolation, journey states and evidence, rejection handling,
  financial readiness (no plan, gap, covered, unknown), eligibility concerns, scholarship labels, program
  recommendations, alert groups that don't overlap, visa readiness, arrival areas and late tasks, progress figures, withdrawn
  applications.
- `tests/test_command_center_pages.py` (22 tests): login required, 403 for experts and admins, inactive accounts, every page renders,
  honest new-student dashboard, data isolation, priority filter and invalid values, every internal link on the three
  pages opens, tracker, 14 journey stages, no reminders sent on opening (and the scheduled command still sends them once),
  no INSERT/UPDATE/DELETE on any of the three pages, no profile auto-created, own notifications only, sidebar links,
  admin and expert areas unchanged.

## 9. Test results

Run after the corrections, in a Linux cloud copy of D:\Globify (Python 3.13, same package versions):

- `python -m pytest -q tests/test_command_center.py tests/test_command_center_pages.py` → **54 passed**, 0 failed (39.9 s)
- `python -m pytest -q tests` → **1297 passed**, 0 failed (14 min 44 s). Before Phase 13: 1243 passed; the 54 new tests make up the difference.

On the Windows PC (D:\Globify, Python 3.14.3): see "Results on the Windows PC" at the end of this report (54 passed; 1297 passed).

## 10. Known limitations

- Students with several budget plans, visa cases or arrival plans see the most recent one on the dashboard, with a count of the others.
- Program and university recommendations use only preferred countries, degree level and fields. If those are not set, nothing is shown.
- Scholarship recommendations depend on scholarship records having a country and degree levels.
- Progress figures count records and cannot see work done outside Globify.
- The dashboard reads from every module on each visit. This was fast on demo data but has not been measured with large data.
- Since the dashboard no longer sends reminders, students get them only if `flask send-reminders` is scheduled (for example daily in
  Windows Task Scheduler) or when they open the Deadline Center.
- The layout was checked with headless Chrome screenshots, not on real phones or with a screen reader.

## 11. Needs real-world verification

- Official deadlines, visa rules, arrival information and scholarship details come from records that admins must verify on
  official pages. Most current records are empty or awaiting verification, and the dashboard says so.
- Application, visa and arrival statuses are what the student recorded. Globify does not check them with universities or embassies.
- Budget figures depend on the cost figures and exchange rates in the database. The dashboard does not refresh exchange rates.
- Set up the daily `flask send-reminders` task on the machine that will run Globify.

### Results on the Windows PC

Run on 14 December 2026, 00:05 to 00:23 (local time), with Python 3.14.3.

1. `venv\Scripts\python.exe -m pytest -q tests\test_command_center.py tests\test_command_center_pages.py`

   `54 passed, 47 warnings in 62.93s (0:01:02)`

2. `venv\Scripts\python.exe -m pytest -q .\tests`

   `1297 passed, 2129 warnings in 1005.92s (0:16:45)`

No tests failed and there were no errors in either run. The warnings shown are WTForms deprecation warnings about `SelectField` choices.
