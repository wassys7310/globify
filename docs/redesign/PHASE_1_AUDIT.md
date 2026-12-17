# Globify redesign, Phase 1: audit and plan

Date: 17 Dec 2026. Branch: `ui-polish-dec-2026` (builds on commit 739ad68, the earlier polish pass).
Full route list, generated from the running app's URL map: [route_inventory.md](route_inventory.md).

## 1. What the codebase is

| Item | Finding |
|---|---|
| Framework | Flask with Jinja templates, SQLAlchemy models, Flask-Login, Flask-WTF (CSRF), Alembic migrations. No front-end framework. |
| Routes | 316 routes in 12 blueprints: main 21, auth 3, account 3, files 2, finder 4, notifications 6, universities 2, programs 2, scholarships 2, student 87, expert 19, admin 165 (most admin routes are generic create/edit/delete screens for catalogue records). |
| Templates | 153 HTML files. One root (`base.html`) and three layouts: `layouts/public.html` (navbar + footer), `layouts/dashboard.html` (sidebar + top bar, used by student, expert and admin), `layouts/auth.html` (split screen). Error pages use `errors/_base.html`. |
| Reusable parts | 15 macro files (`macros/ui.html`, `forms.html`, `catalog.html`, `discover.html`, `student_ui.html`, `admin.html`, ...) and 11 partials (navbar, sidebar, top bar, footer, credit, toasts, confirm modal, theme toggle). |
| Roles | Visitor, student, expert (counsellor), admin. `role_required` guards every workspace route; the sidebar is built per role in `app/navigation.py` and hides any item whose route does not exist. |
| Icons | One inline SVG set in `app/utils/icons.py` (24px grid, one stroke weight, many paths from Lucide, ISC licence). No emoji icons found in templates or scripts. |
| Fonts | Self-hosted Inter and Plus Jakarta Sans (no Google Fonts call; a test enforces this). |
| CSS | 20 files, about 4,900 lines, **all loaded on every page**, plus `student_ui.css` for students. |
| JavaScript | 14 small vanilla files (about 2,300 lines). No libraries. |
| Tests | 40 test files, 1,467 tests, all passing at the start. Many pin real behaviour (no fake links, no invented data, credit line once per page, heading order, menu accessibility). |

## 2. Page inventory (grouped)

Every page below was opened in the running app at 1440px and 390px and compared with its template.

### Public (visitor)

| Page | Route | Purpose | Current sections | Main problems | Needed |
|---|---|---|---|---|---|
| Home | `/` | Explain Globify, start a search | Hero with tabbed search and sample application card, live counts, destinations by region, featured universities, programs, scholarships, tool cards, 12-step roadmap, experts, guides, FAQ, final CTA | Very long (about 7 screens). Tool section is a wall of cards. Saffron and blue compete. Headings are heavy. The "How it works" idea is split across a 12-step grid. | Shorter story: hero, counts, destinations, universities, program subjects, scholarships, 5-step journey, features, FAQ, CTA. |
| Destinations | `/destinations` | Browse countries | Region filter, flag cards | Big flag blocks dominate. | Calmer country cards. |
| Country | `/destinations/<slug>` | One country guide | Hub with sections, official links | Long single column. | Section navigation, clear "official" vs "guidance" labels (already present in data). |
| Universities | `/universities/` | Search and filter | Filters, sort, grid, pagination, compare bar | Cards repeat "Not verified yet / Not recorded yet" four times. | Quieter cards, result count, clearer filter panel. |
| University | `/universities/<id>` | University profile | Hub hero, tabs, programs, scholarships, requirements | Good structure; visual weight uneven. | Restyle hero and section nav. |
| Programs | `/programs/`, `/programs/<id>` | Same pattern | Same | Same | Same |
| Scholarships | `/scholarships/`, `/scholarships/<id>` | Same pattern | Same | Same | Same |
| Finder | `/finder/`, `/finder/results` | Guided matching | Form, ranked results with reasons | Form feels long. | Form styling. |
| Search | `/search` | Site-wide search | Grouped results | Fine. | Restyle only. |
| Guides | `/guides`, `/guides/<slug>` | Articles | List, article | Fine. | Reading width, type. |
| Experts, About, FAQs, Contact, Legal | `/experts`, `/about`, `/faqs`, `/contact`, `/privacy`, `/terms`, `/cookies` | Information | Page header and content | Information pages look like the discovery pages. | One calm information layout. |
| Tools | `/cost-calculator`, `/cost-compare`, `/application-checklist` | Planning tools | Forms and results | Fine. | Restyle only. |
| Auth | `/login`, `/register` | Sign in, sign up | Split screen | Fine, but colours differ from the rest. | Restyle, password toggle exists. |
| Errors | 400 to 500 | Errors | Card | Fine. | Restyle. |

