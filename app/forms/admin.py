"""Administration forms. Catalogue forms share the verification fields and rules."""
from datetime import date, timedelta

from flask_wtf import FlaskForm
from wtforms import (BooleanField, DateField, DecimalField, EmailField, IntegerField, PasswordField, SelectField,
                     StringField, TextAreaField)
from wtforms.validators import DataRequired, Email, InputRequired, Length, NumberRange, Optional, ValidationError

from app.extensions import db
from app.models import (LINK_CATEGORIES, AdmissionRequirement, CostFigure, Scholarship, ScholarshipBenefit, ScholarshipRequirement, Article, ContactStatus, CountryInfo, DegreeLevel, Program,
                        ProgramInfo,
                        Role, ScholarshipStatus, University, UniversityInfo)
from app.models.requirement import DOCUMENT_CATEGORIES, MAXIMUM_KINDS, OPERATORS, REQUIRED_LEVELS
from app.models.deadline import DEADLINE_KINDS, DeadlineStatus
from app.services.deadlines import time_zones
from app.utils.passwords import problems as password_problems

STRIP = [lambda v: v.strip() if isinstance(v, str) else v]
LEVEL_CHOICES = [(level, level) for level in DegreeLevel.ALL]


def _http_url(form, field):
    if field.data and not field.data.lower().startswith(("https://", "http://")):
        raise ValidationError("Enter a full address starting with https://")


def _csv_levels(form, field):
    allowed = set(DegreeLevel.ALL)
    bad = [p.strip() for p in (field.data or "").split(",") if p.strip() and p.strip() not in allowed]
    if bad:
        raise ValidationError(f"Use only: {', '.join(DegreeLevel.ALL)}.")



def _check_links(text, categories):
    """Validate "Label|https://address[|Category]" lines (shared by the country and university editors)."""
    for line in (text or "").splitlines():
        if not line.strip():
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) not in (2, 3) or not parts[0] or not parts[1].lower().startswith(("https://", "http://")):
            raise ValidationError(f"Check this line: '{line.strip()[:60]}'. Use Label|https://address|Category")
        if len(parts) == 3 and parts[2] not in categories:
            raise ValidationError(f"Unknown category '{parts[2][:30]}'. Use one of: {', '.join(categories)}.")


class VerificationMixin:
    official_url = StringField("Official source URL", filters=STRIP, validators=[Optional(), Length(max=500), _http_url],
                               description="The page this record was checked against.")
    last_verified = DateField("Last verified on", validators=[Optional()],
                              description="The date you checked this record against the official source.")
    is_demo = BooleanField("Demo data (shown with a 'verify with official source' label)", default=True)

    def validate_last_verified(self, field):
        if field.data and field.data > date.today():
            raise ValidationError("The verification date cannot be in the future.")

    def validate_is_demo(self, field):
        if not field.data:  # publishing as real data
            if not self.official_url.data:
                raise ValidationError("Add the official source URL before marking this as verified data.")
            if not self.last_verified.data:
                raise ValidationError("Add the date you verified it before marking this as verified data.")


class CountryForm(VerificationMixin, FlaskForm):
    SECTIONS = (("Basics", ("name", "iso_code", "region", "is_featured")),
                ("Overview", ("description", "languages", "degree_levels", "popular_fields")),
                ("Planning notes", ("currency", "average_cost_info", "application_info", "scholarship_info", "official_links")),
                ("Verification", ("official_url", "last_verified", "is_demo")))
    name = StringField("Country name", filters=STRIP, validators=[DataRequired(), Length(max=80)])
    iso_code = StringField("ISO code", filters=STRIP, validators=[Optional(), Length(min=2, max=2)],
                           description="Two letters, e.g. IT")
    region = StringField("Region", filters=STRIP, validators=[Optional(), Length(max=60)])
    is_featured = BooleanField("Feature on the homepage")
    description = TextAreaField("Overview", filters=STRIP, validators=[Optional(), Length(max=4000)])
    languages = StringField("Languages", filters=STRIP, validators=[Optional(), Length(max=200)])
    degree_levels = StringField("Degree levels", filters=STRIP, validators=[Optional(), Length(max=100), _csv_levels],
                                description="Comma-separated: Bachelor, Master, PhD")
    popular_fields = StringField("Popular fields", filters=STRIP, validators=[Optional(), Length(max=500)],
                                 description="Comma-separated")
    average_cost_info = TextAreaField("Costs", filters=STRIP, validators=[Optional(), Length(max=2000)])
    application_info = TextAreaField("Applying", filters=STRIP, validators=[Optional(), Length(max=2000)])
    scholarship_info = TextAreaField("Scholarships", filters=STRIP, validators=[Optional(), Length(max=2000)])
    official_links = TextAreaField("Official links", filters=STRIP, validators=[Optional(), Length(max=2000)],
                                   description="One per line as: Label|https://address|Category (category optional: "
                                               + ", ".join(LINK_CATEGORIES) + ")")
    currency = StringField("Currency", filters=STRIP, validators=[Optional(), Length(min=3, max=3)],
                           description="Three-letter ISO code, e.g. EUR")

    def validate_currency(self, field):
        if field.data and not field.data.isalpha():
            raise ValidationError("Use a three-letter code such as EUR.")
        field.data = (field.data or "").upper() or None

    def validate_iso_code(self, field):
        if field.data and not field.data.isalpha():
            raise ValidationError("Use two letters.")
        field.data = (field.data or "").upper() or None

    def validate_official_links(self, field):
        _check_links(field.data, LINK_CATEGORIES)


