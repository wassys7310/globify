# Globify Final Production Readiness Report

**Date:** 14 December 2026 · **Project:** `D:\Globify` · **Release package:** `release/Globify/`

**Sources:** the production audit of 13 December 2026 (`PRODUCTION_AUDIT_REPORT.md`, which describes every
finding in detail) and the release check of 14 December 2026 (a clean installation of the release package on
the Windows PC). Each result below says which of the two it comes from.

## Final classification: READY WITH CONDITIONS

**Globify is not classified READY FOR PRODUCTION.** No Critical or High problem is open in the code, but:

1. **Critical data verification is incomplete (C1).** 0 catalogue records have been verified against an
   official source, the 959 programs are generated, and no deadlines, tuition or admission requirements are
   recorded.
2. **It has never been deployed.** Nothing was tested on a real host, domain or public certificate.
3. **The legal pages are templates**, and uploaded documents need an encrypted disk on the server.

It must not be opened to real students until the conditions at the end of section 14 are met.

## 1. Overall production audit summary

| Severity | Found | Fixed | Open |
|---|---:|---:|---:|
| Critical | 1 | 0 | 1 |
| High | 4 | 4 | 0 |
| Medium | 10 | 7 | 3 |
| Low | 9 | 3 | 6 |
| **Audit total** | **24** | **14** | **10** |

Preparing the release package found four more problems (section 6). All four were in the documentation or
the packaging, none in the application code, and all four are corrected.

## 2. Critical findings

| # | Finding | Status |
|---|---|---|
| C1 | No catalogue data is verified; programs are generated; no deadlines, tuition or requirements are recorded | **Open.** Needs people, not code. Blocks a public launch |

## 3. High findings

| # | Finding | Status |
|---|---|---|
| H1 | PostgreSQL rejected audit-log values longer than their column, turning user actions into errors | Fixed, tested |
| H2 | No production entry point; `gunicorn run:app` would have run the development configuration | Fixed: `wsgi.py`, `gunicorn.conf.py`, `Procfile` |
| H3 | Signed-in sessions never expired | Fixed: end after 8 hours without activity (`SESSION_HOURS`) |
| H4 | No deployment, backup or restore procedure | Fixed: `DEPLOYMENT_GUIDE.md`, `deploy/` |

## 4. Medium findings

| # | Finding | Status |
|---|---|---|
| M1 | No production logging | Fixed |
| M2 | Exchange rates fetched inside page requests | Fixed: off in production, daily job instead |
| M3 | Horizontal scrolling on phones (Visa Center, audit-log filters) | Fixed |
| M4 | One query per row on admin lists and Destinations | Fixed |
| M5 | WTForms 3.4 would break every select menu | Fixed: pinned below 3.4 |
| M6 | Unbranded pages for some HTTP errors; error page could fail twice | Fixed |
| M7 | Privacy, terms and cookie pages are templates | **Open, condition for launch** |
| M8 | No self-service password reset (the app sends no email) | **Open**, known limitation; an administrator resets passwords |
| M9 | Uploaded documents are not encrypted by the app | **Open, condition for launch**: encrypted disk and backups |
| M10 | Static files had no long caching or versioned URLs | Fixed |

## 5. Low findings

| # | Finding | Status |
|---|---|---|
| L1 | Homepage and dashboard run about 60 queries each (about 100 ms warm) | Open |
| L2 | 10 separate CSS files and inline icons on every page | Open |
| L3 | The contact-form limit can be bypassed by clearing cookies | Open |
| L4 | Empty `DEMO_PASSWORD=` gave demo accounts an empty password | Fixed |
| L5 | `.gitignore` missed logs, backups and `.env.*` | Fixed |
| L6 | PostgreSQL driver and gunicorn not installed by the requirements | Fixed: `requirements-prod.txt` |
| L7 | Flask-Login uses a deprecated date function | Open (third-party package) |
| L8 | The test suite runs on SQLite only | Open |
| L9 | The project folder holds local data that must not be deployed | Open in the working folder by design; the release package leaves it out |

