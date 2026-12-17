"""Globify application factory."""
import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

import click
from flask import Flask, render_template, request, jsonify
from flask_login import current_user
from flask_wtf.csrf import CSRFError
from jinja2 import TemplateError
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.exceptions import HTTPException

from config import BASE_DIR, ProductionConfig, config_by_name
from .extensions import csrf, db, login_manager, migrate


def create_app(config_name=None):
    config_name = config_name or os.environ.get("FLASK_CONFIG", "development")
    if config_name not in config_by_name:
        raise ValueError(f"Unknown FLASK_CONFIG '{config_name}'")
    if config_name == "production":
        ProductionConfig.validate()

    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config_by_name[config_name])
    _configure_logging(app)
    if config_name == "production":
        for warning in ProductionConfig.warnings():
            app.logger.warning("Configuration: %s", warning)

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)

    db.init_app(app)
    migrate.init_app(app, db, directory=str(BASE_DIR / "migrations"), render_as_batch=True)
    csrf.init_app(app)
    login_manager.init_app(app)

    from . import models  # noqa: F401  (registers models with SQLAlchemy)

    from . import security_headers
    security_headers.init_app(app)

    _register_blueprints(app)
    _register_error_handlers(app)
    _register_template_helpers(app)
    _register_static_versioning(app)
    _register_cli(app)
    return app


def _configure_logging(app):
    """One readable format for the app's log lines, on the console (gunicorn/systemd collect it) and,
    when LOG_FILE is set, in a rotating file. Never logs secrets: only messages the code writes."""
    level = getattr(logging, str(app.config.get("LOG_LEVEL", "INFO")), logging.INFO)
    formatter = logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
    app.logger.setLevel(level)
    for handler in app.logger.handlers:
        handler.setFormatter(formatter)
    log_file = app.config.get("LOG_FILE")
    if log_file and not app.testing:
        Path(log_file).parent.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(log_file, maxBytes=5 * 1024 * 1024, backupCount=5, encoding="utf-8")
        file_handler.setFormatter(formatter)
        file_handler.setLevel(level)
        app.logger.addHandler(file_handler)
        logging.getLogger("app").addHandler(file_handler)      # module loggers such as app.services.exchange
    logging.getLogger("app").setLevel(level)


def _register_static_versioning(app):
    """Add ?v=<modification time> to static file URLs so long browser caching never serves an old file."""
    versions = {}

    @app.url_defaults
    def _static_version(endpoint, values):
        if endpoint != "static" or "filename" not in values or "v" in values:
            return
        filename = values["filename"]
        if filename not in versions or app.debug:
            try:
                versions[filename] = int(os.path.getmtime(os.path.join(app.static_folder, filename)))
            except OSError:
                versions[filename] = None
        if versions[filename]:
            values["v"] = versions[filename]


def _register_blueprints(app):
    from .routes.admin import bp as admin_bp
    from .routes import admin_deadlines  # noqa: F401  (adds the deadline overview to the admin blueprint)
    from .routes import admin_arrival  # noqa: F401  (adds the arrival overview and preview to the admin blueprint)
    from .routes import admin_visa  # noqa: F401  (adds the visa overview and preview to the admin blueprint)
    from .routes.auth import bp as auth_bp
    from .routes.expert import bp as expert_bp
    from .routes.account import bp as account_bp
    from .routes.files import bp as files_bp
    from .routes.finder import bp as finder_bp
    from .routes.main import bp as main_bp
    from .routes.notifications import bp as notifications_bp
    from .routes.programs import bp as programs_bp
    from .routes.scholarships import bp as scholarships_bp
    from .routes.student import bp as student_bp
    from .routes import student_deadlines  # noqa: F401  (adds the Deadline Center to the student blueprint)
    from .routes import student_arrival  # noqa: F401  (adds Arrival & Student Life to the student blueprint)
    from .routes import student_visa  # noqa: F401  (adds the Visa Center to the student blueprint)
    from .routes.universities import bp as universities_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(account_bp, url_prefix="/account")
    app.register_blueprint(files_bp)
    app.register_blueprint(finder_bp, url_prefix="/finder")
    app.register_blueprint(notifications_bp, url_prefix="/notifications")
    app.register_blueprint(universities_bp, url_prefix="/universities")
    app.register_blueprint(programs_bp, url_prefix="/programs")
    app.register_blueprint(scholarships_bp, url_prefix="/scholarships")
    app.register_blueprint(student_bp, url_prefix="/student")
    app.register_blueprint(expert_bp, url_prefix="/expert")
    app.register_blueprint(admin_bp, url_prefix="/admin")