class UniversityForm(VerificationMixin, FlaskForm):
    SECTIONS = (("Basics", ("name", "short_name", "country_id", "city", "website_url", "is_featured")),
                ("Overview", ("description", "study_areas", "degree_levels")),
                ("Admissions", ("tuition_info", "application_requirements", "english_requirement", "deadline_info")),
                ("Intelligence", ("institution_type", "official_links")),
                ("Verification", ("official_url", "last_verified", "is_demo")))
    name = StringField("University name", filters=STRIP, validators=[DataRequired(), Length(max=160)])
    short_name = StringField("Short name", filters=STRIP, validators=[Optional(), Length(max=40)],
                             description="Used for the logo tile, e.g. PoliMi")
    country_id = SelectField("Country", coerce=int, validators=[DataRequired("Choose a country.")])
    city = StringField("City", filters=STRIP, validators=[Optional(), Length(max=80)])
    website_url = StringField("Website", filters=STRIP, validators=[Optional(), Length(max=300), _http_url])
    is_featured = BooleanField("Feature on the homepage")
    description = TextAreaField("Overview", filters=STRIP, validators=[Optional(), Length(max=4000)])
    study_areas = StringField("Study areas", filters=STRIP, validators=[Optional(), Length(max=500)],
                              description="Comma-separated")
    degree_levels = StringField("Degree levels", filters=STRIP, validators=[Optional(), Length(max=100), _csv_levels],
                                description="Comma-separated: Bachelor, Master, PhD")
    tuition_info = TextAreaField("Tuition", filters=STRIP, validators=[Optional(), Length(max=2000)])
    application_requirements = TextAreaField("Application requirements", filters=STRIP,
                                             validators=[Optional(), Length(max=2000)])
    english_requirement = TextAreaField("English requirement", filters=STRIP, validators=[Optional(), Length(max=2000)])
    deadline_info = TextAreaField("Deadlines", filters=STRIP, validators=[Optional(), Length(max=2000)])
    institution_type = SelectField("Institution type", choices=[("", "Not recorded")] + [(t, t) for t in University.INSTITUTION_TYPES],
                                   validators=[Optional()], description="Only if stated by an official source")
    official_links = TextAreaField("Official links", filters=STRIP, validators=[Optional(), Length(max=3000)],
                                   description="One per line as: Label|https://address|Category (category optional: "
                                               + ", ".join(University.LINK_CATEGORIES) + ")")

    def validate_official_links(self, field):
        _check_links(field.data, University.LINK_CATEGORIES)


