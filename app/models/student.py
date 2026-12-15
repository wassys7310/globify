from app.extensions import db
from .base import TimestampMixin, split_csv, utcnow


class StudentProfile(TimestampMixin, db.Model):
    """Everything the profile wizard collects. Grouped by wizard step."""

    __tablename__ = "student_profiles"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    assigned_expert_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), index=True)

    # Step 1 - personal information
    phone = db.Column(db.String(30))
    country = db.Column(db.String(80))  # country of residence
    nationality = db.Column(db.String(80))
    city = db.Column(db.String(80))
    date_of_birth = db.Column(db.Date)
    # Step 2 - education
    current_education = db.Column(db.String(60))
    institution = db.Column(db.String(160))
    field_of_study = db.Column(db.String(120))
    graduation_year = db.Column(db.Integer)
    # Step 3 - academic performance
    gpa = db.Column(db.Float)
    gpa_scale = db.Column(db.Float)
    academic_notes = db.Column(db.Text)
    # Step 4 - English test
    english_test = db.Column(db.String(40))
    english_score = db.Column(db.String(20))
    english_section_min = db.Column(db.Float)  # lowest section score on the same test, if the student adds it
    english_test_date = db.Column(db.Date)
    # Step 5 - work experience
    work_experience_years = db.Column(db.Float)
    work_experience_summary = db.Column(db.Text)
    # Step 6 - budget (the student's own figure)
    budget_currency = db.Column(db.String(3), default="EUR")
    budget_annual = db.Column(db.Integer)
    # Step 7 - preferred countries
    preferred_countries = db.Column(db.Text)  # comma-separated
    # Step 8 - preferred programs
    preferred_degree = db.Column(db.String(40))
    preferred_fields = db.Column(db.Text)  # comma-separated
    preferred_intake = db.Column(db.String(40))
    # Step 9 - career goals
    career_goals = db.Column(db.Text)

    # Deadline Center: days before a date to send reminders, e.g. "30,14,7". Empty text = none, NULL = the default.
    reminder_days = db.Column(db.String(40))

    wizard_step = db.Column(db.Integer, nullable=False, default=1)

    user = db.relationship("User", foreign_keys=[user_id], back_populates="student_profile")
    assigned_expert = db.relationship("User", foreign_keys=[assigned_expert_id], back_populates="assigned_students")

    PROFILE_SECTIONS = (
        ("personal", "Personal information", ("phone", "country", "nationality", "date_of_birth")),
        ("education", "Education", ("current_education", "institution", "field_of_study", "graduation_year")),
        ("academic", "Academic performance", ("gpa", "gpa_scale")),
        ("english", "English language test", ("english_test",)),
        ("work", "Work experience", ("work_experience_years",)),
        ("budget", "Budget", ("budget_annual",)),
        ("countries", "Preferred countries", ("preferred_countries",)),
        ("programs", "Preferred programs", ("preferred_degree", "preferred_fields")),
        ("goals", "Career goals", ("career_goals",)),
    )

    @staticmethod
    def _filled(value):
        if value is None:
            return False
        return value.strip() != "" if isinstance(value, str) else True

    def section_status(self):
        sections = []
        for step, (key, label, fields) in enumerate(self.PROFILE_SECTIONS, start=1):
            filled = sum(self._filled(getattr(self, f)) for f in fields)
            sections.append({
                "step": step, "key": key, "label": label,
                "filled": filled, "total": len(fields), "complete": filled == len(fields),
            })
        return sections

    def completion_percentage(self):
        fields = [f for _, _, group in self.PROFILE_SECTIONS for f in group]
        filled = sum(self._filled(getattr(self, f)) for f in fields)
        return round(100 * filled / len(fields))

    @property
    def preferred_country_list(self):
        return split_csv(self.preferred_countries)

    @property
    def preferred_field_list(self):
        return split_csv(self.preferred_fields)

    @property
    def gpa_display(self):
        if self.gpa is None:
            return None
        return f"{self.gpa:g} / {self.gpa_scale:g}" if self.gpa_scale else f"{self.gpa:g}"


class StudentNote(db.Model):
    """Private notes an expert keeps about a student."""

    __tablename__ = "student_notes"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    expert_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    body = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    student = db.relationship("User", foreign_keys=[student_id])
    expert = db.relationship("User", foreign_keys=[expert_id])


class RoadmapProgress(db.Model):
    """A roadmap step a student has marked complete."""

    __tablename__ = "roadmap_progress"
    __table_args__ = (db.UniqueConstraint("student_id", "step_key", name="uq_roadmap_student_step"),)

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    step_key = db.Column(db.String(40), nullable=False)
    completed_at = db.Column(db.DateTime, default=utcnow, nullable=False)
