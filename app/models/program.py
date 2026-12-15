from app.extensions import db
from .base import TimestampMixin, VerifiableMixin, group_official_links, parse_official_links


class DegreeLevel:
    BACHELOR = "Bachelor"
    MASTER = "Master"
    PHD = "PhD"
    OTHER = "Other"
    ALL = (BACHELOR, MASTER, PHD, OTHER)


class Program(VerifiableMixin, TimestampMixin, db.Model):
    """A degree program. ``official_url`` (from VerifiableMixin) is the application page."""

    __tablename__ = "programs"

    id = db.Column(db.Integer, primary_key=True)
    university_id = db.Column(db.Integer, db.ForeignKey("universities.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(200), nullable=False)
    slug = db.Column(db.String(220), unique=True, nullable=False, index=True)
    degree_level = db.Column(db.String(20), nullable=False, index=True)
    field = db.Column(db.String(80), nullable=False, index=True)
    duration_months = db.Column(db.Integer)
    language = db.Column(db.String(60), index=True)
    intake = db.Column(db.String(80))
    tuition_info = db.Column(db.Text)
    # Only filled in when verified against an official source; used for range filters.
    annual_tuition_eur = db.Column(db.Integer)
    requirements = db.Column(db.Text)
    deadline_info = db.Column(db.Text)
    description = db.Column(db.Text)
    specialization = db.Column(db.String(160))      # only if stated by the official program page
    study_mode = db.Column(db.String(20))           # one of STUDY_MODES, or None when not recorded
    official_links = db.Column(db.Text)             # one "Label|https://...[|Category]" per line

    university = db.relationship("University", back_populates="programs")
    applications = db.relationship("Application", back_populates="program")
    info = db.relationship("ProgramInfo", back_populates="program", cascade="all, delete-orphan")
    scholarships = db.relationship("Scholarship", back_populates="program")

    STUDY_MODES = ("Full-time", "Part-time", "Online", "Blended")
    LINK_CATEGORIES = ("Program page", "Admissions", "Application portal", "International office",
                       "Program handbook", "Requirements", "Scholarships")

    def _parsed_links(self):
        return parse_official_links(self.official_links, self.LINK_CATEGORIES)

    @property
    def official_link_groups(self):
        return group_official_links(self._parsed_links(), self.LINK_CATEGORIES)

    @property
    def application_url(self):
        """The official application portal, only when one is recorded (never guessed)."""
        return next((url for _, url, cat in self._parsed_links() if cat == "Application portal"), None)

    @property
    def verified_tuition(self):
        """Annual tuition in EUR only when the program record is verified; otherwise None."""
        return self.annual_tuition_eur if (self.is_verified and self.annual_tuition_eur is not None) else None

    @property
    def duration_label(self):
        if not self.duration_months:
            return None
        years = self.duration_months / 12
        return f"{years:g} year" + ("" if years == 1 else "s") if self.duration_months % 6 == 0 else f"{self.duration_months} months"

    @property
    def display_name(self):
        return f"{self.name} - {self.university.name}" if self.university else self.name

    def __repr__(self):
        return f"<Program {self.name}>"


class ProgramInfo(VerifiableMixin, TimestampMixin, db.Model):
    """One structured, separately verified fact about a program (curriculum, other costs, procedure)."""
    __tablename__ = "program_info"
    __table_args__ = (db.UniqueConstraint("program_id", "topic", name="uq_program_info_topic"),)

    TOPICS = {
        "curriculum": "Curriculum and study content",
        "other_costs": "Other program costs",
        "application": "Application procedure",
    }

    id = db.Column(db.Integer, primary_key=True)
    program_id = db.Column(db.Integer, db.ForeignKey("programs.id", ondelete="CASCADE"), nullable=False, index=True)
    topic = db.Column(db.String(30), nullable=False)
    summary = db.Column(db.Text, nullable=False)
    source_label = db.Column(db.String(160))

    program = db.relationship("Program", back_populates="info")

    @property
    def topic_label(self):
        return self.TOPICS.get(self.topic, self.topic)

    @property
    def name(self):
        return f"{self.program.name if self.program else '?'}: {self.topic_label}"
