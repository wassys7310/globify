from datetime import date, timedelta

from flask_wtf import FlaskForm
from wtforms import DateField, IntegerField, SelectField, TextAreaField
from wtforms.validators import DataRequired, Length, Optional, ValidationError

from app.models import ApplicationStatus

MAX_FUTURE = timedelta(days=3 * 365)


def _not_far_future(form, field):
    if field.data and field.data > date.today() + MAX_FUTURE:
        raise ValidationError("Choose a date within the next three years.")


class ApplicationCreateForm(FlaskForm):
    program_id = IntegerField("Program", validators=[DataRequired("Choose a program.")])
    personal_deadline = DateField("Your target date (optional)", validators=[Optional(), _not_far_future])
    notes = TextAreaField("Notes", validators=[Optional(), Length(max=2000)])


class ApplicationEditForm(FlaskForm):
    status = SelectField("Status", choices=ApplicationStatus.CHOICES, validators=[DataRequired()])
    personal_deadline = DateField("Your target date", validators=[Optional(), _not_far_future])
    submitted_on = DateField("Submitted on", validators=[Optional()])
    decided_on = DateField("Decision received on", validators=[Optional()])
    notes = TextAreaField("Notes", validators=[Optional(), Length(max=4000)])

    def validate_submitted_on(self, field):
        if field.data and field.data > date.today():
            raise ValidationError("The submission date cannot be in the future.")

    def validate_decided_on(self, field):
        if not field.data:
            return
        if field.data > date.today():
            raise ValidationError("The decision date cannot be in the future.")
        if self.submitted_on.data and field.data < self.submitted_on.data:
            raise ValidationError("The decision date cannot be before the submission date.")
