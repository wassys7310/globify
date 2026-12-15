"""Arrival & Student Life administration forms. A record is either checked against its official source (it has a "last
verified" date) or students see it as awaiting verification, exactly as in the Visa Center."""
from flask_wtf import FlaskForm
from wtforms import IntegerField, SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, InputRequired, Length, NumberRange, Optional, ValidationError

from app.forms.admin import STRIP
from app.forms.arrival import web_address
from app.forms.visa_admin import SOURCE_SECTION, SourceMixin
from app.models.arrival import GUIDE_TOPICS, PUBLICATION, ArrivalChecklist
from app.models.deadline import DeadlineStatus
from app.forms.arrival import phone_number

NONE_ID = 0


class ArrivalSourceMixin(SourceMixin):
    record_status = SelectField("Publication", choices=list(PUBLICATION.items()), validators=[DataRequired()],
                                default=DeadlineStatus.ACTIVE,
                                description="Outdated hides the text and tells students to use the official page. "
                                            "Unpublished hides the record")

    def validate_official_url(self, field):
        web_address(self, field)

    def validate_record_status(self, field):
        if field.data != DeadlineStatus.INACTIVE and not self.official_url.data:
            raise ValidationError("Add the official source URL, or keep this record unpublished until you have one.")


def _order():
    return IntegerField("Order", default=100, validators=[InputRequired("Enter a number."), NumberRange(min=0, max=9999)],
                        description="Lower numbers come first, e.g. 10, 20, 30")


class ArrivalAirportForm(ArrivalSourceMixin, FlaskForm):
    SECTIONS = (("Airport", ("country_id", "iata_code", "name", "city", "serves")), SOURCE_SECTION)
    country_id = SelectField("Country", coerce=int, validators=[DataRequired("Choose a country.")])
    iata_code = StringField("Airport code", filters=STRIP, validators=[DataRequired(), Length(min=3, max=3)],
                            description="Three letters, e.g. MUC")
    name = StringField("Name", filters=STRIP, validators=[DataRequired(), Length(max=120)])
    city = StringField("City", filters=STRIP, validators=[DataRequired(), Length(max=80)])
    serves = StringField("Also serves", filters=STRIP, validators=[Optional(), Length(max=300)],
                         description="Other university cities, comma-separated. Suggested to students who study there")

    def validate_iata_code(self, field):
        if not (field.data.isascii() and field.data.isalpha()):
            raise ValidationError("Use three letters.")
        field.data = field.data.upper()


class ArrivalGuideForm(ArrivalSourceMixin, FlaskForm):
    SECTIONS = (("Where it applies", ("country_id", "city", "university_id", "airport_id")),
                ("Who it applies to", ("nationality_id", "visa_category_id", "audience")),
                ("Information", ("section", "title", "detail", "phone", "sort_order")), SOURCE_SECTION)
    country_id = SelectField("Destination", coerce=int, validators=[DataRequired("Choose a destination.")])
    city = StringField("City", filters=STRIP, validators=[Optional(), Length(max=80)],
                       description="Empty: the whole country. Only students going to this city see it")
    university_id = SelectField("University", coerce=int, validators=[Optional()])
    airport_id = SelectField("Airport", coerce=int, validators=[Optional()])
    nationality_id = SelectField("Nationality", coerce=int, validators=[Optional()],
                                 description="Choose one when the source is for that nationality only")
    visa_category_id = SelectField("Visa category", coerce=int, validators=[Optional()],
                                   description="Choose one for rules that depend on the visa, such as work limits")
    audience = StringField("Audience as the source states it", filters=STRIP, validators=[Optional(), Length(max=200)],
                           description="e.g. Students from outside the EU")
    section = SelectField("Section", choices={title: [(f"{topic}.{key}", label) for key, label in sections.items()]
                                              for topic, (title, _, sections) in GUIDE_TOPICS.items()},
                          validators=[DataRequired()])
    title = StringField("Title", filters=STRIP, validators=[DataRequired(), Length(max=160)])
    detail = TextAreaField("What the source says", filters=STRIP, validators=[Optional(), Length(max=4000)],
                           description="In your own words. No prices that change often, and nothing the page does not state")
    phone = StringField("Phone number", filters=STRIP, validators=[Optional(), Length(max=40), phone_number],
                        description="Emergency section only. Students see the number and the text above only after you verify "
                                    "this record, so do not put the number into the title")
    sort_order = _order()

    def validate_phone(self, field):
        if field.data and not (self.section.data or "").startswith("emergency."):
            raise ValidationError("Only records of the emergency section have a phone number.")


class ArrivalChecklistItemForm(ArrivalSourceMixin, FlaskForm):
    SECTIONS = (("Task", ("country_id", "checklist", "group", "title", "detail", "day_offset", "link_to", "sort_order")),
                SOURCE_SECTION)
    country_id = SelectField("Destination", coerce=int, validators=[Optional()],
                             description="A task for one destination needs an official source")
    checklist = SelectField("Checklist", choices=list(ArrivalChecklist.LISTS.items()), validators=[DataRequired()],
                            description="'On arrival', 'Local setup' and 'Settling in' also form the first 30 days")
    group = SelectField("Group", choices=[("", "None")] + list(ArrivalChecklist.GROUPS.items()), validators=[Optional()],
                        description="For the list 'Before you travel'")
    title = StringField("Task", filters=STRIP, validators=[DataRequired(), Length(max=160)])
    detail = TextAreaField("Explanation", filters=STRIP, validators=[Optional(), Length(max=1000)])
    day_offset = IntegerField("Suggested day", validators=[
        Optional(), NumberRange(min=-365, max=365, message="Enter a number from -365 to 365.")],
        description="Days after arrival. -14 is two weeks before, 0 the day of arrival. Empty: no date")
    link_to = SelectField("Opens", choices=list(ArrivalChecklist.LINKS.items()), validators=[Optional()])
    sort_order = _order()

    def validate_record_status(self, field):
        if self.country_id.data:                     # general tasks are Globify suggestions and need no source
            super().validate_record_status(field)
        elif field.data == DeadlineStatus.OUTDATED:
            raise ValidationError("A general task has no source that can be outdated. Edit or unpublish it.")

    def validate_group(self, field):
        if self.checklist.data == ArrivalChecklist.BEFORE and not field.data:
            raise ValidationError("Choose a group for this list.")

    def validate_day_offset(self, field):
        if field.data is not None and (field.data < 0) != (self.checklist.data == ArrivalChecklist.BEFORE):
            raise ValidationError("Use a negative number for 'Before you travel' and 0 or more for the other lists.")
