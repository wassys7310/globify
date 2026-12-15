# Globify design phase 2: university, program, country and scholarship discovery

Completed 14 December 2026, in the working copy at `D:\Globify`.

## 1. Pages redesigned

| Page | What changed |
|---|---|
| Universities, Programs, Scholarships | Navy search header with live totals, grouped filters, removable filter chips, sorting, grid or list, new cards, pagination |
| Destinations | Search by country, city, language or subject, region filter, sorting, flag cards |
| University profile | Tabs: Overview, Programs, Fees, Admissions, Scholarships, Location and living (with accommodation), Resources |
| Program profile | Key facts under the title. Tabs: Overview, Requirements, Fees, Deadlines and applying, Scholarships, University and location, Resources |
| Country guide | "Where to begin" in four steps. Tabs: Overview, Study options, Costs, Scholarships, Admissions, Visa and arrival, Living there, Resources |
| Scholarship detail | Funding and deadline ticket beside the title. Tabs: Overview, Eligibility, Funding, Deadline, Applying, Source, Related |
| Homepage, site search, Finder, student Discover pages | Use the same new cards, so there is one card design everywhere |

Every detail page also has a "What is on record" card. It lists which topics have information and which do not, and each line opens the right tab.

## 2. Files modified

- Python: `app/services/catalog.py`, `app/services/scholarship_hub.py`, and `app/routes/` `main.py`, `universities.py`, `programs.py`, `scholarships.py`, `student.py`
- Templates: `base.html`, `macros/catalog.html`, `macros/requirements.html`, the `index.html` and `detail.html` pages of universities, programs and scholarships, `public/country.html`, `public/destinations.html`, `public/index.html`, `public/search.html`, `finder/results.html`, `student/discover.html`, `student/compare.html`
- CSS: `hub.css` (rewritten), `home.css` (card rules moved out), `public.css`, `theme.css`
- JavaScript: `hub.js` (rewritten), `public.js`
- Tests: `tests/test_homepage.py`

## 3. Files created

- `app/static/css/catalog.css`: discovery header, filters, drawer, cards, compare bar
- `app/static/js/catalog.js`: live results, drawer, compare bar
- `app/templates/macros/discover.html`: shared parts of the four detail pages
- `tests/test_discovery.py`: 24 new tests
- `docs/reports/DESIGN_PHASE_2_REPORT.md`: this report

## 4. Features implemented

- **Live results.** Filters, search, sorting, chips, pages and layout update without reloading. The address changes too, so a search can be bookmarked or shared and the back button works. The server still does all the filtering, and everything works as ordinary forms and links without JavaScript.
- **New filters.** University type and verified tuition for universities. The city list follows the chosen country, and so does the university list for programs. Destinations have search and sorting.
- **Phone and tablet filter drawer**, with a "Show 12 programs" button that counts as you choose. It closes with Escape.
- **Compare bar.** Pick up to four universities, programs or scholarships across pages, then open the existing comparison. A visitor who is asked to sign in has the selection in the return address.
- **Tabs** with keyboard arrows, links to a specific tab, sticky position and sideways scrolling on phones. Old links such as `#costs-title` still open the right place.
- **Expandable sections** for filter groups and general planning guidance.
- **Requirement tiles** with icons for academic, language, degree, document and other conditions.
- **Honest gaps.** Missing values read "Not specified", "Not verified yet" or "Not recorded yet" in a dashed or muted style. Deadlines get a date tile and a days-left count only when the record is verified. No rankings are shown, because none are stored.

## 5. Backend functionality preserved

- No change to the database structure, migrations, sign-in, roles, CSRF protection, or the student, expert and admin workspaces beyond the student Discover and Compare pages listed above.
- Existing addresses and filter names still work. Save, Compare, application tracking and the Finder use the same routes as before.
- Compare and Save stay hidden for experts and administrators.
- My browser checks and the automated tests were set up to use separate databases, not the project database. See the database note in section 7.
- The credit `Developed By Waseem Akram | Software Engineer` is on every page.

## 6. Tests executed and results

**Automated tests.** The full suite passes: 1,370 of 1,370 tests (1,346 existing and 24 new). Before any change it was 1,346 of 1,346. A few spacing rules in the stylesheets were adjusted while that run was in progress. Afterwards the 32 discovery and theme tests were run again and passed.

Two homepage tests were updated, because the new card shows tuition as a labelled fact and the Compare label has slightly different markup. They check the same things as before.

**Browser checks** in headless Microsoft Edge:

- 205 page and width combinations, with every tab opened: 70 as a visitor at 320, 390, 768, 1024 and 1440 px, and 135 as student, expert and admin at 320, 768 and 1440 px. No page scrolled sideways and there were no console errors.
- Working end to end: filters, search, sorting, chips, clear all, back button, pages, grid and list, drawer, tabs, deep links, compare for all three types, and save, including after results had been replaced.
- Light and dark themes reviewed by eye on the eight main pages, at desktop and phone width.

Some small spacing changes were made after this. A final visitor sweep of 14 pages at all five widths (70 checks) was then clean.

Not tested: Firefox, Safari, real phones, and screen readers.

## 7. Remaining problems

1. **The catalogue is still demo data.** No university, program or scholarship is verified. There are no tuition figures, institution types, admission requirements or verified deadlines, so those filters and cards say so. The university type and tuition filters appear by themselves once such data is added.
2. **`release\Globify` is out of date.** It still has the design from before phases 1 and 2 and needs rebuilding before you share it.
3. Egypt, Hong Kong, Mexico and Saudi Arabia have no flag drawing yet and show their country code.
4. University pictures are illustrations, not photos, and logos are initials.
5. The compare selection is stored in the browser, so it does not follow a student to another device. Saved items do.

6. **The project database file changed while the final tests were running.** It matched its starting fingerprint after most of the browser checks, but not at the end. I did not open it to find out what changed. Globify was also running on port 5000 with that database the whole time, so normal use such as signing in would explain it, but this is not confirmed.

## 8. Recommended phase 3

**Student workspace**: dashboard, shortlist, comparison, application tracker, documents and Deadline Center in the same design. The Discover pages inside it already use the new cards, so the rest of the workspace is now the visible gap.

Alongside it, verifying even 10 to 20 popular universities with real fees, requirements and deadlines would do more for visitors than any further design work.
