"""Visa Center administration forms. Unlike the catalogue forms there is no demo data here: a record is either checked
against its official source (it has a "last verified" date) or it is shown as awaiting verification."""
from datetime import date

from flask_wtf import FlaskForm
from wtforms import BooleanField, DateField, DecimalField, IntegerField, SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, InputRequired, Length, NumberRange, Optional, ValidationError

from app.forms.admin import LEVEL_CHOICES, STRIP, _csv_levels, _http_url
from app.models.deadline import DeadlineStatus
from app.models.visa import DOCUMENT_TYPE_LABELS, VisaFinancialRule, VisaQuestion, VisaRoute, VisaRule

SOURCE_SECTION = ("Source and verification", ("source_label", "official_url", "last_verified", "next_review",
                                              "record_status", "admin_notes"))
SCOPE = ("category_id", "nationality_id", "study_level")


class SourceMixin:
    source_label = StringField("Source name", filters=STRIP, validators=[Optional(), Length(max=160)],
                               description="The authority, e.g. German Missions in India. Use government, embassy or "
                                           "consulate pages")
    official_url = StringField("Official source URL", filters=STRIP, validators=[Optional(), Length(max=500), _http_url],
                               description="The exact page that states this")
    last_verified = DateField("Last verified on", validators=[Optional()],
                              description="The day you compared this record with the official page. Leave empty if you "
                                          "have not: students then see 'Awaiting verification'")
    next_review = DateField("Next review", validators=[Optional()],
                            description="Empty: six months after the verification date")
    record_status = SelectField("Record status", choices=list(DeadlineStatus.LABELS.items()), validators=[DataRequired()],
                                default=DeadlineStatus.ACTIVE,
                                description="Outdated hides the text and tells students to use the official page. "
                                            "Inactive hides the record")
    admin_notes = TextAreaField("Administrator notes", filters=STRIP, validators=[Optional(), Length(max=2000)],
                                description="Never shown to students")

    def validate_last_verified(self, field):
        if field.data and field.data > date.today():
            raise ValidationError("The verification date cannot be in the future.")
        if field.data and not self.official_url.data:
            raise ValidationError("Add the official source URL before entering a verification date.")

    def validate_next_review(self, field):
        if field.data and self.last_verified.data and field.data <= self.last_verified.data:
            raise ValidationError("The next review must be after the verification date.")

    def validate_record_status(self, field):
        if field.data != DeadlineStatus.INACTIVE and not self.official_url.data:
            raise ValidationError("Add the official source URL, or keep this record inactive until you have one.")


class ScopeMixin:
    category_id = SelectField("Visa category", coerce=int, validators=[DataRequired("Choose a visa category.")])
    nationality_id = SelectField("Applies to", coerce=int, validators=[Optional()],
                                 description="Choose a nationality when the source is for applicants from that country. "
                                             "Choose 'All applicants' only when the source says so")
    study_level = SelectField("Study level", choices=[("", "Every level")] + LEVEL_CHOICES, validators=[Optional()])
    sort_order = IntegerField("Order", default=100, validators=[InputRequired("Enter a number."),
                                                                NumberRange(min=0, max=9999)],
                              description="Lower numbers come first, e.g. 10, 20, 30")


class CurrencyMixin:
    def validate_currency(self, field):
        if field.data and not (field.data.isascii() and field.data.isalpha() and len(field.data) == 3):
            raise ValidationError("Use a three-letter code such as EUR.")
        field.data = (field.data or "").upper()


class VisaNationalityForm(FlaskForm):
    SECTIONS = (("Nationality", ("iso_code", "country_name", "demonym", "aliases", "is_active")),)
    iso_code = StringField("ISO code", filters=STRIP, validators=[DataRequired(), Length(min=2, max=2)],
                           description="Two letters, e.g. NP")
    country_name = StringField("Country", filters=STRIP, validators=[DataRequired(), Length(max=80)])
    demonym = StringField("Nationality", filters=STRIP, validators=[DataRequired(), Length(max=80)],
                          description="e.g. Nepalese")
    aliases = StringField("Also written as", filters=STRIP, validators=[Optional(), Length(max=200)],
                          description="Comma-separated, e.g. Nepali. Used to recognise what students write in their profile")
    is_active = BooleanField("Students can choose this nationality", default=True)

    def validate_iso_code(self, field):
        if not (field.data.isascii() and field.data.isalpha()):
            raise ValidationError("Use two letters.")
        field.data = field.data.upper()


class VisaCategoryForm(SourceMixin, FlaskForm):
    SECTIONS = (("Category", ("country_id", "name", "study_levels", "description")), SOURCE_SECTION)
    country_id = SelectField("Destination", coerce=int, validators=[DataRequired("Choose a destination.")],
                             description="Not in the list? Add the country in the catalogue first")
    name = StringField("Visa or permit name", filters=STRIP, validators=[DataRequired(), Length(max=120)],
                       description="As the authority calls it")
    study_levels = StringField("Study levels", filters=STRIP, validators=[Optional(), Length(max=120), _csv_levels],
                               description="Comma-separated. Empty: not limited by level")
    description = TextAreaField("What it is for", filters=STRIP, validators=[Optional(), Length(max=4000)])


