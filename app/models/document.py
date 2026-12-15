from app.extensions import db
from .base import utcnow


class DocumentStatus:
    PENDING = "pending_review"
    VERIFIED = "verified"
    REJECTED = "rejected"
    LABELS = {PENDING: "Pending review", VERIFIED: "Verified", REJECTED: "Needs changes"}
    TONES = {PENDING: "warning", VERIFIED: "success", REJECTED: "danger"}


class Document(db.Model):
    """An uploaded student file. Stored under UPLOAD_FOLDER with a random name."""

    __tablename__ = "documents"

    CATEGORIES = (
        ("passport", "Passport"), ("transcript", "Transcript"),
        ("degree_certificate", "Degree certificate"), ("cv", "CV"),
        ("sop", "Statement of purpose"), ("lor", "Letter of recommendation"),
        ("english_test", "English test"), ("financial", "Financial documents"), ("other", "Other"),
    )
    CATEGORY_LABELS = dict(CATEGORIES)

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    application_id = db.Column(db.Integer, db.ForeignKey("applications.id", ondelete="SET NULL"), index=True)
    category = db.Column(db.String(30), nullable=False, index=True)
    title = db.Column(db.String(160), nullable=False)
    original_filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(80), unique=True, nullable=False)
    mime_type = db.Column(db.String(100))
    size_bytes = db.Column(db.Integer, nullable=False, default=0)
    status = db.Column(db.String(20), nullable=False, default=DocumentStatus.PENDING)
    review_note = db.Column(db.Text)
    reviewed_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at = db.Column(db.DateTime)
    uploaded_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    student = db.relationship("User", foreign_keys=[student_id])
    reviewed_by = db.relationship("User", foreign_keys=[reviewed_by_id])
    application = db.relationship("Application", back_populates="documents")

    @property
    def category_label(self):
        return self.CATEGORY_LABELS.get(self.category, self.category)

    @property
    def status_label(self):
        return DocumentStatus.LABELS.get(self.status, self.status)

    @property
    def status_tone(self):
        return DocumentStatus.TONES.get(self.status, "neutral")
