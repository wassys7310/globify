"""Production readiness: configuration, entry point, sessions, error pages, logging, audit-log limits,
static caching and admin list performance. Added by the production-readiness audit."""
import importlib
import logging
import re
import sys
from pathlib import Path

import pytest
from sqlalchemy import event

from app import create_app
from app.extensions import db
from app.models import AuditLog, Country, Program, Role, University
from app.services.audit import log_action
from config import BASE_DIR, ProductionConfig
from tests.conftest import login

STRONG_SECRET = "x" * 48


# --- Production configuration ------------------------------------------------------------------
@pytest.mark.parametrize("secret", ["", "change-me", "dev-insecure-secret-change-me", "short-secret"])
def test_production_refuses_weak_secret_keys(monkeypatch, secret):
    monkeypatch.setenv("SECRET_KEY", secret)
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@localhost/db")
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        ProductionConfig.validate()


def test_production_requires_a_database_url(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", STRONG_SECRET)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        ProductionConfig.validate()


def test_production_settings_are_safe():
    cfg = ProductionConfig
    assert cfg.DEBUG is False and cfg.TESTING is False
    assert cfg.SHOW_DEMO_ACCOUNTS is False
    assert cfg.SESSION_COOKIE_SECURE and cfg.REMEMBER_COOKIE_SECURE
    assert cfg.SESSION_COOKIE_HTTPONLY and cfg.REMEMBER_COOKIE_HTTPONLY
    assert cfg.SESSION_COOKIE_SAMESITE == "Lax"
    assert cfg.PREFERRED_URL_SCHEME == "https"
    assert cfg.SQLALCHEMY_ENGINE_OPTIONS.get("pool_pre_ping") is True
    assert cfg.SEND_FILE_MAX_AGE_DEFAULT >= 86400


def test_production_does_not_fetch_rates_inside_requests_by_default():
    import os
    import subprocess
    local_env = BASE_DIR / ".env"
    if local_env.exists() and "EXCHANGE_RATE_AUTO_UPDATE" in local_env.read_text(encoding="utf-8", errors="ignore"):
        pytest.skip("A local .env sets EXCHANGE_RATE_AUTO_UPDATE")
    env = {k: v for k, v in os.environ.items() if k != "EXCHANGE_RATE_AUTO_UPDATE"}
    code = "import config; print(config.ProductionConfig.EXCHANGE_RATE_AUTO_UPDATE, config.DevelopmentConfig.EXCHANGE_RATE_AUTO_UPDATE)"
    out = subprocess.run([sys.executable, "-c", code], cwd=BASE_DIR, env=env, capture_output=True, text=True, check=True)
    assert out.stdout.split() == ["False", "True"]


def test_production_warns_about_sqlite_and_missing_upload_folder(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:////tmp/globify.db")
    monkeypatch.delenv("UPLOAD_FOLDER", raising=False)
    found = " ".join(ProductionConfig.warnings())
    assert "SQLite" in found and "UPLOAD_FOLDER" in found
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@localhost/db")
    monkeypatch.setenv("UPLOAD_FOLDER", "/var/lib/globify/uploads")
    monkeypatch.delenv("DEMO_PASSWORD", raising=False)
    assert ProductionConfig.warnings() == []


def test_production_app_starts_with_valid_settings(monkeypatch, tmp_path):
    monkeypatch.setenv("SECRET_KEY", STRONG_SECRET)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'p.db'}")
    monkeypatch.setattr(ProductionConfig, "SQLALCHEMY_DATABASE_URI", f"sqlite:///{tmp_path / 'p.db'}")
    monkeypatch.setattr(ProductionConfig, "UPLOAD_FOLDER", str(tmp_path / "uploads"))
    app = create_app("production")
    assert app.debug is False and app.config["CONFIG_NAME"] == "production"
    with app.app_context():
        db.create_all()
    response = app.test_client().get("/health")
    assert response.status_code == 200 and response.get_json() == {"status": "ok", "database": "ok"}
    assert "Strict-Transport-Security" in response.headers


def test_wsgi_entry_point_defaults_to_production(monkeypatch, tmp_path):
    monkeypatch.delenv("FLASK_CONFIG", raising=False)
    monkeypatch.setenv("SECRET_KEY", STRONG_SECRET)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'w.db'}")
    monkeypatch.setattr(ProductionConfig, "SQLALCHEMY_DATABASE_URI", f"sqlite:///{tmp_path / 'w.db'}")
    monkeypatch.setattr(ProductionConfig, "UPLOAD_FOLDER", str(tmp_path / "uploads"))
    sys.modules.pop("wsgi", None)
    try:
        wsgi = importlib.import_module("wsgi")
        assert wsgi.app.config["CONFIG_NAME"] == "production"
    finally:
        sys.modules.pop("wsgi", None)