def _wants_json():
    return request.path.startswith("/api/") or request.accept_mimetypes.best == "application/json"


def _register_error_handlers(app):
    def render_error(code, template, message=None):
        if _wants_json():
            return jsonify(error=message or template, status=code), code
        try:
            return render_template(f"errors/{template}.html", code=code, message=message), code
        except (TemplateError, SQLAlchemyError, OSError):
            # The error page itself failed (e.g. the database is down and the layout reads settings).
            # Answer with a minimal page rather than a second, unbranded failure.
            app.logger.exception("Could not render the %s error page", code)
            db.session.rollback()
            return (f"<!doctype html><title>{code}</title><h1>{code}</h1><p>{message or 'Error'}.</p>",
                    code, {"Content-Type": "text/html; charset=utf-8"})

    @app.errorhandler(403)
    def forbidden(_e):
        return render_error(403, "403", "Forbidden")

    @app.errorhandler(404)
    def not_found(_e):
        return render_error(404, "404", "Not found")

    @app.errorhandler(413)
    def too_large(_e):
        return render_error(413, "413", "File too large")

    @app.errorhandler(CSRFError)
    def csrf_error(_e):
        if request.endpoint == "auth.logout" and _same_origin_request():
            # An expired token on our own Sign out button: sign out anyway instead of leaving the
            # user stuck. Cross-site posts (no matching Origin/Referer) still get the 400.
            from .routes.auth import sign_out
            return sign_out()
        return render_error(400, "400", "Your session expired. Refresh the page and try again.")

    @app.errorhandler(405)
    def method_not_allowed(_e):
        return render_error(405, "405", "Method not allowed")

    @app.errorhandler(429)
    def too_many_requests(_e):
        return render_error(429, "429", "Too many requests")

    @app.errorhandler(500)
    def server_error(_e):
        db.session.rollback()
        return render_error(500, "500", "Server error")

    @app.errorhandler(HTTPException)
    def other_http_error(e):
        # Any other HTTP error (e.g. 401, 410, 501) gets the site's layout instead of the bare default page.
        if e.code is None or e.code < 400:
            return e
        return render_error(e.code, "generic", e.name)


def _same_origin_request():
    """True when the browser says the POST came from a page on this site."""
    from urllib.parse import urlsplit
    source = request.headers.get("Origin") or request.headers.get("Referer") or ""
    return bool(source) and urlsplit(source).netloc == request.host


def _register_template_helpers(app):
    from .models.base import utcnow
    from .navigation import PUBLIC_NAV, dashboard_label_for, dashboard_url_for, sidebar_for, visible
    from .services.notification_service import unread_count
    from .utils.filters import register_filters
    from .utils.destinations import flag_file
    from .utils.icons import icon, subject_icon

    register_filters(app)
    app.jinja_env.globals["icon"] = icon
    app.jinja_env.globals["subject_icon"] = subject_icon
    app.jinja_env.globals["flag_file"] = flag_file
    app.jinja_env.globals["has_endpoint"] = lambda endpoint: endpoint in app.view_functions
    from .navigation import public_menu
    app.jinja_env.globals["public_menu"] = public_menu  # evaluated only where the public navbar renders

    @app.context_processor
    def inject_globals():
        from .services.settings import all_settings
        try:
            site = all_settings()
        except Exception:  # noqa: BLE001 - settings table missing (e.g. before migrations): use defaults
            from .services.settings import SETTINGS
            site = {s.key: s.default for s in SETTINGS}
        ctx = {
            "site_settings": site,
            "app_name": app.config["APP_NAME"],
            "app_tagline": app.config["APP_TAGLINE"],
            "current_year": utcnow().year,
            "public_nav": visible(PUBLIC_NAV),
        }
        if current_user.is_authenticated:
            ctx["sidebar_sections"] = sidebar_for(current_user.role)
            ctx["dashboard_url"] = dashboard_url_for(current_user)
            ctx["dashboard_label"] = dashboard_label_for(current_user)
            ctx["unread_notifications"] = unread_count(current_user.id)
            if current_user.is_student:
                from .services.shortlist import keys_for
                ctx["shortlisted"] = keys_for(current_user.id)
        return ctx


