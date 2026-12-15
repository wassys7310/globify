# Updating Globify (change, save to GitHub, redeploy)

The code lives in a **private GitHub repository**. The live site on **Render** watches the `main` branch:
every time new code reaches `main` on GitHub, Render rebuilds and restarts the site by itself (about 3 to 5
minutes). Nothing has to be uploaded by hand.

```
your PC (D:\Globify)  --git push-->  GitHub (main)  --automatic-->  Render (live site)
```

All commands below are typed in **PowerShell** in the project folder:

```powershell
cd D:\Globify
```

## The everyday routine

1. **Make your change** (or ask Claude to make it).
2. **Test it on your PC**:

   ```powershell
   venv\Scripts\python.exe -m pytest -q tests
   ```

   All tests should pass. To look at it in the browser: `venv\Scripts\python.exe run.py`, then open
   http://127.0.0.1:5000 (stop it with Ctrl+C).
3. **See what changed**:

   ```powershell
   git status
   ```

4. **Save the change in git** (a "commit") with a short message that says what you did:

   ```powershell
   git add -A
   git commit -m "Add Spain to the visa center"
   ```

5. **Send it to GitHub** (this also starts the redeploy):

   ```powershell
   git push
   ```

6. **Watch the deploy** in the Render dashboard (https://dashboard.render.com → *globify* → *Events*).
   When it says *Deploy live*, open the site and check your change. `https://<your site>/health` should
   show `"status": "ok"`.

That's it. If a deploy fails, Render keeps the previous version running, so the site does not go down.

## If the change includes a database change

When a model in `app/models/` changes, create a migration on your PC **before** committing:

```powershell
venv\Scripts\flask.exe db migrate -m "describe the change"
venv\Scripts\flask.exe db upgrade
venv\Scripts\python.exe -m pytest -q tests
```

Commit the new file in `migrations\versions\` together with the code. Render applies it automatically on
the next start (`flask db upgrade` runs in `deploy/render-start.sh`).

## Undoing a bad release

* **Fastest:** Render dashboard → *globify* → *Events* → pick the last good deploy → **Rollback**.
* **In git:** `git revert HEAD` then `git push` (this adds a new commit that undoes the last one, and
  Render deploys it).

Never use `git push --force` on `main`.

## Bigger changes (optional, safer)

Work on a separate branch so `main` (the live site) is untouched until you are ready:

```powershell
git switch -c new-feature
# ...change, test, commit...
git push -u origin new-feature
```

Open a pull request on GitHub, check it, then press **Merge**. Merging into `main` deploys it.

## Things that must never go into git

`.gitignore` already blocks them, but check `git status` before committing:

* `.env` (passwords and secret keys)
* `instance\` (the local database and the local secret key)
* `uploads\` (student documents), `backups\`, `release\`, `venv\`

Secrets for the live site are set only in the Render dashboard (*globify* → *Environment*), never in
files.

## Getting the code on another PC

```powershell
git clone https://github.com/<your-account>/globify.git
cd globify
python -m venv venv
venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env
venv\Scripts\python.exe seed.py
venv\Scripts\python.exe run.py
```
