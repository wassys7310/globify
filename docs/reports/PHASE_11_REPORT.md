# Phase 11: Visa Center, completion report

Date: 13 December 2026. Project folder: `D:\Globify`.

## Please read first

- **No visa record is verified.** All 75 starter records show "Awaiting verification" until an administrator compares them with the official page and presses Verify.
- **The German records need extra care.** The websites of the German missions and the Federal Foreign Office refused my page reader. Those records come from a search engine's summary of the mission's pages. GOV.UK and DAAD pages were read directly. Each record's admin notes say which applies.
- **GOV.UK disagrees with itself on living costs.** `gov.uk/student-visa/money` gives £1,203 a month (£1,570 in London). The financial evidence guidance, last updated 31 December 2025, gives £1,171 (£1,529 in London). Globify shows £1,203, from the Phase 9 cost figure. Check this one first.

## 1. Features implemented

- **Requirements by nationality, destination, visa category and study level.** An Indian and a Nepalese student see different requirements for Germany. A nationality with nothing recorded sees only official links, never another nationality's rules.
- **Visa information per combination:** eligibility, admission and language, health insurance, procedure, fees, processing time, appointment, biometrics, interview, after approval, and official links. Missing information is shown as not recorded.
- **Document checklist** with 13 document types, conditions, progress, expiry dates, notes and links to the student's own uploaded files.
- **Financial requirements:** the official minimum and the estimated living expenses are separate values with separate sources. Both can come from the Phase 9 planner.
- **Application tracker** with the 11 requested statuses, dates, appointment, private notes and history.
- **Interview practice** with 18 questions on 7 topics and private answers. They are labelled as Globify practice material, not official questions.
- **Deadline Center integration:** appointment, document, target, arrival and document expiry dates. They are read from the application, not copied, so reminders are not duplicated.
- **Source management:** source, verification date, next review, status and admin notes on every record. Nothing is verified automatically.

**Starter data loaded:** 199 nationalities, 18 practice questions, and 75 visa records covering Indian and Nepalese students to Germany and the United Kingdom.

## 2. New files

- `app/models/visa.py`, `app/services/visa.py`, `app/services/visa_data.py`
- `app/forms/visa.py`, `app/forms/visa_admin.py`, `app/visa_resources.py`
- `app/routes/student_visa.py`, `app/routes/admin_visa.py`
- `app/templates/macros/visa.html`, `app/templates/student/visa/` (7 templates), `app/templates/admin/visa_center.html`, `app/templates/admin/visa_preview.html`
- `app/static/css/visa.css`
- `seed_data/nationalities.py`, `seed_data/visa_information.py`
- `migrations/versions/45fb18b4c5fd_visa_center.py`
- `tests/test_visa.py`, `tests/test_visa_pages.py`, `PHASE_11_REPORT.md`

## 3. Modified files

- App: `app/__init__.py`, `app/navigation.py`, `app/admin_resources.py`, `app/models/__init__.py`, `seed.py`
- Services: `deadlines.py`, `reminders.py`, `admin_crud.py`
- Routes: `student.py`, `student_deadlines.py`
- Templates: student `dashboard.html`, `roadmap.html`, `deadlines/index.html`, `deadlines/detail.html`; public `country.html`; admin `resource_list.html`, `resource_form.html`
- Styles: `student.css` (removes a stray vertical scrollbar on tab rows)
- Tests: `test_migrations.py` and `test_schema_check.py` now name the new migration, and one migration test was added. No test was removed.
- `README.md`

## 4. Models and migrations

Migration `45fb18b4c5fd`, built on `b2a8f73d3d7f`, is applied to `instance/globify.db`. It adds 11 tables and changes no existing table. A test checks that it can be reversed.

| Reference information | Student records |
|---|---|
| `visa_nationalities`, `visa_categories`, `visa_routes`, `visa_rules`, `visa_document_rules`, `visa_financial_rules`, `visa_questions` | `visa_cases`, `visa_case_documents`, `visa_case_events`, `visa_practice_answers` |

The database allows one open application per student and destination, and one route per nationality and category. Backups: `instance/backups/globify-20261213-172218.db` (before Phase 11) and `globify-20261213-190225.db` (before the starter data).

## 5. Routes added

