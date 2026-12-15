# Globify Deployment Guide

> **Globify is hosted on Render** (see [docs/RENDER_DEPLOYMENT.md](docs/RENDER_DEPLOYMENT.md) and
> [docs/UPDATING.md](docs/UPDATING.md)). This guide is the alternative for a self-managed Linux server.

This guide deploys Globify on a standard Linux server (Ubuntu 22.04/24.04 or Debian 12) with
**PostgreSQL**, **gunicorn** and **nginx**, with HTTPS from Let's Encrypt. Windows commands are given for local development only:
gunicorn does not run on Windows, and the Flask development server (`python run.py`) must never be
used in production.

The commands below were checked against a local test
server (PostgreSQL 16, gunicorn 27, HTTPS with a self-signed certificate) during the production audit,
not on a real public host.

Paths used below (change them if you like):

| What | Path |
|---|---|
| Application code | `/srv/globify/app` |
| Uploaded student documents | `/var/lib/globify/uploads` |
| Log files | `/var/log/globify` |
| Backups | `/var/backups/globify` |
| System user | `globify` |

---

## 1. Required software

| Software | Version | Purpose |
|---|---|---|
| Python | 3.11 – 3.14 (tested with 3.13 and 3.14) | runs the app |
| PostgreSQL | 14 or newer (tested with 16) | production database |
| nginx | any current | HTTPS, static files, reverse proxy |
| certbot | any current | free HTTPS certificates |
| git (optional) | any | fetching updates |

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip postgresql nginx certbot python3-certbot-nginx git
sudo adduser --system --group --home /srv/globify globify
sudo mkdir -p /srv/globify/app /var/lib/globify/uploads /var/log/globify /var/backups/globify
sudo chown -R globify:globify /srv/globify /var/lib/globify /var/log/globify /var/backups/globify
sudo chmod 750 /var/lib/globify/uploads /var/backups/globify
```

Copy the **contents of the release package** (`release/Globify/`) into `/srv/globify/app` (scp, rsync or
git). It already leaves out `venv/`, `instance/` data, `uploads/` data, `.env`, `__pycache__/` and
`.pytest_cache/`, which must never be copied from a development PC. Files copied from Windows lose their
execute permission, so set it once on the server (the daily job needs it):

```bash
sudo chown -R globify:globify /srv/globify/app
sudo chmod 750 /srv/globify/app/deploy/backup.sh
```

## 2. Production environment variables

Create `/srv/globify/app/.env` (readable only by the `globify` user). Keep comments on their own lines:
systemd reads this file too, and it treats text after a value as part of the value.

```ini
FLASK_APP=wsgi.py
FLASK_CONFIG=production
# Generate with: python3 -c "import secrets; print(secrets.token_hex(32))"
SECRET_KEY=<64 random hex characters>
DATABASE_URL=postgresql+psycopg://globify:<db password>@localhost:5432/globify
UPLOAD_FOLDER=/var/lib/globify/uploads
MAX_UPLOAD_MB=10
LOG_LEVEL=INFO
LOG_FILE=/var/log/globify/app.log
SESSION_HOURS=8
REMEMBER_DAYS=14
# nginx sits in front of the app
TRUSTED_PROXY_COUNT=1
# The zone that defines "today" for reminders
REMINDER_TIMEZONE=Asia/Kolkata
```

```bash
sudo chown globify:globify /srv/globify/app/.env && sudo chmod 600 /srv/globify/app/.env
```

What the app enforces in production (`config.py`, `ProductionConfig`):

* It **refuses to start** without a `SECRET_KEY` of 32+ characters, or without `DATABASE_URL`.
* It logs a warning at start-up if `DATABASE_URL` is SQLite, if `UPLOAD_FOLDER` is not set, or if
  `DEMO_PASSWORD` is set.
* Debug mode is off, cookies are `Secure`/`HttpOnly`/`SameSite=Lax`, HSTS is sent, demo accounts are
  hidden, `seed.py` refuses to run, and exchange rates are not fetched during page requests.

Never commit `.env`. `.env.example` lists every variable without real values.

## 3. PostgreSQL setup

```bash
sudo -u postgres psql <<'SQL'
CREATE ROLE globify LOGIN PASSWORD '<db password>';
CREATE DATABASE globify OWNER globify ENCODING 'UTF8';
SQL
```

Keep PostgreSQL listening on localhost only (the default). If the database is on another server, use
`?sslmode=require` at the end of `DATABASE_URL`.

## 4. Installing dependencies

```bash
cd /srv/globify/app
sudo -u globify python3 -m venv venv
sudo -u globify venv/bin/pip install --upgrade pip
sudo -u globify venv/bin/pip install -r requirements-prod.txt
```

`requirements-prod.txt` = `requirements.txt` + `psycopg[binary]` (PostgreSQL driver) + `gunicorn`.
`WTForms` is pinned below 3.4, which removes the select-menu format the forms use.

Windows development PC:

```powershell
cd D:\Globify
python -m venv venv
venv\Scripts\python.exe -m pip install -r requirements.txt
```

## 5. Database migration

```bash
cd /srv/globify/app
sudo -u globify bash -c 'set -a; . ./.env; set +a; venv/bin/flask db upgrade'
sudo -u globify bash -c 'set -a; . ./.env; set +a; venv/bin/flask check-db'   # "The database schema matches the code."
```

Optional reference data (each command only adds missing records and leaves existing ones alone; the
records show as "Awaiting verification" until an administrator checks them):

**A new production database has an empty catalogue.** The cost, visa and arrival records belong to
countries, so on an empty database these commands only add nationalities, practice questions and general
checklist tasks. Add (and verify) the countries in **Admin → Countries** first, then run the commands
again. `seed.py` is for development only and refuses to run in production.

```bash
venv/bin/flask load-cost-figures
venv/bin/flask load-visa-data
venv/bin/flask load-arrival-data
venv/bin/flask update-rates
```

> Run every `flask` command as the `globify` user with the `.env` loaded, as in the first example.
> A shortcut: `sudo -u globify bash -c 'cd /srv/globify/app && set -a && . ./.env && set +a && venv/bin/flask <command>'`.

Never run `seed.py` in production: it creates demo accounts and demo catalogue data (it refuses to run
with `FLASK_CONFIG=production`).

The migrations were checked during the audit on an empty PostgreSQL 16 database (upgrade, full
downgrade to an empty database, upgrade again) and against a copy of the development SQLite
database. The schema created by the migrations matched the models exactly.

## 6. Creating the first administrator account

```bash
venv/bin/flask create-admin        # asks for email, full name and password (10+ characters)
```

Sign in at `https://<your domain>/login?as=admin`. Further staff accounts are created in
**Admin → Users**; those accounts must change their password on first sign-in.

