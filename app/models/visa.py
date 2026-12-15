"""Visa Center records.

Reference information (entered by administrators, each record with its own official source and verification):

    Country (existing) -> VisaCategory -> VisaRoute (one nationality for that category)
                                       -> VisaRule, VisaDocumentRule, VisaFinancialRule

A VisaRoute states that a nationality and destination combination has been looked at. Without one, students of that
nationality see no requirements at all, only official links: requirements are never assumed to be the same for
everybody. The three rule tables have an optional nationality. Empty means the source states the rule for every
applicant in the category; it is still shown only to nationalities that have a route.

Student records (private to their owner; no expert or administrator page reads them):

    VisaCase -> VisaCaseDocument, VisaCaseEvent
    VisaPracticeAnswer
"""
from datetime import date, timedelta

from app.extensions import db
from .base import TimestampMixin, VerifiableMixin, split_csv, utcnow
from .budget import MONEY, CostFigure
from .deadline import DeadlineStatus

REVIEW_AFTER_DAYS = 180        # default time until a verified record should be checked again


class VisaSourceMixin(VerifiableMixin):
    """Source and verification of one piece of visa information. Nothing here sets `last_verified` by itself."""
    is_demo = db.Column(db.Boolean, default=False, server_default=db.false(), nullable=False)
    source_label = db.Column(db.String(160))          # e.g. "Federal Foreign Office" (the URL is official_url)
    next_review = db.Column(db.Date)
    admin_notes = db.Column(db.Text)                  # never shown to students
    record_status = db.Column(db.String(10), nullable=False, default=DeadlineStatus.ACTIVE,
                              server_default=DeadlineStatus.ACTIVE)

    @property
    def is_outdated(self):
        return self.record_status == DeadlineStatus.OUTDATED

    @property
    def is_active_record(self):
        return self.record_status == DeadlineStatus.ACTIVE

    @property
    def review_due(self):
        return self.is_verified and self.next_review is not None and self.next_review <= date.today()

    @property
    def trust(self):
        """What the pages say about this record: outdated, verified, review (verified, check again) or unverified."""
        if self.is_outdated:
            return "outdated"
        if not self.is_verified:
            return "unverified"
        return "review" if self.review_due else "verified"

    @property
    def verification_label(self):
        return f"Last verified {self.last_verified:%d %b %Y}" if self.is_verified else "Awaiting verification"

    @property
    def status_label(self):
        return DeadlineStatus.LABELS.get(self.record_status, self.record_status)


class VisaNationality(TimestampMixin, db.Model):
    """A nationality students can choose. `aliases` are other ways people write it in their profile."""
    __tablename__ = "visa_nationalities"

    id = db.Column(db.Integer, primary_key=True)
    iso_code = db.Column(db.String(2), unique=True, nullable=False)
    country_name = db.Column(db.String(80), unique=True, nullable=False)
    demonym = db.Column(db.String(80), nullable=False)
    aliases = db.Column(db.String(200))               # comma-separated
    is_active = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())

    @property
    def name(self):
        return f"{self.demonym} ({self.country_name})"

    @property
    def spellings(self):
        return {s.lower() for s in (self.country_name, self.demonym, *split_csv(self.aliases))}


