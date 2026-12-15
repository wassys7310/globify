# Globify Design Phase 4: Admin and Expert Workspaces

Date: 15 December 2026. Stack unchanged: Flask, Jinja2, HTML5, CSS3, vanilla JavaScript. No new dependencies.
Originals of every changed file: `instance/backups/before-phase4-admin-expert-2026-12-15.zip`.

## 1. Audit findings

The admin and expert areas were already feature-rich: a generic catalogue CRUD layer (`app/admin_resources.py`,
26 resources), audit log, CSV exports, user management, expert assignment, an expert workspace with tabs, and
scoped access through `services/expert.assigned_student_or_404`. The gaps were presentation and organisation:

* The admin sidebar had 40 links in 9 groups (15 under "Catalogue" alone).
* No analytics page, no roles page, no reports page, no hub for the detailed catalogue data.
* Catalogue lists could not be sorted and showed nothing about how complete a record is.
* Student and expert management had one filter each and plain tables.
* Documents could only be reviewed inline in lists; there was no review page with history.
* The expert dashboard had no deadlines, task list, pipeline or activity; the student view had no shortlist,
  deadlines or conversation history.

No existing route was duplicated: new pages were added only where no route provided the function.

## 2. Admin pages redesigned

| Page | What changed |
|---|---|
| Dashboard | Hero band with a "needs attention" queue, 8 KPI tiles (students, universities, programs, scholarships, active applications, pending reviews, experts, countries), monthly registrations, applications-by-stage ring chart, catalogue completeness meters, destinations, expert load, readable activity feed, quick actions, documents, appointments, search insights. |
| Analytics (new) | Registrations per month and week, application status, documents, appointments, destinations and study areas (from profiles and from applications), shortlist activity, scholarship activity, catalogue completeness field by field, expert workload table, search insights. Every chart has an empty state. |
| Universities, Countries, Programs, Scholarships | Summary tiles (total, verified, complete, average completeness), completeness column with a meter and a tooltip listing what is missing, completeness filter, sortable headers (`aria-sort`) and a sort menu, delete from the list with a confirmation dialog. Edit pages show a completeness card listing missing fields. |
| All other catalogue lists | Sort by last update, delete with confirmation, breadcrumb back to their hub. |
| Catalogue data (new hub) | The 10 detail lists grouped by Countries / Universities / Programs / Scholarships with record and verification counts. |
| Student management | Summary tiles, filters for expert, account status, applications and document state, 6 sort orders, registration and last sign-in, profile meter, open/total applications, document pills, CSV export. |
| Student detail | Profile header with status badges, progress tiles, registration, academic profile, applications, shortlist, core-document checklist, documents with review links, appointments, expert notes. |
| Experts | Card grid with specializations, countries, languages, account status, availability and workload (students, open applications, documents to review, appointments, tasks). Search and filters. Expert edit page shows the workload. |
| Roles and permissions (new) | Accounts per role and a permission matrix that documents what the server enforces. |
| Content management (new hub) | Articles, FAQs, Visa Center, Arrival, announcements, contact messages. |
| Reports (new) | Students, applications, accounts, catalogue completeness and audit log CSVs, plus recent downloads. |
| Document reviews | Renamed, links to the new review page. |
| Document review page (new) | Preview (images inline, PDFs in the browser's viewer in a new tab, Word as download), student, category, application, status, approve / request changes / back to pending with feedback, review history, "next document waiting". |

Navigation is now 6 groups: Overview (Dashboard, Analytics, Activity), Students (Student management,
Applications, Document reviews, Appointments), Catalogue (Universities, Countries, Programs, Scholarships,
Catalogue data), Team (Experts, Accounts, Roles and permissions), Content (Content management, Visa Center,
Arrival and student life), System (Platform settings, Reports, My account). Nested pages keep their group
highlighted through endpoint prefixes.

## 3. Expert pages redesigned

* Dashboard: hero with "your queue", KPI tiles, appointment requests, upcoming consultations, documents to
  review, target dates, overdue tasks, important deadlines (next 30 days), pending tasks, application progress
  by status, recent activity of the expert's own students.
* Student detail: summary tiles on Overview, and three new tabs: Shortlist, Deadlines, Messages. The Documents
  tab now starts with the core-document checklist and lists what is missing.
* Document review page (shared component with the admin page).

## 4. Features implemented

* `services/analytics.py`: KPIs, monthly registrations, application stages, preferred destinations and study areas,
  applications by study area, shortlist and scholarship activity, expert workload, catalogue completeness (one SQL
  expression used for display, sorting, filtering and statistics), readable activity sentences.
* `services/expert.py`: application pipeline, pending tasks, important deadlines, conversation history.
* `services/documents.py`: review history, preview type, next pending document.
* Honest data rules: official deadlines appear only when verified and active; unverified catalogue data is
  labelled; no chart shows a number that is not counted from the database.

## 5. Files modified

`app/routes/admin.py`, `app/routes/expert.py`, `app/navigation.py`, `app/admin_resources.py`,
`app/services/analytics.py`, `app/services/expert.py`, `app/services/documents.py`,
`app/templates/layouts/dashboard.html`, `app/templates/macros/admin.html`, `app/templates/macros/expert.html`,
`app/templates/admin/{dashboard,resource_list,resource_form,students,student_detail,experts,expert_edit,documents}.html`,
`app/templates/expert/{dashboard,student_detail}.html`, `app/static/css/admin.css`.

## 6. Files created

`app/templates/admin/{analytics,catalogue_data,content,roles,reports,document_detail}.html`,
`app/templates/expert/document_detail.html`, `tests/test_admin_expert_workspaces.py`, this report.
No new CSS or JavaScript files: styles extend `admin.css`; existing JavaScript (confirm dialogs, auto-submit
filters, collapsible sidebar groups, table filter, toasts, drawer) drives every interaction.

## 7. Security measures preserved

* Every admin route stays behind `restrict_blueprint(bp, Role.ADMIN)`; every expert route behind the expert role.
* Expert pages load students and documents only through `assigned_student_or_404`; the new document page, tabs,
  dashboard lists and activity feed are all limited to assigned students (tested with another expert's data).
* Files are still served only by `files.view` / `files.download` after `can_access`; uploaded files keep
  `X-Frame-Options: DENY` and a sandbox CSP, so PDFs are never framed. No public file URLs.
* CSRF tokens on every new form; delete and review still use POST.
* Sort parameters are whitelisted; unknown values fall back to the default order.
* CSV exports keep formula-injection protection and are written to the audit log.
* Student lists never show phone numbers or dates of birth; private notes are labelled as never shown to students.
* Roles cannot be edited in place (documented on the Roles page).

## 8. Tests

* New: `tests/test_admin_expert_workspaces.py`, 64 tests covering admin and expert authentication, role
  restrictions, student privacy, catalogue CRUD with sorting, completeness (SQL matches Python), filters,
  document review and history, dashboard and analytics numbers, empty states, navigation, reports, and
  stylesheet coverage of dark theme and breakpoints.
* Full suite: 1,456 passed, 0 failed (11 min 38 s). After the last style and wording fixes, the admin, expert, theme and workspace test files were rerun: 234 passed.
* Visual check in the browser on a copy of the database at desktop and phone widths, light and dark.

## 9. Remaining issues

* Catalogue data is still unverified (0 verified records), so completeness averages and "verified" counts are low
  by design until official sources are checked.
* PDF previews open in a new tab rather than inside the page, by choice, to keep the strict file headers.
* Wide tables (programs) scroll horizontally on tablets.
* `release/Globify` was not rebuilt and still has the old admin and expert screens.

## 10. Recommended next phase

Data verification workflow: a reviewer queue that walks admins through unverified universities, programs and
scholarships one by one against the official source, using the completeness and verification tools added here.
