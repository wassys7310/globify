"""Application configuration.

Values come from environment variables (loaded from .env in development) with
safe development defaults. ProductionConfig refuses to start without a real
SECRET_KEY and DATABASE_URL, and warns about settings that are unsafe for a
real deployment (see ProductionConfig.warnings).

Select a configuration with FLASK_CONFIG=development | testing | production.
wsgi.py (the production entry point) defaults to production.
"""
import os
import secrets
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

_DEV_SECRET = "dev-insecure-secret-change-me"   # never accepted in production (see ProductionConfig)


def _local_dev_secret():
    """A random secret for THIS installation, kept in instance/ (git-ignored, never packaged).

    A single hard-coded development secret made cookies from any copy of the project valid in every
    other copy, so a browser that had signed in to an older copy stayed signed in (as whoever now had
    that user id) after a reinstall. Each installation now signs its own cookies.
    """
    path = BASE_DIR / "instance" / ".dev-secret-key"
    try:
        if path.exists():
            key = path.read_text(encoding="ascii").strip()
            if len(key) >= 32:
                return key
        path.parent.mkdir(parents=True, exist_ok=True)
        key = secrets.token_hex(32)
        path.write_text(key, encoding="ascii")
        try:
            path.chmod(0o600)
        except OSError:
            pass
        return key
    except OSError:
        return secrets.token_hex(32)     # read-only filesystem: a per-process secret


def _env_int(name, default):
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def _database_url():
    url = os.environ.get("DATABASE_URL", "").strip()
    # Hosting providers (Render, Railway, Heroku) give postgres:// or postgresql:// with no driver. SQLAlchemy
    # would then look for psycopg2, which is not installed: use psycopg 3 (requirements-prod.txt) instead.
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            url = "postgresql+psycopg://" + url[len(prefix):]
            break
    return url or f"sqlite:///{BASE_DIR / 'instance' / 'globify.db'}"


def _production_engine_options():
    options = {"pool_pre_ping": True, "pool_recycle": 300}
    if _database_url().startswith("postgresql+psycopg"):
        options["connect_args"] = {"prepare_threshold": None}
    return options


class Config:
    # Demo seed data: "full" (extended catalogue, default for development) or "core" (small fixed set).
    SEED_DATASET = os.environ.get("SEED_DATASET", "full")
    CONFIG_NAME = "base"

    # Branding: change the product name here or through the environment.
    APP_NAME = os.environ.get("APP_NAME", "Globify")
    APP_TAGLINE = os.environ.get("APP_TAGLINE", "Your Complete Journey to Global Education")

    SECRET_KEY = os.environ.get("SECRET_KEY") or _local_dev_secret()

    SQLALCHEMY_DATABASE_URI = _database_url()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    # Uploads are stored outside the static folder and never served directly.
    UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER") or str(BASE_DIR / "uploads")
    MAX_CONTENT_LENGTH = int(os.environ.get("MAX_UPLOAD_MB", 10)) * 1024 * 1024
    ALLOWED_UPLOAD_EXTENSIONS = {"pdf", "jpg", "jpeg", "png", "doc", "docx"}
    # Zone that defines "today" for deadline reminders (an IANA name such as Europe/Rome). Empty: the server's
    # own local time. Needed on Windows to use a zone other than the system one.
    REMINDER_TIMEZONE = os.environ.get("REMINDER_TIMEZONE", "").strip() or None
    # Number of reverse proxies in front of the app (0 = none). Needed for correct client IPs.
    TRUSTED_PROXY_COUNT = int(os.environ.get("TRUSTED_PROXY_COUNT", 0))
    LOGIN_MAX_FAILURES_PER_ACCOUNT = 5
    LOGIN_MAX_FAILURES_PER_IP = 20
    REGISTRATIONS_PER_IP_PER_HOUR = 5
    MAX_DOCUMENTS_PER_STUDENT = int(os.environ.get("MAX_DOCUMENTS_PER_STUDENT", 60))
    STUDENT_STORAGE_QUOTA_MB = int(os.environ.get("STUDENT_STORAGE_QUOTA_MB", 150))

    # Session and cookie hardening. Sign-in sessions are "permanent" (see routes/auth.py), so a session
    # cookie expires after SESSION_HOURS without activity; each request renews it (idle timeout).
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_DURATION = timedelta(days=_env_int("REMEMBER_DAYS", 14))
    PERMANENT_SESSION_LIFETIME = timedelta(hours=_env_int("SESSION_HOURS", 8))

    # Logging: level for the app's own log lines; LOG_FILE adds a rotating file next to the console output.
    LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()
    LOG_FILE = os.environ.get("LOG_FILE", "").strip() or None
    # Static files get a ?v=<file version> in their URLs, so browsers can cache them for long periods and
    # still fetch a new copy after an update. 0 = revalidate every time (development).
    SEND_FILE_MAX_AGE_DEFAULT = 0

    WTF_CSRF_TIME_LIMIT = 60 * 60 * 4

    # Fetch the European Central Bank's daily reference rates when the stored ones are old (one small HTTPS
    # request, no key, no personal data). Set to 0 to update only with `flask update-rates`.
    EXCHANGE_RATE_AUTO_UPDATE = os.environ.get("EXCHANGE_RATE_AUTO_UPDATE", "1") != "0"

    ITEMS_PER_PAGE = 12
    SHOW_DEMO_ACCOUNTS = False


