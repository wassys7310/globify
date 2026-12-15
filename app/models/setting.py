from app.extensions import db
from .base import utcnow


class SiteSetting(db.Model):
    """Small key/value store for settings administrators can change without a deploy."""

    __tablename__ = "site_settings"

    key = db.Column(db.String(60), primary_key=True)
    value = db.Column(db.Text)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)
    updated_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))

    updated_by = db.relationship("User")
