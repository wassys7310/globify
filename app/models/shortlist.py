from app.extensions import db
from .base import utcnow


class ShortlistItem(db.Model):
    """A saved university, program or scholarship. Exactly one target column is set."""

    __tablename__ = "shortlist_items"
    __table_args__ = (
        db.CheckConstraint(
            "(CASE WHEN university_id IS NULL THEN 0 ELSE 1 END"
            " + CASE WHEN program_id IS NULL THEN 0 ELSE 1 END"
            " + CASE WHEN scholarship_id IS NULL THEN 0 ELSE 1 END) = 1",
            name="ck_shortlist_single_target",
        ),
        db.UniqueConstraint("student_id", "university_id", name="uq_shortlist_university"),
        db.UniqueConstraint("student_id", "program_id", name="uq_shortlist_program"),
        db.UniqueConstraint("student_id", "scholarship_id", name="uq_shortlist_scholarship"),
    )

    TYPES = ("university", "program", "scholarship")

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    item_type = db.Column(db.String(20), nullable=False, index=True)
    university_id = db.Column(db.Integer, db.ForeignKey("universities.id", ondelete="CASCADE"))
    program_id = db.Column(db.Integer, db.ForeignKey("programs.id", ondelete="CASCADE"))
    scholarship_id = db.Column(db.Integer, db.ForeignKey("scholarships.id", ondelete="CASCADE"))
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    student = db.relationship("User", back_populates="shortlist_items")
    university = db.relationship("University")
    program = db.relationship("Program")
    scholarship = db.relationship("Scholarship")

    @property
    def target(self):
        return self.university or self.program or self.scholarship
