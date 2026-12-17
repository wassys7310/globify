# Globify redesign, Dec 2026: final report

Branch `ui-polish-dec-2026` (local, not pushed). Builds on the polish commit 739ad68.

## 1 to 3. Audit, page inventory, problems

See [PHASE_1_AUDIT.md](PHASE_1_AUDIT.md) and the generated [route_inventory.md](route_inventory.md) (316 routes, 153 templates, 4 roles).

## 4. Design system

See [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md). Navy, professional blue and one teal accent replace the royal blue and saffron. Inter is the only font. Type and spacing scales are tokens. Shared rules cover buttons, cards, badges, inputs, tables and alerts.

Approach: the app already had one component layer (macros plus `theme.css` loaded last), so the redesign changed that layer instead of adding a second design system. Every page picks up the new identity from the same tokens.

## 5. Templates changed

| Template | Change |
|---|---|
| `partials/_navbar.html` | Direct links for Universities, Countries, Programs, Scholarships; Resources (three columns: Plan, Prepare, Guides) and About menus; "Get started" button; flat list on phones |
| `public/index.html` | Hero actions "Explore universities" and "Find your program"; browse-by-subject tiles with live counts; removed the 12-step block from the feature grid |
| `macros/catalog.html` | University cards gather missing tuition and type into one quiet line |
| `student/dashboard.html` | Profile completion with a bar in the hero facts |
| `partials/_footer.html` | Reads guide topics from the new Resources menu |
| `base.html` | Dropped the second font preload |

All other templates change through the shared CSS and macros.

## 6. CSS and JavaScript changed

`theme.css` (tokens, components v2, navbar v2, card, workspace rules), `home.css`, `student_ui.css`, `admin.css`, `catalog.css`, `hub.css`, `dashboard.css` (colour references now use tokens), `home.js` (globe colours). Python: `navigation.py` (menu groups), `routes/main.py` (subject counts), `utils/icons.py` (`subject_icon`), `__init__.py` (template global).

## 7. Phase summaries

| Phase | Result |
|---|---|
| 1 Audit | Report and route inventory |
| 2 Design system | New tokens, Inter only, component rules, hard-coded brand colours replaced with tokens in every stylesheet |
| 3 Public | New navigation, homepage, catalogue cards, shorter country flag bands, one cover colour family |
| 4 Student | Profile completion in the header; four main counts lead, four preparation counts as a quieter row; calmer priority edges on next steps |
| 5 Auth | Login and register already use the split-screen layout, labelled fields, password show/hide and role choice; checked in the new colours, no change needed |
| 6 Admin | Blue accent instead of violet; figure icons in one colour, red only for items needing attention; badges no longer break mid-word (the "Featured" badge did) |
| 7 Expert | Same accent and hero as admin |
| 8 Polish | 46 pages checked at 390px and 768px as visitor, student, admin and expert: no sideways scrolling, no console errors. Dark mode checked. Full test suite run (below) |

## 8. Responsive testing

Checked with a real browser (Edge via Playwright) at 390, 768, 1024, 1150 and 1440px. The public menu collapses into the phone menu below 1100px. The Resources menu is centred under its button so it stays on screen at 1100 to 1440px. On phones the homepage hides the decorative globe and sample card.

## 9. Tests

Full run on 17 Dec 2026: **1,468 passed, 0 failed** (`pytest tests`, 13 min 49 s). Tests changed only where the structure changed on purpose:
- menu tests now check the four direct links plus the Resources and About menus (2 menu buttons instead of 4);
- role menu test uses the new group names; experts now see the same public menus as visitors (student-only tools are still hidden from them);
- "Sign up" button is now "Get started";
- university card test checks "Tuition not verified yet" and "Type not recorded yet" (same rule: missing facts are never invented).

## 10. Known remaining items

- Forgot password, reset password and email verification do not exist in the backend; not built.
- No testimonials (none genuine and authorised exist).
- Rankings stay hidden (not verified data).
- The 7-stop journey on the homepage was kept instead of the 5-step Discover to Apply list, because it also covers documents, visa, travel and arrival, which Globify supports.
- Social links in the footer were not added: there are no official accounts to link to.
- Plus Jakarta font files remain in `static/fonts` (a test checks they are served) but no page uses them.
- `release/Globify` still has the old design and needs rebuilding.
- Not pushed live. Pushing main redeploys https://globify-ye6s.onrender.com.
