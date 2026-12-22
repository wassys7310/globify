# Globify developer guide

The full technical notes for Globify. For a short introduction, see the [main README](../README.md).

**Your Complete Journey to Global Education**

Globify is a full-stack study abroad guidance platform. Students discover countries, universities,
programs and scholarships, then organise applications, documents, tasks and deadlines in one place,
with support from assigned experts. Administrators manage the catalogue, content and users.

Globify provides guidance and information, not guarantees. It never promises admission, visas or
scholarships, and all reference data carries an official source and a "last verified" date.

---

## Live site, GitHub and updates

| | |
|---|---|
| **Code** | [public GitHub repository](https://github.com/wassys7310/globify), branch `main` |
| **Live site** | https://globify-ye6s.onrender.com (free plan: the first visit after a quiet spell takes about a minute) |
| **Hosting** | [Render](https://render.com) website, set up by [`render.yaml`](../render.yaml), and [Neon](https://neon.com) PostgreSQL; both free with no time limit |
| **Deploys** | automatic: every push to `main` redeploys the live site in a few minutes |

* **Update routine (change, test, commit, push):** [docs/UPDATING.md](UPDATING.md)
* **Render set-up, free vs paid, going live for real users:** [docs/RENDER_DEPLOYMENT.md](RENDER_DEPLOYMENT.md)
* **Self-managed Linux server instead:** [DEPLOYMENT_GUIDE.md](../DEPLOYMENT_GUIDE.md)
* **Run it on your PC:** see [Getting started](#getting-started) below.

---

## Build status

The platform is built in phases. Each phase leaves the app runnable and fully tested.

| Phase | Scope | Status |
|------:|-------|--------|
| 1 | Project setup, app factory, full database schema, authentication, roles, audit logging | **Done** |
| 2 | Public website: countries, universities, programs, scholarships (+ seed data) | **Done** |
| 3 | Student dashboard, profile wizard, search, shortlist, compare, applications | **Done** |
| 4 | Documents, tasks, notifications, appointments | **Done** |
| 5 | Expert workspace | **Done** |
| 6 | Admin CRUD, content management, analytics | **Done** |
| 7 | Security hardening, account settings, whole-site checks, accessibility polish | **Done** |
| | Later: Finder, search, Country / University / Program / Scholarship Intelligence, requirements and eligibility, Cost & Budget Planner, Deadline Center, Visa Center, Arrival & Student Life | **Done** |

All seven phases are complete. Every route in the original specification exists.

## Features in Phase 1

- Flask application factory with development / testing / production configurations
- Complete SQLAlchemy schema for every module (17 domain tables) with Alembic migrations
- Student registration with server-side and client-side validation
- Login for students, experts and admins, redirecting each role to its own dashboard
- Role-based access control, enforced per blueprint so no route can be left unprotected
- CSRF protection on every form and on `fetch` requests (`X-CSRFToken` header)
- Audit log of sign-ins, failed sign-ins, registrations and field-level data changes
- Role dashboards backed by real queries (profile completion, applications, students, activity)
- Design system: CSS variables, reusable components, responsive layout from 320px upwards
- Accessible UI: semantic HTML, labelled inputs, keyboard-navigable menus, focus-trapped modals
- 403 / 404 / 413 / 500 error pages and a `/health` endpoint
- 44 automated tests

## Features in Phase 2

- **Destinations**: all 12 countries with a region filter; country pages with languages, degree levels,
  popular fields, planning notes, universities, scholarships and official resources
- **Universities, programs, scholarships**: searchable directories with filters (country, city, level,
  study area, field, language, duration, intake, funding type, status), sorting, grid/list views and
  pagination; detail pages with key facts, related records and a "Report incorrect information" link
- **Honest data display**: every record shows a verification banner and its official source. A tuition
  filter only appears once programs have verified fee figures; until then cards say "Check official page"
- **Global search** across destinations, universities, programs, scholarships and guides, with live
  suggestions (accessible combobox, full keyboard support) and a no-JavaScript results page
- **Guides**: article list with categories and search, article pages with a table of contents
- **FAQs** (accordion), **Experts**, **About**, **Contact**, **Privacy**, **Terms**, **Cookies**
- **Contact form**: stored in the database, admins notified, honeypot spam trap and a per-session
  limit of 3 messages per 15 minutes
- **Cost calculator**: now the Cost & Budget Planner, see "Cost & Budget Planner" below
- **Application checklist**: progress saved in the visitor's browser only
- **Homepage**: search, real catalogue counts, destinations, featured universities, programs,
  scholarships, expert guidance, the 12-step roadmap and FAQs
- **Seed data**: 12 countries, 32 universities, 46 programs, 22 scholarships, 22 FAQs, 16 guides

### About the seed data

Seeded catalogue records are marked `is_demo=True` with no `last_verified` date, so the site labels
them "Demo data - verify with official source". Descriptions are deliberately general: **no tuition
figures, deadlines, scholarship amounts or visa rules are invented**, and every scholarship's status is
"Check official website". Official links point to university websites and government or national
study portals. To publish a record as verified, an administrator checks it against the official source
and records the verification date in the admin area. Seed data lives in `seed_data/`.

## Features in Phase 3

- **Student dashboard**: applications in progress with progress bars, roadmap progress and next step,
  profile completion with a link to the next unanswered section, target dates, programs matching the
  student's stated preferences (labelled "not a ranking"), notifications and assigned expert
- **Nine-step profile wizard**: personal information, education, academic performance, English test,
  work experience, budget, preferred countries, preferred programs and career goals. Save and continue,
  save and exit, jump to any step, live completion percentage, server-side validation (GPA cannot exceed
  its scale, sensible dates, phone format, options checked against the catalogue). Every changed field
  is written to the audit log; completing the profile sends one notification
- **Interactive roadmap**: the 12 steps with tick/untick (works with and without JavaScript), progress
  percentage, links to the relevant page, and hints when the student's data suggests a step is done.
  Nothing is ticked automatically
- **Discover**: universities, programs and scholarships inside the workspace with every public filter,
  plus a one-click "Match my preferences" filter built from the profile
- **Shortlist**: save or unsave from any card or detail page (bookmark buttons update in place),
  tabs for programs, universities and scholarships, remove with confirmation, "Track application"
  straight from a saved program
- **Compare** up to 4 programs or universities side by side: location, level, field, duration, language,
  intake, tuition (only when verified), requirements, deadlines, verification status and official source,
  plus an "Against your profile" section that answers Yes / No / Not enough information for the
  student's own preferences and budget. No option is ever ranked or called "best"
- **Application tracker**: start tracking from a program page, the shortlist or the applications page;
  11 statuses with a stage stepper and progress bar; target date, submission and decision dates (filled
  in automatically when the status moves on, validated so they cannot be in the future or out of order);
  notes; history of every change; linked tasks and documents; stop tracking with confirmation. The
  assigned expert is notified when an application starts or changes status
- **Target dates are the student's own.** Dashboard labels say "target dates", not deadlines, and a
  target date stops counting as due or overdue once the application is submitted. Official deadline
  information is shown separately with its verification label
- **Sample activity** for the demo students: shortlists, five tracked applications and roadmap progress
  (target dates are set relative to the day you run `seed.py`)

## Features in Phase 4

- **Documents**: upload (drag and drop or file picker), preview, download, rename, upload a new
  version, and delete with confirmation. Documents are grouped by category with status tabs
  (Pending review / Needs changes / Verified), the reviewer's feedback shown inline, a checklist of the
  eight core document types, and a storage meter. Uploads can be linked to an application
- **Secure file handling**:
  - The type is decided by the file's **content** (magic bytes) and must match its extension, so a
    renamed script or executable is refused. PDF, JPG, PNG, DOC and DOCX only
  - Files are stored outside `static/` as `<student_id>/<random>.<ext>`; the original name is used
    only for display and downloads. Paths are resolved and checked so they cannot leave the upload folder
  - Per-file limit (`MAX_UPLOAD_MB`), per-student document count and storage quota
  - Only the owner, their assigned expert and administrators can open a file; anyone else gets 404
  - Responses are `no-store`, `nosniff`, and inline previews are sandboxed; Word files always download
  - Files are removed from disk only after the database change commits
- **Tasks**: add, edit, start, tick off (instantly, without a reload), and delete with confirmation;
  due dates, priorities, overdue highlighting, and links to applications. Tasks set by an expert can
  only have their status changed by the student, and the expert is notified when they are done
- **Appointments**: request a session (expert, consultation type, date, start time, 30/45/60 minutes,
  notes), ask for another time, or cancel. Times are stored in UTC and shown in each viewer's own time
  zone; the booking form sends the browser's time zone so local times convert exactly, including
  daylight-saving changes. Bookings need 12 hours' notice, are limited to 120 days ahead, and
  overlapping bookings for the expert or the student are refused. The expert-side actions (accept,
  decline with a reason, reschedule, complete with notes) are implemented and tested in
  `services/appointments.py` and used by the expert workspace (Phase 5)
- **Notifications**: an inbox for every role with All / Unread views, type filters, open (marks as
  read and follows the link), mark read/unread, mark all read and delete. The topbar bell opens a
  dropdown of the latest five and refreshes the unread count every minute while the tab is visible.
  Notification links can only point inside the app
- **Deadline reminders**: `flask send-reminders` notifies students about tasks, application target dates (before
  submission only) and verified official deadlines at the times they chose (see "Deadline Center"), and both people
  about confirmed appointments in the next 24 hours. It can safely run more than once a day. Schedule it with
  cron, for example `0 7 * * * cd /srv/globify && flask send-reminders`
- **Sample data**: documents with real sample PDFs (clearly marked as samples), tasks (some set by the
  expert), appointments in every state, and related notifications

## Features in Phase 5

- **Scope rule**: an expert only ever sees students assigned to them. Every student-related view,
  action and file download goes through one check (`services/expert.assigned_student_or_404`), and
  anything else returns 404. Re-assigning a student immediately moves access to the new expert
- **Expert dashboard**: appointment requests with accept / decline in place, confirmed sessions coming
  up, documents waiting for review, unsubmitted applications with a target date in the next 14 days,
  overdue tasks, and a filterable table of assigned students
- **Students**: cards with profile completion, applications, documents to review and open or overdue
  tasks; filters for "needs attention" and "profile incomplete"; search by name, email or country
- **Student page** with tabs: overview (profile sections, roadmap, contact, background and goals),
  applications, documents (review in place), tasks (set new ones), appointments and private notes
- **Document reviews**: a queue, oldest first. Mark verified, or "needs changes" with required feedback;
  the student is notified and sees the feedback next to the file
- **Appointments**: accept, decline with a reason, reschedule (the new time is converted from the
  expert's own time zone), cancel with a reason, and mark as completed with a session summary the
  student can read. A switch pauses new requests without touching existing appointments
- **Tasks** across all assigned students, with filters by status, student and "set by me". Experts can
  update the status of any of their students' tasks but only edit or delete the tasks they created
- **Private notes** per student, searchable. Visible to experts and administrators only; never shown
  to the student anywhere
- **Messaging** for students and experts: conversation list with unread counts, threads with local
  times and day dividers, send with Enter, and new messages appearing every 10 seconds without a reload.
  A student can message their assigned expert (and keep talking to a previous expert they already have
  history with); experts can message only their students; no student-to-student or expert-to-expert
  messages. One "new message" notification per conversation, cleared when the thread is opened.
  On phones the inbox shows either the list or one thread
- **Expert profile**: title, bio, specialisations, countries, languages, experience and availability,
  shown on the public Experts page
- **Sample data**: two conversations and some private notes

## Features in Phase 6

- **Dashboard with analytics**: live counts, new students per week (12 weeks), applications by status and
  by destination, students per expert, documents and appointments by status, catalogue verification
  progress, and a warning when active students have no expert. Charts are plain HTML/CSS (no chart
  library) and each has a text alternative for screen readers
- **Catalogue and content management** for countries, universities, programs, scholarships, articles
  and FAQs: search, filters, pagination, create, edit, delete with a confirmation, a link to the public
  page, and a **change history** on every record (who changed which field, from what, to what, when)
- **Verification rules** enforced on save:
  - a record can only be published as verified data with an official source URL and a verification date
    that isn't in the future; otherwise it stays labelled as demo data on the site
  - "Mark verified today" records a check in one click (only when a source URL exists)
  - a program's tuition figure needs an official source, and is only shown once the record is verified
  - a scholarship can only be set to Open, Upcoming or Closed after its official call is verified
  - only `http(s)` links are accepted, degree levels are checked, and official link lists are validated
- **Safe deletes**: a country with universities, or a program or university that students are tracking
  applications to, can't be deleted, and the page explains why. Deleting removes dependent shortlist
  entries. Country and university names must be unique; slugs are made unique automatically
- **Articles and FAQs**: drafts and publishing, publish/unpublish from the list, publication date set on
  first publish, author recorded. Article bodies use the safe text format (no HTML)
- **Users**: search and filter by role and status, create students, experts or administrators with a
  temporary password, edit name and email, deactivate or reactivate (never delete, so history is kept),
  and reset passwords. Admins can't deactivate themselves, and the last active admin can't be deactivated
- **Students and experts**: assign or change a student's expert from the list or the student record (both
  people are notified, and the previous expert loses access immediately); a read-only student record with
  applications, documents, appointments and private notes; expert workload and profile editing
- **Operations**: all applications (status chips, search, CSV export), all documents (filters, review any
  file), all appointments (filters, cancel with both people notified)
- **Communication**: announcements to everyone or one role (links must stay inside the app), and the
  contact-form inbox with New / In progress / Resolved statuses
- **Settings** (new `site_settings` table and migration): a site-wide announcement banner (information or
  warning style), a switch to pause new registrations, and a support email shown on the contact page
- **Audit log**: filter by action, record type, person and date range; previous and new values side by
  side; CSV export
- **CSV exports** for users, applications and the audit log. Cells that start like a spreadsheet formula
  are escaped, and every export is itself written to the audit log

## Features in Phase 7

- **Account settings for every role** (`/account/`, also reachable at `/student/settings`): change
  name and email (a new email needs the current password, and the user is notified), change password,
  and "sign out other devices"
- **Sessions end when they should.** Each user has a session version that is part of every session
  and remember-me cookie. Changing a password, an admin password reset, or "sign out other devices"
  bumps it, so every other session stops working at once. Deactivation also ends live sessions.
  Sessions created before this upgrade keep working until the next bump
- **Temporary passwords must be replaced.** Accounts created by an admin, and admin password resets,
  require a new password at the next sign-in; until then every other page redirects there (and API
  or form requests get 403)
- **Brute-force protection** built on the audit log, with no new tables: an email is locked for 15
  minutes after 5 failed sign-ins since its last success, an IP address after 20 failures (password
  spraying), and an IP can create at most 5 accounts per hour. While locked, the password is not even
  checked, so the response never reveals whether it was right. Unknown emails lock the same way
- **One password policy** everywhere (registration, account settings, admin-set passwords,
  `flask create-admin`): 8-128 characters, a letter and a number, not a common password, and not
  containing the user's name or email
- **Security headers** on every response: a Content-Security-Policy with a fresh nonce per request
  (scripts only from this site or nonce-tagged inline blocks; no plugins; forms only post to this site;
  the site cannot be framed), `X-Frame-Options: DENY`, `nosniff`, a strict referrer policy, a
  permissions policy disabling camera/microphone/location/payment, `Cross-Origin-Opener-Policy`, HSTS
  when cookies are secure, and `Cache-Control: no-store` on signed-in pages
- **Correct client IPs behind a proxy**: set `TRUSTED_PROXY_COUNT` so rate limits and audit IPs use the
  real client address
- **Accessibility**: an automated axe-core audit of every page type for all four roles (396 pages)
  now reports zero violations. Fixes: the light grey text colour was darkened to meet WCAG AA contrast
  (4.6:1 or better on every surface), warning text no longer fades, links inside running text are
  underlined, and card lists have headings so screen-reader heading navigation has no gaps. The skip
  link is the first focusable element and moves focus to the main content
- **Whole-site checks in the test suite**: a crawler follows every internal link as a visitor, student,
  expert and admin and fails on any broken link; every private page is checked to require sign-in;
  every POST endpoint is checked to require a CSRF token; and each role is checked to be locked out of
  the other roles' areas
- **Test harness fix**: the app now resolves the signed-in user from each request's own session. Flask-Login
  caches the user on `g`, which outlived a request when an application context was reused, as in tests;
  without this, a multi-client test could see another client's user. Production was not affected

## Public homepage redesign

The homepage now presents Globify as one place for the whole study abroad journey.

- **Navigation**: Explore, Plan, Prepare and Guidance menus (disclosure pattern: keyboard operable,
  Escape returns focus, arrow keys move through links), a search panel with live suggestions, and a
  grouped mobile menu. Entries are built per request from what exists (`navigation.public_menu`):
  routes that aren't registered are left out, guide topics appear only when published guides match
  them, account-only tools are hidden from experts and admins, and planned features are listed as
  "Soon" without a link
- **Hero**: headline, "Explore programs" and "Build my study plan", and a two-tab finder: search
  everything (the existing `/search` and suggestions) or find programs by country, degree and field
  (the existing `/programs/` filters)
- **Sections**: a toolkit of eight entry points, a strip of platform capabilities with live catalogue
  counts, destinations, featured universities, programs and scholarships (cards with View, Compare and
  Save), the eight-stage journey, cost-calculator and requirement previews, the roadmap, experts,
  guides from three different categories, FAQs and a closing call to action
- **Honest data**: counts come from the database; unknown tuition and deadlines say "not specified";
  unverified records say "Demo data"; nothing claims rankings, success rates or eligibility
- **Design tokens** follow the slate/blue palette (background `#F8FAFC`, primary `#0F172A`, accent
  `#2563EB`, border `#E2E8F0`, text `#111827`). Status colours stay darker than typical brand
  greens and ambers because they are used as text and must meet WCAG AA contrast
- Homepage-only styles live in `static/css/home.css`, loaded only on that page

## Look and feel ("Aurora" theme)

The interface uses a theme layer on top of the component styles:

- `app/static/css/theme.css`, loaded after the page styles on every page: brand palette (navy `#0A1733`, blue `#2B4FD8`,
  saffron accent `#F6B545`), buttons, cards, navbar, footer, the workspace sidebar and a full dark mode.
- `app/static/css/student_ui.css`, `app/static/js/student_ui.js` and `templates/macros/student_ui.html`: the student workspace.
  Loaded after `theme.css`, for signed-in students only.
- `app/static/css/home.css` and `app/static/js/home.js`: homepage only (globe, region filter, journey, budget slider).
- Flags and campus illustrations are original SVG files in `app/static/images`; `app/utils/destinations.py`
  maps countries to flags, map positions and regions. A country without a flag file shows its ISO code.
- `app/static/js/ui.js` (vanilla JS): light/dark toggle saved in the browser, reading-progress bar,
  back-to-top button, scroll-reveal animations, card spotlight, button ripple and count-up stats.
  Everything respects "reduce motion" and the pages work the same without JavaScript.
- Fonts are self-hosted in `app/static/fonts` (Inter and Plus Jakarta Sans, SIL Open Font License),
  so the Content-Security-Policy no longer allows any third-party font host.
- Icons are the inline SVG set in `app/utils/icons.py` (`{{ icon('name') }}`).
- Every layout includes `partials/_credit.html`: "Developed By Waseem Akram | Software Engineer".

To go back to the previous look, remove the `theme.css` link and the `ui.js` script from `templates/base.html`.

## Global search

`/search` is the single entry point for discovering public information. It searches programs,
universities, scholarships, destinations, published guides and published FAQs. It never touches
private data (profiles, documents, applications, messages, notes, appointments, notifications or logs).

- **Understands multi-word queries**: "computer science italy" matches the program name, its field,
  its university and the country. Every word must match somewhere (logical AND). Filler words are
  ignored; type words ("universities", "scholarships") put that type first, and a query of only a
  type word lists that whole type; degree words ("masters", "msc", "phd") match degree levels; a few
  documented synonyms apply ("ai" = "artificial intelligence"); words under three letters match only
  whole words, so "ai" does not match "Sustainability"
- **Transparent ranking** (documented in `app/services/search.py`): exact name, then name prefix,
  whole phrase, words in the name, then key fields (university, country, field, degree, provider,
  category), then longer text. Ties are broken by name. This is keyword matching, not AI search
- **Subject + place scholarships**: for a search like "computer science italy", Italian scholarships
  open to "All fields" count as matching the subject. This applies only when the search names a
  place and uses words from the catalogue's own subject vocabulary
- **Tabs with real counts** for All, Programs, Universities, Scholarships, Destinations, Guides and
  FAQs; the All tab previews each type with "See all" links; type tabs are paginated (20 per page)
- **Filters that the data can answer**: country and degree on every tab; field, language, duration and
  intake for programs; study area for universities; funding type and status for scholarships; region
  for destinations; category for guides and FAQs. Active filters show as removable chips; on phones
  the filters collapse behind a button
- **Shareable URLs**: query, tab, filters, sort and page are all GET parameters, e.g.
  `/search?q=engineering&type=program&country=germany&level=Master&sort=name&page=2`
- **Discovery page** with no query (suggested searches, real catalogue counts, destinations), a
  **no-results page** with next steps, and clearly labelled **related results** only when a
  multi-word search matches nothing at all
- **Live suggestions** (`/api/search/suggest`, two-character minimum): best matches across types,
  keyboard navigation, screen-reader announcements, a clear button and loading and empty states
- **Result cards** reuse the catalogue cards (View, Compare, Save through the existing shortlist and
  compare features); matched words are highlighted in guides and FAQs; FAQ results open the right
  answer on the FAQ page
- **Performance**: related records are loaded in batches, so the number of queries does not grow with
  the number of results (checked by a test); autocomplete is limited per type
- **Anonymous statistics**: one row per search phrase per day (count and last result count only; no
  user, session or IP; emails and phone-like numbers are never stored). Admins see top searches and
  searches that found nothing on the dashboard, which points to catalogue gaps

For large catalogues on PostgreSQL, trigram indexes (`pg_trgm`) on the searched text columns would speed
up `ILIKE '%...%'` matching. They are not added yet because ordinary indexes cannot help these queries
and the current catalogue is small.

## Requirements and eligibility

One comparison service, `app/services/requirements.py`, is used everywhere a requirement meets a student's profile:
program, university and scholarship pages, the Study Abroad Finder, the Scholarship Finder, the dashboard and the
**requirement checker** (`/student/requirements`). It compares only the signed-in student's own profile and
documents with requirements an admin has recorded from an official source. It never predicts admission or funding
and never calculates a probability.

**Requirement records.** The existing tables are extended, not duplicated: `AdmissionRequirement` (a program, or a
whole university) and `ScholarshipRequirement` share `models/requirement.py:RequirementMixin`: kind, listed value
with a comparison (`>=`, or `<=` for age limits and maximum work experience), grading scale, language test and a minimum per section, previous
degree level, the document category that satisfies a document requirement, exemptions ("not required for" listed
nationalities or countries), required/optional, source name, and the usual official URL, verification state and
date. Kinds: previous degree, academic field, prerequisites, minimum grade, language test, nationality, work
experience, research experience, research proposal, portfolio, age, financial, document and other conditions.

**Statuses.** Every comparison returns exactly one of: *Meets listed criterion*, *Does not meet listed criterion*,
*Information missing*, *Needs manual review*, *Requirement not specified* (a whole category with nothing recorded)
and *Not applicable* (the requirement's own exemption list covers the student). Missing information is never a
failure, and unverified or demo requirements are flagged on every row ("confirm it on the official page").

**Rules.** Grades are compared only on the same grading scale (8.0/10 is never treated as 80%); an unknown or
different scale is "Needs manual review". Language scores are compared only on the same test, including the
student's lowest section score when a minimum per section is listed. Previous degrees follow an explicit table
(`DEGREE_RULES`); a degree title never proves subject prerequisites, which always need manual review. Nationality
is compared by name with the listed entries. Age limits within a year of the limit need review because the
official call decides the reference date. Financial and text-only conditions are never judged automatically.

**Documents.** Document requirements look at the student's existing documents in the linked category: *Not
uploaded*, *Uploaded* (not reviewed: needs manual review, because a file existing proves nothing), *Needs review*
(the adviser asked for changes), *Submitted* (linked to an application the student recorded as submitted). Only a
file reviewed in Globify counts as met. Links go to the student's own upload page with the category chosen.

**Checker, checklist and dashboard.** The checker covers the student's open tracked applications and saved
programs and scholarships (at most 40 of each, a fixed number of queries). It shows a summary, each item grouped by
category with sources, the documents needed, and an action checklist (add grades, record test scores, upload a
transcript or degree certificate, request recommendation letters, review unverified requirements, check the
official application page). "Add to my tasks" creates tasks through the existing task service; each checklist item
has a stable `source_key` with a unique constraint, so repeating the request never creates a duplicate, even after
the task is done. The dashboard's "Requirements summary" shows requirements checked, apparently met, not met,
missing information, documents missing and needing manual review, counting each requirement record once.

**Finders.** Study Abroad Finder cards say whether a program has verified requirements, published but not all
verified requirements, incomplete requirement data (no academic or language requirement recorded) or none, link to
the detailed requirements, and compare the structured rows with this search's own answers. Scholarship Finder cards
(public list and the student workspace) show the number of listed and verified criteria and, for signed-in students,
"Matches listed criteria", "Potential match", "Missing information" or "Needs review" by the same rules as the
scholarship page. Never a percentage.

**Admin.** The existing *Admission requirements* and *Scholarship criteria* screens edit every field, with
validation (for example "at most" only for age limits and maximum years of work experience, a section minimum not
above the overall minimum, a document type only on a document requirement, https source URLs, no future
verification dates) and the existing field-level audit log. The models also refuse values outside these lists
(unknown kinds, comparisons other than at least / at most, unknown degree levels, document types or tests,
negative numbers), and a row written by another tool with an unsupported comparison is shown as "Needs manual
review", never guessed. The demo seed adds no requirement records, because none could be verified.

## Cost & Budget Planner

**Planner** (`/cost-calculator`): country, university, program, duration, accommodation preference, budget and the
costs the visitor knows. Shows monthly, annual, first-year and full-degree costs, and whether the budget covers them.
Results update while typing; everything also works without JavaScript. Old calculator links keep working.

**Where costs come from**, in this order: what the visitor typed, then `CostFigure` rows for the program, the university
and the country (Admin > Cost figures). A figure is used only if it has an official source link. It reads "Not yet verified" until an
administrator records a verification date. Demo figures are never used, and a missing cost stays "Not available".
`seed_data/cost_figures.py` holds official minimum funds for ten countries; `flask load-cost-figures` adds them
(existing rows are never changed). These are the minimum a student visa or permit asks for, not typical spending.

**How it is calculated** (`services/budget.py`): living costs for every month of the course; yearly costs per 12 months
(a chosen program always has at least one full year of tuition); one-off costs once, in year 1. Today's prices.

**Affordability.** "Covered" appears only when tuition, rent, food, transport and insurance are all known. If the known
costs already exceed the budget, the gap is shown as "at least". Anything else is "Insufficient information".

**Scholarships.** Listed scholarships are shown for information and never subtracted. Only awards that students record
as awarded (with the date of the award letter) in Budget planner > My scholarships reduce costs: full and partial tuition
waivers, fixed grants and monthly stipends. Waivers pay tuition only, and no cost is paid twice.

**Currencies** (`services/exchange.py`): euro reference rates of the European Central Bank, stored with their date in
`exchange_rates`. Refreshed at most every 12 hours when a planner page is opened, or with `flask update-rates`. If the
bank can't be reached, the last stored rates are used with their date. Currencies it does not publish are not converted.

**Comparison** (`/cost-calculator/compare`): two to four countries with the same duration and budget.

**Student dashboard** (`/student/budget`): saved plans (30 per student), charts, funding and remaining expenses. A plan
stores the inputs, so results use the latest figures and rates each time it is opened.

## Deadline Center

**Student pages** (`/student/deadlines`): overview (overdue, due today, next 14 days, later, completed) with filters,
month and week calendar, a detail page per date, preparation timelines, and personal reminders with their history.
"My deadlines" covers saved and tracked items plus the student's own dates; "All verified deadlines" covers the catalogue.

**Official or personal.** Official dates are `UniversityDeadline`, `ProgramDeadline` and `ScholarshipDeadline` rows. They
appear only once **verified and active** (`published()` in `models/deadline.py`), and always link to their source. Personal reminders
and timeline steps are ordinary tasks, so they also appear under Tasks. They are labelled "Your own date" or
"Recommended date" and never as official. A saved item without a verified deadline says so and links to the official page.

**Timelines** (`services/timeline.py`): recommended steps counted from one recorded official deadline. Nothing is added until
the student chooses steps. If the official date changes later, the page offers to move the steps; a step the student moved
stays where it is.

**Reminders** (`services/reminders.py`): 60, 30, 14, 7, 3 and 1 days before and on the day, chosen per student or per
reminder. `reminder_log` has a unique key per student, item, date and interval, so a reminder is never sent twice. A missed
interval sends only the closest one. An overdue task gets one notice. Delivery is **in the app only** (no email, no push), by
`flask send-reminders` and when the student opens the dashboard or the Deadline Center.

**Admin** (Admin > Deadline Center): add, edit, verify, mark outdated, disable, and disable everything expired at once. A
changed date or source needs a new verification date. An outdated record returns only by verifying it again. All changes
are in the audit log. No deadlines are seeded: add them from official pages.

## Student Command Center

**Student pages**: the dashboard (`/student/dashboard`), **My next steps** (`/student/next-steps`, filter with
`?priority=critical|high|medium|low`) and **My journey** (`/student/journey`). All three are student-only, read-only (GET),
and built by `services/command_center.py`, which reads each existing module once per request and adds no tables.

**What it shows.** A welcome with the current journey stage; eight overview cards (saved universities, programs and
scholarships, upcoming deadlines, applications in progress, pending documents, visa and arrival status), each a count of
real records linking to the page that owns them; next steps; deadline alerts from the Deadline Center (past the date, within
7 days, within 30 days, then later scholarship, application and other dates, each date in one group only); an application
tracker built from tracked applications only; financial, eligibility, visa and arrival readiness; scholarship and program
recommendations; saved items; the existing in-app notifications; and six progress figures.

**Next steps rules.** Steps come from records: dated items due within 30 days (past or due within 7 days: Critical; within
14: High; else Medium), missing profile information, the requirement checker's actions, documents with changes requested,
application statuses (ready to submit, documents pending, interview), saved programs without an application, scholarships
listed for the student's destination and level, the budget plan, proof of funds after an acceptance or with an open visa
case, the visa checklist, and the arrival plan. Finished work is never listed, a step with a done task of the same source
key is hidden, and each step appears once (an application with a dated target is not listed again as "submit").
A student with no preferences and nothing saved is only asked to complete the profile.

**No invented figures.** Financial readiness is the Budget Planner's own first-year result for the most recent plan; without
a plan or an available budget it says "Not enough information to calculate financial readiness." Eligibility uses the
requirement checker's report (confirmed vs unverified rows) and never promises admission. Scholarships are only
"Potential match", never "eligible". Visa status is what the student recorded. A progress figure without a total shows no
percentage, and the overall journey figure is the number of completed stages out of 14, not an average of other figures.

**Notifications.** The dashboard shows the existing notifications. Reminders are still sent only by
`services/reminders.py`, once a day on opening the dashboard, which respects the reminder settings and never repeats one.

## Visa Center

**Student pages** (`/student/visa`): overview, requirements, document checklist, tracker with history, and interview
practice. One open application per destination. Cases, checklist lines, notes and practice answers are private to their
owner: no expert or administrator page reads them, and the audit log records only that a case was created or deleted.

**Nationality first** (`services/visa.py`). `VisaCategory` (destination) has `VisaRoute` rows, one per nationality. Without
a route, a student sees only official links, never another nationality's requirements. `VisaRule`, `VisaDocumentRule` and
`VisaFinancialRule` may name a nationality and a study level; without a nationality they are what the source states for every
applicant, and are labelled so.

**Trust.** Every record has its own source, verification date, next review (six months by default), status and private admin
notes. Pages show "Verified", "Check due", "Awaiting verification" or "Outdated"; outdated text is hidden. Nothing is verified
automatically, and changing checked text needs a new check date.

**Money.** The official minimum comes from the visa financial rule or, if that is empty, from the planner's "minimum funds"
figure. Estimated living expenses are a separate value from the student's budget plan or the planner's living-cost figure.

**Dates.** Appointment, target, document and arrival dates and document expiry dates are read by the Deadline Center from
the case itself. They are not copied, so a reminder is never sent twice.

**Admin** (Admin > Visa Center): verification queue, nationality coverage, student preview, and screens for nationalities,
categories, routes, information, documents, financial rules and interview questions. To add a combination, create the
category, then a nationality route, then its records.

**Starter data.** `flask load-visa-data` adds nationalities, practice questions and sourced records for Indian and Nepalese
students to Germany and the United Kingdom, all awaiting verification. It never changes a destination that already has records.

## Arrival & Student Life

**Student pages** (`/student/arrival`): overview, before-you-travel, on-arrival and local-setup checklists, First 30 Days
planner, flights and airport, accommodation comparison, living guide (registration, transport, SIM, banking, health, daily
life, work, community) and the emergency center. One plan per destination. Plans, flights, accommodation options, tasks,
notes, links and contacts are private to their owner: no expert or administrator page reads them.

**Information** (`services/arrival.py`). An `ArrivalGuide` belongs to a country and may be limited to a city, university,
airport, nationality or visa category. A student sees only what fits their plan. Country, University, Visa and Budget
records are read from where they already live, never copied. Sections without a record are named as "Not recorded".
`app/arrival_content.py` holds Globify's own general advice, labelled as such.

**Trust.** Records use the same verification as the Visa Center. A record with a phone number shows neither the number nor
its text until an administrator has verified it. Globify is not an emergency service, and the page says so.

**Dates.** Suggested dates count from the student's arrival (the last flight, otherwise the planned date) and move with it.
Arrival, flights, accommodation and the student's own task dates appear in the Deadline Center without being copied.

**Admin** (Admin > Arrival and student life): verification queue, coverage, student preview, and screens for records,
airports and checklist tasks with verify, publish, unpublish and mark outdated.

**Starter data.** `flask load-arrival-data` adds general checklist tasks and sourced records for Germany and the United
Kingdom, all awaiting verification. It adds only what is missing and never changes existing records.

## Scholarship Intelligence and the Scholarship Finder

**Scholarship Finder** (`/scholarships/`): keyword (name, provider, fields, description, country, university),
study country (or "multiple countries"), university, program (its own, university-wide and country-wide
scholarships), degree, field, scholarship type, funding type, explicitly fully funded, verified deadline within 30
or 90 days (or any upcoming one), nationality mentioned in the listed eligibility, status and "verified only".
All filters run in SQL and live in the URL, with removable chips and "Clear all filters". Sorts include the
soonest verified deadline. Cards show what is covered and the next verified deadline (one query per page).

**Scholarship page** (`/scholarships/<id>`, `app/services/scholarship_hub.py`): overview, listed eligibility
criteria, funding coverage item by item, verified deadlines with intake and duration, the listed application
process, documents (required by this scholarship, kept separate from general guidance), source, related programs
(only real relationships: the program, programs at the university, or programs in the country that fit the listed
degrees and fields) and country/university links. "Apply officially" appears only when an official application URL
is recorded.

**Matching** (signed-in students, own profile only): saved degree, fields and destinations against the listed
scope, plus structured criteria (minimum grade, English test, work experience, nationality list). Labels follow
explicit rules: "Matches listed criteria", "Potential match", "Needs review", "Missing information". Missing
information never means not eligible; grades and scores are never converted; nothing predicts who receives an
award.

**Structured records** (each with source, verification state and date; managed in the admin):
- Scholarships: `scholarship_type`, `fully_funded` (only when the source says so; never inferred),
  `application_url`, `application_process`, `intake_info`, `duration_info`
- **Funding coverage** (`ScholarshipBenefit`): tuition, living allowance, accommodation, travel, health insurance,
  application fee, other; Covered / Partly covered / Not covered with the details exactly as listed. "Up to"
  amounts are partial coverage (the admin refuses to save them as Covered)
- **Deadlines** (`ScholarshipDeadline`): shown publicly, in filters and on dashboards only once verified
- **Eligibility criteria** (`ScholarshipRequirement`)

**Elsewhere**: the existing Student Dashboard shows saved scholarships, upcoming verified deadlines for them,
potential matches, profile details their criteria need, recently viewed scholarships and the Application Checklist.
Compare (students) supports scholarships with factual rows only (no scores or winners). Program, university and
country pages list scholarships by scope. The demo seed adds none of these records, because none could be verified.

## Program Intelligence and the Program Finder

**Program Finder** (`/programs/`): keyword, country, university, degree, field, specialization, language,
intake, duration, study mode, tuition range, "program or university scholarships listed" and "verified
information only", with sorting by relevance (the default for a keyword), name, university, duration or
tuition. All filters are URL parameters (shareable; the form keeps its state), each active filter is a
removable chip, and "Clear all filters" resets. Filtering runs in SQL (`catalog.program_query`); the
scholarship indicator on result cards is one query per page. Specialization and study mode appear only
once programs have that data; the tuition range appears only once verified fees exist.
**Tuition filters and the tuition sort use verified figures only**: an unverified figure never matches a
budget or sorts as a confirmed price (previously a figure on a demo record could match a filter while its
own card said "Not specified").

**Program pages** (`/programs/<id>`, `app/services/program_hub.py`): quick facts, overview, curriculum,
admission requirements (program-specific and general university, compared with the signed-in student's
own profile), tuition (amount, currency, period, source and date, only when verified), other costs
(country costs are linked, not copied), intakes and verified deadlines, scholarships by scope
(program-specific, university-wide, country-wide), applying (general steps clearly separated from any
program-specific procedure), official resources, the university and country hubs, related programs, and,
for students, how many of their saved preferences the listed information confirms ("3 of 4"; never a
probability). The **Apply** button appears only when an "Application portal" link is recorded.

New structured data (all optional, managed in the admin with verification and the audit log):
`Program.specialization`, `Program.study_mode`, categorised `Program.official_links`; `ProgramInfo`
(curriculum, other costs, application procedure); and `Scholarship.program_id`, which makes a
scholarship program-specific (the admin checks the program belongs to the scholarship's university and
country). The program comparison adds specialization, study mode, verified deadlines, listed
requirements and scholarships, still without scores or winners. The demo seed adds none of this data.

## University Intelligence Hub

Each university page (`/universities/<id>`) is a research hub with 13 sections: quick facts, overview,
programs, tuition and costs, admission requirements, intakes and deadlines, applying, scholarships,
student life, international students, official resources, the country, and related universities, plus
"Plan your next step" links. No rankings, acceptance rates or statistics are stored or shown.

- **Derived from the catalogue** (`app/services/university_hub.py`): program, field and degree-level counts,
  teaching languages, intake months, a program list, and verified tuition (a range across verified
  programs, "Tuition varies by program", never an average). A fixed number of queries per page (tested)
- **Structured, separately verified records** (each with source URL, verification state and date through
  the existing `VerifiableMixin`, managed in the admin under Catalogue):
  - **University information** (`UniversityInfo`): university-level tuition, admissions, application
    procedure, international students, student life, services, accommodation, campus
  - **Admission requirements** (`AdmissionRequirement`): university-wide or per program; minimum grade (with
    its scale), English test and minimum score, work experience, qualification, prerequisites, documents,
    portfolio. Validated (a minimum grade can't exceed its scale; a program must belong to the university)
  - **Program deadlines** (`ProgramDeadline`): per program, intake and applicant group, **shown publicly only
    once verified**
- **Requirement comparison** (`app/services/requirements.py`): a signed-in student sees their own profile
  next to each listed requirement ("Meets listed threshold", "Needs review", "Not provided", "Not
  comparable", "Check yourself"). Grades are never converted between scales and scores never between
  tests. It is labelled as a comparison with the currently listed requirement, not an admission decision.
  Visitors see the requirements without any profile column
- **Official links** use the country format (`Label|https://…|Category`; categories: Admissions,
  International office, Program catalogue, Application portal, Student services, Accommodation,
  Scholarships), validated by the same shared code. Institution type is recorded only if an official
  source states it
- **Connected to the rest of Globify**: program filters submit to the existing catalogue
  (`/programs/?university=<id>`), the existing shortlist and compare (Compare is offered to students and,
  with a sign-in prompt, to visitors), the country hub (costs, visas, student life, scholarships), related
  universities by shared fields (neutral wording, not a ranking), the Finder, the Cost Planner and the
  Application Checklist
- The seeded free-text notes (tuition, application, English, deadlines) are generic demo text; the hub
  labels them "General note, not specific to this university's programs". The demo seed adds no
  requirements, deadlines, official links or university information, because none could be verified

## Country Intelligence Hub

Each destination page (`/destinations/<slug>`) is a research hub with 16 sections: quick facts, overview,
study fields, universities, programs, tuition and costs, scholarships, applying, admission and
requirements, visa and residence, accommodation, healthcare, student life, part-time work, after
graduation and official resources, plus "Plan your next step" links into the rest of Globify.

- **Derived, not duplicated** (`app/services/country_hub.py`): counts, universities with program counts, a
  program sample across universities, fields with the most programs, cities, intake months and teaching
  languages on listed programs, and verified tuition all come from the catalogue. The page runs a fixed
  number of queries however large the catalogue is (a test checks this)
- **Structured, separately verified facts** (`CountryInfo`, one record per country and topic: education
  system, tuition, living costs, other costs, application, admission, recognition, deadlines, visa,
  accommodation, healthcare, student life, work, after graduation). Each record has its own source URL,
  source name, verification state and last-verified date through the existing `VerifiableMixin`.
  Admins manage them under **Catalogue → Country information**, with the usual audit log and rules (no
  future verification dates; a source and date are required before a record counts as verified)
- **Honest gaps**: a topic with no record says so ("Visa information is not currently available in the
  Globify catalogue."), next to the relevant official links. No fees, visa rules, work limits or
  deadlines are generated. Tuition figures appear only for verified programs; the visa section always
  reminds readers that rules change
- **Grouped official resources**: official links take an optional category
  (`Label|https://…|Immigration`; categories: Education, Immigration, Government, Scholarships,
  Recognition, Embassy/Consulate). Immigration links also appear in the visa section
- **Cross-links** keep the country: Find programs, Study Abroad Finder (opens with the country chosen),
  University, Scholarship and Program finders, Cost Planner ("Estimate only. Actual costs vary."),
  Application Checklist, Guides and Experts
- **Ready for comparison**: `country_hub.structured(country)` returns plain, JSON-friendly data (counts,
  levels, intakes, languages, verified tuition, and each topic with its verification)
- Countries also have a `currency` (ISO code). The demo seed fills currency codes and categorises the seeded
  official links; it adds no `CountryInfo` records, because none could be verified. Seeding backfills these
  on existing databases without overwriting anything an administrator has edited

## Study Abroad Finder

`/finder` is a short, skippable wizard (field, degree, destination, academic background, English, budget,
intake, preferences) that leads to `/finder/results`: matching programs, the universities and countries
they belong to, potential scholarship opportunities, and guides for the chosen destinations. It is a
discovery tool: it never estimates chances of admission, eligibility, scholarships or visas.

- **Shareable results, private details**: criteria (field, degree, countries, language, intake,
  duration, tuition limit, budget, target year) are GET parameters, e.g.
  `/finder/results?field=Computer+Science&level=Master&country=italy&language=English`. Grades, English
  scores and work experience are kept in the browser session (or read from a student's profile) and are
  never put in a URL. "Clear my answers from this browser" removes them
- **Transparent matching** (rules documented in `app/services/finder.py`): field, degree and country
  narrow the list; language, intake and duration narrow it but keep programs that don't list that
  information, marked "not listed"; a tuition limit removes only programs whose *verified* tuition is
  higher, and keeps the rest as "Tuition information unavailable" unless the student asks for listed
  tuition only. Each program shows every chosen criterion as confirmed, not listed or not matching
- **Labels with explicit rules**: Strong match (all confirmed, verified record), Good match (all
  confirmed, record not verified), Potential match (nothing contradicts, something missing), Needs
  review, and Listed program (no preferences chosen). Each card also says "N of M chosen criteria
  confirmed by listed data". No percentages or probabilities
- **Requirements side by side**: the catalogue lists entry requirements as text, so the student's GPA,
  English test and work experience are shown next to them with "Review official requirements" or
  "Information missing", under "Based on the information currently listed"
- **Why am I seeing these results?** lists the filters used, what could not be checked (with real counts,
  e.g. verified tuition for 0 of 3 programs) and the label rules
- **Adjust preferences** on the results page without restarting; sort by best match, tuition or duration
  (unknown values last, never treated as zero), university or program name. Deadline sorting is not
  offered because deadlines are listed as text
- **No results**: exact counts for relaxing one choice at a time ("No tuition limit: 7 programs"), or for
  keeping just one choice when no single relaxation helps. Choices are never changed silently
- **Students**: the wizard is pre-filled from the profile ("From your profile"); answers changed in the
  Finder affect that search only ("These changes affect this search only"). "Save these preferences to
  my profile" lists exactly what would change and writes it (audited) only when pressed; blank answers
  never clear saved data. Results reuse the existing shortlist, compare and "Track application" actions
- **Explicit profile choices**: a student sees "Use my profile" (`/finder/?start=profile`) and "Start with
  blank answers" (`/finder/?start=blank`) on the wizard, and "Use my profile instead" on the results page
- **Budget**: maximum annual tuition (EUR, compared with verified tuition only), a yearly living-cost
  budget and a total budget. Living and total budgets are planning notes because the catalogue stores no
  living costs; nothing is converted between currencies
- **Related fields**: choosing a broad field such as "Engineering" offers, with an exact count, to include
  related fields ("Civil Engineering", "Aerospace Engineering"...). The rule is documented in
  `services/finder.py` and nothing is added unless the student follows the link
- **Friendly links**: `/finder/results?field=computer-science&degree=masters&country=italy` works as well as
  the canonical `field=Computer+Science&level=Master&country=italy`
- **Visitors** can use everything except saving, and are invited to create an account
- **Entry points**: homepage hero ("Find my options") and toolkit, the Plan menu, the student dashboard
  and the profile page
- **Performance**: filtering happens in SQL; related records are loaded in batches (a test checks the query
  count doesn't grow with the number of programs)

**Limits set by today's catalogue**: 0 of 46 seeded programs have verified tuition, so budget checks show
"Tuition information unavailable" until admins verify figures; requirements and deadlines are text, so
they can't be compared or sorted; intakes list months, not years; living costs aren't stored, so the
total budget is a planning note; there is no currency conversion (tuition is compared in EUR only); and
fields match exactly (choosing "Engineering" does not include "Electrical Engineering").

## Demo data

`python seed.py` builds a realistic demo site for development. Two datasets exist (`SEED_DATASET`):

- **`full`** (default for development): 48 countries across Europe, North America, Latin America,
  Oceania, Asia, the Middle East and Africa; 220 universities; 959 programs (Master 595, Bachelor 183,
  PhD 181) in 42 fields and 22 languages; 113 scholarships; 52 FAQs; 32 guides; 13 demo students and
  10 demo experts with shortlists, applications in every status, documents, tasks, appointments,
  messages, notes and notifications
- **`core`**: the original small, curated set (12 countries, 32 universities, 46 programs, 22
  scholarships). The automated tests use it so their exact assertions stay stable;
  `tests/test_seed_data.py` checks the full dataset separately

Seeding is idempotent: running it again creates nothing new, and new records added to the data files are
added on the next run. It never resets the database unless you pass `--reset`, and it refuses to run with
the production configuration.

**What is real and what is demo**

- Universities are real institutions with their real names, cities, countries and official websites.
  Scholarships are real, long-running programs with their real providers and official sites. Country
  official links are listed only where the national portal is well established
- Program titles follow each country's naming convention, and durations, intakes and languages use each
  country's typical values for that degree level. They are **not** checked per program
- No tuition figures, entry requirements (for generated programs), deadlines, scholarship amounts or
  rankings are recorded. Scholarships have the status "Check official website"
- Every catalogue record is `is_demo=True` with no verification date, so the site labels it "Demo data"
  until an administrator verifies it against the official source. All demo users are `is_demo=True`

**Where the data lives**: `seed_data/catalogue.py` assembles the datasets;
`countries_more.py`; `universities_europe.py`, `universities_americas.py`,
`universities_asia_pacific.py` and `universities_mea.py` (universities with the subjects they teach);
`catalogue_builder.py` (program conventions and generation, capped at 3 master's, 1 bachelor's and 1
PhD per university); `scholarships_more.py`; `content_more.py`; `demo_people.py` (extra experts,
students and activity).

**Demo accounts** (password `Demo-Pass-2026`): `admin@example.com`; experts `expert@example.com` and
`expert2@` to `expert10@example.com`; students `student@example.com` and `student2@` to
`student13@example.com`, with deliberately different fields, grading scales (4, 5, 10, 20, 100),
English tests (IELTS, TOEFL, Duolingo, Cambridge, planned, none), budgets, destinations, degree levels
and profile completeness.

## Technology

| Layer | Stack |
|-------|-------|
| Backend | Python 3.10+, Flask 3, Blueprints, Flask-SQLAlchemy, Flask-Login, Flask-WTF, Flask-Migrate |
| Database | SQLite (development), PostgreSQL (production) |
| Frontend | Jinja2, HTML5, CSS3 (custom properties), vanilla JavaScript |
| Tests | pytest |

## Getting started

```bash
cd globify
python -m venv venv

# Windows
venv\Scripts\activate
# macOS / Linux
source venv/bin/activate

pip install -r requirements.txt
cp .env.example .env          # Windows: copy .env.example .env

python seed.py                # creates the database, demo accounts, catalogue and guides
python run.py                 # http://127.0.0.1:5000 (checks the database schema first)
```

`python seed.py --reset` drops all tables and reseeds from scratch.

**Upgrading from an earlier phase?** Just run `python seed.py` again. It applies any new migrations
and adds the missing catalogue, content and sample activity without touching existing records.

### Demo accounts (development only)

All demo accounts share one password, set by `DEMO_PASSWORD` in `.env`
(default **`Demo-Pass-2026`**). Every demo account uses an `@example.com` address,
is flagged `is_demo` in the database, and shows a "Demo account" badge in the app.

| Role | Email | Notes |
|------|-------|-------|
| Admin | `admin@example.com` | Full management access |
| Expert | `expert@example.com` | Assigned to Arjun and Lucas |
| Expert | `expert2@example.com` … `expert10@example.com` | Different specialisations and regions |
| Student | `student@example.com` | Nearly complete profile |
| Student | `student2@example.com` … `student13@example.com` | Varying fields, grading scales, English tests, budgets and completion |

The full demo dataset (`SEED_DATASET=full`, the development default) creates all of these; the `core`
dataset creates the admin, three experts and five students. In development the login page lists the main
demo emails for each role (not passwords); choosing one also selects its sign-in option.

### Signing in

There is one sign-in page (`/login`) for everyone, with three options: **Student**, **Expert** and
**Admin** (`/login?as=expert` opens a specific option). The option is only a check on what the person
expects: the email and password are verified first, then the option must match the role stored on the
account, otherwise sign-in is refused (and audited) without revealing the account's actual role.
Access always comes from the stored role, so choosing an option can never grant anything. Each role
lands on its own area: `/student/dashboard`, `/expert/dashboard` or `/admin/dashboard`.

Signed-in sessions are tied to one exact account record (id, session version and an account
fingerprint). In development, each installation signs cookies with its own random secret, created in
`instance/.dev-secret-key` (git-ignored). A browser that was signed in to another copy, or before a
database reset, is therefore signed out instead of being mistaken for whichever account now has that id.
`seed.py` refuses to run with the production configuration.

## Environment variables

| Variable | Purpose | Default |
|----------|---------|---------|
| `FLASK_CONFIG` | `development`, `testing` or `production` | `development` |
| `SECRET_KEY` | Session signing key. **Required** in production (32+ chars) | random per installation in development (`instance/.dev-secret-key`) |
| `DATABASE_URL` | SQLAlchemy URL. **Required** in production | `sqlite:///instance/globify.db` |
| `APP_NAME`, `APP_TAGLINE` | Branding | `Globify`, `Your Complete Journey to Global Education` |
| `UPLOAD_FOLDER` | Private upload directory (never served statically) | `./uploads` |
| `MAX_UPLOAD_MB` | Upload size limit | `10` |
| `DEMO_PASSWORD` | Password assigned by `seed.py` | `Demo-Pass-2026` |
| `SEED_DATASET` | Demo data to seed: `full` or `core` | `full` (tests: `core`) |
| `MAX_DOCUMENTS_PER_STUDENT` | Documents each student can keep | `60` |
| `STUDENT_STORAGE_QUOTA_MB` | Storage per student | `150` |
| `EXCHANGE_RATE_AUTO_UPDATE` | `0` stops the automatic exchange-rate refresh | `1` (off in tests) |
| `TRUSTED_PROXY_COUNT` | Reverse proxies in front of the app, so client IPs are read correctly | `0` |
| `REMINDER_TIMEZONE` | IANA zone (e.g. `Europe/Rome`) that defines "today" for deadline reminders | empty: the server's local time |

## Database and migrations

The schema is managed with Alembic through Flask-Migrate. `seed.py` applies migrations
automatically, so development and production share one schema path.

```bash
flask db upgrade                          # apply migrations
flask db check                            # confirm the models and the migration files agree
flask db current                          # the database's revision (latest: 45fb18b4c5fd)
flask db migrate -m "describe change"     # after editing models
```

### Checking the database

`python run.py` compares the database with the code before the development server starts (read-only). If
migrations have not been applied, it prints what is missing and stops, instead of starting a server whose pages fail
with errors such as `no such column: scholarships.scholarship_type`. Nothing is changed automatically.

```bash
flask check-db      # which database file is used, its revision, pending migrations, every missing table/column
flask backup-db     # timestamped copy of the SQLite file in instance/backups (safe while the app is running)
flask db upgrade    # apply pending migrations; existing rows are kept
```

The tests never touch this database: they build a temporary in-memory one from the models. So the tests can pass
while an old `instance/globify.db` still needs `flask db upgrade`.

Which database: `DATABASE_URL` (environment or `.env`) if set, otherwise `instance/globify.db` next to
`config.py`. `python run.py` and every `flask` command build the same app, so they use the same file;
`flask check-db` prints its full path. A relative SQLite path in `DATABASE_URL` depends on the folder you run from:
use an absolute path.

| Revision | Release | Adds |
|----------|---------|------|
| `461bc8b682d1` | Initial schema | all base tables |
| `831f26054d36` | Contact form | `contact_messages` |
| `9c5730787b52` | Site settings | `site_settings` |
| `437b44d22f34` | Session security | `users.session_version`, `users.must_change_password` |
| `8e613e5bb2ed` | Search statistics | `search_stats` |
| `fd7bc7a5ee34` | Country Intelligence | `country_info`, `countries.currency` |
| `ed08d15719ef` | University Intelligence | `university_info`, `admission_requirements`, `program_deadlines`, `universities.institution_type`, `universities.official_links` |
| `626616a1d22b` | Program Intelligence | `program_info`, `programs.specialization`, `programs.study_mode`, `programs.official_links`, `scholarships.program_id` |
| `06490bb91143` | Scholarship Intelligence | `scholarship_benefits`, `scholarship_deadlines`, `scholarship_requirements`, `scholarships.scholarship_type`, `fully_funded`, `application_url`, `application_process`, `duration_info`, `intake_info` |
| `01ec050e5b0b` | Requirements & Eligibility | requirement fields on `admission_requirements` and `scholarship_requirements`, `student_profiles.english_section_min`, `tasks.source_key` |
| `ae2535b17230` | Cost & Budget Planner | `cost_figures`, `exchange_rates`, `scholarship_awards`, `budget_plans` |
| `b2a8f73d3d7f` | Deadline Center | `university_deadlines`, `reminder_log`, type, title, time zone and record status on program and scholarship deadlines, related items and reminder times on `tasks`, `student_profiles.reminder_days` |
| `45fb18b4c5fd` | Visa Center | 11 new `visa_*` tables (nationalities, categories, routes, rules, documents, finances, questions, cases, case documents, case events, practice answers) |
| `a113d49eb133` | Arrival & Student Life | 9 new `arrival_*` tables (airports, guides, checklist items, plans, flights, stays, tasks, links, contacts) |

If `flask check-db` reports that no revision is recorded (a database created without migrations), do not run
`flask db upgrade` on it directly. Back it up, find the newest revision in the table above whose additions all exist
in your database, record it with `flask db stamp <revision>`, check again with `flask check-db`, then upgrade.

### Upgrading an existing installation (Windows / PowerShell)

Extract each release into a **new, empty folder**. Extracting over an older copy and choosing to skip files
that already exist leaves the old models, services and routes in place next to the new tests and migration
(the Phase 8 symptom: `'source_label' is an invalid keyword argument`, `module 'app.services.requirements' has
no attribute 'check'`, `/student/requirements` returning 404). Then bring your data across and migrate:

```powershell
# in the NEW folder
python -m venv venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass   # only if activation is blocked
venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item ..\old-folder\.env .                                   # if you have one
Copy-Item ..\old-folder\instance\studypath.db instance\globify.db   # keeps your data
Copy-Item ..\old-folder\uploads\* uploads\ -Recurse            # keeps uploaded documents
$env:FLASK_APP = "run.py"
flask check-db                                                   # shows what is missing, changes nothing
flask backup-db                                                  # copy in instance\backups
flask db upgrade                                                 # adds the new tables and columns; rows are kept
flask load-cost-figures                                          # official minimum-funds figures, not yet verified
flask load-visa-data                                             # nationalities and visa records, not yet verified
flask load-arrival-data                                          # checklists and arrival records, not yet verified
flask update-rates                                               # European Central Bank exchange rates
flask check-db                                                   # expect: The database schema matches the code.
python -m pytest -q tests
python run.py
```

`python seed.py` also applies pending migrations, but it adds any missing demo records too (and `--reset` deletes
everything), so use `flask db upgrade` for a database with your own data. No database reset or manual SQL is needed.
`tests/test_migrations.py` runs the whole migration chain on a temporary database and fails with a clear message if
the models and migration files on disk come from different releases; `tests/test_schema_check.py` upgrades a
database from the Program Intelligence release and checks that every row is kept.

### PostgreSQL in production

```bash
pip install -r requirements-prod.txt      # adds psycopg and gunicorn
export FLASK_APP=wsgi.py                  # wsgi.py defaults to FLASK_CONFIG=production
export SECRET_KEY=$(python -c "import secrets; print(secrets.token_hex(32))")
export DATABASE_URL=postgresql+psycopg://user:password@host:5432/globify
flask db upgrade
flask create-admin                        # prompts for email, name and password
gunicorn -c gunicorn.conf.py wsgi:app
```

The full step-by-step procedure (nginx, HTTPS, systemd, backups, logs, updates and rollback) is in
**DEPLOYMENT_GUIDE.md**.

Models use only portable column types and naive UTC timestamps, so the same code runs on SQLite and PostgreSQL.

## Tests

```bash
python -m pytest -q tests
```

1293 tests, including `test_command_center.py` and `test_command_center_pages.py` for the Student Command Center, `test_arrival.py` and `test_arrival_pages.py` for Arrival & Student Life, `test_visa.py` and `test_visa_pages.py` for the Visa Center, `test_deadlines.py` and `test_deadline_pages.py` for the Deadline Center, and `test_budget.py` and
`test_budget_pages.py` for the Cost & Budget Planner. Phase 1: registration and validation, login per role, case-insensitive email,
failed-login auditing, inactive accounts, open-redirect protection on `?next=`, POST-only logout,
CSRF enforcement, the full role-access matrix (every role against every protected area), cascading
deletes, profile completion, field-level audit diffs, error pages and the health check.

Phase 2: seed counts against the spec, seed idempotence, "no demo record presented as verified and no
invented fees", every public page (with and without data), 404s, each filter and their combinations,
rejection of invalid filter values, LIKE-wildcard escaping, page clamping, search API and HTML escaping
of queries, contact form storage/validation/honeypot/rate limit, cost-calculator arithmetic and input
validation, article-renderer escaping, and blocking of `javascript:` URLs.

Phase 3: every student page, role isolation (experts and admins get 403, anonymous users go to login),
each wizard step's validation, audit rows per changed field, zero years of experience counting as an
answer, multi-select storage, the single "profile complete" notification, shortlist toggling (JSON and
form), rejection of bad item types/ids and external `next` URLs, private shortlists and applications
(other students get 404), the preference filter, compare limits and de-duplication, objective fit
checks (tuition only compared when verified), application creation, duplicates, automatic dates,
date validation, status audit rows and expert notifications, deletion, stage states, target dates
after submission, and roadmap toggling without auto-completion.

Phase 4: genuine uploads of every allowed type, refusal of disguised and disallowed files (nothing
written to disk), the 413 size limit and document quota, access rules for owner / assigned expert /
other expert / other student / admin / anonymous, security headers, Word files never inline,
rename / new version / delete including files on disk, path-traversal protection, document review
rules, task permissions (expert tasks are status-only), validation and privacy, time-zone conversion
(including half-hour offsets), booking notice / range / overlap / availability rules, every appointment
transition, student move and cancel, notification actions and privacy, internal-only links, an inbox for
every role, and once-a-day reminders plus the CLI command.

Phase 5: every expert page and tab, 403 for other roles, the assignment boundary (other experts'
students, unassigned students and non-students all 404, including lists, reviews, tasks, notes,
appointments and file downloads, and access moving on re-assignment), document review rules and
notifications, every appointment action and the unknown-action 404, pausing availability, task
creation and permissions, private notes that never reach the student, author-only note deletion,
profile updates reaching the public page, who can message whom, history after re-assignment, sending,
reading, polling, one notification per conversation, message privacy and validation (including HTML
escaping), and the student inbox showing the assigned expert before the first message.

Finder: the wizard and its catalogue-based choices; valid submission to a shareable URL; rejection of
invalid grades, scores, budgets and choices; field, degree, country, language, intake, duration and
verified-tuition filters alone and combined; deterministic ordering; missing data reported as unknown;
no "match" labels without preferences; no-results relax and keep-only suggestions; visitor access;
profile pre-fill; no silent profile changes; temporary vs saved information; explicit save (audited);
blank answers never clearing the profile; students-only saving; clearing session answers; shortlist,
compare and track-application integration; personal details never in URLs; other students' data never
shown; hostile parameters; CSRF; constant query count; and no over-promising wording.

Search: discovery and short-query pages; every result type; multi-word matching across fields; exact
names first; whole-word matching for short words; degree words; type words; the subject + place rule
and its limits; deterministic ranking; every filter (names and slugs, unknown values ignored, type-specific
filters only on their tab, no filter that returns nothing); URL state; pagination and clamping; real tab
counts; no-results and related results; suggestions and type hints; private and unpublished data never
found; escaping of hostile queries; SQL wildcards treated literally; no errors on malicious input; no N+1
queries; anonymous statistics; and save/compare from results.

Homepage: every link on the page resolves for visitors, students, experts and admins; no empty,
`#` or `javascript:` links; forms only target existing routes; planned features are marked and not
links; guide topics and journey stages disappear or fall back when there is no matching content;
student-only tools follow the role; menus are accessible disclosures; the program finder filters
correctly with options from the database; counts match the database; no invented claims; unverified
data says so and verified tuition is shown; experts show only stored, available profiles; heading
levels never skip; repeated card actions and save buttons have distinct accessible names; and empty
sections are left out.

Phase 7: security headers and the CSP nonce, no un-nonced inline scripts or inline event handlers
anywhere in the templates, HSTS only with secure cookies, no caching of signed-in pages, account and IP
lockout (including unknown emails and reset after a successful sign-in), registration rate limiting,
the password policy, session revocation on password change / admin reset / "sign out other devices" /
deactivation, legacy session ids, forced password change after admin-set passwords, account settings for
every role, email changes needing the current password, change-password validation, the
`create-admin` password policy, sign-in required on every private page, CSRF required on every POST
endpoint, role areas being exclusive, and no broken internal links for any role.

Requirements and eligibility: program and scholarship requirements by category with sources, verified /
unverified / demo states and "no official source recorded"; every comparison rule (same grading scale only, no
conversion even for higher grades on another scale, unknown scales, same test only, planned tests, section minimums,
nationality lists and exemptions, the previous-degree table, prerequisites never inferred from a degree title, field
matches by name, age limits near the boundary); the six statuses; missing profile data never shown as a failure;
missing, uploaded, reviewed, changes-requested and submitted documents; another student's documents never used or
shown; checklist tasks created through the task service with an audit row, never duplicated (repeat requests, done
tasks, and a database constraint); dashboard counts matching the records, each requirement counted once; Finder data
status, structured rows and this search's own answers; Scholarship Finder labels without percentages; admin create /
edit / delete with field-level audit rows; invalid input; 403 for students and experts; the student role for the
checker; CSRF; privacy for visitors, experts and other students; a constant query count; the profile section score;
and the existing hubs, Finder, search, authentication, documents, applications, expert workspace and admin dashboard.
Regression set (`test_requirements_regression.py`): persisted fields and defaults, model value checks, eligible /
ineligible / missing-data students, empty reports (also with no profile), minimums and maximums, unsupported
comparisons, TOEFL section scores and non-numeric scores, scholarship labels, unverified counts, the report structure,
a student without a profile row, invalid and valid admin and profile-wizard submissions. Migrations
(`test_migrations.py`): a fresh database built by the migration chain matches the models (`flask db check`), and a
database from the previous release keeps its rows through upgrade, downgrade and upgrade again.

The suite runs on Windows, macOS and Linux. The two reminder tests that simulate other server time zones switch the
process zone where `time.tzset` exists (macOS, Linux) and use `REMINDER_TIMEZONE` on Windows, which has no `tzset`.

Phase 6: every admin page and edit screen, 403 for students and experts (including CSV exports and
deletes), creation with slugs and audit rows, one audit row per changed field, every verification rule,
"mark verified today", tuition and scholarship-status rules, duplicate names on create and edit, delete
protection and shortlist clean-up, list filters, the article lifecycle and HTML escaping, FAQ publishing,
creating users with profiles, duplicate and weak passwords, deactivation rules (self and last admin),
password resets, assigning and reassigning experts, admin document review and appointment cancellation,
CSV formula escaping, announcements (including external links being refused), contact-message status,
the banner / registration / support-email settings and their validation, audit-log filters and export,
and analytics matching real counts.

## Project structure

```
globify/
├── app/
│   ├── __init__.py            # application factory, error handlers, CLI
│   ├── extensions.py          # db, migrate, csrf, login_manager
│   ├── navigation.py          # per-role menus (auto-hide unbuilt modules)
│   ├── models/                # one module per domain area
│   │   ├── base.py            # mixins: timestamps, verification fields
│   │   ├── user.py            # User, Role, ExpertProfile
│   │   ├── student.py         # StudentProfile, StudentNote, RoadmapProgress
│   │   ├── country.py  university.py  program.py  scholarship.py
│   │   ├── application.py  document.py  task.py  appointment.py
│   │   ├── message.py  notification.py  content.py (Article, FAQ)
│   │   ├── shortlist.py  audit.py  contact.py (ContactMessage)
│   │   ├── budget.py          # CostFigure, ExchangeRate, ScholarshipAward, BudgetPlan
│   │   ├── deadline.py        # shared deadline fields, UniversityDeadline, ReminderLog
│   │   ├── visa.py            # visa reference records and the student's own cases
│   │   ├── arrival.py         # arrival reference records and the student's own plans
│   │   ├── requirement.py     # fields shared by admission requirements and scholarship criteria
│   ├── roadmap.py             # the 12 roadmap steps (homepage + student roadmap)
│   ├── routes/                # blueprints: main, auth, universities, programs, scholarships,
│   │                          #   student, expert, admin, files (document downloads),
│   │                          #   notifications (inbox shared by every role),
│   │                          #   _messaging (message views shared by students and experts),
│   │                          #   account (settings for every role), finder (Study Abroad Finder)
│   ├── security_headers.py    # CSP nonce, security headers, forced password change, proxy support
│   ├── forms/                 # WTForms classes
│   ├── services/              # audit, notifications, catalog (filters + search),
│   │                          # content (safe article renderer), calculator, profile_wizard,
│   │                          # shortlist, compare, applications, roadmap, documents,
│   │                          # tasks, appointments, reminders, messages, expert (scope),
│   │                          # security (brute-force limits), settings, analytics, admin_crud,
│   │                          # search (global search engine and statistics),
│   │                          # finder (Study Abroad Finder matching),
│   │                          # country_hub, university_hub, program_hub, scholarship_hub,
│   │                          # requirements (the one requirement comparison and checker),
│   │                          # budget (planner arithmetic), exchange (rates), cost_data,
│   │                          # deadlines (Deadline Center lists and calendar), timeline,
│   │                          # visa (Visa Center), visa_data (starter records),
│   │                          # arrival (Arrival & Student Life), arrival_data (starter records)
│   │                          # command_center (the student dashboard, next steps and journey)
│   ├── admin_resources.py     # declarative admin screens for catalogue and content
│   ├── visa_resources.py      # the same for visa records
│   ├── arrival_resources.py   # the same for arrival records
│   ├── arrival_content.py     # general checklist tasks and advice
│   ├── utils/                 # decorators, security, passwords, filters, icons, choices
│   ├── templates/
│   │   ├── base.html
│   │   ├── layouts/           # public, auth, dashboard shells
│   │   ├── partials/          # navbar, footer, sidebar, topbar, toasts, confirm modal
│   │   ├── macros/            # form fields, UI components, catalogue cards and filters,
│   │   │                      #   requirements (requirement tables, sources, document status)
│   │   ├── public/ universities/ programs/ scholarships/
│   │   ├── auth/ student/ expert/ admin/ errors/
│   └── static/
│       ├── css/               # style, components, public, dashboard, student, workspace,
│       │                      # expert (incl. messaging), admin, responsive
│       └── js/                # main, forms, public (filters, checklist, save buttons), search,
│                              # calculator, student (roadmap, compare, tasks, uploads),
│                              # notifications (topbar bell), messages
├── migrations/                # Alembic
├── seed_data/                 # demo catalogue, content and people used by seed.py (see "Demo data")
├── tests/
├── uploads/  instance/        # private runtime data (git-ignored)
├── seed.py  config.py  run.py
├── requirements.txt  .env.example  .gitignore
```

## Architecture notes

**Changing the product name.** Set `APP_NAME` and `APP_TAGLINE`. Templates never hard-code the name.

**Access control.** Each role blueprint calls `restrict_blueprint(bp, Role.X)`, which checks every
request before any view runs. `role_required(...)` is available for individual views elsewhere.
Admins manage the platform from `/admin`; they cannot open the personal student or expert
workspaces (those return 403 by design).

**Reference data is never presented as verified by default.** `Country`, `University`, `Program`
and `Scholarship` share `VerifiableMixin`: `official_url`, `last_verified`, `is_demo` and
`updated_by_id`. Templates render `record.verification_label`, which reads
"Demo data - verify with official source" until an admin records a verification date.

**Audit trail.** `services.audit.log_action()` records security events. `apply_changes(obj, data)`
assigns form data and writes one audit row per changed field with old and new values; admin
edit screens in Phase 6 use it for "updated by / previous value / new value" history.

**Article format.** Guides use a small text format (`## heading`, `- list`, `1. list`, `> note`,
`**bold**`, `[label](https://...)`) rendered by `services/content.py`. All text is HTML-escaped first
and only http(s) links are allowed, so article content cannot inject markup.

**Catalogue queries.** `services/catalog.py` validates every filter value against known options
before it reaches a query, escapes `%` and `_` in free-text search, and clamps out-of-range pages.

**Admin resources.** Catalogue and content screens are declared once in `app/admin_resources.py`
(model, form, list columns, search, filters, public link). `routes/admin.py` turns each declaration
into list / new / edit / delete pages, plus "verify" for catalogue records and "publish" for content,
all sharing the same audit trail and validation.

**Comparison without ranking.** `services/compare.py` returns facts and Yes / No / Not enough
information answers for the student's own preferences. Budget is only compared when a program has a
verified tuition figure in EUR, and living costs are never assumed.

**Ownership checks.** Student routes load applications with `filter_by(id=..., student_id=current_user.id)`
and return 404 for anything else, so record ids cannot be probed.

**Shortlist integrity.** A saved item points to exactly one university, program or scholarship,
enforced by a database check constraint and per-type unique constraints.

## Internal API

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Liveness and database check (JSON) |
| GET | `/api/search/suggest?q=` | Up to 8 search suggestions: `{type, type_label, label, detail, url}` |
| GET | `/cost-calculator/options?country=&university=` | Planner menus: `{currency, universities, programs}` |
| POST | `/student/shortlist/toggle` | Body `{type: "program"\|"university"\|"scholarship", id}` → `{saved, message, count}` |
| POST | `/student/roadmap/<step>` | Body `{complete: true\|false}` → `{key, complete, percent}` |
| POST | `/student/tasks/<id>/status` | Body `{status: "todo"\|"in_progress"\|"done"}` → `{id, status, label, done}` |
| GET | `/notifications/api/summary` | `{unread, items: [{id, title, body, is_read, icon, created_at, url}]}` |
| POST | `/notifications/<id>/read` | Body `{unread?: true}` → `{id, is_read, unread}` |
| POST | `/notifications/read-all` | → `{updated, unread: 0}` |
| GET | `/documents/<id>/view`, `/documents/<id>/download` | File for the owner, assigned expert or an admin (404 otherwise) |
| POST | `/student/messages?with=<id>`, `/expert/messages?with=<id>` | Form `body` with `Accept: application/json` → `{message}` |
| GET | `/student/messages/poll`, `/expert/messages/poll` | `?with=<id>&after=<message id>` → `{messages, unread_total}` |

The POST endpoints also accept normal form posts and redirect, so everything works without JavaScript.

JSON endpoints for shortlist, compare, tasks and notifications arrive with their modules.
`window.Globify.api(url, {method, body})` sends the CSRF token automatically.

## Security notes

**Accounts and sessions**
- Passwords hashed with Werkzeug (scrypt); one policy for every place a password is set
- Constant-time handling of unknown emails during sign-in; lockouts behave identically for them
- 5 failed sign-ins lock an email for 15 minutes, 20 lock an IP; 5 registrations per IP per hour
- Session cleared on sign-in and sign-out; sign-out is POST-only
- Password changes, admin resets and "sign out other devices" end all other sessions immediately
- Admin-set passwords must be replaced at the next sign-in
- `HttpOnly` and `SameSite=Lax` cookies; `Secure` cookies and HSTS in production
- Production refuses to start without a strong `SECRET_KEY` and a `DATABASE_URL`

**Requests and responses**
- CSRF tokens on every form and JSON request (checked by a test for every POST endpoint)
- Content-Security-Policy with a per-request nonce; the site cannot be framed
- Redirect targets validated against the current host; notification links must stay inside the app
- User content is always HTML-escaped; articles use a small safe format instead of HTML
- CSV exports escape cells that would otherwise run as spreadsheet formulas

**Data access**
- Role areas are exclusive; experts only see students assigned to them (404 otherwise)
- Students only see their own records (404 for anyone else's)
- Uploads are identified by content, stored outside `static/` under random names, size- and
  quota-limited, and served only to the owner, their assigned expert and admins, with `no-store`,
  `nosniff` and a sandbox on previews
- Every important change is in the audit log with who, when, and the old and new value

**Deliberate trade-off:** the CSP allows inline *styles* (`style-src 'unsafe-inline'`) because progress
bars and charts set their width with a style attribute. Inline styles cannot run code; inline scripts
remain blocked unless they carry the nonce.

## Production checklist

1. `FLASK_CONFIG=production`, a random 32+ character `SECRET_KEY`, and a PostgreSQL `DATABASE_URL`
2. Serve over HTTPS only (secure cookies and HSTS switch on automatically in production)
3. If a reverse proxy sits in front of the app, set `TRUSTED_PROXY_COUNT` (usually `1`)
4. Put `UPLOAD_FOLDER` on persistent storage that is backed up with the database, and never serve it
   directly from the web server
5. `flask db upgrade`, then `flask create-admin` (don't run `seed.py` in production; it refuses to)
6. Schedule `flask send-reminders` and `flask update-rates` once a day (see `deploy/globify-daily.*`)
7. Enable gzip or Brotli compression in the web server or proxy (the homepage HTML is about 136 KB raw
   and 13 KB compressed, mostly repeated inline icons)
8. **Verify catalogue content** before real students rely on it. Seed records are demo data; an admin
   must check each record against its official source and mark it verified
9. Have the privacy policy, terms and cookie pages reviewed for your jurisdiction (they are templates)

## Future improvements

Outgoing email (verification on sign-up, self-service "forgot password", and email copies of
notifications), two-factor authentication for admins and experts, virus scanning of uploads, a shared
rate-limit store such as Redis when running several app servers (the current limits are based on the
database, which works across servers but adds a query per sign-in), and full-text search on PostgreSQL.
