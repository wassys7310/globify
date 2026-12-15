"""Deadline Center forms: personal reminders and reminder intervals."""
from datetime import date, timedelta

from flask_wtf import FlaskForm
from wtforms import BooleanField, DateField, SelectField, SelectMultipleField, StringField, TextAreaField
from wtforms.validators import DataRequired, Length, Optional, ValidationError

from app.models.task import TASK_CATEGORIES
from app.services.reminders import INTERVALS

STRIP = [lambda v: v.strip() if isinstance(v, str) else v]
MAX_AHEAD = timedelta(days=3 * 365)


class IntervalsMixin:
    days = SelectMultipleField("Remind me", coerce=int, choices=list(INTERVALS.items()), validators=[Optional()])


class ReminderForm(IntervalsMixin, FlaskForm):
    title = StringField("What do you need to remember?", filters=STRIP,
                        validators=[DataRequired("Describe the reminder."), Length(max=160)])
    due_date = DateField("Date", validators=[DataRequired("Choose a date.")])
    category = SelectField("Type", choices=list(TASK_CATEGORIES.items()), default="personal")
    related = SelectField("Related to", choices=[], default="", validators=[Optional()])
    description = TextAreaField("Notes", filters=STRIP, validators=[Optional(), Length(max=2000)])
    own_days = BooleanField("Use different reminder times for this one")

    def __init__(self, *args, original_date=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._original_date = original_date

    def validate_due_date(self, field):
        if field.data == self._original_date:       # editing something else on an old reminder is fine
            return
        if field.data < date.today() - timedelta(days=1):
            raise ValidationError("Choose today or a later date.")
        if field.data > date.today() + MAX_AHEAD:
            raise ValidationError("Choose a date within the next three years.")


class IntervalsForm(IntervalsMixin, FlaskForm):
    """The student's default reminder times. Nothing ticked means no deadline reminders."""