class VisaRouteForm(SourceMixin, FlaskForm):
    SECTIONS = (("Nationality and destination", ("category_id", "nationality_id", "visa_needed", "summary")),
                SOURCE_SECTION)
    category_id = SelectField("Destination and visa category", coerce=int,
                              validators=[DataRequired("Choose a visa category.")])
    nationality_id = SelectField("Nationality", coerce=int, validators=[DataRequired("Choose a nationality.")])
    visa_needed = SelectField("Do these nationals need this visa?", choices=list(VisaRoute.NEEDS.items()),
                              default=VisaRoute.UNCLEAR, validators=[DataRequired()])
    summary = TextAreaField("Summary", filters=STRIP, validators=[Optional(), Length(max=4000)],
                            description="What the source says for this nationality")


class VisaRuleForm(CurrencyMixin, ScopeMixin, SourceMixin, FlaskForm):
    SECTIONS = (("Applies to", SCOPE), ("Information", ("section", "title", "detail", "amount", "currency", "sort_order")),
                SOURCE_SECTION)
    section = SelectField("Section", choices=list(VisaRule.SECTIONS.items()), validators=[DataRequired()])
    title = StringField("Title", filters=STRIP, validators=[DataRequired(), Length(max=160)])
    detail = TextAreaField("Details", filters=STRIP, validators=[Optional(), Length(max=6000)],
                           description="Only what the source states, in plain words")
    amount = DecimalField("Fee amount", validators=[Optional(), NumberRange(min=0, max=1_000_000_000)],
                          description="Only for visa fees")
    currency = StringField("Currency", filters=STRIP, validators=[Optional()], description="e.g. EUR")

    def validate_amount(self, field):
        if field.data is not None and self.section.data != "fee":
            raise ValidationError("An amount is only for the 'Visa fees' section.")
        if field.data is not None and not self.currency.data:
            raise ValidationError("Enter the currency of this amount.")


class VisaDocumentRuleForm(ScopeMixin, SourceMixin, FlaskForm):
    SECTIONS = (("Applies to", SCOPE),
                ("Document", ("document_type", "title", "detail", "is_required", "condition", "sort_order")),
                SOURCE_SECTION)
    document_type = SelectField("Type", choices=list(DOCUMENT_TYPE_LABELS.items()), validators=[DataRequired()])
    title = StringField("Title", filters=STRIP, validators=[DataRequired(), Length(max=160)])
    detail = TextAreaField("Details", filters=STRIP, validators=[Optional(), Length(max=4000)],
                           description="Copies, format, age of the document and so on, as the source states")
    is_required = BooleanField("Required by the source", default=True)
    condition = StringField("Only when", filters=STRIP, validators=[Optional(), Length(max=200)],
                            description="Leave empty if everybody needs it. Conditional documents are not counted as missing")


class VisaFinancialRuleForm(CurrencyMixin, ScopeMixin, SourceMixin, FlaskForm):
    SECTIONS = (("Applies to", SCOPE),
                ("Official minimum", ("minimum_amount", "currency", "period", "amount_note")),
                ("Rules", ("accepted_evidence", "tuition_rule", "scholarship_rule", "sort_order")), SOURCE_SECTION)
    minimum_amount = DecimalField("Official minimum amount", validators=[Optional(), NumberRange(min=0, max=1_000_000_000)],
                                  description="Only the minimum the authority states, never an estimate of living costs. "
                                              "Empty: the 'minimum funds' figure of the Cost & Budget Planner is used")
    currency = StringField("Currency", filters=STRIP, validators=[Optional()], description="e.g. EUR")
    period = SelectField("Period", choices=[("", "Not set")] + list(VisaFinancialRule.PERIODS.items()),
                         validators=[Optional()])
    amount_note = StringField("Note about the amount", filters=STRIP, validators=[Optional(), Length(max=300)])
    accepted_evidence = TextAreaField("Accepted evidence", filters=STRIP, validators=[Optional(), Length(max=3000)],
                                      description="One type per line, as the source lists them")
    tuition_rule = TextAreaField("Tuition fees", filters=STRIP, validators=[Optional(), Length(max=2000)],
                                 description="What the source says about showing money for tuition")
    scholarship_rule = TextAreaField("Scholarships", filters=STRIP, validators=[Optional(), Length(max=2000)],
                                     description="What the source says about scholarships as proof")

    def validate_minimum_amount(self, field):
        if field.data is not None and not (self.currency.data and self.period.data):
            raise ValidationError("Enter the currency and the period of this amount.")


class VisaQuestionForm(FlaskForm):
    SECTIONS = (("Question", ("country_id", "topic", "question", "guidance", "sort_order", "is_published")),)
    country_id = SelectField("Destination", coerce=int, validators=[Optional()],
                             description="Choose a country only if the question is special to it")
    topic = SelectField("Topic", choices=list(VisaQuestion.TOPICS.items()), validators=[DataRequired()])
    question = StringField("Question", filters=STRIP, validators=[DataRequired(), Length(max=300)])
    guidance = TextAreaField("Guidance", filters=STRIP, validators=[Optional(), Length(max=3000)],
                             description="Help students answer truthfully and clearly. Never suggest what to claim, and "
                                         "never promise an approval")
    sort_order = IntegerField("Order", default=100, validators=[InputRequired("Enter a number."),
                                                                NumberRange(min=0, max=9999)])
    is_published = BooleanField("Published", default=True)