class VisaCategory(VisaSourceMixin, TimestampMixin, db.Model):
    """A visa or permit type of one destination, e.g. "Student visa"."""
    __tablename__ = "visa_categories"
    __table_args__ = (db.UniqueConstraint("country_id", "name", name="uq_visa_category_name"),)

    id = db.Column(db.Integer, primary_key=True)
    country_id = db.Column(db.Integer, db.ForeignKey("countries.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    study_levels = db.Column(db.String(120))          # comma-separated; empty = not limited by level
    description = db.Column(db.Text)

    country = db.relationship("Country")
    routes = db.relationship("VisaRoute", back_populates="category", cascade="all, delete-orphan")
    rules = db.relationship("VisaRule", back_populates="category", cascade="all, delete-orphan")
    documents = db.relationship("VisaDocumentRule", back_populates="category", cascade="all, delete-orphan")
    finances = db.relationship("VisaFinancialRule", back_populates="category", cascade="all, delete-orphan")

    @property
    def level_list(self):
        return split_csv(self.study_levels)

    @property
    def full_name(self):
        return f"{self.country.name if self.country else '?'}: {self.name}"


class VisaRoute(VisaSourceMixin, TimestampMixin, db.Model):
    """One supported combination of nationality, destination and visa category."""
    __tablename__ = "visa_routes"
    __table_args__ = (db.UniqueConstraint("category_id", "nationality_id", name="uq_visa_route"),)

    REQUIRED, NOT_REQUIRED, UNCLEAR = "required", "not_required", "unclear"
    NEEDS = {REQUIRED: "This visa is required", NOT_REQUIRED: "This visa is not required",
             UNCLEAR: "Check with the authority"}

    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(db.Integer, db.ForeignKey("visa_categories.id", ondelete="CASCADE"), nullable=False)
    nationality_id = db.Column(db.Integer, db.ForeignKey("visa_nationalities.id", ondelete="CASCADE"), nullable=False,
                               index=True)
    visa_needed = db.Column(db.String(15), nullable=False, default=UNCLEAR)
    summary = db.Column(db.Text)

    category = db.relationship("VisaCategory", back_populates="routes")
    nationality = db.relationship("VisaNationality")

    @property
    def needed_label(self):
        return self.NEEDS.get(self.visa_needed, self.visa_needed)

    @property
    def name(self):
        return (f"{self.nationality.demonym if self.nationality else '?'} nationals to "
                f"{self.category.full_name if self.category else '?'}")


class VisaScopeMixin:
    """Who a rule applies to, within its category."""
    study_level = db.Column(db.String(20))            # empty = every level of the category
    sort_order = db.Column(db.Integer, nullable=False, default=100, server_default="100")

    @property
    def applies_to(self):
        who = f"{self.nationality.demonym} nationals" if self.nationality else "All applicants in this category"
        return f"{who}, {self.study_level}" if self.study_level else who


class VisaRule(VisaScopeMixin, VisaSourceMixin, TimestampMixin, db.Model):
    """One statement from an official source, filed under a section of the visa guide."""
    __tablename__ = "visa_rules"
    __table_args__ = (db.UniqueConstraint("category_id", "nationality_id", "study_level", "section", "title",
                                          name="uq_visa_rule"),
                      db.CheckConstraint("amount IS NULL OR amount >= 0", name="ck_visa_rule_amount"))

    SECTIONS = {
        "eligibility": "Eligibility conditions", "admission": "Admission and language requirements",
        "insurance": "Health insurance", "procedure": "Application procedure", "fee": "Visa fees",
        "processing": "Processing time", "appointment": "Appointment", "biometrics": "Biometrics",
        "interview": "Interview", "after": "After approval", "link": "Official links",
    }
    # Sections with one answer: a rule for the student's own nationality replaces the general one.
    SINGLE = ("fee", "processing", "biometrics", "interview")

    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(db.Integer, db.ForeignKey("visa_categories.id", ondelete="CASCADE"), nullable=False,
                            index=True)
    nationality_id = db.Column(db.Integer, db.ForeignKey("visa_nationalities.id", ondelete="CASCADE"), index=True)
    section = db.Column(db.String(20), nullable=False)
    title = db.Column(db.String(160), nullable=False)
    detail = db.Column(db.Text)
    amount = db.Column(MONEY)                         # fees only
    currency = db.Column(db.String(3))

    category = db.relationship("VisaCategory", back_populates="rules")
    nationality = db.relationship("VisaNationality")

    @property
    def section_label(self):
        return self.SECTIONS.get(self.section, self.section)

    @property
    def name(self):
        return f"{self.category.full_name if self.category else '?'}: {self.title}"


# key -> (label, category in the student's private document store, whether it normally has an expiry date)
VISA_DOCUMENT_TYPES = {
    "passport": ("Valid passport", "passport", True),
    "admission_letter": ("University admission letter", "other", False),
    "financial_proof": ("Proof of financial resources", "financial", False),
    "bank_statements": ("Bank statements", "financial", False),
    "scholarship": ("Scholarship confirmation", "financial", False),
    "transcripts": ("Academic transcripts", "transcript", False),
    "certificates": ("Educational certificates", "degree_certificate", False),
    "language_test": ("Language test results", "english_test", True),
    "insurance": ("Health insurance", "other", True),
    "accommodation": ("Accommodation proof", "other", False),
    "photos": ("Passport photographs", "other", False),
    "application_form": ("Visa application form", "other", False),
    "other": ("Other document", "other", True),
}
DOCUMENT_TYPE_LABELS = {key: label for key, (label, _, _) in VISA_DOCUMENT_TYPES.items()}


class VisaDocumentRule(VisaScopeMixin, VisaSourceMixin, TimestampMixin, db.Model):
    """A document the source asks for."""
    __tablename__ = "visa_document_rules"
    __table_args__ = (db.UniqueConstraint("category_id", "nationality_id", "study_level", "document_type", "title",
                                          name="uq_visa_document_rule"),)

    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(db.Integer, db.ForeignKey("visa_categories.id", ondelete="CASCADE"), nullable=False,
                            index=True)
    nationality_id = db.Column(db.Integer, db.ForeignKey("visa_nationalities.id", ondelete="CASCADE"), index=True)
    document_type = db.Column(db.String(20), nullable=False)
    title = db.Column(db.String(160), nullable=False)
    detail = db.Column(db.Text)
    is_required = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())
    condition = db.Column(db.String(200))             # "Only if ...", as the source states it

    category = db.relationship("VisaCategory", back_populates="documents")
    nationality = db.relationship("VisaNationality")

    @property
    def type_label(self):
        return DOCUMENT_TYPE_LABELS.get(self.document_type, self.document_type)

    @property
    def name(self):
        return f"{self.category.full_name if self.category else '?'}: {self.title}"


class VisaFinancialRule(VisaScopeMixin, VisaSourceMixin, TimestampMixin, db.Model):
    """The official financial proof for a visa. `minimum_amount` is only ever the official minimum. Estimated living
    expenses are a different thing and come from the Cost & Budget Planner, never from this table. When the amount is
    empty, the planner's sourced "minimum funds" figure for the country is used, so it is not typed in twice."""
    __tablename__ = "visa_financial_rules"
    __table_args__ = (db.UniqueConstraint("category_id", "nationality_id", "study_level", name="uq_visa_financial_rule"),
                      db.CheckConstraint("minimum_amount IS NULL OR minimum_amount >= 0",
                                         name="ck_visa_financial_amount"))

    PERIODS = {k: CostFigure.PERIODS[k] for k in ("month", "year", "once", "total")}

    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(db.Integer, db.ForeignKey("visa_categories.id", ondelete="CASCADE"), nullable=False,
                            index=True)
    nationality_id = db.Column(db.Integer, db.ForeignKey("visa_nationalities.id", ondelete="CASCADE"), index=True)
    minimum_amount = db.Column(MONEY)
    currency = db.Column(db.String(3))
    period = db.Column(db.String(10))
    amount_note = db.Column(db.String(300))
    accepted_evidence = db.Column(db.Text)            # one type per line
    tuition_rule = db.Column(db.Text)
    scholarship_rule = db.Column(db.Text)

    category = db.relationship("VisaCategory", back_populates="finances")
    nationality = db.relationship("VisaNationality")

    @property
    def evidence_list(self):
        return [line.strip() for line in (self.accepted_evidence or "").splitlines() if line.strip()]

    @property
    def period_label(self):
        return self.PERIODS.get(self.period, "")

    @property
    def name(self):
        return f"{self.category.full_name if self.category else '?'}: financial proof"


class VisaQuestion(TimestampMixin, db.Model):
    """A practice question for a visa interview. These are Globify practice material, not official questions.
    Without a country it is general; with one it is shown only for that destination."""
    __tablename__ = "visa_questions"
    __table_args__ = (db.UniqueConstraint("country_id", "question", name="uq_visa_question"),)

    TOPICS = {"general": "Common questions", "purpose": "Purpose of study", "university": "University selection",
              "funding": "Financial sponsorship", "career": "Career plans", "accommodation": "Accommodation",
              "return": "Plans after your studies"}

    id = db.Column(db.Integer, primary_key=True)
    country_id = db.Column(db.Integer, db.ForeignKey("countries.id", ondelete="CASCADE"), index=True)
    topic = db.Column(db.String(20), nullable=False)
    question = db.Column(db.String(300), nullable=False)
    guidance = db.Column(db.Text)
    sort_order = db.Column(db.Integer, nullable=False, default=100, server_default="100")
    is_published = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())

    country = db.relationship("Country")

    @property
    def topic_label(self):
        return self.TOPICS.get(self.topic, self.topic)

    @property
    def name(self):
        return self.question