class DevelopmentConfig(Config):
    CONFIG_NAME = "development"
    DEBUG = True
    SHOW_DEMO_ACCOUNTS = True


class TestingConfig(Config):
    CONFIG_NAME = "testing"
    TESTING = True
    SECRET_KEY = "testing-secret"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_ENGINE_OPTIONS = {}
    WTF_CSRF_ENABLED = False
    EXCHANGE_RATE_AUTO_UPDATE = False    # tests never use the network
    SEED_DATASET = "core"   # tests assert against the small, fixed catalogue


class ProductionConfig(Config):
    CONFIG_NAME = "production"
    DEBUG = False
    TESTING = False
    SHOW_DEMO_ACCOUNTS = False
    SESSION_COOKIE_SECURE = True
    REMEMBER_COOKIE_SECURE = True
    PREFERRED_URL_SCHEME = "https"
    # Recycle connections before PostgreSQL or a firewall drops idle ones (Neon also suspends an idle database
    # after 5 minutes). prepare_threshold=None turns off psycopg's server-side prepared statements, which a
    # connection pooler such as Neon's PgBouncer endpoint may not keep between transactions.
    SQLALCHEMY_ENGINE_OPTIONS = _production_engine_options()
    # In production, fetch exchange rates with the scheduled `flask update-rates` job, not inside a page
    # request (a slow outside service would otherwise delay that page). Set to 1 to allow it anyway.
    EXCHANGE_RATE_AUTO_UPDATE = os.environ.get("EXCHANGE_RATE_AUTO_UPDATE", "0") == "1"
    # Static URLs carry a version, so a long browser cache is safe.
    SEND_FILE_MAX_AGE_DEFAULT = 60 * 60 * 24 * 365

    @staticmethod
    def validate():
        secret = os.environ.get("SECRET_KEY", "")
        if not secret or secret in (_DEV_SECRET, "change-me") or len(secret) < 32:
            raise RuntimeError("Set a strong SECRET_KEY (32+ characters) for production.")
        if not os.environ.get("DATABASE_URL"):
            raise RuntimeError("Set DATABASE_URL for production (PostgreSQL recommended).")

    @staticmethod
    def warnings():
        """Settings that work but are risky in a real deployment. Logged at start-up, never fatal."""
        found = []
        if _database_url().startswith("sqlite"):
            found.append("DATABASE_URL points to SQLite. Use PostgreSQL in production: SQLite allows only one "
                         "writer at a time and is easy to lose with the application folder.")
        if not os.environ.get("UPLOAD_FOLDER"):
            found.append("UPLOAD_FOLDER is not set, so student documents are stored inside the application "
                         "folder. Set it to a persistent folder outside the code (and include it in backups).")
        if os.environ.get("DEMO_PASSWORD"):
            found.append("DEMO_PASSWORD is set. Demo accounts are for development only; remove it.")
        return found


config_by_name = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}
