# Phase 12: Arrival & Student Life, completion report

Date: 13 December 2026. Project folder: `D:\Globify`.

## Please read first

- **Students see no emergency number yet.** Six records with a number are loaded: three for Germany and three for the United Kingdom. Each number stays hidden until an administrator compares it with the official page and presses Verify. Until then, students see a link to the official source. Do this first, in Admin > Arrival and student life.
- **No arrival record is verified.** All 51 starter records show "Awaiting verification". I read each official page on 13 December 2026, but the check is yours to make.
- **Only Germany and the United Kingdom have records.** Other destinations get the general checklists, the planner and the student's own records. Their official sections say "Not recorded".

## 1. Features implemented

- **Arrival dashboard:** destination, city, university, arrival date, accommodation, flights, visa status, progress for three checklists, upcoming tasks, First 30 Days, important contacts and living budget.
- **Checklists:** before you travel, on arrival and local setup. Students can tick and untick, set dates, write notes, hide and restore suggestions, and add their own tasks. Administrators can add tasks per destination.
- **First 30 Days planner:** first 24 hours, first week, second week, and third and fourth weeks. Suggested dates count from the student's arrival and move with it.
- **Accommodation workspace:** students record and compare their own options, with cost per month, deposit, distance and six safety checks. There are no listings.
- **Flights and airport:** the student's own flights, warnings when dates do not match, customs and border records, and official airport websites.
- **Living guide:** registration, transport, SIM and internet, banking, healthcare, daily life, work and community. Every page names what is not recorded. Globify's own general advice is in a separate, labelled block.
- **Emergency center:** in the sidebar, with a clear warning that Globify is not an emergency service.
- **Reuse:** Country and University Intelligence, Visa Center rules, Budget Planner estimates and the Deadline Center are read where they already live. Nothing is copied.
- **Starter data:** 48 checklist tasks (43 general, 2 for Germany, 3 for the United Kingdom), 9 airports and 51 sourced records.

## 2. Files created

- `app/models/arrival.py`, `app/services/arrival.py`, `app/services/arrival_data.py`, `app/arrival_content.py`
- `app/forms/arrival.py`, `app/forms/arrival_admin.py`, `app/arrival_resources.py`
- `app/routes/student_arrival.py`, `app/routes/admin_arrival.py`
- `app/templates/macros/arrival.html`, `app/templates/student/arrival/` (14 templates), `app/templates/admin/arrival_center.html`, `app/templates/admin/arrival_preview.html`
- `app/static/css/arrival.css`
- `seed_data/arrival_information.py`
- `migrations/versions/a113d49eb133_arrival_and_student_life.py`
- `tests/test_arrival.py`, `tests/test_arrival_pages.py`, `PHASE_12_REPORT.md`

## 3. Files modified

- App: `app/__init__.py`, `app/navigation.py`, `app/admin_resources.py`, `app/models/__init__.py`, `seed.py`
- Services: `visa.py`, `deadlines.py`, `reminders.py`, `admin_crud.py`
- Routes: `student.py`, `student_deadlines.py`
- Templates: student `dashboard.html`, `roadmap.html`, `deadlines/detail.html`; public `country.html`; admin `resource_list.html`; `macros/admin.html`
- Styles and script: `deadlines.css`, `admin.css`, `main.js`. The script now scrolls a tab row to the current tab on a phone, on every page that has tabs.
- Tests: `test_migrations.py` and `test_schema_check.py` now name the new migration. One migration test was added and none was removed.
- `README.md`

## 4. Models

| Reference information | Student records |
|---|---|
| `ArrivalAirport`, `ArrivalGuide`, `ArrivalChecklistItem` | `ArrivalPlan`, `ArrivalFlight`, `ArrivalStay`, `ArrivalTask`, `ArrivalLink`, `ArrivalContact` |

The database allows one plan per student and destination, one saved state per suggested task, and no duplicate links, and refuses negative costs.

## 5. Migrations

`a113d49eb133`, built on `45fb18b4c5fd`. It adds 9 `arrival_` tables and changes no existing table. A test checks that it can be reversed. It is applied to `instance/globify.db`, and `flask check-db` reports that the schema matches the code. The row count of every existing table is unchanged.

Backups: `instance/backups/globify-20261213-194516.db` (before Phase 12) and `globify-20261213-202344.db` (just before the migration).

## 6. Routes added