class ProgramForm(VerificationMixin, FlaskForm):
    SECTIONS = (("Basics", ("name", "university_id", "degree_level", "field", "specialization")),
                ("Details", ("duration_months", "language", "study_mode", "intake", "description")),
                ("Official links", ("official_links",)),
                ("Fees, requirements and deadlines", ("annual_tuition_eur", "tuition_info", "requirements", "deadline_info")),
                ("Verification", ("official_url", "last_verified", "is_demo")))
    name = StringField("Program name", filters=STRIP, validators=[DataRequired(), Length(max=200)])
    university_id = SelectField("University", coerce=int, validators=[DataRequired("Choose a university.")])
    degree_level = SelectField("Degree level", choices=LEVEL_CHOICES, validators=[DataRequired()])
    field = StringField("Field of study", filters=STRIP, validators=[DataRequired(), Length(max=120)])
    duration_months = IntegerField("Duration (months)", validators=[Optional(), NumberRange(1, 96)])
    language = StringField("Language of instruction", filters=STRIP, validators=[Optional(), Length(max=80)])
    intake = StringField("Intake", filters=STRIP, validators=[Optional(), Length(max=80)],
                         description="Comma-separated, e.g. September, February")
    description = TextAreaField("Overview", filters=STRIP, validators=[Optional(), Length(max=4000)])
    annual_tuition_eur = IntegerField("Annual tuition in EUR (verified figure only)",
                                      validators=[Optional(), NumberRange(0, 200000)],
                                      description="Leave empty unless taken from the official page. It is only shown "
                                                  "when the record is verified.")
    tuition_info = TextAreaField("Tuition notes", filters=STRIP, validators=[Optional(), Length(max=2000)])
    requirements = TextAreaField("Entry requirements", filters=STRIP, validators=[Optional(), Length(max=2000)])
    deadline_info = TextAreaField("Deadlines", filters=STRIP, validators=[Optional(), Length(max=2000)])

    def validate_annual_tuition_eur(self, field):
        if field.data is not None and not self.official_url.data:
            raise ValidationError("A tuition figure needs an official source URL.")
    specialization = StringField("Specialization", filters=STRIP, validators=[Optional(), Length(max=160)],
                                 description="Only if the official program page names one")
    study_mode = SelectField("Study mode", choices=[("", "Not recorded")] + [(m, m) for m in Program.STUDY_MODES],
                             validators=[Optional()])
    official_links = TextAreaField("Official links", filters=STRIP, validators=[Optional(), Length(max=3000)],
                                   description="One per line as: Label|https://address|Category (category optional: "
                                               + ", ".join(Program.LINK_CATEGORIES) + "). The Apply button appears "
                                               "only when an 'Application portal' link is recorded.")

    def validate_official_links(self, field):
        _check_links(field.data, Program.LINK_CATEGORIES)


class ScholarshipForm(VerificationMixin, FlaskForm):
    SECTIONS = (("Basics", ("name", "provider", "scholarship_type", "country_id", "university_id", "program_id", "status",
                            "funding_type", "fully_funded")),
                ("Who it's for", ("degree_levels", "fields", "eligible_nationalities")),
                ("Details", ("description", "eligibility", "required_documents", "deadline_info", "intake_info",
                             "duration_info")),
                ("Applying", ("application_url", "application_process")),
                ("Verification", ("official_url", "last_verified", "is_demo")))
    name = StringField("Scholarship name", filters=STRIP, validators=[DataRequired(), Length(max=200)])
    provider = StringField("Provider", filters=STRIP, validators=[Optional(), Length(max=160)])
    country_id = SelectField("Study country", coerce=int, validators=[Optional()],
                             description="Choose 'Multiple countries' for international programs")
    university_id = SelectField("University (optional)", coerce=int, validators=[Optional()])
    status = SelectField("Status", choices=list(ScholarshipStatus.LABELS.items()), validators=[DataRequired()])
    funding_type = StringField("Funding type", filters=STRIP, validators=[Optional(), Length(max=60)])
    degree_levels = StringField("Degree levels", filters=STRIP, validators=[Optional(), Length(max=100), _csv_levels],
                                description="Comma-separated: Bachelor, Master, PhD")
    fields = StringField("Fields", filters=STRIP, validators=[Optional(), Length(max=500)], description="Comma-separated")
    eligible_nationalities = TextAreaField("Eligible nationalities", filters=STRIP, validators=[Optional(), Length(max=2000)])
    description = TextAreaField("Overview", filters=STRIP, validators=[Optional(), Length(max=4000)])
    eligibility = TextAreaField("Eligibility", filters=STRIP, validators=[Optional(), Length(max=2000)])
    required_documents = TextAreaField("Documents usually requested", filters=STRIP,
                                       validators=[Optional(), Length(max=2000)])
    deadline_info = TextAreaField("Deadlines", filters=STRIP, validators=[Optional(), Length(max=2000)])

    def validate_status(self, field):
        if field.data in (ScholarshipStatus.OPEN, ScholarshipStatus.UPCOMING, ScholarshipStatus.CLOSED) \
                and not (self.official_url.data and self.last_verified.data):
            raise ValidationError("Only set Open, Upcoming or Closed after checking the official call. "
                                  "Add the source URL and verification date, or use 'Check official website'.")
    program_id = SelectField("Program (optional)", coerce=int, validators=[Optional()],
                             description="Only for a scholarship tied to one program (its scope becomes program-specific)")

    def validate_program_id(self, field):
        if not field.data:
            return
        program = db.session.get(Program, field.data)
        if program is None:
            raise ValidationError("Choose a program from the list.")
        if self.university_id.data and program.university_id != self.university_id.data:
            raise ValidationError("The program must belong to the selected university.")
        if self.country_id.data and program.university.country_id != self.country_id.data:
            raise ValidationError("The program must be in the selected study country.")
    scholarship_type = SelectField("Scholarship type", choices=[("", "Not recorded")] + list(Scholarship.TYPES.items()),
                                   validators=[Optional()], description="Only if the official source supports it")
    fully_funded = SelectField("Fully funded", choices=[("", "Not stated"), ("yes", "Yes, the official source says so"),
                                                        ("no", "No")], validators=[Optional()],
                               description="Never infer this from partial information")
    application_url = StringField("Official application page", filters=STRIP,
                                  validators=[Optional(), Length(max=500), _http_url],
                                  description="Shows the 'Apply officially' button")
    application_process = TextAreaField("Application process", filters=STRIP, validators=[Optional(), Length(max=4000)],
                                        description="As listed by the provider")
    intake_info = StringField("Intake", filters=STRIP, validators=[Optional(), Length(max=160)])
    duration_info = StringField("Duration of support", filters=STRIP, validators=[Optional(), Length(max=160)])