# ---------------------------------------------------------------------------------------------
# Student records
# ---------------------------------------------------------------------------------------------
class VisaStatus:
    NOT_STARTED = "not_started"
    PREPARING = "preparing"
    READY = "ready"
    APPOINTMENT_PENDING = "appointment_pending"
    APPOINTMENT_BOOKED = "appointment_booked"
    SUBMITTED = "submitted"
    PROCESSING = "processing"
    MORE_DOCUMENTS = "more_documents"
    APPROVED = "approved"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"

    LABELS = {
        NOT_STARTED: "Not started", PREPARING: "Preparing documents", READY: "Documents ready",
        APPOINTMENT_PENDING: "Appointment pending", APPOINTMENT_BOOKED: "Appointment booked",
        SUBMITTED: "Application submitted", PROCESSING: "Processing", MORE_DOCUMENTS: "Additional documents requested",
        APPROVED: "Approved", REJECTED: "Rejected", WITHDRAWN: "Withdrawn",
    }
    TONES = {NOT_STARTED: "neutral", PREPARING: "info", READY: "info", APPOINTMENT_PENDING: "warning",
             APPOINTMENT_BOOKED: "info", SUBMITTED: "info", PROCESSING: "info", MORE_DOCUMENTS: "warning",
             APPROVED: "success", REJECTED: "danger", WITHDRAWN: "neutral"}
    # Steps of the progress line, in order. "More documents" is a pause inside processing, not a step.
    STAGES = (NOT_STARTED, PREPARING, READY, APPOINTMENT_PENDING, APPOINTMENT_BOOKED, SUBMITTED, PROCESSING)
    BEFORE_APPOINTMENT = frozenset({NOT_STARTED, PREPARING, READY, APPOINTMENT_PENDING, APPOINTMENT_BOOKED})
    SENT = frozenset({SUBMITTED, PROCESSING, MORE_DOCUMENTS, APPROVED, REJECTED})
    DECIDED = frozenset({APPROVED, REJECTED})
    CLOSED = frozenset({APPROVED, REJECTED, WITHDRAWN})


