"""Site settings with typed defaults. Values are read once per request."""
from dataclasses import dataclass

from flask import g, has_request_context

from app.extensions import db
from app.models import SiteSetting
from app.services.audit import log_action


@dataclass(frozen=True)
class Setting:
    key: str
    label: str
    kind: str  # "text", "bool", "email", "choice"
    default: object
    help: str = ""
    choices: tuple = ()


SETTINGS = (
    Setting("announcement", "Announcement banner", "text", "",
            "Shown at the top of every page. Leave empty to hide it."),
    Setting("announcement_tone", "Banner style", "choice", "info", choices=(("info", "Information"), ("warning", "Warning"))),
    Setting("registration_open", "Allow new student registrations", "bool", True,
            "When off, the register page explains that sign-ups are paused."),
    Setting("support_email", "Support email", "email", "",
            "Shown on the contact page. Leave empty to hide it."),
)
BY_KEY = {s.key: s for s in SETTINGS}


def _parse(setting, raw):
    if raw is None:
        return setting.default
    if setting.kind == "bool":
        return raw == "1"
    return raw


def all_settings():
    if has_request_context() and "site_settings" in g:
        return g.site_settings
    stored = {row.key: row.value for row in SiteSetting.query.all()}
    values = {s.key: _parse(s, stored.get(s.key)) for s in SETTINGS}
    if has_request_context():
        g.site_settings = values
    return values


def get(key):
    return all_settings()[key]


def _raw(setting, value):
    if setting.kind == "bool":
        return "1" if value else "0"
    return (value or "").strip()


def update(values, actor):
    """Save settings and audit each change. Returns the list of changed keys."""
    changed = []
    for key, value in values.items():
        setting = BY_KEY[key]
        raw = _raw(setting, value)
        row = db.session.get(SiteSetting, key)
        old = row.value if row else None
        if old == raw or (row is None and raw == _raw(setting, setting.default)):
            continue
        if row is None:
            row = SiteSetting(key=key)
            db.session.add(row)
        log_action("settings.update", "setting", None, field_name=key,
                   old_value=old if old is not None else _raw(setting, setting.default), new_value=raw, user=actor)
        row.value, row.updated_by_id = raw, actor.id
        changed.append(key)
    if has_request_context():
        g.pop("site_settings", None)
    return changed