def test_wsgi_entry_point_refuses_to_start_without_secrets(monkeypatch):
    monkeypatch.delenv("FLASK_CONFIG", raising=False)
    monkeypatch.delenv("SECRET_KEY", raising=False)
    sys.modules.pop("wsgi", None)
    try:
        with pytest.raises(RuntimeError):
            importlib.import_module("wsgi")
    finally:
        sys.modules.pop("wsgi", None)


def test_deployment_files_exist_and_hold_no_secrets():
    for name in ("wsgi.py", "gunicorn.conf.py", "Procfile", "requirements-prod.txt", ".env.example",
                 "DEPLOYMENT_GUIDE.md"):
        assert (BASE_DIR / name).is_file(), name
    assert "wsgi:app" in (BASE_DIR / "Procfile").read_text()
    example = (BASE_DIR / ".env.example").read_text()
    assert re.search(r"^SECRET_KEY=change-me$", example, re.M)
    assert not re.search(r"^DEMO_PASSWORD=\S", example, re.M)
    ignored = (BASE_DIR / ".gitignore").read_text().split()
    for entry in ("venv/", ".venv/", "__pycache__/", ".pytest_cache/", ".env", "*.py[cod]", "*.log", "uploads/*",
                  "instance/*", "*.db"):
        assert entry in ignored, entry


def test_wtforms_is_pinned_below_the_breaking_release():
    text = (BASE_DIR / "requirements.txt").read_text()
    assert re.search(r"^WTForms>=[\d.]+,<3\.4$", text, re.M)


# --- Sessions --------------------------------------------------------------------------------------
def test_sign_in_session_expires_after_inactivity(app, client, users):
    response = login(client, "student@test.io")
    cookie = next(c for c in response.headers.getlist("Set-Cookie") if c.startswith("session="))
    assert "Expires=" in cookie and "HttpOnly" in cookie
    with client.session_transaction() as session:
        assert session.permanent is True
    assert app.permanent_session_lifetime.total_seconds() == 8 * 3600


def test_registration_session_also_expires(app, client):
    response = client.post("/register", data={
        "full_name": "New Student", "email": "new@test.io", "password": "Str0ng-pass-1",
        "confirm_password": "Str0ng-pass-1", "country": "India", "current_education": "Bachelor's (completed)",
        "field_of_study": "Physics", "graduation_year": "2025", "accept_terms": "y"})
    assert response.status_code == 302
    with client.session_transaction() as session:
        assert session.permanent is True


# --- Error pages and logging ----------------------------------------------------------------------
def test_unhandled_errors_show_a_safe_page_and_are_logged(app, caplog):
    app.config["PROPAGATE_EXCEPTIONS"] = False

    @app.route("/_boom")
    def boom():
        raise RuntimeError("secret internal detail")

    with caplog.at_level(logging.ERROR):
        response = app.test_client().get("/_boom")
    body = response.get_data(as_text=True)
    assert response.status_code == 500
    assert "Something went wrong" in body
    assert "secret internal detail" not in body and "Traceback" not in body
    assert "secret internal detail" in caplog.text        # the details go to the log, not the page


def test_405_and_other_http_errors_use_the_site_layout(client):
    response = client.put("/login")
    assert response.status_code == 405
    assert "<html" in response.get_data(as_text=True).lower() and "isn’t available" in response.get_data(as_text=True)


def test_generic_http_error_page(app):
    from werkzeug.exceptions import Gone

    @app.route("/_gone")
    def gone():
        raise Gone()

    response = app.test_client().get("/_gone")
    assert response.status_code == 410 and "Gone" in response.get_data(as_text=True)


def test_json_clients_get_json_errors(client):
    response = client.get("/api/does-not-exist")
    assert response.status_code == 404 and response.get_json()["status"] == 404


