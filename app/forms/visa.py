"""Visa Center forms for students. The choices of select fields are set by the routes."""
from datetime import timedelta

from flask_wtf import FlaskForm
from wtforms import DateField, SelectField, StringField, TextAreaField, TimeField
from wtforms.validators import DataRequired, Length, Optional, ValidationError

from app.models import DegreeLevel, VisaCaseDocument, VisaStatus
from app.models.visa import DOCUMENT_TYPE_LABELS
from app.services.deadlines import local_today

STRIP = [lambda v: v.strip() if isinstance(v, str) else v]
CASE_RANGE = timedelta(days=5 * 365)
EXPIRY_RANGE = timedelta(days=20 * 365)
LEVELS = [("", "Any level")] + [(level, level) for level in DegreeLevel.ALL]


def optional_id(value):
    """'' and None are no choice; anything that is not a number is refused as an invalid choice."""
    return int(value) if value not in (None, "") else None


def within(span, message):
    def check(_form, field):
        if field.data and abs(field.data - local_today()) > span:
            raise ValidationError(message)
    return check


NEAR = within(CASE_RANGE, "Check the year of this date.")
EXPIRY = within(EXPIRY_RANGE, "Check the year of this date.")


class StartForm(FlaskForm):
    country = SelectField("Destination country", coerce=optional_id, validators=[DataRequired("Choose a destination.")])
    nationality = SelectField("Your nationality", coerce=optional_id,
                              validators=[DataRequired("Choose your nationality.")])
    level = SelectField("Study level", choices=LEVELS, validators=[Optional()])
    category = SelectField("Visa category", coerce=optional_id, validators=[Optional()])


class SelectionForm(FlaskForm):
    nationality = SelectField("Nationality", coerce=optional_id, validators=[DataRequired("Choose your nationality.")])
    category = SelectField("Visa category", coerce=optional_id, validators=[Optional()])
    level = SelectField("Study level", choices=LEVELS, validators=[Optional()])


class TrackerForm(FlaskForm):
    status = SelectField("Status", choices=list(VisaStatus.LABELS.items()), validators=[DataRequired()])
    target_date = DateField("Target submission date", validators=[Optional(), NEAR])
    documents_due = DateField("Document submission deadline", validators=[Optional(), NEAR])
    appointment_date = DateField("Appointment date", validators=[Optional(), NEAR])
    appointment_time = TimeField("Appointment time", validators=[Optional()])
    appointment_place = StringField("Appointment place", filters=STRIP, validators=[Optional(), Length(max=160)])
    submitted_on = DateField("Submitted on", validators=[Optional(), NEAR])
    decided_on = DateField("Decision received on", validators=[Optional(), NEAR])
    arrival_deadline = DateField("University arrival deadline", validators=[Optional(), NEAR])
    notes = TextAreaField("Private notes", filters=STRIP, validators=[Optional(), Length(max=4000)])

    FIELDS = ("status", "target_date", "documents_due", "appointment_date", "appointment_time", "appointment_place",
              "submitted_on", "decided_on", "arrival_deadline", "notes")

    def validate(self, extra_validators=None):
        ok = super().validate(extra_validators)

        def refuse(field, message):
            nonlocal ok
            if not field.errors:
                field.errors = [message]
            ok = False

        today = local_today()
        if self.status.data == VisaStatus.APPOINTMENT_BOOKED and not self.appointment_date.data:
            refuse(self.appointment_date, "Add the date of the appointment you booked.")
        if not self.appointment_date.data and self.appointment_time.data:
            refuse(self.appointment_date, "Add the date that goes with this time.")
        for field in (self.submitted_on, self.decided_on):
            if field.data and field.data > today:
                refuse(field, "This date cannot be in the future.")
        if self.submitted_on.data and self.decided_on.data and self.decided_on.data < self.submitted_on.data:
            refuse(self.decided_on, "The decision cannot be earlier than the submission.")
        return ok

    def values(self):
        return {name: self[name].data for name in self.FIELDS}


class DocumentForm(FlaskForm):
    """One checklist line. A field that was not sent is left as it is (see routes.student_visa)."""
    status = SelectField("Status", choices=list(VisaCaseDocument.STATUSES.items()), validators=[DataRequired()])
    expires_on = DateField("Expiry date", validators=[Optional(), EXPIRY])
    document_id = SelectField("File from your documents", coerce=optional_id, validators=[Optional()])
    notes = TextAreaField("Notes", filters=STRIP, validators=[Optional(), Length(max=2000)])


class PersonalDocumentForm(FlaskForm):
    title = StringField("Document name", filters=STRIP,
                        validators=[DataRequired("Name the document."), Length(max=160)])
    document_type = SelectField("Type", choices=list(DOCUMENT_TYPE_LABELS.items()), default="other")
    expires_on = DateField("Expiry date", validators=[Optional(), EXPIRY])


class AnswerForm(FlaskForm):
    answer = TextAreaField("Your practice answer", filters=STRIP, validators=[Optional(), Length(max=5000)])
