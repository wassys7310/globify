from app.extensions import db
from .base import TimestampMixin, VerifiableMixin, split_csv
from .deadline import DeadlineMixin
from .requirement import RequirementMixin


class ScholarshipStatus:
    OPEN = "open"
    UPCOMING = "upcoming"
    CLOSED = "closed"
    CHECK_OFFICIAL = "check_official"
    LABELS = {OPEN: "Open", UPCOMING: "Upcoming", CLOSED: "Closed", CHECK_OFFICIAL: "Check official website"}
    TONES = {OPEN: "success", UPCOMING: "info", CLOSED: "neutral", CHECK_OFFICIAL: "warning"}


class Scholarship(VerifiableMixin, TimestampMixin, db.Model):
    __tablename__ = "scholarships"

    id = db.Column(db.Integer, primary_key=True)
    country_id = db.Column(db.Integer, db.ForeignKey("countries.id", ondelete="SET NULL"), index=True)  # null = multi-country
    university_id = db.Column(db.Integer, db.ForeignKey("universities.id", ondelete="SET NULL"), index=True)
    # Set only for a scholarship tied to one program (its scope is then "program-specific").
    program_id = db.Column(db.Integer, db.ForeignKey("programs.id", ondelete="SET NULL"), index=True)
    name = db.Column(db.String(200), nullable=False)
    slug = db.Column(db.String(220), unique=True, nullable=False, index=True)
    provider = db.Column(db.String(200))
    degree_levels = db.Column(db.String(120))
    eligible_nationalities = db.Column(db.Text)
    fields = db.Column(db.Text)
    funding_type = db.Column(db.String(80))
    description = db.Column(db.Text)
    eligibility = db.Column(db.Text)
    required_documents = db.Column(db.Text)
    deadline_info = db.Column(db.Text)
    status = db.Column(db.String(20), nullable=False, default=ScholarshipStatus.CHECK_OFFICIAL)
    scholarship_type = db.Column(db.String(30))     # one of TYPES, only when the official source supports it
    # True only when the official source explicitly says the award is fully funded. Never inferred.
    fully_funded = db.Column(db.Boolean)
    application_url = db.Column(db.String(500))     # the official application page; drives "Apply officially"
    application_process = db.Column(db.Text)        # only as listed by the provider
    duration_info = db.Column(db.String(160))
    intake_info = db.Column(db.String(160))

    country = db.relationship("Country", back_populates="scholarships")
    university = db.relationship("University", back_populates="scholarships")
    program = db.relationship("Program", back_populates="scholarships")
    benefits = db.relationship("ScholarshipBenefit", back_populates="scholarship", cascade="all, delete-orphan")
    deadlines = db.relationship("ScholarshipDeadline", back_populates="scholarship", cascade="all, delete-orphan",
                                order_by="ScholarshipDeadline.deadline")
    criteria = db.relationship("ScholarshipRequirement", back_populates="scholarship", cascade="all, delete-orphan")

    TYPES = {"government": "Government scholarship", "university": "University scholarship",
             "external": "External scholarship", "merit": "Merit scholarship", "need": "Need-based scholarship",
             "research": "Research scholarship", "tuition_waiver": "Tuition waiver", "fellowship": "Fellowship"}

    @property
    def type_label(self):
        return self.TYPES.get(self.scholarship_type) if self.scholarship_type else None

    @property
    def scope(self):
        """How widely the scholarship applies: program-specific, university-wide, country-wide or multi-country."""
        if self.program_id:
            return "Program-specific"
        if self.university_id:
            return "University-wide"
        return "Country-wide" if self.country_id else "Multi-country"

    @property
    def status_label(self):
        return ScholarshipStatus.LABELS.get(self.status, self.status)

    @property
    def status_tone(self):
        return ScholarshipStatus.TONES.get(self.status, "neutral")

    @property
    def degree_level_list(self):
        return split_csv(self.degree_levels)

    @property
    def field_list(self):
        return split_csv(self.fields)

    def __repr__(self):
        return f"<Scholarship {self.name}>"


