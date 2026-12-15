# Hosting Globify on Render

Globify runs on [Render](https://render.com) (the website) and [Neon](https://neon.com) (the PostgreSQL
database), both on free plans with no time limit. Everything Render needs is in
[`render.yaml`](../render.yaml) (a "Blueprint"); the only setting kept outside it is the Neon connection
string (`DATABASE_URL`), which is pasted in the Render dashboard because it contains the database password.
For the everyday update routine, see [UPDATING.md](UPDATING.md). For a self-managed Linux server instead,
see [DEPLOYMENT_GUIDE.md](../DEPLOYMENT_GUIDE.md).

## What happens on each deploy

1. Render downloads the `main` branch and runs `pip install -r requirements-prod.txt` (Python version from
   `.python-version`).
2. It runs [`deploy/render-start.sh`](../deploy/render-start.sh), which:
   * applies database migrations (`flask db upgrade`),
   * runs `flask bootstrap`: on the very first start it adds the **starter catalogue** (countries,
     universities, programs, scholarships, FAQs, guides, cost, visa and arrival records, all shown as
     *awaiting verification*) and creates the **first administrator** from `ADMIN_EMAIL` /
     `ADMIN_PASSWORD` / `ADMIN_NAME`. On later starts it changes nothing. It **never** creates demo
     accounts.
   * starts gunicorn (`wsgi.py`, production configuration).
3. Render checks `/health` and then switches traffic to the new version.

## Current plan: free forever

| | Free (now) | Paid, for real users |
|---|---|---|
| Website (Render) | sleeps after 15 min idle, ~1 min to wake | always on (`starter`, about $7/month) |
| Database (Neon) | 1 GB, kept permanently; pauses after 5 min idle and wakes in a second or two | Neon paid plan or Render PostgreSQL (about $6/month) |
| Uploaded documents | lost on every redeploy/restart | kept on a 1 GB Render disk (about $0.25/month) |
| Daily reminders job | none | Render cron job, a few cents/month |

Check current prices at https://render.com/pricing and https://neon.com/pricing.

## Moving the database to another Neon project (or anywhere else)

1. Create the new PostgreSQL database and copy its connection string.
2. Render → *globify* → *Environment* → `DATABASE_URL` → paste → **Save, rebuild and deploy**.
3. On start, `deploy/render-start.sh` creates the tables and `flask bootstrap` adds the starter catalogue
   and (if `ADMIN_EMAIL`/`ADMIN_PASSWORD` are set) the first administrator. Data in the old database is
   not copied; use `pg_dump`/`pg_restore` for that.

## First-time set-up (done once)

1. Sign in at https://dashboard.render.com with **GitHub** and allow Render to see the `globify`
   repository.
2. Create a free Neon project (https://console.neon.tech, sign in with GitHub, region *AWS Europe Central 1
   (Frankfurt)*), press **Connect** and copy the connection string.
3. **New → Blueprint** in Render, choose the `globify` repository, branch `main`. Render asks for:
   * `DATABASE_URL`: the Neon connection string
   * `ADMIN_EMAIL`: the email you will sign in with as administrator
   * `ADMIN_NAME`: your name
   * `ADMIN_PASSWORD`: a strong password (10+ characters, not a common one). Type it yourself.
4. Press **Apply**. The first deploy takes about 5 to 10 minutes.
5. Open the site address Render shows (like `https://globify-xxxx.onrender.com`) and sign in at
   `/login?as=admin`.
6. **Remove `ADMIN_PASSWORD`**: Render → *globify* → *Environment* → delete `ADMIN_PASSWORD` → Save.
   (The account stays; the password is no longer stored in Render.)

## Going live for real users

Before inviting real students: verify the catalogue, visa and arrival data in the admin area, replace the
template legal pages with real ones, then upgrade:

1. In `render.yaml`: change the web service to `plan: starter`, uncomment the `disk` block and the
   `UPLOAD_FOLDER` variable, and uncomment the `globify-daily` cron job.
2. Commit and push. In Render → *Blueprints* → *globify* → **Sync** to apply.
3. Consider a paid Neon plan (backups and no 1 GB cap) once real student data is stored.

## Custom domain

Render → *globify* → *Settings* → *Custom Domains*. Add the domain, create the DNS record Render shows at
your domain registrar, and Render issues the HTTPS certificate automatically.

## Useful places in the Render dashboard

* *Events*: every deploy, with **Rollback** to an earlier one.
* *Logs*: live application log (errors, sign-in warnings, start-up checks).
* *Environment*: settings and secrets. A change here restarts the site.
* Neon console → *globify*: the database, its connection string, and *Backup & Restore*.
