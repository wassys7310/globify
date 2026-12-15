# Phase 10: Deadline Center, completion report

Date: 13 December 2026. Project folder: `D:\Globify`.

## 1. Features implemented

**Central deadline management**
- Universities, programs and scholarships now share the same deadline fields: type (application, document submission, intake and so on), title, description, intake, date, time zone, source URL, verification, last verified date and record status (active, outdated, inactive).
- The existing program and scholarship deadline tables were extended. Only university-wide deadlines needed a new table.
- Official dates are shown only when an administrator has verified them and the record is active. Personal dates are labelled "Your own date" or "Recommended date".

**Student Deadline Center** (`/student/deadlines`)
- Overdue, due today, approaching (14 days), upcoming and completed sections, plus important application dates.
- Filters by country, university, program, scholarship, intake, type and status.
- Month and week calendar with colour-coded categories, an upcoming list, navigation and a detail page for each date.
- Saved items with no verified deadline say so and link to the official page.

**Smart reminders**
- 60, 30, 14, 7, 3 and 1 days before, and on the day. Students choose their usual times and can set different times for one reminder.
- A database rule prevents the same reminder from being sent twice.
- Delivery is in Globify notifications only. The pages say that there are no emails or phone alerts.

**Preparation timeline**
- Seven suggested steps, counted from one recorded official deadline and labelled as recommendations.
- Students choose which steps to add. If the official date changes, the page offers to move the steps.

**Personal reminders**
- Create, edit, complete, delete and view history. They are ordinary tasks, so they also appear on the Tasks page.

**Administrators** (Admin > Deadline Center)
- Add, edit, verify, update the source, mark outdated, disable, and disable all expired records at once. Changes are in the audit log.
- Validation covers dates, time zones, related records, source links and duplicates. A changed date or source needs a new verification date.

**Integration**: student dashboard card, sidebar, public menu (replaces the "Soon" Deadline tracker), shortlist, comparison, and the university, program and scholarship pages.

### Existing behaviour that changed
- An overdue task now gives one notice instead of one every day.
- Tasks and application target dates are reminded at the chosen intervals. Before, tasks were reminded from two days before and target dates every day of the last week.
- Students with inactive accounts no longer receive reminders.

## 2. Files created and modified

**Created**
- `app/models/deadline.py`
- `app/services/deadlines.py`, `app/services/timeline.py`
- `app/forms/deadlines.py`
- `app/routes/student_deadlines.py`, `app/routes/admin_deadlines.py`
- `app/templates/student/deadlines/` (8 templates), `app/templates/macros/deadlines.html`, `app/templates/admin/deadline_center.html`
- `app/static/css/deadlines.css`
- `migrations/versions/b2a8f73d3d7f_deadline_center.py`
- `tests/test_deadlines.py`, `tests/test_deadline_pages.py`
- `PHASE_10_REPORT.md`

**Modified**
- App: `app/__init__.py`, `app/navigation.py`, `app/admin_resources.py`, `app/forms/admin.py`
- Models: `__init__.py`, `university.py`, `scholarship.py`, `student.py`, `task.py`
- Routes: `admin.py`, `student.py`
- Services: `reminders.py`, `tasks.py`, `admin_crud.py`, `catalog.py`, `university_hub.py`, `program_hub.py`, `scholarship_hub.py`
- Templates: student `dashboard.html`, `tasks.html`, `shortlist.html`, `compare.html`; `detail.html` for universities, programs and scholarships
- Tests: `test_homepage.py`, `test_migrations.py`, `test_schema_check.py` (see section 5)
- `README.md`

## 3. Database changes

Migration `b2a8f73d3d7f`, built on `ae2535b17230`, has been applied to `instance/globify.db`.
- New tables: `university_deadlines`, `reminder_log`.
- New columns on `program_deadlines` and `scholarship_deadlines`: type, title, time zone and record status.
- New columns on `tasks`: category, related program, university and scholarship, reminder times, and the official date a step was counted from.
- New column on `student_profiles`: `reminder_days`.

Row counts are the same as before the migration (959 programs, 113 scholarships, 220 universities, 23 tasks, 64 shortlist items, 24 applications, 24 users, 45 notifications). The migration can be reversed, which a test checks. Backup taken first: `instance/backups/globify-20261213-154841.db`.

## 4. Routes added