class ScholarshipBenefit(VerifiableMixin, TimestampMixin, db.Model):
    """What one scholarship covers for one item (tuition, living allowance...), with its own verification.
    "Up to X" is recorded as PARTIAL with the wording in `detail`, never as COVERED."""
    __tablename__ = "scholarship_benefits"
    __table_args__ = (db.UniqueConstraint("scholarship_id", "item", name="uq_scholarship_benefit_item"),)

    ITEMS = {"tuition": "Tuition", "living": "Living allowance", "accommodation": "Accommodation",
             "travel": "Travel", "insurance": "Health insurance", "application_fee": "Application fee",
             "other": "Other benefits"}
    COVERED, PARTIAL, NOT_COVERED = "covered", "partial", "not_covered"
    STATUSES = {COVERED: "Covered", PARTIAL: "Partly covered", NOT_COVERED: "Not covered"}

    id = db.Column(db.Integer, primary_key=True)
    scholarship_id = db.Column(db.Integer, db.ForeignKey("scholarships.id", ondelete="CASCADE"), nullable=False,
                               index=True)
    item = db.Column(db.String(20), nullable=False)
    status = db.Column(db.String(20), nullable=False)
    detail = db.Column(db.String(200))              # e.g. "€X per month", "up to €Y per year", exactly as listed

    scholarship = db.relationship("Scholarship", back_populates="benefits")

    @property
    def item_label(self):
        return self.ITEMS.get(self.item, self.item)

    @property
    def status_label(self):
        return self.STATUSES.get(self.status, self.status)

    @property
    def name(self):
        return f"{self.scholarship.name if self.scholarship else '?'}: {self.item_label}"


class ScholarshipDeadline(DeadlineMixin, VerifiableMixin, TimestampMixin, db.Model):
    """A dated application deadline for one scholarship round. Shown publicly only once verified."""
    __tablename__ = "scholarship_deadlines"

    id = db.Column(db.Integer, primary_key=True)
    scholarship_id = db.Column(db.Integer, db.ForeignKey("scholarships.id", ondelete="CASCADE"), nullable=False,
                               index=True)
    round_label = db.Column(db.String(60), nullable=False)       # e.g. "2027/28 call"
    intake = db.Column(db.String(60))
    deadline = db.Column(db.Date, nullable=False, index=True)
    applicant_group = db.Column(db.String(80))
    note = db.Column(db.String(300))

    scholarship = db.relationship("Scholarship", back_populates="deadlines")

    @property
    def name(self):
        return f"{self.scholarship.name if self.scholarship else '?'}: {self.round_label}"


class ScholarshipRequirement(RequirementMixin, VerifiableMixin, TimestampMixin, db.Model):
    """A listed eligibility criterion. Compared with the student's profile by services/requirements.py using the
    same rules as admission requirements (no conversion between scales or tests). "nationality" and "field"
    list their entries one per line; shared fields come from RequirementMixin."""
    __tablename__ = "scholarship_requirements"

    KINDS = {"nationality": "Nationality", "qualification": "Degree requirement", "field": "Academic field",
             "prerequisite": "Prerequisite", "gpa": "Minimum grade", "english": "English test",
             "work": "Work experience", "research": "Research experience", "research_proposal": "Research proposal",
             "portfolio": "Portfolio", "financial": "Financial requirement", "age": "Age requirement",
             "document": "Required document", "other": "Other criterion"}

    id = db.Column(db.Integer, primary_key=True)
    scholarship_id = db.Column(db.Integer, db.ForeignKey("scholarships.id", ondelete="CASCADE"), nullable=False,
                               index=True)
    kind = db.Column(db.String(20), nullable=False)
    test = db.Column(db.String(20))
    min_value = db.Column(db.Float)
    scale = db.Column(db.Float)
    description = db.Column(db.Text)

    scholarship = db.relationship("Scholarship", back_populates="criteria")

    @property
    def name(self):
        return f"{self.scholarship.name if self.scholarship else '?'}: {self.kind_label}"
