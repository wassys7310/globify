"""Brute-force protection built on the audit log (no extra tables).

* An email address is locked for 15 minutes after 5 failed sign-ins since its last success.
* An IP address is blocked for 15 minutes after 20 failed sign-ins (password spraying).
* An IP address can create at most 5 accounts per hour.

While locked, the password is not checked at all, so the response can't reveal whether it was right.
"""
from datetime import timedelta

from flask import current_app, request

from app.models import AuditLog, User, utcnow

LOCK_WINDOW = timedelta(minutes=15)
REGISTER_WINDOW = timedelta(hours=1)


def _cfg(key, default):
    return current_app.config.get(key, default)


def _ip():
    return (request.remote_addr or "")[:45]


def login_blocked(email):
    """True if this email or this client IP has too many recent failed sign-ins."""
    since = utcnow() - LOCK_WINDOW
    user = User.query.filter_by(email=email).first()
    account_since = since
    if user is not None:
        last_ok = (AuditLog.query.filter_by(action="auth.login", user_id=user.id)
                   .order_by(AuditLog.created_at.desc()).first())
        if last_ok is not None and last_ok.created_at > account_since:
            account_since = last_ok.created_at
    by_account = AuditLog.query.filter(AuditLog.action == "auth.login_failed", AuditLog.note == email[:255],
                                       AuditLog.created_at > account_since).count()
    if by_account >= _cfg("LOGIN_MAX_FAILURES_PER_ACCOUNT", 5):
        return True
    ip = _ip()
    if not ip:
        return False
    by_ip = AuditLog.query.filter(AuditLog.action == "auth.login_failed", AuditLog.ip_address == ip,
                                  AuditLog.created_at > since).count()
    return by_ip >= _cfg("LOGIN_MAX_FAILURES_PER_IP", 20)


def registration_blocked():
    ip = _ip()
    if not ip:
        return False
    recent = AuditLog.query.filter(AuditLog.action == "auth.register", AuditLog.ip_address == ip,
                                   AuditLog.created_at > utcnow() - REGISTER_WINDOW).count()
    return recent >= _cfg("REGISTRATIONS_PER_IP_PER_HOUR", 5)
