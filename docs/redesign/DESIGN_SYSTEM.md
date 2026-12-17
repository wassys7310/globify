# Globify design system (Dec 2026 redesign)

All tokens live at the top of `app/static/css/theme.css`, which is loaded after every other stylesheet. Shared component rules are in the "Design system v2" block of the same file. Page-only styles stay in their own file (`home.css`, `catalog.css`, `hub.css`, `student_ui.css`, ...).

## Colour

| Token | Light | Use |
|---|---|---|
| `--navy` | #0b1b3a | Hero bands, sidebar, footer, headings (`--primary`) |
| `--blue` | #1f5fd1 | Main buttons, links, active states (`--secondary`) |
| `--accent` | #2cc7b4 | Teal: highlights, progress, the main action on dark surfaces (with navy text) |
| `--accent-ink` | #0b7068 | Teal used as text |
| `--background` | #f6f8fb | Page background |
| `--surface` / `--surface-muted` | #fff / #f0f3f8 | Cards / quiet panels |
| `--text` / `--muted` | #1c2536 / #566176 | Body text / secondary text |
| `--success` `--warning` `--danger` `--info` | green / amber / red / blue | Status, each with a `-soft` tint for badges and alerts |

Dark mode overrides the same tokens under `html[data-theme="dark"]`. Status colours are dark enough to be used as text (WCAG AA).

## Type

Inter (self-hosted, variable) for everything. Scale tokens: `--fs-display`, `--fs-h1`, `--fs-h2`, `--fs-h3`, `--fs-body` (16px), `--fs-sm`, `--fs-xs`, `--fs-label`. Headings 700 (h1, section titles), 680 (h2), 620 (h3), with slightly negative letter spacing; body 400 at line height 1.6.

## Spacing and shape

4px scale: `--sp-1` (4) to `--sp-24` (96). Section padding `--section-y`, card padding `--card-pad` (20). Radius: 8 (`-sm`), 12 (default), 16 (`-lg`, cards), 24 (`-xl`). Shadows: `--shadow`, `--shadow-card`, `--shadow-md`, `--shadow-lg`.

## Components

| Component | Where | Notes |
|---|---|---|
| Buttons | `.btn` + `-primary` / `-secondary` / `-ghost` / `-accent` / `-danger` / `-light` / `-outline-light`; sizes `-sm` (34) default (42) `-lg` (48) | `.is-loading` shows a spinner; `:disabled` dims |
| Cards | `.card`, `.entity-card`, `.dashboard-card` | Hairline ring shadow, 16px radius; only link cards lift on hover |
| Badges | `macros/ui.html` `badge(text, tone)` | tones: neutral, info, success, warning, danger |
| Inputs | `macros/forms.html` | 44px tall, focus ring, `aria-invalid` turns the border red, password show/hide toggle |
| Tables | `.table-wrap > .table` | Scrolls sideways on small screens |
| Empty states | `empty_state()` in `macros/ui.html` | Icon, title, text, one action |
| Breadcrumbs, pagination, progress | `macros/ui.html` | |
| Catalogue cards | `macros/catalog.html` | One card per entity type everywhere; missing facts are gathered into one quiet `.card-gaps` line |
| Modals, toasts | `partials/_confirm_modal.html`, `partials/_toasts.html` | |
| Upload | `.dropzone` (workspace.css) | Wraps the normal file input, same form post |

## Icons

One inline SVG set in `app/utils/icons.py` (24px grid, round caps, one stroke width, paths from Lucide, ISC licence). Use `{{ icon('name', size) }}`. `subject_icon(field)` picks an icon for a study field. No emoji icons.

## Motion

180ms ease-out for hover and focus; menus and modals pop in over about 200ms. Everything respects `prefers-reduced-motion`.
