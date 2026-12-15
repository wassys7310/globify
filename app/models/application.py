from app.extensions import db
from .base import TimestampMixin


class ApplicationStatus:
    DRAFT = "draft"
    PREPARING = "preparing"
    DOCUMENTS_PENDING = "documents_pending"
    READY_TO_SUBMIT = "ready_to_submit"
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    INTERVIEW = "interview"
    DECISION_PENDING = "decision_pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"

    ORDER = (DRAFT, PREPARING, DOCUMENTS_PENDING, READY_TO_SUBMIT, SUBMITTED, UNDER_REVIEW,
             INTERVIEW, DECISION_PENDING, ACCEPTED, REJECTED, WITHDRAWN)
    LABELS = {
        DRAFT: "Draft", PREPARING: "Preparing", DOCUMENTS_PENDING: "Documents pending",
        READY_TO_SUBMIT: "Ready to submit", SUBMITTED: "Submitted", UNDER_REVIEW: "Under review",
        INTERVIEW: "Interview", DECISION_PENDING: "Decision pending", ACCEPTED: "Accepted",
        REJECTED: "Rejected", WITHDRAWN: "Withdrawn",
    }
    TONES = {
        DRAFT: "neutral", PREPARING: "info", DOCUMENTS_PENDING: "warning", READY_TO_SUBMIT: "info",
        SUBMITTED: "info", UNDER_REVIEW: "info", INTERVIEW: "info", DECISION_PENDING: "warning",
        ACCEPTED: "success", REJECTED: "danger", WITHDRAWN: "neutral",
    }
    PROGRESS = {
        DRAFT: 5, PREPARING: 20, DOCUMENTS_PENDING: 35, READY_TO_SUBMIT: 55, SUBMITTED: 70,
        UNDER_REVIEW: 80, INTERVIEW: 85, DECISION_PENDING: 90, ACCEPTED: 100, REJECTED: 100, WITHDRAWN: 0,
    }
    CLOSED = frozenset({ACCEPTED, REJECTED, WITHDRAWN})
    # Stages where the student's target date still matters (before the application is sent).
    PRE_SUBMISSION = frozenset({DRAFT, PREPARING, DOCUMENTS_PENDING, READY_TO_SUBMIT})


ApplicationStatus.CHOICES = [(s, ApplicationStatus.LABELS[s]) for s in ApplicationStatus.ORDER]


class Application(TimestampMixin, db.Model):
    __tablename__ = "applications"
    __table_args__ = (db.UniqueConstraint("student_id", "program_id", name="uq_application_student_program"),)

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    program_id = db.Column(db.Integer, db.ForeignKey("programs.id", ondelete="RESTRICT"), nullable=False, index=True)
    status = db.Column(db.String(30), nullable=False, default=ApplicationStatus.DRAFT, index=True)
    personal_deadline = db.Column(db.Date)  # the date the student is working towards
    submitted_on = db.Column(db.Date)
    decided_on = db.Column(db.Date)
    notes = db.Column(db.Text)

    student = db.relationship("User", back_populates="applications")
    program = db.relationship("Program", back_populates="applications")
    documents = db.relationship("Document", back_populates="application")
    tasks = db.relationship("Task", back_populates="application")

    @property
    def status_label(self):
        return ApplicationStatus.LABELS.get(self.status, self.status)

    @property
    def status_tone(self):
        return ApplicationStatus.TONES.get(self.status, "neutral")

    @property
    def progress_percent(self):
        return ApplicationStatus.PROGRESS.get(self.status, 0)

    @property
    def is_open(self):
        return self.status not in ApplicationStatus.CLOSED

    @property
    def deadline_active(self):
        """True while the target date is still something to work towards."""
        return self.personal_deadline is not None and self.status in ApplicationStatus.PRE_SUBMISSION