def test_error_page_survives_a_failing_template(app, monkeypatch):
    import app as app_module
    from jinja2 import TemplateError

    def broken(*_a, **_k):
        raise TemplateError("layout failed")

    monkeypatch.setattr(app_module, "render_template", broken)
    response = app.test_client().get("/no-such-page")
    assert response.status_code == 404 and "<h1>404</h1>" in response.get_data(as_text=True)


def test_log_file_is_written_when_configured(monkeypatch, tmp_path):
    monkeypatch.setattr("config.DevelopmentConfig.LOG_FILE", str(tmp_path / "logs" / "app.log"))
    app = create_app("development")
    app.logger.warning("log file check")
    for handler in app.logger.handlers:
        handler.flush()
    assert "log file check" in (tmp_path / "logs" / "app.log").read_text(encoding="utf-8")
    for handler in list(app.logger.handlers):
        if getattr(handler, "baseFilename", None):
            app.logger.removeHandler(handler)
            logging.getLogger("app").removeHandler(handler)
            handler.close()


# --- Audit log on PostgreSQL (VARCHAR limits are enforced there, not in SQLite) ---------------
def test_audit_entries_fit_their_columns(app):
    entry = log_action("x" * 100, "y" * 100, 1, field_name="f" * 100, note="n" * 1000)
    db.session.commit()
    assert len(entry.action) <= 60 and len(entry.entity_type) <= 40 and len(entry.field_name) <= 60
    assert len(entry.note) == 255 and entry.note.endswith("...")
    stored = db.session.get(AuditLog, entry.id)
    for column in ("action", "entity_type", "field_name", "note", "ip_address", "user_agent"):
        limit = AuditLog.__table__.c[column].type.length
        value = getattr(stored, column)
        assert value is None or len(value) <= limit, column


# --- Static files -----------------------------------------------------------------------------------
def test_static_urls_carry_a_version(app):
    with app.test_request_context():
        from flask import url_for
        url = url_for("static", filename="css/style.css")
    assert re.search(r"/static/css/style\.css\?v=\d+$", url)
    response = app.test_client().get(url)
    assert response.status_code == 200


def test_pages_link_versioned_assets(client):
    html = client.get("/login").get_data(as_text=True)
    assert re.search(r'href="/static/css/theme\.css\?v=\d+"', html)
    assert re.search(r'src="/static/js/main\.js\?v=\d+"', html)


# --- Admin list performance ------------------------------------------------------------------------
def _count_queries(client, url):
    counter = {"n": 0}

    def count(*_args, **_kwargs):
        counter["n"] += 1
    event.listen(db.engine, "before_cursor_execute", count)
    try:
        assert client.get(url).status_code == 200
    finally:
        event.remove(db.engine, "before_cursor_execute", count)
    return counter["n"]


@pytest.mark.parametrize("url", ["/admin/programs", "/admin/universities", "/admin/scholarships", "/destinations"])
def test_list_pages_do_not_query_once_per_row(app, client, users, url):
    login(client, "admin@test.io", **{"as": "admin"}) if url.startswith("/admin") else None
    country = Country(name="Testland", slug="testland")
    db.session.add(country)
    db.session.commit()
    small = _count_queries(client, url)
    for i in range(12):
        uni = University(country=Country(name=f"Land {i}", slug=f"land-{i}"), name=f"Uni {i}", slug=f"uni-{i}")
        db.session.add(uni)
        for j in range(2):
            db.session.add(Program(university=uni, name=f"MSc {i}-{j}", slug=f"msc-{i}-{j}", degree_level="Master",
                                   field="Physics"))
    db.session.commit()
    big = _count_queries(client, url)
    assert big - small <= 3, (url, small, big)


# --- Responsive layout guards ------------------------------------------------------------------------
def test_form_grid_cannot_be_widened_by_long_select_options():
    css = (Path(BASE_DIR) / "app" / "static" / "css" / "components.css").read_text()
    assert ".form { display: grid; grid-template-columns: minmax(0, 1fr);" in css
    for name in ("expert.css", "public.css"):
        text = (Path(BASE_DIR) / "app" / "static" / "css" / name).read_text()
        assert "min-width: 180px" not in text, name