### Student workspace (24 sidebar items in 4 groups)

Overview dashboard, next steps, journey, roadmap, applications (list, detail, award form), shortlist, compare, discover (universities, programs, scholarships), documents, deadlines (list, calendar, timeline, reminders, detail, reminder form), tasks, requirement checker, budget planner, Visa Center (5 pages), arrival planner (13 pages), emergency center, messages, appointments, notifications, profile (overview and 6 wizard steps), settings and password.

Problems: the dashboard shows 8 KPI tiles, then next steps with heavy red bars, then applications, then deadlines, so the first screen has no clear focus. The sidebar is long (24 items). Page headers and card styles vary between the older modules (tasks, documents) and the newer ones (deadlines, visa, arrival).

### Expert workspace (10 pages)

Dashboard, students, student detail, applications, document reviews and detail, notes, appointments, tasks, messages, profile. Problems: tables and stat cards use the admin look; no clear "today" focus.

### Admin workspace (29 templates, 165 routes)

Dashboard, analytics, activity log, students, applications, document reviews, appointments, catalogue (universities, countries, programs, scholarships through the generic `resource_list` and `resource_form`), catalogue data, deadline center, experts, accounts (list, new, edit), roles, content, notifications, contact messages, Visa Center, arrival center, settings, reports.

Problems: dense tables, toolbar buttons of mixed sizes, generic forms with long single columns.

## 3. Cross-cutting UI/UX problems

1. **Three design layers stacked.** `style.css` set the first tokens, then `components.css`/`public.css`, then `theme.css` (loaded last) overrides almost everything, then `student_ui.css` overrides again for students. 78 `!important` (31 in theme.css) and 292 hard-coded hex colours.
2. **Identity mixes royal blue and saffron**, while the brief asks for navy, professional blue and teal. Two display fonts (Plus Jakarta for headings, Inter for text).
3. **Public navigation hides the main things.** The menu says Explore, Plan, Prepare, Guidance; a student has to open a menu to find "Universities".
4. **Too many cards.** The homepage tool section, the dashboard KPI wall and catalogue cards all use the same bordered card, so nothing stands out.
5. **Missing values are loud.** Catalogue cards print "Not verified yet" or "Not recorded yet" for several fields at once.
6. **Inline styles:** 15, almost all progress widths (acceptable) and a few layout one-offs.
7. **No dead links found.** Tests already check that every link on the homepage resolves and that there are no `href="#"`.

## 4. Things the brief asks for that the backend does not have

These are listed so nothing is faked. They will **not** be built as fake screens.

| Asked for | Status |
|---|---|
| Forgot password, reset password, email verification | No routes, tokens or mail sending exist. Building them is new backend work (and needs an email service). Left out; can be a later project if wanted. |
| Testimonials | No genuine, authorised testimonials exist. The section is left out. |
| Verified rankings | Rankings are not stored as verified data. Hidden everywhere. |
| Grid/list toggle on listings | Can be added in the front end only (same data). Will add. |
| Drag-and-drop upload | Can wrap the existing file input (same form post). Will add. |

## 5. Technical risks

- **Tests pin wording and structure** (exact hero text, credit line once per page, 4 menu triggers, heading order, section headings). Any change of structure must update these tests to the new structure without weakening what they check.
- **Shared templates.** `resource_list.html` and `resource_form.html` render most admin screens, so one change affects 100+ routes. Good for consistency, risky for regressions.
- **CSS cascade.** Changing tokens in `theme.css` reaches every page at once. Screenshots of every page after each phase are needed.
- **Full test run takes about 29 minutes** on this PC.

## 6. Plan

| Phase | Work |
|---|---|
| 2. Design system | New tokens (deep navy, professional blue, teal accent, neutral greys, status colours), Inter for everything, a type scale, a spacing scale, and one component layer for buttons, cards, badges, inputs, tabs, tables, alerts, empty states, pagination. Remove saffron as the action colour. Written as one new file loaded last, replacing the theme.css token block. |
| 3. Public | New navbar (Universities, Countries, Programs, Scholarships, Resources menu, About menu, Log in, Get started), homepage restructure, footer, listing cards with fewer "not recorded" lines, detail page heroes. |
| 4. Student | Dashboard with a clear first screen (greeting, profile completion, 4 key numbers, next step, deadlines), grouped sidebar, consistent page headers in every module. |
| 5. Auth | Restyle login and register in the new identity. |
| 6. Admin | Table toolbar, filters, forms in two columns, overview figures. |
| 7. Expert | Same workspace language, "today" focus on the dashboard. |
| 8. Polish | Every page at 320, 390, 768, 1024, 1440; dark mode; reduced motion; full pytest run; console errors; broken links. |