## 6. Issues fixed

The 14 audit findings marked Fixed above, plus these four from the release check:

| # | Severity | Problem | Correction |
|---|---|---|---|
| R1 | High | The sample `.env` in `DEPLOYMENT_GUIDE.md` had comments after values. systemd passes such text on as part of the value, and `TRUSTED_PROXY_COUNT=1   # ...` then stops the app at start-up (`ValueError`, reproduced). `.env.example` had the same pattern | Comments moved to their own lines in both files, with a warning |
| R2 | Medium | The guide did not say that cost, visa and arrival records need their countries first, so on a new production database the load commands add none of them (observed) | Explained in section 5 of the guide |
| R3 | Low | Files copied from Windows lose the execute permission that the daily backup job needs; the update step ran the backup without its settings | Both commands corrected in the guide |
| R4 | Low | `python -m pytest` without a folder would also collect the tests inside `release/Globify/` | README now says `python -m pytest -q tests` |

## 7. Issues still open

* **Blocks a public launch:** C1 (data), M7 (legal pages), M9 (encrypted storage, on the server).
* **Accepted limitations:** M8 (password reset by email), L1, L2, L3, L7, L8, L9.
* **Not yet possible to test:** real host, domain, certificate, nginx and systemd set-up, off-site backups.

## 8. Security assessment

**No open Critical or High security finding.** This is an internal audit, not a penetration test or a
security certification.

* **Passwords:** scrypt hashes, a password policy, and lockout after 5 failures per account or 20 per address.
* **Sessions:** `Secure`, `HttpOnly`, `SameSite=Lax` cookies; idle expiry; ended by password changes and deactivation.
* **Access:** role checks on every student, expert and admin area; every student record is loaded by owner.
* **Web:** CSRF on every form, Content-Security-Policy with nonces, HSTS, escaped templates, no string-built SQL.
* **Uploads:** type checked by content and extension, random names, stored outside `static/`, served only to
  the owner, the assigned expert or an administrator.
* **Secrets:** none in the code or the package; production refuses to start with a weak or missing `SECRET_KEY`.
* **Dependencies:** `pip-audit` reported no known vulnerabilities on 13 December. It was not repeated on
  14 December; the clean installation resolved to the same versions of the audited packages.

Confirmed again on the clean installation: secure cookie flags, security headers, CSRF refusal, account lockout,
role separation, refused fake and PHP uploads, and 404 for another student's document.

## 9. Database assessment

| Check | SQLite, clean installation (14 Dec) | PostgreSQL 16 (13 Dec audit) |
|---|---|---|
| All 14 migrations on an empty database | Passed, at revision `a113d49eb133` | Passed |
| Schema compared with the models | No differences | No differences |
| Full downgrade and upgrade again | Passed | Passed |
| Backup and restore | Not applicable | Passed (`deploy/backup.sh`, `pg_restore`) |

* **PostgreSQL was not run again on 14 December:** the PC has no PostgreSQL server. Checked there instead:
  `postgresql+psycopg://`, `postgresql://` and `postgres://` addresses all select the installed driver, and
  the migrations render completely as PostgreSQL SQL.
* The working database passes `PRAGMA integrity_check` (read-only check, 14 December) and is at the same revision.
  It holds demo accounts only: 13 students, 10 experts and 1 administrator.
* SQLite works in production mode but logs a warning. Use PostgreSQL for a real deployment.

## 10. Performance assessment

Measured in the audit on PostgreSQL with the full demo catalogue; not measured again for the release.

| Page | Queries before | After |
|---|---:|---:|
| Admin → Programs | 104 | 7 |
| Admin → Universities | 51 | 7 |
| Admin → Scholarships | 19 | 6 |
| Destinations | 57 | 10 |

Static files are cached for a year with versioned URLs, and production pages never wait for the exchange-rate
service. The homepage and dashboard still run about 60 queries each. **No load test was done**, so the number of
simultaneous users a server can handle is unknown.

## 11. Deployment readiness

