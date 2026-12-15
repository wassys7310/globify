from app.extensions import db
from .base import TimestampMixin


class AppointmentStatus:
    REQUESTED = "requested"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    RESCHEDULED = "rescheduled"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    LABELS = {REQUESTED: "Requested", ACCEPTED: "Confirmed", REJECTED: "Declined",
              RESCHEDULED: "Rescheduled", COMPLETED: "Completed", CANCELLED: "Cancelled"}
    TONES = {REQUESTED: "warning", ACCEPTED: "success", REJECTED: "danger",
             RESCHEDULED: "info", COMPLETED: "neutral", CANCELLED: "neutral"}
    UPCOMING = frozenset({REQUESTED, ACCEPTED, RESCHEDULED})


class Appointment(TimestampMixin, db.Model):
    __tablename__ = "appointments"

    TYPES = ("Profile Review", "University Guidance", "Application Review",
             "CV Review", "SOP Review", "General Guidance")

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    expert_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    consultation_type = db.Column(db.String(40), nullable=False)
    scheduled_at = db.Column(db.DateTime, nullable=False, index=True)
    duration_minutes = db.Column(db.Integer, nullable=False, default=30)
    status = db.Column(db.String(20), nullable=False, default=AppointmentStatus.REQUESTED, index=True)
    student_notes = db.Column(db.Text)
    expert_notes = db.Column(db.Text)

    student = db.relationship("User", foreign_keys=[student_id])
    expert = db.relationship("User", foreign_keys=[expert_id])

    @property
    def status_label(self):
        return AppointmentStatus.LABELS.get(self.status, self.status)

    @property
    def status_tone(self):
        return AppointmentStatus.TONES.get(self.status, "neutral")