| Route | Methods | Purpose |
|---|---|---|
| `/student/deadlines` | GET | Overview and filters |
| `/student/deadlines/calendar` | GET | Month and week calendar |
| `/student/deadlines/item/<source>/<id>` | GET | Detail of one date |
| `/student/deadlines/timeline` | GET | Deadlines that can have a timeline |
| `/student/deadlines/timeline/<source>/<id>` | GET, POST | View a timeline and add steps |
| `/student/deadlines/timeline/<source>/<id>/update` | POST | Move steps after a date change |
| `/student/deadlines/reminders` | GET | Reminders and history |
| `/student/deadlines/reminders/new` | GET, POST | Create a reminder |
| `/student/deadlines/reminders/<id>/edit` | GET, POST | Edit a reminder |
| `/student/deadlines/reminders/settings` | POST | Save usual reminder times |
| `/admin/deadline-center` | GET | All official dates |
| `/admin/deadline-center/<source>/<id>/status` | POST | Mark outdated, disable, reactivate |
| `/admin/deadline-center/disable-expired` | POST | Disable all expired records |
| `/admin/university_deadlines` and `/new`, `/<id>/edit`, `/<id>/verify`, `/<id>/delete` | GET, POST | University deadline records |

Completing and deleting reminders uses the existing task routes.

## 5. Tests executed and results

| Run | Result |
|---|---|
| Complete suite before any change | 914 passed |
| New Deadline Center tests (`test_deadlines.py`, `test_deadline_pages.py`) | 136 passed, 0 failed |
| **Complete suite after the work** | **1052 passed, 0 failed** (12 min 49 s) |

The 138 added tests are the 136 above, one migration test and one menu link test. While the complete suite ran, only one template's column layout and the help text of one command were edited. The 136 new tests were run again afterwards and passed.

The new tests cover creating and editing, verification, filters, upcoming and overdue calculations, calendar data, reminder scheduling, duplicate prevention, student ownership, admin authorization and timelines.

**Existing tests that were edited.** None was removed.
- `test_migrations.py` and `test_schema_check.py` name the newest migration, so they now name the Phase 10 one. The budget planner migration test now stops at the Phase 9 revision, which is the migration it checks.
- `test_homepage.py` checked that planned menu items are marked "Soon". The Deadline tracker was the last planned item, so the check now uses an example item. A new test checks that the Deadline Center link works.

**Other checks**
- Main student and admin actions were run over HTTP against a running server, with real CSRF tokens, on a copy of the database.
- Screenshots from Edge were reviewed. Overview, month calendar and the admin list: desktop, tablet and phone. Detail page, timeline, dashboard card and admin form: desktop only. Reminders and the reminder form: tablet and phone. Week calendar: phone only.
- The timeline list was covered by tests but not looked at. Clicking through in a browser window was not done, because the browser pane was too slow. Section 7 covers that.

## 6. Remaining warnings and errors

- **Errors:** none known.
- **Warnings:** 1558, up from 1375. All are one deprecation notice from the WTForms library about how drop-down choices are passed. The project already had it. It needs attention only before upgrading to WTForms 3.4.
- `flask db check` and `flask check-db` report that the database matches the code.

## 7. Manual browser testing

Start the app, then open http://127.0.0.1:5000.

```powershell
venv\Scripts\python.exe run.py
```

1. Sign in as an administrator. Open Admin > Deadline Center and add a program deadline from a real official page, with its source URL and today's verification date.
2. Try to save the same record again, and one with a future verification date. Both should be refused.
3. Sign in as a student and save that program. Open Deadline Center: the date should appear as "Official deadline".
4. Try the filters, then the calendar: month, week, next, previous and today. Open a date.
5. Open Timeline, add two steps, and check that they read "Recommended date" and also appear under Tasks.
6. Add a personal reminder for tomorrow and reload the page twice. The bell should show one notification for it.
7. Edit, complete and delete the reminder. Check the history before deleting.
8. As the administrator, mark the record as outdated. The student should no longer see its date. Verify it again to bring it back.
9. Repeat steps 4 to 7 with a narrow window (about 390 pixels).

## 8. Known limitations

- **No official deadlines are recorded yet.** The database had none and none were invented. Official lists and timelines stay empty until an administrator adds and verifies dates.
- **Reminders are in the app only.** For daily delivery, schedule `flask send-reminders` once a day. This has not been scheduled. Otherwise reminders arrive when the student opens the dashboard or the Deadline Center.
- Time zones are shown as information. Days left are counted in the server's "today", or `REMINDER_TIMEZONE` if it is set.
- Deadlines are whole dates. Closing times can go in the description.
- Intakes are free text, so "Autumn 2027" and "September 2027" are separate filter values.
- Visa steps are general preparation dates. Official visa processing times are not recorded.
- Disabling an expired record also removes it from students' past dates.

Phase 11 has not been started.
