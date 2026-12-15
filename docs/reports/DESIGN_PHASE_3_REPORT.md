# Globify design phase 3: the student workspace

Completed 14 December 2026, in the working copy at `D:\Globify`.

## 1. Pages redesigned

| Page | What changed |
|---|---|
| Dashboard | Welcome panel with the next thing to do and journey progress, eight live counts, next steps, application status, deadlines, profile, notifications, recent activity, the visa-to-arrival path, documents, finances, shortlist, suggestions and scholarships |
| Sidebar | Four groups: My journey, Discover, Preparation, Account. Groups fold and stay folded. Icon rail on tablets, drawer on phones |
| My applications | Status pipeline, then one card per application: university, program, status, stage 1 to 8, dates, open requirements and next action |
| Application detail | New "What is still open" card with the next action, and the official deadline (or "None verified") in the dates |
| Documents | Progress ring, a tile for each core document (Missing, Needs changes, Pending review, Verified), four upload steps, expiry dates |
| Deadline Center | Tiles for applications, scholarships, documents, visa, arrival and personal reminders that filter the page, and a 12-week timeline. The calendar, timeline and reminders pages are kept |
| Budget planner | Cost chart and table for the first year or full degree, with a label on every amount, and a separate row for money already paid |
| Cost calculator | A slider under each amount |
| Visa Center, Arrival planner | The same seven-step path on both: visa, documents, appointment, flights, accommodation, before travel, settling in |

## 2. Files modified

- Python: `app/navigation.py`; `app/routes/` `student.py`, `student_deadlines.py`, `student_visa.py`, `student_arrival.py`; `app/services/` `applications.py`, `budget.py`, `command_center.py`, `deadlines.py`, `documents.py`
- Templates: `base.html`, `layouts/dashboard.html`, `partials/_sidebar.html`; in `student/`: `dashboard.html`, `applications.html`, `application_detail.html`, `documents.html`, `budget.html`, `deadlines/index.html`, `visa/index.html`, `arrival/index.html`
- CSS: `dashboard.css`, `responsive.css`, `budget.css`
- JavaScript: `main.js`, `calculator.js`
- `README.md`

## 3. New files and components

- `app/templates/macros/student_ui.html`: progress ring, stage bar, application card, pipeline, preparation path, activity list, week timeline, cost chart
- `app/static/css/student_ui.css`, `app/static/js/student_ui.js`: the styles, tabs and chart highlighting. Loaded only for signed-in students
- `app/services/activity.py`: recent activity, read from records that already exist
- `app/services/preparation.py`: the seven steps from visa to arrival
- `tests/test_student_ui.py`: 22 new tests

## 4. Honest data

- Every number comes from the student's own records. Nothing is hardcoded.
- Budget amounts are marked "Your estimate", "Official, verified" or "Official, not verified". Payments the student recorded are shown apart from estimates, and missing costs are named.
- A slider appears only where there is already a figure to start from. The server still does the calculation.
- Documents have no expiry field of their own. The date shown is the one the student recorded on the visa checklist.
- Official deadlines appear only when verified. No visa or admission result is predicted.

## 5. Functionality preserved

- No change to the database structure, migrations, sign-in, permissions, upload checks, messages, notifications, reminder rules or budget formulas.
- All existing addresses still work, and no duplicate pages were made.
- Opening the dashboard, next steps and journey pages still writes nothing and sends no reminders.
- The credit `Developed By Waseem Akram | Software Engineer` is on every page.

## 6. Tests executed and results

**Automated tests.** The full suite passes: 1,392 of 1,392 tests (1,370 existing and 22 new), in about 20 minutes. No existing test was changed.

**Browser checks**, on a separate database and upload folder:

- 15 student pages at 320, 390, 600, 768, 900, 1024, 1100, 1280 and 1440 px, in the light theme. Two pages scrolled sideways on phones (application detail and journey). Both were fixed and checked again.
- Working: the phone drawer with Escape and focus return, sidebar groups, dashboard tabs, the budget period switch, a slider recalculating the totals, and a real document upload.
- Reviewed by eye in light: dashboard (full and empty account), applications, application detail, documents, deadlines, budget, arrival. In dark: dashboard, visa, budget, and deadlines at phone width.
- Chart colours passed a colour-blindness check in both themes. Amber is slightly under the 3:1 contrast guide on white, so every amount is also written in the table.

Not tested: Firefox, Safari, real phones, screen readers, and the dark theme on every page and width.

## 7. Remaining issues

1. **The catalogue is still unverified.** Cards often say "None verified" or "No listed requirements recorded" until real data is added.
2. **`release\Globify` is out of date** and needs rebuilding before you share it.
3. **The project database file changed once during this work**, at 17:19 on 14 December. The only records dated in that period are the 29 exchange rates, which Globify refreshes when a budget page is opened. The tests use an in-memory database and the browser checks a separate one, so a budget page opened in the running app is the likely cause, though I could not confirm it. During the final full test run the file did not change at all.
4. The pages inside the Visa Center and Arrival planner, and Messages, Profile and Settings, have the shared design but no new layout of their own.

## 8. Recommended next phase

**Expert and admin workspaces** in the same design, since they are now the visible gap. Verifying real fees, requirements and deadlines for 10 to 20 popular universities would help students more than further design work, because the new cards are ready to show them.