class ArticleForm(FlaskForm):
    SECTIONS = (("Article", ("title", "category", "summary", "body")), ("Publishing", ("is_published",)))
    title = StringField("Title", filters=STRIP, validators=[DataRequired(), Length(max=200)])
    category = SelectField("Category", choices=[(c, c) for c in Article.CATEGORIES], validators=[DataRequired()])
    summary = TextAreaField("Summary", filters=STRIP, validators=[Optional(), Length(max=300)],
                            description="One or two sentences shown on the guides list and in search results.")
    body = TextAreaField("Body", filters=STRIP, validators=[DataRequired(), Length(max=40000)],
                         description="## Heading · ### Sub-heading · - bullet · 1. numbered · > note · **bold** · "
                                     "[label](https://link). HTML is not allowed.")
    is_published = BooleanField("Published (visible on the public site)")


class FAQForm(FlaskForm):
    SECTIONS = (("Question", ("question", "answer", "category", "sort_order", "is_published")),)
    question = StringField("Question", filters=STRIP, validators=[DataRequired(), Length(max=255)])
    answer = TextAreaField("Answer", filters=STRIP, validators=[DataRequired(), Length(max=4000)])
    category = StringField("Category", filters=STRIP, validators=[Optional(), Length(max=60)],
                           description="FAQs are grouped by category on the public page.")
    sort_order = IntegerField("Order", default=100, validators=[Optional(), NumberRange(0, 100000)],
                              description="Lower numbers appear first.")
    is_published = BooleanField("Published", default=True)


# ---------------------------------------------------------------------------
# People and operations
# ---------------------------------------------------------------------------
ROLE_CHOICES = [(Role.STUDENT, "Student"), (Role.EXPERT, "Expert"), (Role.ADMIN, "Administrator")]


class UserCreateForm(FlaskForm):
    full_name = StringField("Full name", filters=STRIP, validators=[DataRequired(), Length(max=120)])
    email = EmailField("Email", filters=STRIP, validators=[DataRequired(), Email(), Length(max=255)])
    role = SelectField("Role", choices=ROLE_CHOICES, validators=[DataRequired()])
    password = PasswordField("Temporary password", validators=[DataRequired(), Length(min=8, max=128)],
                             description="At least 8 characters with a letter and a number. Share it securely.")

    def validate_password(self, field):
        problem = password_problems(field.data, email=self.email.data, name=self.full_name.data)
        if problem:
            raise ValidationError(problem)


class UserEditForm(FlaskForm):
    full_name = StringField("Full name", filters=STRIP, validators=[DataRequired(), Length(max=120)])
    email = EmailField("Email", filters=STRIP, validators=[DataRequired(), Email(), Length(max=255)])
    is_active_account = BooleanField("Account active (can sign in)")


class PasswordResetForm(FlaskForm):
    password = PasswordField("New temporary password", validators=[DataRequired(), Length(min=8, max=128)])

    def validate_password(self, field):
        problem = password_problems(field.data)
        if problem:
            raise ValidationError(problem)