## 7. Running the production server

The production entry point is `wsgi.py` (it defaults to the production configuration). Settings are
in `gunicorn.conf.py` (bind `127.0.0.1:8000`, `2×CPU+1` workers up to 9, 60 s timeout, logs to
stdout/stderr). Override with `GUNICORN_WORKERS`, `GUNICORN_BIND`, etc.

Quick manual test:

```bash
sudo -u globify bash -c 'cd /srv/globify/app && set -a && . ./.env && set +a && venv/bin/gunicorn -c gunicorn.conf.py wsgi:app'
```

As a service (starts on boot, restarts on failure):

```bash
sudo cp deploy/globify.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now globify
sudo systemctl status globify
```

Platforms that read a `Procfile` (Render, Railway, Heroku-style) use:
`web: gunicorn -c gunicorn.conf.py wsgi:app` and `release: flask --app wsgi db upgrade`.
`gunicorn.conf.py` binds to `$PORT` when the platform sets it. On such platforms the disk is often
temporary: `UPLOAD_FOLDER` must point to a persistent volume, or uploaded documents will be lost.

## 8. Static file configuration

nginx serves `/static/` directly from `app/static/` with a one-year cache. This is safe because every
static URL carries a version (`/static/css/style.css?v=<file time>`), so browsers fetch the new file
after an update. Copy `deploy/nginx-globify.conf` to `/etc/nginx/sites-available/globify`, replace
`globify.example.com`, then:

```bash
sudo ln -s /etc/nginx/sites-available/globify /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
```

Also enable gzip in nginx (`gzip on; gzip_types text/css application/javascript application/json image/svg+xml;`).
HTML pages are 25–150 KB uncompressed because icons are inline SVG; they compress about 10:1.

## 9. Uploaded file storage

* Documents are stored in `UPLOAD_FOLDER` as `<student id>/<random name>.<ext>`; the original file
  name is only kept in the database.
* They are served **only** through the app (`/documents/<id>/download` and `/view`), which checks that
  the user is the student, the student's assigned expert or an administrator. Anyone else gets a 404.
* **Never** add an nginx `location` for the upload folder.
* Allowed types: PDF, JPG/JPEG, PNG, DOC, DOCX. The type is decided by the file's content (magic
  bytes) and must match the extension. Limits: `MAX_UPLOAD_MB` (default 10 MB) per file, 60 files and
  150 MB per student. nginx's `client_max_body_size` must be a little above `MAX_UPLOAD_MB`.
* Permissions: the folder belongs to `globify` with mode `750`; nobody else can read it.
* Encrypt the disk or volume that holds the folder and the backups (passports and transcripts are
  sensitive personal data). The app does not encrypt files itself.

## 10. Domain configuration

At your DNS provider, create an `A` record (and `AAAA` for IPv6) for your domain pointing to the
server's public IP. Wait until `dig +short <domain>` returns the server address. Open only ports 22,
80 and 443:

