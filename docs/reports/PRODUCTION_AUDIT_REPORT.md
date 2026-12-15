# Globify Production Audit Report

**Date:** 13 December 2026 · **Scope:** the full project at `D:\Globify` (app, config, migrations, seed data,
tests, static files, dependencies) · **Method:** code review, then measurement: full test suite, migrations
on PostgreSQL 16, a production server (gunicorn + PostgreSQL + HTTPS) driven end to end, 250 page/width
layout checks in Chrome, query counting, `pip-audit`, and a check of the development database.

This report lists what was found **before** any change, with the status after the fixes. The fixes, tests
and final classification are in `FINAL_PRODUCTION_READINESS_REPORT.md`. No real secret appears in this
report.

## Summary

| Severity | Found | Fixed | Open |
|---|---:|---:|---:|
| Critical | 1 | 0 | 1 (data verification, needs people, not code) |
| High | 4 | 4 | 0 |
| Medium | 10 | 7 | 3 (conditions for launch) |
| Low | 9 | 3 | 6 |

The codebase was already in good shape on security: role checks on whole blueprints, ownership checks on
every student record, CSRF on every form, a strict Content-Security-Policy, content-sniffed uploads served
only through access checks, and sign-in throttling. The serious gaps were in **running it for real**:
PostgreSQL behaviour, the production entry point, session expiry, logging, deployment and backup
procedures, and the fact that **none of the catalogue data is verified**.

## Critical

| # | Problem | Affected | Recommended correction | Blocks production? | Status |
|---|---|---|---|---|---|
| C1 | **No catalogue data is verified.** 0 of 48 countries, 220 universities, 959 programs, 113 scholarships, 10 cost figures, 75 visa records and 108 arrival records has a verification date. All are flagged demo. The 959 programs are generated from each university's subject list (title, duration, intake and language are typical values, not checked per program). No tuition, deadlines or admission requirements are recorded. 13 countries have no source link. The site labels all of it "Demo data" / "Awaiting verification", so it does not claim to be verified, but students could still act on it. | `seed_data/*`, database | Verify records against official sources in the admin area (checklist in `docs/DATA_VERIFICATION_CHECKLIST.md`), starting with visa rules and deadlines; remove generated programs that cannot be confirmed. Do not launch publicly to students until the data they rely on is verified, or launch as a clearly labelled preview. | **Yes, for a public launch** | Open (human work) |

## High

| # | Problem | Affected | Recommended correction | Blocks production? | Status |
|---|---|---|---|---|---|
| H1 | **PostgreSQL crash on long audit entries.** SQLite ignores `VARCHAR` lengths; PostgreSQL rejects the whole row. `seed.py` failed on PostgreSQL with `value too long for type character varying(255)`, and any audit note, action or field name over its column length would have turned a user action into a 500 error. | `app/services/audit.py` | Fit every audit value to its column. | Yes | **Fixed** + test |
| H2 | **No production entry point.** The only entry point, `run.py`, defaults to the development configuration. `gunicorn run:app` without `FLASK_CONFIG` would run with non-secure cookies, the demo-account list on the sign-in page and no start-up secret check. No gunicorn config or Procfile. | `run.py`, missing files | Add `wsgi.py` that defaults to production, `gunicorn.conf.py`, `Procfile`. | Yes | **Fixed** + tests |
| H3 | **Sessions never expired.** `session.permanent` was never set, so `PERMANENT_SESSION_LIFETIME` (8 h) had no effect: a sign-in lasted until the browser was closed, with no idle timeout. | `app/routes/auth.py`, `config.py` | Make sign-in sessions permanent so they expire after `SESSION_HOURS` (default 8) without activity; "Keep me signed in" keeps its own 14-day cookie. | Yes | **Fixed** + tests |
| H4 | **No deployment, backup or restore procedure** for PostgreSQL plus uploaded documents; uploads defaulted to a folder inside the code directory, which an update could overwrite. | docs, `config.py` | Deployment guide, tested backup script, nginx/systemd examples, start-up warning when `UPLOAD_FOLDER` is unset. | Yes | **Fixed** |

## Medium