def _register_cli(app):
    @app.cli.command("check-db")
    def check_db_command():
        """Show which database the app uses and whether its schema matches the code (read-only)."""
        from .services.schema_check import report
        result = report()
        for line in result.lines():
            click.echo(line)
        if not result.up_to_date:
            raise SystemExit(1)

    @app.cli.command("backup-db")
    @click.option("--to", "folder", default=None, help="Folder for the copy (default: a 'backups' folder next to it).")
    def backup_db_command(folder):
        """Copy the SQLite database file to a timestamped backup. Changes nothing in the database."""
        from .services.schema_check import backup_sqlite, report
        result = report()
        if result.sqlite_path is None:
            raise click.ClickException("Only SQLite files can be copied this way. For PostgreSQL use pg_dump.")
        if not result.exists:
            raise click.ClickException(f"There is no database file at {result.sqlite_path} yet.")
        click.echo(f"Backed up {result.sqlite_path}\n      to {backup_sqlite(result.sqlite_path, folder)}")

    @app.cli.command("update-rates")
    def update_rates_command():
        """Fetch the European Central Bank's latest reference rates. Run daily."""
        from .services.exchange import SOURCE, RatesUnavailable, update_rates
        try:
            rate_date, count = update_rates()
        except RatesUnavailable as exc:
            raise click.ClickException(str(exc))
        db.session.commit()
        click.echo(f"Stored {count} rates from the {SOURCE}, dated {rate_date:%d %b %Y}.")

    @app.cli.command("load-cost-figures")
    def load_cost_figures_command():
        """Add the official living-cost figures in seed_data/cost_figures.py. Existing figures are left alone."""
        from .services.cost_data import load_cost_figures
        added, skipped = load_cost_figures()
        db.session.commit()
        click.echo(f"Added {added} cost figure(s), skipped {skipped}. They show as 'Not yet verified' until an "
                   "administrator checks each source in Admin > Cost figures.")

    @app.cli.command("load-visa-data")
    def load_visa_data_command():
        """Add nationalities, practice questions and the starter visa records. Existing records are left alone."""
        from .services.visa_data import load_visa_data
        added = load_visa_data()
        db.session.commit()
        click.echo(f"Added {added['nationalities']} nationalities, {added['questions']} practice questions and "
                   f"{added['records']} visa records. Visa records show as 'Awaiting verification' until an administrator "
                   "checks each source in Admin > Visa Center.")

    @app.cli.command("load-arrival-data")
    def load_arrival_data_command():
        """Add the general arrival tasks and the starter arrival records. Existing records are left alone."""
        from .services.arrival_data import load_arrival_data
        added = load_arrival_data()
        db.session.commit()
        click.echo(f"Added {added['tasks']} checklist tasks, {added['airports']} airports and {added['records']} arrival "
                   "records. Arrival records show as 'Awaiting verification', and emergency numbers stay hidden, until an "
                   "administrator checks each source in Admin > Arrival and student life.")

    @app.cli.command("send-reminders")
    def send_reminders_command():
        """Send in-app reminders for tasks, target dates, official deadlines and appointments. Run daily."""
        from .services.reminders import send_reminders
        sent = send_reminders()
        click.echo(f"Sent {len(sent)} reminder(s).")

    @app.cli.command("create-admin")
    @click.option("--email", prompt=True)
    @click.option("--name", "full_name", prompt="Full name")
    @click.password_option()
    def create_admin(email, full_name, password):
        """Create an administrator account (use this in production instead of seed.py)."""
        from .models import Role, User
        from .services.audit import log_action

        email = User.normalize_email(email)
        if User.query.filter_by(email=email).first():
            raise click.ClickException("A user with that email already exists.")
        problem = _admin_password_problem(password, email, full_name)
        if problem:
            raise click.ClickException(problem)
        user = User(email=email, full_name=full_name.strip(), role=Role.ADMIN)
        user.set_password(password)
        db.session.add(user)
        db.session.flush()
        log_action("user.create_admin", "user", user.id, note="Created from CLI")
        db.session.commit()
        click.echo(f"Admin {email} created.")

    @app.cli.command("bootstrap")
    def bootstrap_command():
        """First-start set-up for hosted platforms without a shell (Render free). Safe to run on every start.

        STARTER_CATALOGUE=1 adds the starter catalogue (countries, universities, programs, scholarships, FAQs,
        guides, cost, visa and arrival records) when the database has no countries yet. It never creates demo
        accounts, and every record shows as awaiting verification until an administrator checks it.
        ADMIN_EMAIL, ADMIN_PASSWORD and ADMIN_NAME create the first administrator when there is none yet.
        """
        from .models import Country, Role, User
        from .services.audit import log_action

        if os.environ.get("STARTER_CATALOGUE") == "1":
            if Country.query.first() is None:
                import seed      # project root; only its catalogue and content functions are used
                from .services.arrival_data import load_arrival_data
                from .services.cost_data import load_cost_figures
                from .services.visa_data import load_visa_data
                catalog = seed.seed_catalog()
                content = seed.seed_content(author=None)
                load_cost_figures()
                load_visa_data()
                load_arrival_data()
                summary = ", ".join(f"{n} {k}" for k, n in {**catalog, **content}.items())
                log_action("bootstrap.catalogue", note=f"Starter catalogue added: {summary}")
                db.session.commit()
                click.echo(f"Starter catalogue added ({summary}). It shows as awaiting verification.")
            else:
                click.echo("Catalogue already has countries; starter catalogue not added again.")

        email = os.environ.get("ADMIN_EMAIL", "").strip()
        password = os.environ.get("ADMIN_PASSWORD", "")
        full_name = os.environ.get("ADMIN_NAME", "").strip() or "Administrator"
        if User.query.filter_by(role=Role.ADMIN).first() is not None:
            if password:
                click.echo("An administrator already exists. Remove ADMIN_PASSWORD from the environment now.")
        elif email and password:
            email = User.normalize_email(email)
            problem = _admin_password_problem(password, email, full_name)
            if problem:
                click.echo(f"First administrator NOT created: {problem} Change ADMIN_PASSWORD and redeploy.")
            elif User.query.filter_by(email=email).first():
                click.echo("First administrator NOT created: a user with ADMIN_EMAIL already exists.")
            else:
                user = User(email=email, full_name=full_name, role=Role.ADMIN)
                user.set_password(password)
                db.session.add(user)
                db.session.flush()
                log_action("user.create_admin", "user", user.id, note="Created by bootstrap from environment")
                db.session.commit()
                click.echo(f"First administrator {email} created. Remove ADMIN_PASSWORD from the environment now.")
        else:
            click.echo("No administrator yet. Set ADMIN_EMAIL and ADMIN_PASSWORD (or run `flask create-admin`).")


def _admin_password_problem(password, email, full_name):
    """Why a new administrator's password is not acceptable, or None."""
    from .utils.passwords import problems
    if len(password) < 10:
        return "Admin passwords must be at least 10 characters."
    return problems(password, email=email, name=full_name)
