# Globify design phase 1: design system and homepage

Completed 14 December 2026, in the working copy at `D:\Globify`.

## 1. What was changed

**Design system.** One palette, type scale, shadow set and button style now live in `theme.css`: deep navy, a strong blue, and a saffron accent used sparingly for search, the active menu and key actions. Fonts are the self-hosted ones the project already had (Plus Jakarta Sans and Inter). Light and dark themes both use the same tokens, so the other public pages, sign-in pages and workspaces pick up the new look too.

**Homepage.** It keeps the database content and is rebuilt in this order:

| Section | What it does |
|---|---|
| Hero | Your exact headline and supporting text, one search box with four tabs (Everything, Programs, Universities, Scholarships), an interactive globe, a dashboard preview labelled "Sample", and live catalogue counts |
| Destinations | Flag, name, popular fields, languages, real university and program counts, and Explore. Region filter covers all countries |
| Universities and programs | Cards from the database, with View, Compare and Save |
| Scholarships | Ticket-style cards, with links by degree level |
| Journey | Explore, Shortlist, Apply, Documents, Visa, Travel, Arrive, as keyboard-friendly tabs |
| Features | The tools that exist today, with a small working budget slider |
| Experts, guides, FAQ, final call to action | Kept and restyled |

**Navbar.** Four groups with icons and short descriptions, a "Free account" tag on tools that need sign-in, clear Sign in and Sign up buttons, active states, and a phone menu. The light and dark switch is now reachable on phones and tablets. Before, it disappeared there.

**Footer and credit.** The footer is reorganised into five columns. Every page shows `Developed By Waseem Akram | Software Engineer` exactly once, from one shared file.

**Icons and artwork.** Interface icons come from the existing icon helper in the Lucide style. Flags and campus illustrations are original SVG files in the project. There are no new libraries and nothing loads from another website.

**Small fixes found on the way.** Sign-in and sign-up cards had no inner spacing. Warning icons on dashboards were almost invisible. Fonts were downloaded twice. The homepage said the requirement checker was "coming later", although it already exists. Country pages showed a two-letter code where the flag now is.

## 2. Files modified

- Python: `app/__init__.py`, `app/navigation.py`, `app/routes/main.py` (homepage query only), `app/utils/icons.py`
- Templates: `base.html`, `public/index.html`, `public/country.html`, `macros/catalog.html`, `layouts/auth.html`, `errors/_base.html`, and the partials `_navbar.html`, `_footer.html`, `_credit.html`, `_sidebar.html`
- CSS: `home.css`, `theme.css`, `style.css`, `responsive.css`, `hub.css`
- JavaScript and images: `public.js`, `ui.js`, `favicon.svg`
- Tests and docs: `tests/test_homepage.py`, `tests/test_ui_theme.py`, `README.md` (credit wording)

## 3. Files created

- `app/utils/destinations.py`: flags, map positions and region groups
- `app/static/js/home.js`: globe, region filter, budget slider
- `app/templates/partials/_brand_mark.html`: the logo mark
- `app/static/images/flags/`: 44 flags
- `app/static/images/art/`: 4 campus illustrations
- `docs/reports/DESIGN_PHASE_1_REPORT.md`: this report

## 4. Existing functionality preserved

- Flask, Jinja2 and vanilla JavaScript. No React, Node or new dependency.
- Routes, database models, migrations, authentication, roles and CSRF protection were not changed. The homepage search forms use the existing search and list pages.
- Save, Compare, search suggestions, themes and the workspaces still work as before.
- Without JavaScript the homepage still shows every section and search form. With reduced motion switched on, the globe does not tour by itself and entrance animations are off.
- The project database is byte-for-byte identical to when the work started. Browser checks used a separate temporary database.

## 5. Tests executed and results

**Automated tests:** the full suite ran 1,346 tests: 1,345 passed and 1 failed. The failure was a sentence under the homepage counts that I had reworded. I restored the wording and re-ran the six related test files (homepage, public pages, theme and credit, sign-in, roles, search): all 197 passed. The full suite was not run a second time after that one-line fix.

Two existing test files were updated because the brief changed what they check:

- The credit tests now look for the new exact wording.
- The homepage form test now also allows the university and scholarship searches.
- The "coming later" check is reversed, because that tool exists.

Eight new tests cover the exact hero wording, the search tabs and their filters, destination counts against the database, flags and their fallback, the globe stops, the seven journey stops, and the credit.

**Checks in Chrome:**

| Check | Result |
|---|---|
| Homepage at 1920, 1440, 1280, 1100, 1024, 768, 390 and 320 px, light and dark | No horizontal overflow, no console errors |
| 16 other public, sign-in and error pages at 1440 and 390 px, light and dark | No horizontal overflow, no console errors |
| Homepage and dashboard as student, expert and admin, at 1440 and 390 px, light and dark | No horizontal overflow, no console errors |
| Every internal link on the homepage: visitor 132, student 131, expert 106, admin 106 | All opened |
| Search, program, university and scholarship queries | Returned results, and an unknown word gave the empty state |
| Menus, Escape key, search tabs, region filter, journey by click and keyboard, budget slider, globe pause | All worked |
| Text contrast on solid backgrounds, six pages, both themes | No failures against WCAG AA. Text over gradients was checked by eye only |

## 6. Remaining issues

1. **The release package is out of date.** `release\Globify` still holds the previous design. Rebuild it before you send or deploy it.
2. **The catalogue is mostly unverified.** Cards keep their "Demo data" label until records are checked against official sources.
3. **Four countries show a letter code instead of a flag:** Egypt, Hong Kong, Mexico and Saudi Arabia. Their emblems are too detailed to draw by hand faithfully.
4. **University covers are illustrations, not photos.** Real campus photos need images you have the right to use.
5. **Only Chrome was tested.** Safari, Firefox and a physical phone have not been tried.
6. **External website links were not checked** in this phase.

## 7. Recommended next phase

Bring the same level of design to the catalogue: university, program, scholarship and country lists and detail pages, including filters on phones. These are the pages people reach straight from the homepage. The student dashboard and planning tools would follow.
