# Hosting Globify on Render

Globify runs on [Render](https://render.com) from the GitHub repository. Everything Render needs is in
[`render.yaml`](../render.yaml) (a "Blueprint"): the website, its PostgreSQL database, and the settings.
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

## Current plan: free preview

| | Free preview (now) | Paid, for real users |
|---|---|---|
| Website | sleeps after 15 min idle, ~1 min to wake | always on (`starter`, about $7/month) |
| Database | deleted 30 days after creation (+14 days to upgrade) | kept, with backups (about $6/month) |
| Uploaded documents | lost on every redeploy/restart | kept on a 1 GB disk (about $0.25/month) |
| Daily reminders job | none | cron job, a few cents/month |

Check current prices at https://render.com/pricing.

## First-time set-up (done once)

1. Sign in at https://dashboard.render.com with **GitHub** and allow Render to see the `globify`
   repository.
2. **New → Blueprint**, choose the `globify` repository, branch `main`.
3. Render shows the services from `render.yaml` and asks for three values:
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

1. In `render.yaml`: change both `plan: free` lines (web: `starter`, database: the basic plan), uncomment the
   `disk` block and the `UPLOAD_FOLDER` variable, and uncomment the `globify-daily` cron job.
2. Commit and push. In Render → *Blueprints* → *globify* → **Sync** to apply.
3. Upgrade the database **before** its 30 days run out, or its data is deleted.

## Custom domain

Render → *globify* → *Settings* → *Custom Domains*. Add the domain, create the DNS record Render shows at
your domain registrar, and Render issues the HTTPS certificate automatically.

## Useful places in the Render dashboard

* *Events*: every deploy, with **Rollback** to an earlier one.
* *Logs*: live application log (errors, sign-in warnings, start-up checks).
* *Environment*: settings and secrets. A change here restarts the site.
* Database → *Info*: connection details (needed for a manual `pg_dump` backup).
