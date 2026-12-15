from app.extensions import db
from .base import utcnow


class ContactStatus:
    NEW = "new"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    LABELS = {NEW: "New", IN_PROGRESS: "In progress", RESOLVED: "Resolved"}
    TONES = {NEW: "info", IN_PROGRESS: "warning", RESOLVED: "success"}


class ContactMessage(db.Model):
    """A message sent through the public contact form."""

    __tablename__ = "contact_messages"

    TOPICS = ("General question", "Guidance for my application", "Partnership", "Report incorrect information",
              "Technical problem", "Privacy request")

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), nullable=False, index=True)
    topic = db.Column(db.String(60), nullable=False)
    subject = db.Column(db.String(160), nullable=False)
    message = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), nullable=False, default=ContactStatus.NEW, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    ip_address = db.Column(db.String(45))
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)

    user = db.relationship("User")

    @property
    def status_label(self):
        return ContactStatus.LABELS.get(self.status, self.status)