_OPEN = db.text("status NOT IN ('approved', 'rejected', 'withdrawn')")


class VisaCase(TimestampMixin, db.Model):
    """A student's own visa application. At most one open application per destination."""
    __tablename__ = "visa_cases"
    __table_args__ = (db.Index("uq_visa_case_open", "student_id", "country_id", unique=True, sqlite_where=_OPEN,
                               postgresql_where=_OPEN),)

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    country_id = db.Column(db.Integer, db.ForeignKey("countries.id", ondelete="RESTRICT"), nullable=False, index=True)
    nationality_id = db.Column(db.Integer, db.ForeignKey("visa_nationalities.id", ondelete="RESTRICT"), nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey("visa_categories.id", ondelete="SET NULL"), index=True)
    study_level = db.Column(db.String(20))
    status = db.Column(db.String(20), nullable=False, default=VisaStatus.NOT_STARTED)
    # Dates the student records. The Deadline Center reads them from here; they are not copied anywhere.
    target_date = db.Column(db.Date)                  # when the student wants to submit
    documents_due = db.Column(db.Date)
    appointment_date = db.Column(db.Date)
    appointment_time = db.Column(db.Time)             # local time at the place of the appointment
    appointment_place = db.Column(db.String(160))
    submitted_on = db.Column(db.Date)
    decided_on = db.Column(db.Date)
    arrival_deadline = db.Column(db.Date)             # the university's latest arrival date
    notes = db.Column(db.Text)

    student = db.relationship("User")
    country = db.relationship("Country")
    nationality = db.relationship("VisaNationality")
    category = db.relationship("VisaCategory")
    documents = db.relationship("VisaCaseDocument", back_populates="case", cascade="all, delete-orphan",
                                order_by="VisaCaseDocument.id")
    events = db.relationship("VisaCaseEvent", back_populates="case", cascade="all, delete-orphan",
                             order_by="VisaCaseEvent.id.desc()")

    @property
    def is_open(self):
        return self.status not in VisaStatus.CLOSED

    @property
    def status_label(self):
        return VisaStatus.LABELS.get(self.status, self.status)

    @property
    def status_tone(self):
        return VisaStatus.TONES.get(self.status, "neutral")


