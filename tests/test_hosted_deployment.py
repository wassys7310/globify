"""Hosted deployment (Render): database URL handling, the `flask bootstrap` first-start command and the
deploy files in the repository."""
from pathlib import Path

import pytest

import config
from app.models import AuditLog, Country, FAQ, Role, User
from config import BASE_DIR
from tests.conftest import make_user

STRONG = "Velvet-harbour-81"


@pytest.mark.parametrize("given, expected", [
    ("postgres://u:p@host:5432/db", "postgresql+psycopg://u:p@host:5432/db"),
    ("postgresql://u:p@host/db", "postgresql+psycopg://u:p@host/db"),
    ("postgresql+psycopg://u:p@host/db", "postgresql+psycopg://u:p@host/db"),
    ("sqlite:///x.db", "sqlite:///x.db"),
])
def test_provider_database_urls_use_psycopg3(monkeypatch, given, expected):
    monkeypatch.setenv("DATABASE_URL", given)
    assert config._database_url() == expected


@pytest.fixture
def clean_env(monkeypatch):
    for name in ("STARTER_CATALOGUE", "ADMIN_EMAIL", "ADMIN_PASSWORD", "ADMIN_NAME"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def _bootstrap(app):
    result = app.test_cli_runner().invoke(args=["bootstrap"])
    assert result.exit_code == 0, result.output
    return result.output


def test_bootstrap_without_settings_changes_nothing(app, clean_env):
    output = _bootstrap(app)
    assert "No administrator yet" in output
    assert User.query.count() == 0 and Country.query.count() == 0


def test_bootstrap_creates_first_admin_once(app, clean_env):
    clean_env.setenv("ADMIN_EMAIL", "Owner@Test.io")
    clean_env.setenv("ADMIN_NAME", "Site Owner")
    clean_env.setenv("ADMIN_PASSWORD", STRONG)
    assert "First administrator owner@test.io created" in _bootstrap(app)
    admin = User.query.filter_by(role=Role.ADMIN).one()
    assert admin.email == "owner@test.io" and admin.check_password(STRONG) and not admin.is_demo
    assert AuditLog.query.filter_by(action="user.create_admin").count() == 1
    # Every later start leaves the account alone and reminds the owner to remove the password.
    assert "Remove ADMIN_PASSWORD" in _bootstrap(app)
    assert User.query.count() == 1


def test_bootstrap_refuses_weak_admin_password_without_failing_start(app, clean_env):
    clean_env.setenv("ADMIN_EMAIL", "owner@test.io")
    clean_env.setenv("ADMIN_PASSWORD", "password2026")
    assert "NOT created" in _bootstrap(app)
    assert User.query.count() == 0


def test_bootstrap_never_replaces_existing_admin(app, clean_env):
    make_user(Role.ADMIN, "first@test.io")
    clean_env.setenv("ADMIN_EMAIL", "second@test.io")
    clean_env.setenv("ADMIN_PASSWORD", STRONG)
    _bootstrap(app)
    assert [u.email for u in User.query.all()] == ["first@test.io"]


def test_bootstrap_starter_catalogue_has_no_demo_accounts(app, clean_env):
    clean_env.setenv("STARTER_CATALOGUE", "1")
    assert "Starter catalogue added" in _bootstrap(app)
    countries = Country.query.count()
    assert countries > 0 and FAQ.query.count() > 0
    assert User.query.count() == 0
    # Not added a second time (an administrator's deletions stay deleted).
    assert "not added again" in _bootstrap(app)
    assert Country.query.count() == countries


def test_render_deploy_files_are_consistent():
    """The database password never goes into the Blueprint: DATABASE_URL is set in the dashboard."""
    blueprint = (BASE_DIR / "render.yaml").read_text(encoding="utf-8")
    assert "startCommand: bash deploy/render-start.sh" in blueprint
    assert "healthCheckPath: /health" in blueprint
    assert "generateValue: true" in blueprint
    assert "DEMO_PASSWORD" not in blueprint
    start = (BASE_DIR / "deploy" / "render-start.sh").read_bytes()
    assert b"\r\n" not in start
    assert b"flask db upgrade" in start and b"flask bootstrap" in start and b"exec gunicorn" in start
    assert "*.sh text eol=lf" in (BASE_DIR / ".gitattributes").read_text(encoding="utf-8")
    assert "- key: DATABASE_URL           # Neon connection string, pasted in the Render dashboard\n        sync: false" in blueprint
    assert "\ndatabases:" not in blueprint


def test_production_psycopg_connections_skip_prepared_statements(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@ep-x-pooler.eu-central-1.aws.neon.tech/db?sslmode=require")
    options = config._production_engine_options()
    assert options["connect_args"] == {"prepare_threshold": None} and options["pool_pre_ping"] is True
    monkeypatch.setenv("DATABASE_URL", "sqlite:///x.db")
    assert "connect_args" not in config._production_engine_options()
