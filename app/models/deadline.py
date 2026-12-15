"""Deadline Center records.

An official date has exactly one home, next to what it belongs to: ProgramDeadline, ScholarshipDeadline or
UniversityDeadline. They share the fields below and are read together by services/deadlines.py. A student's own
dates stay in the existing Task (personal reminders and recommended steps) and Application (target date) records.
ReminderLog remembers which reminders were sent, so none is ever sent twice.
"""
from datetime import date

from sqlalchemy import and_

from app.extensions import db
from .base import TimestampMixin, VerifiableMixin, utcnow


class DeadlineStatus:
    ACTIVE = "active"
    OUTDATED = "outdated"      # the source may have changed: hidden as a date until an admin checks it again
    INACTIVE = "inactive"      # switched off, usually because the date has passed
    LABELS = {ACTIVE: "Active", OUTDATED: "Outdated", INACTIVE: "Inactive"}
    TONES = {ACTIVE: "success", OUTDATED: "warning", INACTIVE: "neutral"}


DEADLINE_KINDS = {"application": "Application deadline", "document": "Document submission deadline",
                  "intake": "Intake or enrolment date", "visa": "Visa-related date"}
STALE_AFTER_DAYS = 180         # a verification older than this is shown as due for another check


class DeadlineMixin:
    """Fields shared by every official deadline table (with VerifiableMixin for the source and verification)."""

    kind = db.Column(db.String(20), nullable=False, default="application", server_default="application")
    title = db.Column(db.String(160))            # optional: how the source names the date
    timezone = db.Column(db.String(64))          # IANA name, only when the source states a time zone
    record_status = db.Column(db.String(10), nullable=False, default=DeadlineStatus.ACTIVE,
                              server_default=DeadlineStatus.ACTIVE)

    @classmethod
    def published(cls):
        """SQL condition: verified against an official source and active. Nothing else is shown as official."""
        return and_(cls.is_demo.is_(False), cls.last_verified.isnot(None),
                    cls.record_status == DeadlineStatus.ACTIVE)

    @property
    def is_published(self):
        return self.is_verified and self.record_status == DeadlineStatus.ACTIVE

    @property
    def kind_label(self):
        return DEADLINE_KINDS.get(self.kind, self.kind)

    @property
    def heading(self):
        return self.title or self.kind_label

    @property
    def status_label(self):
        return DeadlineStatus.LABELS.get(self.record_status, self.record_status)

    @property
    def is_stale(self):
        return self.is_verified and (date.today() - self.last_verified).days > STALE_AFTER_DAYS


class UniversityDeadline(DeadlineMixin, VerifiableMixin, TimestampMixin, db.Model):
    """A date that applies to a whole university (not to one program). Shown publicly only once verified."""
    __tablename__ = "university_deadlines"

    id = db.Column(db.Integer, primary_key=True)
    university_id = db.Column(db.Integer, db.ForeignKey("universities.id", ondelete="CASCADE"), nullable=False,
                              index=True)
    intake = db.Column(db.String(40))
    deadline = db.Column(db.Date, nullable=False, index=True)
    applicant_group = db.Column(db.String(80))
    note = db.Column(db.String(300))

    university = db.relationship("University", back_populates="deadlines")

    @property
    def name(self):
        return f"{self.university.name if self.university else '?'}: {self.heading}"


class ReminderLog(db.Model):
    """One row per reminder sent. `days_before` is the interval it was for (0 = on the day, -1 = overdue notice)."""
    __tablename__ = "reminder_log"
    __table_args__ = (db.UniqueConstraint("user_id", "item_key", "due_date", "days_before", name="uq_reminder_once"),)

    OVERDUE = -1

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    item_key = db.Column(db.String(40), nullable=False)      # e.g. "program-12", "task-7"
    due_date = db.Column(db.Date, nullable=False)            # a changed date gets its own reminders
    days_before = db.Column(db.Integer, nullable=False)
    title = db.Column(db.String(160), nullable=False)
    sent_at = db.Column(db.DateTime, default=utcnow, nullable=False)


def forget_reminders(source):
    """Delete the reminder log of a deleted record. Ids can be used again, and a new record must not inherit it."""
    def after_delete(_mapper, connection, target):
        connection.execute(ReminderLog.__table__.delete().where(ReminderLog.item_key == f"{source}-{target.id}"))
    return after_delete