| Route | Purpose |
|---|---|
| `/student/visa` | Overview |
| `/student/visa/requirements` | Requirements for any selection |
| `/student/visa/cases` (POST) | Start tracking |
| `/student/visa/cases/<id>` and `/details`, `/delete` | Tracker, change details, delete |
| `/student/visa/cases/<id>/documents` and `/add`, `/common`, `/<key>`, `/<key>/delete` | Checklist |
| `/student/visa/interview` and `/<question>` | Practice and answers |
| `/admin/visa` | Verification queue and nationality coverage |
| `/admin/visa/preview` | What a student sees |
| `/admin/visa/<type>/<id>/status` (POST) | Mark outdated, disable, activate |
| `/admin/visa_nationalities`, `visa_categories`, `visa_routes`, `visa_rules`, `visa_documents`, `visa_finances`, `visa_questions` | List, add, edit, delete, and verify or publish |

## 6. Admin functionality

Admin > Visa Center lists what needs checking, with counts, and shows which sections are still empty for each nationality. Administrators can add, edit, verify, mark outdated, disable and preview records. Changing checked text needs a new check date. An outdated record returns only by verifying it again. Duplicates, missing sources, future verification dates and levels outside the category are refused.

## 7. Student functionality

Students choose a destination and nationality, see their requirements, start an application, work through the checklist, record dates and practise answers. The dashboard card shows status, destination, missing documents, the next date, the next appointment and progress. The sidebar, roadmap and country pages link to the Visa Center.

## 8. Security measures

- Student pages need a student account and admin pages need an administrator.
- Another student's application gives "not found", the same as one that does not exist.
- No admin or expert page shows visa applications, notes or practice answers. The audit log records only that an application was created or deleted.
- CSRF tokens on every form, validation of dates, lengths and choices, and escaped text.
- Uploaded files stay in the existing private document store. A checklist line can link only to the student's own file.

## 9. Dedicated test results

`python -m pytest -q tests/test_visa.py tests/test_visa_pages.py`: **101 passed, 0 failed**.

They cover every area you listed: access, authentication, ownership, nationality rules, destination filters, checklist, status, history, appointments, finances, interview, Deadline Center, admin permissions, source verification, relationships, validation and security.

## 10. Full suite results

`python -m pytest -q .\tests`: **1153 passed, 0 failed** (14 min 7 s). Before Phase 11 there were 1052 tests.

During that run I adjusted layout in three Visa Center templates and two style files, and added one migration test, so the suite now has 1154 tests. Afterwards I ran the Visa Center, migration and schema tests again: 112 passed, 0 failed. The complete suite was not repeated after those small edits.

There were 1803 warnings and no errors. Those I looked at are the WTForms notice about drop-down choices that the project already had.

## 11. Known limitations

- **Only two nationalities and two destinations have requirements.** Others show official links until an administrator adds them.
- **"Do I need this visa?" says "Check with the authority"** for all four combinations, because no page I could read states it directly.
- **Some sections are empty.** For Indian students to Germany: fee, appointment, biometrics and interview. For Nepalese students to Germany: biometrics and interview.
- **The Kathmandu embassy's pages disagree** on processing time, forms and the number of photos. The records say so.
- **Reminders are in the app only**, as in Phase 10. Daily delivery needs `flask send-reminders` to be scheduled.
- On a phone, the tab row scrolls sideways, so the Tracker and Interview tabs start off screen.

## 12. Manual browser testing

I looked at these pages in a browser on a copy of your database. At phone width (390 pixels): overview, documents, tracker and interview, plus a check that requirements does not overflow sideways. On desktop: overview, requirements, the admin queue, coverage, preview and the record form. I did not submit the forms by hand there. The automated tests cover that.

```powershell
venv\Scripts\python.exe run.py
```

1. Open http://127.0.0.1:5000 and sign in as a student. Open Visa Center.
2. In Requirements, choose Germany and Indian, then Nepalese. The document lists should differ. Choose a nationality with nothing recorded: only official links should appear.
3. Start tracking Germany. Try to start it a second time: you should be taken to the existing one.
4. In Documents, mark the passport as prepared and add an expiry date. Add a document of your own.
5. In Tracker, choose "Appointment booked" without a date (it should be refused), then with a date. Check the history, the Deadline Center and the dashboard card.
6. In Interview, save a practice answer.
7. Sign in as an administrator and open Admin > Visa Center. Open a record's source, compare it, and press Verify. The student page should now show "Verified".
8. Mark it outdated. Students should no longer see its text.
9. Repeat steps 2 to 6 in a narrow window (about 390 pixels).

Phase 12 has not been started.