| # | Problem | Affected | Recommended correction | Blocks? | Status |
|---|---|---|---|---|---|
| M1 | No production logging set-up: no format, no level setting, no log file. | `app/__init__.py`, `config.py` | `LOG_LEVEL`, optional rotating `LOG_FILE`, one format; throttled sign-ins logged. Unhandled errors are logged with stack traces (never shown to users). | No | **Fixed** + tests |
| M2 | Exchange rates were fetched from the ECB **inside page requests** (up to 4 s delay, a write during a GET) in every configuration. | `config.py`, `services/exchange.py` | Off by default in production; daily `flask update-rates` job. | No | **Fixed** + test |
| M3 | Horizontal scrolling on phones: Visa Center at 390 px and 360 px (a long nationality list widened the form), Audit logs filters at 360 px. Several grids used fixed minimum column widths. | `components.css`, `visa.css`, `expert.css`, `public.css` and 7 other CSS files | Form grids can no longer be widened by long select options; fixed minimum widths capped at the container. | No | **Fixed** + test |
| M4 | N+1 queries on list pages: Admin → Programs 104 queries, Admin → Universities 51, Destinations 57 (one per row). | `app/admin_resources.py`, `app/routes/main.py` | Eager-load the related rows. Now 7, 7 and 10 queries. | No | **Fixed** + tests |
| M5 | WTForms 3.4 removes the `(value, label)` tuple and dict choices the forms use (the suite prints the deprecation warnings). An unpinned install would break every select menu. | `requirements.txt`, `app/forms/*` | Pin `WTForms<3.4` now; move forms to `SelectChoice` later. | No | **Fixed** (pinned) |
| M6 | 405 and other HTTP errors showed the bare Werkzeug page; an error page that failed to render (e.g. database down) produced a second, unbranded failure. | `app/__init__.py`, `templates/errors` | Handlers for 405, 429 and any other HTTP error; plain fallback page if the template fails. | No | **Fixed** + tests |
| M7 | Privacy policy, terms and cookie pages are generic templates with no operator name, contact or legal basis. | `templates/public/legal.html` | Have them written or reviewed for the operator's jurisdiction before launch. | **Condition** | Open |
| M8 | No self-service password reset (the app sends no email). Users who forget a password need an administrator. | auth | Acceptable for launch; add email-based reset later. | No | Open (limitation) |
| M9 | Uploaded passports and transcripts are stored unencrypted on disk; protection relies on file permissions and disk encryption. | deployment | Encrypted disk/volume and encrypted off-site backups (documented). | **Condition** | Open (deployment) |
| M10 | Static files were sent without long caching and without versioned URLs: about 15 revalidation requests per page. | `app/__init__.py`, `config.py` | `?v=<file time>` on every static URL; one-year cache in production and nginx. | No | **Fixed** + tests |

## Low

| # | Problem | Affected | Status |
|---|---|---|---|
| L1 | Homepage and student dashboard run about 60 queries each (lazy loads); about 100 ms warm on PostgreSQL. No meaningful gain from rewriting now. | services | Open (not worth the risk) |
| L2 | 10 CSS files (about 220 KB) and inline SVG icons on every page; no bundling or minifying. Gzip and caching cover most of it. | `templates/base.html` | Open |
| L3 | The contact-form rate limit is stored in the session, so clearing cookies bypasses it. | `routes/main.py` | Open |
| L4 | An empty `DEMO_PASSWORD=` in `.env` would have given demo accounts an empty password. | `seed.py` | **Fixed** |
| L5 | `.gitignore` did not exclude `logs/`, `*.log`, `.env.*`, backups or SQLite journals. | `.gitignore` | **Fixed** |
| L6 | PostgreSQL driver and gunicorn were commented out; SQLAlchemy had no version bound. | `requirements*.txt` | **Fixed** |
| L7 | Flask-Login calls `datetime.utcnow()` (deprecation warning from a third-party package). | dependency | Open (upstream) |
| L8 | The test suite runs on SQLite only; on one shared PostgreSQL database some tests deadlock because they create a second app on the same database. PostgreSQL was verified separately (see final report). | `tests/` | Open |
| L9 | The project folder holds local data that must not be deployed: `venv/`, `instance/` (database, backups, per-install secret), `uploads/` (16 demo PDFs), `.pytest_cache/`. | folder | Excluded by `.gitignore` and the guide; nothing deleted |

## Checked and found sound (no change needed)

* **Passwords:** Werkzeug scrypt hashes; length/letter+digit/common-password policy; timing-equalised
  checks for unknown emails; lockout after 5 failures per account and 20 per IP (15 min); 5 registrations
  per IP per hour.
* **Sessions:** identity is `<id>:<session version>:<account fingerprint>`, so password changes,
  "sign out everywhere" and deactivation end live sessions; session is cleared on sign-in; sign-out also
  works with an expired form token but refuses cross-site posts.
* **Authorization:** `restrict_blueprint` guards every student, expert and admin route; every student
  record is loaded with `student_id=current_user.id`; experts only reach assigned students; documents are
  served only to owner, assigned expert or admin, everyone else gets 404 (no id probing).
* **Web security:** CSRF on every POST (and `Referer` checked on HTTPS); Jinja autoescaping, every
  `Markup` built from escaped text; ORM queries only (no string-built SQL); `?next=` redirects limited to
  this host; CSP with per-request nonces, `frame-ancestors 'none'`, HSTS, nosniff, Referrer-Policy;
  signed-in pages `no-store`.
* **Uploads:** extension allow-list **and** magic-byte check that must agree; random stored names
  outside `static/`; path-traversal guard; size, count and storage quotas; inline previews sandboxed;
  Word files always downloaded.
* **Secrets:** no secret in code; production refuses weak/missing `SECRET_KEY`; development uses a
  per-installation random key in `instance/` (git-ignored).
* **Database:** migrations create exactly the models' schema on PostgreSQL 16 (0 differences in an
  Alembic comparison including column types); full downgrade and re-upgrade work on PostgreSQL and
  SQLite; the development database passes `PRAGMA integrity_check` and `foreign_key_check`.
* **Dependencies:** `pip-audit` found no known vulnerabilities in the resolved requirements (Flask 3.1.3,
  Werkzeug 3.1.9, SQLAlchemy 2.1.10, Jinja2 3.1.6, WTForms 3.3.2, gunicorn 27.0.1, psycopg 3.3.10).
* **Background jobs:** reminders only from `flask send-reminders` (dashboard pages make no writes).