class BroadcastForm(FlaskForm):
    audience = SelectField("Send to", choices=[("all", "Everyone"), (Role.STUDENT, "All students"),
                                               (Role.EXPERT, "All experts"), (Role.ADMIN, "All administrators")])
    title = StringField("Title", filters=STRIP, validators=[DataRequired(), Length(max=160)])
    body = TextAreaField("Message", filters=STRIP, validators=[Optional(), Length(max=1000)])
    link = StringField("Link inside the app (optional)", filters=STRIP, validators=[Optional(), Length(max=300)],
                       description="A path such as /scholarships/ or /guides/student-visa-basics")

    def validate_link(self, field):
        if field.data and (not field.data.startswith("/") or field.data.startswith("//")):
            raise ValidationError("Use a path inside the app that starts with /")


class ContactStatusForm(FlaskForm):
    status = SelectField("Status", choices=list(ContactStatus.LABELS.items()))




class CountryInfoForm(VerificationMixin, FlaskForm):
    """One structured, separately verified fact about a country (see models.CountryInfo)."""
    SECTIONS = (("Topic", ("country_id", "topic")),
                ("Information", ("summary", "source_label")),
                ("Verification", ("official_url", "last_verified", "is_demo")))
    country_id = SelectField("Country", coerce=int, validators=[DataRequired()])
    topic = SelectField("Topic", choices=list(CountryInfo.TOPICS.items()), validators=[DataRequired()])
    summary = TextAreaField("Information", filters=STRIP, validators=[DataRequired(), Length(max=4000)],
                            description="Only what the official source says. No invented fees, limits or dates.")
    source_label = StringField("Source name", filters=STRIP, validators=[Optional(), Length(max=160)],
                               description="e.g. the ministry or agency that publishes the official source URL")


class UniversityInfoForm(VerificationMixin, FlaskForm):
    """One structured, separately verified fact about a university (see models.UniversityInfo)."""
    SECTIONS = (("Topic", ("university_id", "topic")), ("Information", ("summary", "source_label")),
                ("Verification", ("official_url", "last_verified", "is_demo")))
    university_id = SelectField("University", coerce=int, validators=[DataRequired()])
    topic = SelectField("Topic", choices=list(UniversityInfo.TOPICS.items()), validators=[DataRequired()])
    summary = TextAreaField("Information", filters=STRIP, validators=[DataRequired(), Length(max=4000)],
                            description="Only what the official source says. No rankings, rates or statistics.")
    source_label = StringField("Source name", filters=STRIP, validators=[Optional(), Length(max=160)])


