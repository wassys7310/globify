"""Forms for documents, tasks and appointments."""
from datetime import date, timedelta

from flask_wtf import FlaskForm
from flask_wtf.file import FileField
from wtforms import DateField, HiddenField, IntegerField, SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, Length, Optional, ValidationError

from app.models import Appointment, Document, TaskPriority, TaskStatus
from app.services.appointments import DURATIONS, time_slots

STRIP = [lambda v: v.strip() if isinstance(v, str) else v]


class DocumentUploadForm(FlaskForm):
    title = StringField("Document name", filters=STRIP,
                        validators=[DataRequired("Give the document a name."), Length(max=160)])
    category = SelectField("Category", choices=[("", "Choose a category")] + list(Document.CATEGORIES),
                           validators=[DataRequired("Choose a category.")])
    application_id = SelectField("Related application (optional)", coerce=str, choices=[], validators=[Optional()])
    file = FileField("File")


class DocumentRenameForm(FlaskForm):
    title = StringField("Document name", filters=STRIP,
                        validators=[DataRequired("Give the document a name."), Length(max=160)])


class DocumentReplaceForm(FlaskForm):
    file = FileField("New version")


def _within_two_years(form, field):
    if field.data and not (date.today() - timedelta(days=365) <= field.data <= date.today() + timedelta(days=730)):
        raise ValidationError("Choose a date within the next two years.")


class TaskForm(FlaskForm):
    title = StringField("Task", filters=STRIP, validators=[DataRequired("Describe the task."), Length(max=160)])
    description = TextAreaField("Details", filters=STRIP, validators=[Optional(), Length(max=2000)])
    due_date = DateField("Due date", validators=[Optional(), _within_two_years])
    priority = SelectField("Priority", choices=list(TaskPriority.LABELS.items()), default=TaskPriority.MEDIUM)
    application_id = SelectField("Related application", coerce=str, choices=[], validators=[Optional()])


class TaskStatusForm(FlaskForm):
    status = SelectField("Status", choices=list(TaskStatus.LABELS.items()))


def _slot_choices():
    return [("", "Choose a time")] + [(s, s) for s in time_slots()]


class _WhenMixin:
    day = DateField("Date", validators=[DataRequired("Choose a date.")])
    time = SelectField("Start time", choices=_slot_choices(), validators=[DataRequired("Choose a start time.")])
    duration = SelectField("Length", choices=[(str(d), f"{d} minutes") for d in DURATIONS], default="30")
    timezone = HiddenField(default="UTC")


class AppointmentRequestForm(_WhenMixin, FlaskForm):
    expert_id = IntegerField("Expert", validators=[DataRequired("Choose an expert.")])
    consultation_type = SelectField("Consultation type", choices=[("", "Choose a type")] + [(t, t) for t in Appointment.TYPES],
                                    validators=[DataRequired("Choose a consultation type.")])
    notes = TextAreaField("What would you like to discuss?", filters=STRIP, validators=[Optional(), Length(max=1500)])


class AppointmentMoveForm(_WhenMixin, FlaskForm):
    pass


class AppointmentCancelForm(FlaskForm):
    reason = TextAreaField("Reason (optional)", filters=STRIP, validators=[Optional(), Length(max=500)])
