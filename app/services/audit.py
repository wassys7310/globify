"""Audit logging helpers. Callers commit the session themselves."""
from flask import has_request_context, request
from flask_login import current_user

from app.extensions import db
from app.models import AuditLog

_MAX_VALUE = 2000


def _stringify(value):
    if value is None:
        return None
    text = str(value)
    return text if len(text) <= _MAX_VALUE else text[:_MAX_VALUE] + "..."


def _clip(value, limit):
    """Fit a value into a VARCHAR column. SQLite ignores lengths; PostgreSQL rejects the whole row."""
    if value is None:
        return None
    text = str(value)
    return text if len(text) <= limit else text[:limit - 3] + "..."


def _actor_id(user):
    if user is not None:
        return user.id
    if has_request_context() and current_user and current_user.is_authenticated:
        return current_user.id
    return None


def log_action(action, entity_type=None, entity_id=None, *, field_name=None,
               old_value=None, new_value=None, note=None, user=None):
    entry = AuditLog(
        user_id=_actor_id(user), action=_clip(action, 60), entity_type=_clip(entity_type, 40), entity_id=entity_id,
        field_name=_clip(field_name, 60), old_value=_stringify(old_value), new_value=_stringify(new_value),
        note=_clip(note, 255),
    )
    if has_request_context():
        entry.ip_address = (request.remote_addr or "")[:45]
        entry.user_agent = (request.user_agent.string or "")[:255]
    db.session.add(entry)
    return entry


def apply_changes(obj, data, *, entity_type, action="update", user=None):
    """Assign ``data`` to ``obj`` and write one audit row per changed field.

    Returns a dict of {field: (old, new)} so callers can show what changed.
    """
    changes = {}
    for field, new in data.items():
        old = getattr(obj, field)
        if old != new:
            setattr(obj, field, new)
            changes[field] = (old, new)
    if changes and getattr(obj, "id", None) is not None:
        for field, (old, new) in changes.items():
            log_action(f"{entity_type}.{action}", entity_type, obj.id,
                       field_name=field, old_value=old, new_value=new, user=user)
    return changes