class RequirementFieldsMixin:
    """Fields shared by admission requirements and scholarship criteria (see models.requirement)."""
    REQUIREMENT_FIELDS = ("kind", "optional", "test", "operator", "min_value", "scale", "min_section",
                          "required_level", "document_category", "description", "exemptions")
    # Stored as is_required = not optional, so a form that omits the box records a required requirement.
    optional = BooleanField("Optional or recommended (the source does not list it as required)")
    test = SelectField("Language test", choices=[("", "Not a language test")] + [(t, t) for t in AdmissionRequirement.TESTS],
                       validators=[Optional()])
    operator = SelectField("Comparison", choices=list(OPERATORS.items()), default=">=",
                           description="'At most' is only for age limits and maximum years of work experience")
    min_value = DecimalField("Listed value", places=2, validators=[Optional(), NumberRange(0, 1000)],
                             description="Minimum grade, overall test score, years of experience, or age limit")
    scale = SelectField("Grading scale", choices=[("", "Not a grade")] + [(f"{v:g}", f"out of {v:g}") for v in AdmissionRequirement.SCALES],
                        validators=[Optional()])
    min_section = DecimalField("Minimum in each section", places=1, validators=[Optional(), NumberRange(0, 300)],
                               description="Only if the source lists a minimum per section of the same test")
    required_level = SelectField("Previous degree", choices=[("", "Not a degree requirement")] + list(REQUIRED_LEVELS.items()),
                                 validators=[Optional()])
    document_category = SelectField("Document type", choices=[("", "Not linked to a document type")] + list(DOCUMENT_CATEGORIES),
                                    validators=[Optional()],
                                    description="Lets students see whether they have uploaded this document")
    exemptions = TextAreaField("Not required for", filters=STRIP, validators=[Optional(), Length(max=2000)],
                               description="Only if the source says so: one nationality or country per line")
    source_label = StringField("Source name", filters=STRIP, validators=[Optional(), Length(max=160)],
                               description="e.g. the name of the official admissions page")

    def validate_requirement(self):
        """Rules for what each kind needs. Nothing is accepted that the source did not state as a value."""
        ok, kind, minimum = True, self.kind.data, self.min_value.data

        def error(field, message):
            nonlocal ok
            field.errors.append(message)
            ok = False

        if kind == "gpa":
            if minimum is None or not self.scale.data:
                error(self.min_value, "A minimum grade needs a value and a grading scale.")
            elif float(minimum) > float(self.scale.data):
                error(self.min_value, "The minimum grade cannot be higher than the scale.")
        elif kind == "english":
            if minimum is None or not self.test.data:
                error(self.min_value, "A language requirement needs a test and a minimum score.")
            elif self.min_section.data is not None and float(self.min_section.data) > float(minimum):
                error(self.min_section, "The minimum per section cannot be higher than the overall minimum.")
        elif kind == "work":
            if minimum is None or float(minimum) > 50:
                error(self.min_value, "Enter the minimum years of work experience (0 to 50).")
        elif kind == "age":
            if minimum is None or not 10 <= float(minimum) <= 100:
                error(self.min_value, "Enter the age limit stated by the source (10 to 100).")
        elif kind == "qualification":
            if not self.required_level.data and not self.description.data:
                error(self.required_level, "Choose the previous degree level or describe the requirement.")
        elif kind == "document":
            if not self.document_category.data and not self.description.data:
                error(self.description, "Describe this requirement or choose its document type.")
        elif kind == "research" and minimum is not None:
            if float(minimum) > 50:
                error(self.min_value, "Enter the minimum years of research experience (0 to 50).")
        elif not self.description.data:
            error(self.description, "Describe this requirement." if kind not in ("nationality", "field")
                  else "List the entries, one per line.")
        if self.operator.data == "<=" and kind not in MAXIMUM_KINDS:
            error(self.operator, "'At most' is only used for age limits and maximum years of work experience.")
        if self.min_section.data is not None and kind != "english":
            error(self.min_section, "A minimum per section only applies to a language test.")
        if self.test.data and kind != "english":
            error(self.test, "A language test only applies to a language requirement.")
        if self.scale.data and kind != "gpa":
            error(self.scale, "A grading scale only applies to a minimum grade.")
        if self.required_level.data and kind != "qualification":
            error(self.required_level, "A previous degree only applies to a degree requirement.")
        if self.document_category.data and kind != "document":
            error(self.document_category, "A document type only applies to a document requirement.")
        return ok


class AdmissionRequirementForm(RequirementFieldsMixin, VerificationMixin, FlaskForm):
    """A structured requirement, university-wide or for one program (see models.AdmissionRequirement)."""
    SECTIONS = (("Scope", ("university_id", "program_id")),
                ("Requirement", RequirementFieldsMixin.REQUIREMENT_FIELDS),
                ("Source and verification", ("source_label", "official_url", "last_verified", "is_demo")))
    university_id = SelectField("University", coerce=int, validators=[DataRequired()])
    program_id = SelectField("Program", coerce=int, validators=[Optional()],
                             description="Leave as 'All programs' for a university-wide requirement")
    kind = SelectField("Kind", choices=list(AdmissionRequirement.KINDS.items()), validators=[DataRequired()])
    description = TextAreaField("Details", filters=STRIP, validators=[Optional(), Length(max=500)],
                                description="As the source states it. For nationality or field: one entry per line")

    def validate(self, extra_validators=None):
        ok = super().validate(extra_validators)
        if self.program_id.data:
            program = db.session.get(Program, self.program_id.data)
            if program is None or program.university_id != self.university_id.data:
                self.program_id.errors.append("Choose a program at the selected university.")
                ok = False
        return self.validate_requirement() and ok


class DeadlineFieldsMixin:
    """Fields shared by the three official deadline forms (models.deadline.DeadlineMixin)."""
    kind = SelectField("Type of date", choices=list(DEADLINE_KINDS.items()), default="application")
    title = StringField("Title", filters=STRIP, validators=[Optional(), Length(max=160)],
                        description="Only if the source names the date, e.g. Second call. Empty uses the type.")
    timezone = SelectField("Time zone", choices=[], default="", validators=[Optional()],
                           description="Only when the official source states one")
    record_status = SelectField("Record status", choices=list(DeadlineStatus.LABELS.items()),
                                default=DeadlineStatus.ACTIVE,
                                description="Outdated and inactive records are hidden from students and public pages.")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.timezone.choices = [("", "Not stated by the source")] + [(z, z.replace("_", " ")) for z in time_zones()]

    def validate_deadline(self, field):
        if field.data and not date(2000, 1, 1) <= field.data <= date.today() + timedelta(days=6 * 366):
            raise ValidationError("Check the year: the date must be between 2000 and six years from now.")