| Route | Purpose |
|---|---|
| `/student/arrival` | Dashboard, or start a plan |
| `/student/arrival/plans` (POST), `/<id>/details`, `/<id>/delete` (POST) | Create, edit, delete a plan |
| `/student/arrival/<id>/checklist`, `/first-30-days` | Checklists and planner |
| `/student/arrival/<id>/tasks` and `/<key>/status`, `/edit`, `/delete` (POST) | Task changes |
| `/student/arrival/<id>/travel`, `/flights/new`, `/flights/<row>` | Flights and airport |
| `/student/arrival/<id>/accommodation`, `/new`, `/<row>` | Accommodation |
| `/student/arrival/<id>/guide/<topic>` | Living guide |
| `/student/arrival/<id>/links/<topic>`, `/contacts`, `/<kind>/<row>/delete` (POST) | Saved links and contacts, and deleting a row |
| `/student/arrival/emergency` | Emergency center |
| `/admin/arrival`, `/admin/arrival/preview` | Verification queue with coverage, and student preview |
| `/admin/arrival/<type>/<id>/status` (POST) | Publish, unpublish, mark outdated |
| `/admin/arrival_guides`, `/admin/arrival_airports`, `/admin/arrival_items` | List, add, edit, delete, verify |

## 7. Student functionality

A student chooses a destination, or accepts one suggested from an accepted application or visa case. They then add a university, city, airport and arrival date, work through the checklists and planner, record flights and accommodation, read the guides, and save links and contacts. The main dashboard, roadmap, country pages and sidebar link to the section. Arrival dates appear in the Deadline Center with the usual in-app reminders.

## 8. Admin functionality

Admin > Arrival and student life lists records awaiting verification with emergency numbers first, and also those due for review, outdated, verified and unpublished, plus coverage per destination. Administrators can add, edit, delete, verify, publish, unpublish and mark outdated. Changing checked text needs a new check date. The preview shows what a student with a chosen university, airport, nationality or visa category sees.

## 9. Security measures

- Student pages need a student account and admin pages need an administrator.
- Another student's plan gives "not found", the same as one that does not exist.
- No admin or expert page shows plans, flights, accommodation, notes or contacts.
- CSRF tokens on every form, and changes only by POST.
- Dates, lengths, choices and amounts are validated, and text is escaped.
- Saved links must be web addresses. Unsafe ones are refused, and external links open isolated from Globify.
- Work rules limited to another nationality or visa type are not shown to the student. The page only says that such records exist.

## 10. Dedicated test results

`python -m pytest -q tests/test_arrival.py tests/test_arrival_pages.py`: **88 passed, 0 failed**. They cover all 22 areas you listed. The regression area is also covered by the full suite.

## 11. Full suite results

`python -m pytest -q .\tests`: **1243 passed, 0 failed** (8 min 8 s). Before Phase 12 there were 1154 tests. No application code was changed after this run started. I ran it with warnings hidden, so this result says nothing about warnings.

## 12. Known limitations

- **Empty sections.** Nothing is recorded for daily life or community in either country, for banking in the United Kingdom, or for SIM and internet in Germany. Other topics have some empty sections, such as Wi-Fi and transport at Munich Airport. The pages say so.
- **Police number for Germany:** recorded for Berlin only, because I could not open a page that states it for the whole country. That Berlin page was last edited in January 2022, so check it with a newer source.
- **Pages I could not open:** Indian missions in both countries, Deutsche Bahn, and the Edinburgh, Glasgow and Birmingham airports. They are not recorded.
- **No live services.** There are no flight schedules, fares, rental listings, telecom prices or events. Students enter their own.
- **Reminders are in the app only**, as in Phase 10. Daily delivery needs `flask send-reminders` to be scheduled.
- **On a phone,** the accommodation comparison table scrolls sideways.

## 13. Manual browser testing

I looked at these pages in a browser on a copy of your database. On desktop: dashboard, checklists, planner, travel, accommodation and its form, work guide, emergency center, admin queue, record list, edit form and preview. At phone width (390 pixels): dashboard, planner, accommodation, community guide and emergency center, with checks that the checklist, travel and accommodation form do not overflow sideways. I did not submit the new forms by hand. The automated tests cover that.

```powershell
venv\Scripts\python.exe run.py
```

1. Open http://127.0.0.1:5000 and sign in as a student. Open Arrival and student life, and start a plan for Germany.
2. Edit the plan: choose a university, an airport and an arrival date. The suggested dates in the checklists should follow it.
3. Tick a task, untick it, add a note, hide a suggestion and restore it. Add a task of your own.
4. Add a flight that lands on a different day. The dashboard should warn you and use the flight's date.
5. Add two accommodation options and compare them.
6. In First 30 days, give a task your own date. Check that it appears in the Deadline Center.
7. Open the Emergency center. No number should be shown yet, only official links.
8. Sign in as an administrator and open Admin > Arrival and student life. Open the source of an emergency record, compare it, and press Verify. The student page should now show the number.
9. Unpublish a record: it should disappear for students. Publish it again.
10. Sign in as a second student and open the first student's plan address. It should say "not found".
11. Repeat steps 2 to 7 in a narrow window (about 390 pixels).

Phase 13 has not been started.
