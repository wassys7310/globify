from app.extensions import db
from .base import utcnow


class NotificationCategory:
    DEADLINE = "deadline"
    DOCUMENT = "document"
    APPLICATION = "application"
    APPOINTMENT = "appointment"
    SCHOLARSHIP = "scholarship"
    MESSAGE = "message"
    PROFILE = "profile"
    SYSTEM = "system"
    ICONS = {DEADLINE: "clock", DOCUMENT: "file", APPLICATION: "clipboard", APPOINTMENT: "calendar",
             SCHOLARSHIP: "award", MESSAGE: "message", PROFILE: "user", SYSTEM: "info"}


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    category = db.Column(db.String(20), nullable=False, default=NotificationCategory.SYSTEM)
    title = db.Column(db.String(160), nullable=False)
    body = db.Column(db.Text)
    link = db.Column(db.String(300))  # internal path only
    is_read = db.Column(db.Boolean, nullable=False, default=False, index=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)

    user = db.relationship("User", back_populates="notifications")

    @property
    def icon_name(self):
        return NotificationCategory.ICONS.get(self.category, "bell")
