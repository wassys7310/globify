"""HTTP security headers and request-level account checks, registered by the app factory.

Content-Security-Policy: scripts only from this site or inline blocks carrying the per-request
nonce; no plugins; forms only post back to this site; the site can't be framed. Inline *styles*
are allowed because progress bars set their width with a style attribute; that can't run code.
"""
import secrets

from flask import g, redirect, request, url_for
from flask_login import current_user
from werkzeug.middleware.proxy_fix import ProxyFix

# While a password change is required, only these endpoints are reachable.
ALLOWED_DURING_PASSWORD_CHANGE = {"account.password", "auth.logout", "static", "main.health"}


def _csp(nonce):
    return "; ".join((
        "default-src 'self'",
        f"script-src 'self' 'nonce-{nonce}'",
        "style-src 'self' 'unsafe-inline'",
        "font-src 'self'",
        "img-src 'self' data:",
        "connect-src 'self'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ))


def init_app(app):
    proxies = int(app.config.get("TRUSTED_PROXY_COUNT", 0) or 0)
    if proxies:
        # Behind a reverse proxy, trust its X-Forwarded-* headers so rate limits and audit IPs are real.
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=proxies, x_proto=proxies, x_host=proxies)

    @app.before_request
    def _nonce_and_forced_password_change():
        # Always resolve the user from this request's own session. Flask-Login caches the user on `g`,
        # which outlives a request when an application context is reused (tests, some WSGI setups);
        # without this, one client's user could be served to the next request.
        g.pop("_login_user", None)
        g.csp_nonce = secrets.token_urlsafe(16)
        if (current_user.is_authenticated and current_user.must_change_password
                and request.endpoint not in ALLOWED_DURING_PASSWORD_CHANGE):
            wants_json = "/api/" in request.path or request.accept_mimetypes.best == "application/json"
            if request.method == "GET" and not wants_json:
                return redirect(url_for("account.password"))
            return ("Password change required", 403)
        return None

    app.jinja_env.globals["csp_nonce"] = lambda: g.get("csp_nonce", "")

    @app.after_request
    def _security_headers(response):
        headers = response.headers
        headers.setdefault("Content-Security-Policy", _csp(g.get("csp_nonce", "")))
        headers.setdefault("X-Content-Type-Options", "nosniff")
        headers.setdefault("X-Frame-Options", "DENY")
        headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()")
        headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        if app.config.get("SESSION_COOKIE_SECURE"):
            headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        if current_user and getattr(current_user, "is_authenticated", False):
            # Pages with personal data must not be stored by shared caches or the back-forward cache.
            headers.setdefault("Cache-Control", "private, no-store")
        return response
