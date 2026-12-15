#!/usr/bin/env bash
# Start command for Render (see render.yaml). Runs on every deploy and every restart:
#   1. apply database migrations (safe to repeat)
#   2. first-start set-up: starter catalogue and first administrator (safe to repeat, see `flask bootstrap`)
#   3. start the web server
# Free Render services have no shell and no pre-deploy step, so these steps live here.
set -euo pipefail
export FLASK_APP=wsgi
flask db upgrade
flask bootstrap
exec gunicorn -c gunicorn.conf.py wsgi:app