| Item | Status |
|---|---|
| Production dependencies (`requirements-prod.txt`) | Installed in a new environment; `pip check` clean |
| WSGI entry point `wsgi.py` | Starts in production mode, debug off; refuses to start without `SECRET_KEY` |
| `gunicorn.conf.py` | Every setting accepted by gunicorn 27.0.1's own validators. gunicorn cannot run on Windows; it ran with this configuration on Linux in the audit |
| PostgreSQL address | Correct (section 9) |
| nginx, systemd, daily timer, backup script | Included. The backup script ran in the audit; nginx and systemd files have not run on a real server |
| Instructions | `DEPLOYMENT_GUIDE.md` |
| Host, domain, certificate | Not chosen |
| Real deployment | **Has not happened** |

A new production database starts with an **empty catalogue**: the demo catalogue is deliberately not loaded in
production. Verified countries, universities, programs and scholarships must be added before students have
anything to search.

## 12. Real-world data verification status

Counted in the working database on 14 December 2026 (read-only):

| Data | Records | Verified |
|---|---:|---:|
| Countries | 48 | 0 |
| Universities | 220 | 0 |
| Programs (generated, not checked one by one) | 959 | 0 |
| Scholarships | 113 | 0 |
| Cost figures | 10 | 0 |
| Visa records | 75 | 0 |
| Arrival records | 108 | 0 |
| Program, university and scholarship deadlines | 0 | – |
| Admission and scholarship requirements | 0 | – |

The site labels this data "Demo data" or "Awaiting verification" and does not claim it is verified. The steps
and priorities are in `docs/DATA_VERIFICATION_CHECKLIST.md`. No record was marked verified during this work.

## 13. Legal documentation status

**Not ready.** The privacy policy, terms and cookie pages are generic templates, and each page says so. They name
no operator, contact or legal basis. A qualified professional must write or review them for the operator's
jurisdiction, because the site stores passports, transcripts and other sensitive personal data.

## 14. Final test results

| Run | Date and place | Result |
|---|---|---|
| Full suite, `python -m pytest -q tests` | 14 Dec, clean installation of the package (Windows, Python 3.14.3, SQLite) | **1,338 passed, 0 failed, 0 skipped** (9 min 36 s; 2,146 deprecation warnings from third-party packages) |
| Full suite | 13 Dec, audit, the PC | 1,338 passed, 0 failed |
| Production-mode check over HTTP | 14 Dec, clean installation, `FLASK_CONFIG=production`, SQLite | 42 passed, 0 failed |
| Production check with gunicorn, PostgreSQL 16 and HTTPS | 13 Dec, audit, local Linux test server | 32 passed, 0 failed |
| Page layout, 50 pages at 5 widths | 13 Dec, audit, Chrome | 250 checks, 0 overflow |

The 42 checks cover the health endpoint, public pages, registration, sign-in and sign-out, student and admin
access (27 student and 43 admin pages opened), refused access between roles, upload, authorized download and
refused downloads. Their first run reported 12 failures because the check script used wrong dashboard addresses;
the script was corrected and run again on a new database. The application was not changed.

On 14 December the app was served by the Werkzeug server through `wsgi.py`, with the headers nginx would add,
because gunicorn needs Linux.

### Conditions before real students use Globify

1. Verify the data students rely on, starting with visa rules, deadlines, programs and scholarships, and add it
   to the production catalogue. Otherwise open the site only as a clearly labelled private preview.
2. Deploy as described in `DEPLOYMENT_GUIDE.md`: PostgreSQL, HTTPS, a persistent **encrypted** upload folder, the
   daily job timer and encrypted off-site backups. Then check `/health`, sign-in and an upload on the real domain.
3. Have the privacy policy, terms and cookie pages written or reviewed.
4. Create the first administrator with `flask create-admin`. Never run `seed.py` on the server.

## 15. Final production readiness classification

**READY WITH CONDITIONS.** The release package installs cleanly and can be deployed to a private or staging server.
It is **not** READY FOR PRODUCTION while data verification (C1) remains incomplete.
