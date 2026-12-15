from app.extensions import db
from .base import TimestampMixin, VerifiableMixin, group_official_links, parse_official_links, split_csv
from .deadline import DeadlineMixin
from .requirement import LANGUAGE_TESTS, RequirementMixin


class University(VerifiableMixin, TimestampMixin, db.Model):
    __tablename__ = "universities"

    id = db.Column(db.Integer, primary_key=True)
    country_id = db.Column(db.Integer, db.ForeignKey("countries.id", ondelete="RESTRICT"), nullable=False, index=True)
    name = db.Column(db.String(160), unique=True, nullable=False)
    slug = db.Column(db.String(160), unique=True, nullable=False, index=True)
    short_name = db.Column(db.String(30))
    city = db.Column(db.String(80), index=True)
    description = db.Column(db.Text)
    website_url = db.Column(db.String(500))
    study_areas = db.Column(db.Text)  # comma-separated
    degree_levels = db.Column(db.String(120))  # comma-separated
    tuition_info = db.Column(db.Text)
    application_requirements = db.Column(db.Text)
    english_requirement = db.Column(db.Text)
    deadline_info = db.Column(db.Text)
    institution_type = db.Column(db.String(20))  # one of INSTITUTION_TYPES, or None when not recorded
    official_links = db.Column(db.Text)          # one "Label|https://...[|Category]" per line
    is_featured = db.Column(db.Boolean, nullable=False, default=False)

    country = db.relationship("Country", back_populates="universities")
    programs = db.relationship("Program", back_populates="university", order_by="Program.name",
                               cascade="all, delete-orphan")
    scholarships = db.relationship("Scholarship", back_populates="university")
    info = db.relationship("UniversityInfo", back_populates="university", cascade="all, delete-orphan")
    requirements = db.relationship("AdmissionRequirement", back_populates="university", cascade="all, delete-orphan")
    deadlines = db.relationship("UniversityDeadline", back_populates="university", cascade="all, delete-orphan",
                                order_by="UniversityDeadline.deadline")

    INSTITUTION_TYPES = ("Public", "Private", "Other")
    LINK_CATEGORIES = ("Admissions", "International office", "Program catalogue", "Application portal",
                       "Student services", "Accommodation", "Scholarships")

    def _parsed_links(self):
        return parse_official_links(self.official_links, self.LINK_CATEGORIES)

    @property
    def official_link_groups(self):
        return group_official_links(self._parsed_links(), self.LINK_CATEGORIES)

    @property
    def study_area_list(self):
        return split_csv(self.study_areas)

    @property
    def degree_level_list(self):
        return split_csv(self.degree_levels)

    @property
    def logo_initials(self):
        """Short label for the logo tile: 'KTH', 'TUD', 'UBC', 'SU'. Never truncates mid-word."""
        short = (self.short_name or "").strip()
        if short and len(short) <= 6 and " " not in short:
            return short
        if " " in short:  # "TU Delft" -> "TUD", "KU Leuven" -> "KUL"
            first, *rest = short.split()
            if first.isupper():
                return (first + "".join(w[0] for w in rest)).upper()[:4]
        skip = {"of", "di", "the", "de", "and", "&"}
        words = [w for w in self.name.replace("-", " ").split() if w.lower() not in skip]
        return "".join(w[0] for w in words[:3]).upper()

    def __repr__(self):
        return f"<University {self.name}>"


class UniversityInfo(VerifiableMixin, TimestampMixin, db.Model):
    """One structured, separately verified fact about a university (e.g. international student support)."""
    __tablename__ = "university_info"
    __table_args__ = (db.UniqueConstraint("university_id", "topic", name="uq_university_info_topic"),)

    TOPICS = {
        "tuition": "Tuition (university level)",
        "admissions": "Admissions overview",
        "application": "Application procedure",
        "international": "International students",
        "student_life": "Student life",
        "student_services": "Student services",
        "accommodation": "Accommodation",
        "campus": "Campus",
    }

    id = db.Column(db.Integer, primary_key=True)
    university_id = db.Column(db.Integer, db.ForeignKey("universities.id", ondelete="CASCADE"), nullable=False,
                              index=True)
    topic = db.Column(db.String(30), nullable=False)
    summary = db.Column(db.Text, nullable=False)
    source_label = db.Column(db.String(160))

    university = db.relationship("University", back_populates="info")

    @property
    def topic_label(self):
        return self.TOPICS.get(self.topic, self.topic)

    @property
    def name(self):
        return f"{self.university.name if self.university else '?'}: {self.topic_label}"


class AdmissionRequirement(RequirementMixin, VerifiableMixin, TimestampMixin, db.Model):
    """A structured admission requirement: for the whole university (program_id empty) or one program.

    Shared fields (operator, previous degree level, section minimum, document category, exemptions,
    required/optional, source name) come from RequirementMixin. services/requirements.py compares them with
    a student's own profile and documents; comparisons never convert between grading scales or between tests.
    """
    __tablename__ = "admission_requirements"

    KINDS = {"qualification": "Qualification", "field": "Academic field", "prerequisite": "Prerequisite subjects",
             "gpa": "Minimum grade", "english": "English test", "nationality": "Nationality restriction",
             "work": "Work experience", "research": "Research experience", "research_proposal": "Research proposal",
             "document": "Document", "portfolio": "Portfolio", "age": "Age limit",
             "financial": "Financial requirement", "other": "Other"}
    COMPARABLE = ("gpa", "english", "work")
    TESTS = LANGUAGE_TESTS
    SCALES = (4, 5, 10, 20, 30, 100)

    id = db.Column(db.Integer, primary_key=True)
    university_id = db.Column(db.Integer, db.ForeignKey("universities.id", ondelete="CASCADE"), nullable=False,
                              index=True)
    program_id = db.Column(db.Integer, db.ForeignKey("programs.id", ondelete="CASCADE"), index=True)
    kind = db.Column(db.String(20), nullable=False)
    test = db.Column(db.String(20))
    min_value = db.Column(db.Float)
    scale = db.Column(db.Float)
    description = db.Column(db.String(500))

    university = db.relationship("University", back_populates="requirements")
    program = db.relationship("Program")

    @property
    def name(self):
        scope = self.program.name if self.program else "All programs"
        return f"{self.university.name if self.university else '?'} ({scope}): {self.kind_label}"


class ProgramDeadline(DeadlineMixin, VerifiableMixin, TimestampMixin, db.Model):
    """An application deadline for one program and intake. Shown publicly only once verified."""
    __tablename__ = "program_deadlines"

    id = db.Column(db.Integer, primary_key=True)
    program_id = db.Column(db.Integer, db.ForeignKey("programs.id", ondelete="CASCADE"), nullable=False, index=True)
    intake = db.Column(db.String(40), nullable=False)          # e.g. "September 2027"
    deadline = db.Column(db.Date, nullable=False)
    applicant_group = db.Column(db.String(80))                 # e.g. "Non-EU applicants"
    note = db.Column(db.String(300))

    program = db.relationship("Program")

    @property
    def name(self):
        return f"{self.program.name if self.program else '?'}: {self.intake}"