```bash
sudo ufw allow OpenSSH && sudo ufw allow 'Nginx Full' && sudo ufw enable
```

## 11. HTTPS setup

```bash
sudo certbot --nginx -d <your domain>
sudo certbot renew --dry-run          # certbot installs a renewal timer automatically
```

HTTPS is required: production cookies are `Secure`, so sign-in does not work over plain HTTP. Keep
`TRUSTED_PROXY_COUNT=1` so the app sees the real client IP (used by sign-in throttling and the audit
log) and the `https` scheme. Flask-WTF also checks the `Referer` on HTTPS form posts, which nginx passes
through unchanged.

## 12. Backup procedure

`deploy/backup.sh` writes a PostgreSQL dump (`pg_dump --format=custom`) and a `.tar.gz` of the upload
folder to `/var/backups/globify`, keeping 14 days. It was tested during the audit, including a restore
into a fresh database.

**Recommended frequency:** daily automatic backups (the daily timer below runs it at 06:00), plus a
manual backup **before every update or migration**. Copy backups off the server at least weekly
(another region or an object store), encrypted. Test a restore at least once a quarter.

Restore:

```bash
sudo systemctl stop globify
sudo -u postgres dropdb globify && sudo -u postgres createdb -O globify globify
pg_restore --no-owner --dbname "postgresql://globify:<db password>@localhost/globify" /var/backups/globify/globify-db-<stamp>.dump
sudo -u globify tar -xzf /var/backups/globify/globify-uploads-<stamp>.tar.gz -C /var/lib/globify/uploads
sudo systemctl start globify
```

Database and uploads must be restored **from the same backup time**, otherwise documents and their
database records no longer match.

Windows development PC (SQLite):

```powershell
venv\Scripts\flask.exe backup-db          # copies instance\globify.db to instance\backups\
```

## 13. Daily jobs

```bash
sudo cp deploy/globify-daily.service deploy/globify-daily.timer /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now globify-daily.timer
systemctl list-timers globify-daily.timer
```

It runs `flask send-reminders` (in-app reminders for tasks and deadlines), `flask update-rates`
(European Central Bank exchange rates) and `deploy/backup.sh`. On Windows, schedule
`venv\Scripts\flask.exe send-reminders` daily with Task Scheduler (start in `D:\Globify`).

## 14. Log monitoring

| Log | Where |
|---|---|
| Requests (gunicorn access log) | `journalctl -u globify` |
| Application warnings and errors, with stack traces | `journalctl -u globify` and `/var/log/globify/app.log` (rotated at 5 MB, 5 files) |
| nginx | `/var/log/nginx/access.log`, `/var/log/nginx/error.log` |
| Security events (sign-ins, failed sign-ins, lockouts, data changes) | **Admin → Audit logs** |

```bash
journalctl -u globify -f                     # follow live
journalctl -u globify -p warning --since today
grep -c " ERROR " /var/log/globify/app.log
```

Look out for `ERROR` lines (unhandled errors; users saw the 500 page), `Sign-in throttled` warnings
(brute-force attempts) and `Configuration:` warnings at start-up. Error pages never show stack traces
or internal details to users; those go only to the logs.

## 15. Health checks

`GET /health` returns `200 {"status": "ok", "database": "ok"}`, or `503` with
`"database": "unavailable"` when the database cannot be reached. It needs no sign-in and reveals no
data. Point your uptime monitor (or the platform's health check) at `https://<domain>/health`.

```bash
curl -fsS https://<your domain>/health
```

## 16. Updating the application

```bash
cd /srv/globify/app
sudo -u globify bash -c 'set -a; . ./.env; set +a; ./deploy/backup.sh'   # 1. backup first
sudo -u globify git pull                                     # 2. new code (or rsync a release)
sudo -u globify venv/bin/pip install -r requirements-prod.txt   # 3. dependencies
venv/bin/flask db upgrade && venv/bin/flask check-db         # 4. migrations (as globify, .env loaded)
sudo systemctl restart globify                               # 5. restart
curl -fsS https://<your domain>/health                       # 6. check
```

Before updating production, run the test suite on a copy: `python -m pytest -q tests`.

## 17. Rollback procedure

1. **Code only (no migration in the release):** check out the previous release
   (`git checkout <previous tag>`), reinstall requirements, `sudo systemctl restart globify`.
2. **The release included a migration:** first `venv/bin/flask db downgrade <previous revision>` (see
   `venv/bin/flask db history`), then roll back the code as in step 1.
   Downgrades can drop columns or tables that the new release added, and the data in them is lost.
   Every migration in this project has a downgrade, and a full downgrade/upgrade cycle was tested
   on PostgreSQL, but on real data **restoring the backup taken before the update is the safer
   rollback**.
3. **Data problem:** stop the app and restore the database and the uploads from the same backup
   (section 12).

Keep the previous release folder or git tag until the new release has run without errors for a few
days.
