"""Development entry point. In production run: gunicorn -c gunicorn.conf.py wsgi:app (see DEPLOYMENT_GUIDE.md).

Before the development server starts, the database is compared with the code's migrations (read-only). A database
that has not been migrated would fail on every page with "no such column" errors, so the server does not start
and the console says what to run instead. Set SKIP_SCHEMA_CHECK=1 to start anyway.
"""
import os
import sys

from app import create_app

app = create_app()


def schema_is_current():
    from app.services.schema_check import report
    with app.app_context():
        result = report()
    if result.up_to_date:
        return True
    print("\nThe database is not up to date with this version of Globify:\n", file=sys.stderr)
    for line in result.lines():
        print("  " + line, file=sys.stderr)
    print("\nNothing was changed. Back up the database, apply the migrations, then start again:\n"
          "  flask backup-db\n  flask db upgrade\n  python run.py\n", file=sys.stderr)
    return False


if __name__ == "__main__":
    if os.environ.get("SKIP_SCHEMA_CHECK") != "1" and not schema_is_current():
        sys.exit(1)
    app.run(host="127.0.0.1", port=5000, debug=app.config.get("DEBUG", False))
