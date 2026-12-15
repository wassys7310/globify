"""Shared column helpers and mixins."""
from datetime import datetime, timezone

from sqlalchemy.orm import declared_attr

from app.extensions import db

DEMO_DATA_LABEL = "Demo data - verify with official source"


def utcnow():
    """Naive UTC timestamp (portable across SQLite and PostgreSQL)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def split_csv(value):
    """Turn a comma-separated text column into a clean list."""
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


class TimestampMixin:
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class VerifiableMixin:
    """Fields for reference data that changes over time.

    Study-abroad facts (fees, deadlines, requirements) go stale quickly, so every
    record carries its official source, when it was last checked, and whether it
    is demo content. Templates use ``verification_label`` so demo data is never
    presented as verified.
    """

    official_url = db.Column(db.String(500))
    last_verified = db.Column(db.Date)
    is_demo = db.Column(db.Boolean, default=True, nullable=False)

    @declared_attr
    def updated_by_id(cls):  # noqa: N805
        return db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))

    @declared_attr
    def updated_by(cls):  # noqa: N805
        return db.relationship("User", foreign_keys=f"{cls.__name__}.updated_by_id", viewonly=True)

    @property
    def is_verified(self):
        return bool(self.last_verified) and not self.is_demo

    @property
    def verification_state(self):
        """"verified" (official source and date, not demo), "demo" (demo content) or "unverified"
        (real record not yet checked against its source)."""
        if self.is_verified:
            return "verified"
        return "demo" if self.is_demo or self.is_demo is None else "unverified"

    @property
    def verification_label(self):
        if not self.is_verified:
            return DEMO_DATA_LABEL
        return f"Last verified {self.last_verified:%d %b %Y}"


def parse_official_links(text, categories):
    """(label, url, category) for each valid "Label|URL[|Category]" line; other lines are ignored.
    A category outside `categories` is treated as uncategorised."""
    out = []
    for line in (text or "").splitlines():
        parts = [p.strip() for p in line.split("|")]
        if len(parts) < 2 or not parts[1].lower().startswith(("http://", "https://")):
            continue
        category = parts[2] if len(parts) > 2 and parts[2] in categories else None
        out.append((parts[0] or parts[1], parts[1], category))
    return out


def group_official_links(links, categories, other="Other official resources"):
    """[(category, [(label, url)])] in `categories` order; uncategorised links come last."""
    groups = {}
    for label, url, category in links:
        groups.setdefault(category or other, []).append((label, url))
    return [(c, groups[c]) for c in list(categories) + [other] if c in groups]
