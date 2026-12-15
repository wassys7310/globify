"""Production entry point for a WSGI server such as gunicorn:

    gunicorn -c gunicorn.conf.py wsgi:app

Unlike run.py (the development server), this defaults to the production configuration, so a
deployment that forgets FLASK_CONFIG still gets secure cookies, no debug mode and the start-up
checks for SECRET_KEY and DATABASE_URL.
"""
import os

os.environ.setdefault("FLASK_CONFIG", "production")

from app import create_app  # noqa: E402  (FLASK_CONFIG must be set first)

app = create_app()