class ProgramDeadlineForm(DeadlineFieldsMixin, VerificationMixin, FlaskForm):
    """An application deadline for one program and intake. Shown publicly only once verified."""
    SECTIONS = (("Deadline", ("program_id", "kind", "title", "intake", "deadline", "timezone", "applicant_group",
                              "note", "record_status")),
                ("Verification", ("official_url", "last_verified", "is_demo")))
    program_id = SelectField("Program", coerce=int, validators=[DataRequired()])
    intake = StringField("Intake", filters=STRIP, validators=[DataRequired(), Length(max=40)],
                         description="e.g. September 2027")
    deadline = DateField("Deadline", validators=[DataRequired()])
    applicant_group = StringField("Applicant group", filters=STRIP, validators=[Optional(), Length(max=80)],
                                  description="e.g. Non-EU applicants (leave empty if it applies to everyone)")
    note = StringField("Note", filters=STRIP, validators=[Optional(), Length(max=300)])


class UniversityDeadlineForm(DeadlineFieldsMixin, VerificationMixin, FlaskForm):
    """A date for a whole university. Shown publicly only once verified."""
    SECTIONS = (("Deadline", ("university_id", "kind", "title", "intake", "deadline", "timezone", "applicant_group",
                              "note", "record_status")),
                ("Verification", ("official_url", "last_verified", "is_demo")))
    university_id = SelectField("University", coerce=int, validators=[DataRequired()])
    intake = StringField("Intake", filters=STRIP, validators=[Optional(), Length(max=40)],
                         description="e.g. September 2027")
    deadline = DateField("Deadline", validators=[DataRequired()])
    applicant_group = StringField("Applicant group", filters=STRIP, validators=[Optional(), Length(max=80)],
                                  description="e.g. Non-EU applicants (leave empty if it applies to everyone)")
    note = StringField("Note", filters=STRIP, validators=[Optional(), Length(max=300)])


class ProgramInfoForm(VerificationMixin, FlaskForm):
    """One structured, separately verified fact about a program (see models.ProgramInfo)."""
    SECTIONS = (("Topic", ("program_id", "topic")), ("Information", ("summary", "source_label")),
                ("Verification", ("official_url", "last_verified", "is_demo")))
    program_id = SelectField("Program", coerce=int, validators=[DataRequired()])
    topic = SelectField("Topic", choices=list(ProgramInfo.TOPICS.items()), validators=[DataRequired()])
    summary = TextAreaField("Information", filters=STRIP, validators=[DataRequired(), Length(max=4000)],
                            description="Only what the official source says. No invented modules, costs or outcomes.")
    source_label = StringField("Source name", filters=STRIP, validators=[Optional(), Length(max=160)])