class VisaCaseDocument(TimestampMixin, db.Model):
    """The student's progress on one document: an official requirement, or one they added themself.
    An uploaded file is never stored here. It stays in the private document store (models.document)."""
    __tablename__ = "visa_case_documents"
    __table_args__ = (db.UniqueConstraint("case_id", "rule_id", name="uq_visa_case_document"),)

    TODO, PREPARED, SUBMITTED, APPROVED = "todo", "prepared", "submitted", "approved"
    STATUSES = {TODO: "Missing", PREPARED: "Prepared", SUBMITTED: "Submitted", APPROVED: "Approved"}
    TONES = {TODO: "warning", PREPARED: "info", SUBMITTED: "info", APPROVED: "success"}

    id = db.Column(db.Integer, primary_key=True)
    case_id = db.Column(db.Integer, db.ForeignKey("visa_cases.id", ondelete="CASCADE"), nullable=False, index=True)
    rule_id = db.Column(db.Integer, db.ForeignKey("visa_document_rules.id", ondelete="SET NULL"), index=True)
    document_id = db.Column(db.Integer, db.ForeignKey("documents.id", ondelete="SET NULL"), index=True)
    document_type = db.Column(db.String(20), nullable=False, default="other")
    title = db.Column(db.String(160), nullable=False)      # kept if the requirement is removed later
    status = db.Column(db.String(10), nullable=False, default=TODO)
    expires_on = db.Column(db.Date)
    notes = db.Column(db.Text)

    case = db.relationship("VisaCase", back_populates="documents")
    rule = db.relationship("VisaDocumentRule")
    document = db.relationship("Document")


class VisaCaseEvent(db.Model):
    """History of one application. Kept here, not in the audit log, because administrators can read the audit log."""
    __tablename__ = "visa_case_events"

    id = db.Column(db.Integer, primary_key=True)
    case_id = db.Column(db.Integer, db.ForeignKey("visa_cases.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = db.Column(db.String(20), nullable=False)        # created, status, date, details, document
    label = db.Column(db.String(200), nullable=False)
    old_value = db.Column(db.String(160))
    new_value = db.Column(db.String(160))
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    case = db.relationship("VisaCase", back_populates="events")


class VisaPracticeAnswer(TimestampMixin, db.Model):
    """A student's private practice answer."""
    __tablename__ = "visa_practice_answers"
    __table_args__ = (db.UniqueConstraint("student_id", "question_id", name="uq_visa_practice_answer"),)

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    question_id = db.Column(db.Integer, db.ForeignKey("visa_questions.id", ondelete="CASCADE"), nullable=False,
                            index=True)
    answer = db.Column(db.Text, nullable=False)


def default_review(day):
    return day + timedelta(days=REVIEW_AFTER_DAYS)