class CostFigureForm(VerificationMixin, FlaskForm):
    """One sourced amount for the Cost & Budget Planner (see models.CostFigure)."""
    SECTIONS = (("Applies to", ("country_id", "university_id", "program_id")),
                ("Amount", ("category", "amount", "currency", "period", "accommodation", "degree_level",
                            "applicant_group", "note")),
                ("Source and verification", ("source_label", "official_url", "last_verified", "is_demo")))
    country_id = SelectField("Country", coerce=int, validators=[Optional()],
                             description="Choose exactly one: a country, a university or a program")
    university_id = SelectField("University", coerce=int, validators=[Optional()])
    program_id = SelectField("Program", coerce=int, validators=[Optional()])
    category = SelectField("Cost", choices=list(CostFigure.CATEGORIES.items()), validators=[DataRequired()])
    amount = DecimalField("Amount", validators=[InputRequired("Enter the amount."),
                                                NumberRange(min=0, max=1_000_000_000)],
                          description="Exactly as the source states it. For a range, enter the higher amount and "
                                      "explain it in the note")
    currency = StringField("Currency", filters=STRIP, validators=[DataRequired(), Length(min=3, max=3)],
                           description="Three-letter code used by the source, e.g. EUR")
    period = SelectField("Period", choices=list(CostFigure.PERIODS.items()), validators=[DataRequired()])
    accommodation = SelectField("Type of housing", choices=[("", "Any or not stated")]
                                + list(CostFigure.ACCOMMODATION.items()), validators=[Optional()],
                                description="Only for accommodation costs")
    degree_level = SelectField("Degree level", choices=[("", "Every level")] + LEVEL_CHOICES, validators=[Optional()],
                               description="Only for tuition fees")
    applicant_group = StringField("Applicant group", filters=STRIP, validators=[Optional(), Length(max=80)],
                                  description="Enter fees for international applicants, e.g. Non-EU applicants")
    note = StringField("Note", filters=STRIP, validators=[Optional(), Length(max=300)])
    source_label = StringField("Source name", filters=STRIP, validators=[Optional(), Length(max=160)])

    ONE_OFF = ("visa", "travel", "setup")

    def validate_currency(self, field):
        if not (field.data.isascii() and field.data.isalpha()):
            raise ValidationError("Use a three-letter code such as EUR.")
        field.data = field.data.upper()

    def validate_period(self, field):
        if (field.data == "once") != (self.category.data in self.ONE_OFF):
            raise ValidationError("Visa, travel and setting-up costs are one-off; every other cost has a period.")
        if field.data == "total" and not (self.category.data == "tuition" and self.program_id.data):
            raise ValidationError("'For the whole program' is only for a program's tuition.")

    def validate(self, extra_validators=None):
        ok = super().validate(extra_validators)
        if sum(bool(f.data) for f in (self.country_id, self.university_id, self.program_id)) != 1:
            self.country_id.errors = list(self.country_id.errors) + [
                "Choose exactly one country, university or program."]
            ok = False
        return ok


class ScholarshipBenefitForm(VerificationMixin, FlaskForm):
    """What a scholarship covers for one item. "Up to X" is Partly covered, never Covered."""
    SECTIONS = (("Coverage", ("scholarship_id", "item", "status", "detail")),
                ("Verification", ("official_url", "last_verified", "is_demo")))
    scholarship_id = SelectField("Scholarship", coerce=int, validators=[DataRequired()])
    item = SelectField("Item", choices=list(ScholarshipBenefit.ITEMS.items()), validators=[DataRequired()])
    status = SelectField("Coverage", choices=list(ScholarshipBenefit.STATUSES.items()), validators=[DataRequired()])
    detail = StringField("Details as listed", filters=STRIP, validators=[Optional(), Length(max=200)],
                         description="Exactly as the source states it, e.g. 'up to €X per year'")

    def validate_detail(self, field):
        if self.status.data == ScholarshipBenefit.COVERED and field.data and "up to" in field.data.lower():
            raise ValidationError("'Up to' an amount is partial coverage: choose 'Partly covered'.")


class ScholarshipDeadlineForm(DeadlineFieldsMixin, VerificationMixin, FlaskForm):
    """A dated scholarship deadline. Shown publicly only once verified."""
    SECTIONS = (("Deadline", ("scholarship_id", "kind", "title", "round_label", "intake", "deadline", "timezone",
                              "applicant_group", "note", "record_status")),
                ("Verification", ("official_url", "last_verified", "is_demo")))
    scholarship_id = SelectField("Scholarship", coerce=int, validators=[DataRequired()])
    round_label = StringField("Round", filters=STRIP, validators=[DataRequired(), Length(max=60)],
                              description="e.g. 2027/28 call")
    intake = StringField("Intake", filters=STRIP, validators=[Optional(), Length(max=60)])
    deadline = DateField("Deadline", validators=[DataRequired()])
    applicant_group = StringField("Applicant group", filters=STRIP, validators=[Optional(), Length(max=80)])
    note = StringField("Note", filters=STRIP, validators=[Optional(), Length(max=300)])


class ScholarshipRequirementForm(RequirementFieldsMixin, VerificationMixin, FlaskForm):
    """A listed eligibility criterion (see models.ScholarshipRequirement)."""
    SECTIONS = (("Criterion", ("scholarship_id",) + RequirementFieldsMixin.REQUIREMENT_FIELDS),
                ("Source and verification", ("source_label", "official_url", "last_verified", "is_demo")))
    scholarship_id = SelectField("Scholarship", coerce=int, validators=[DataRequired()])
    kind = SelectField("Kind", choices=list(ScholarshipRequirement.KINDS.items()), validators=[DataRequired()])
    description = TextAreaField("Details", filters=STRIP, validators=[Optional(), Length(max=4000)],
                                description="For nationality or field: one eligible entry per line")

    def validate(self, extra_validators=None):
        ok = super().validate(extra_validators)
        return self.validate_requirement() and ok
