"""Forms used in the expert workspace."""
from flask_wtf import FlaskForm
from wtforms import BooleanField, IntegerField, SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, Length, NumberRange, Optional

from app.forms.workspace import AppointmentMoveForm, TaskForm
from app.models import DocumentStatus

STRIP = [lambda v: v.strip() if isinstance(v, str) else v]


class DocumentReviewForm(FlaskForm):
    status = SelectField("Decision", choices=[(DocumentStatus.VERIFIED, "Verified"),
                                              (DocumentStatus.REJECTED, "Needs changes"),
                                              (DocumentStatus.PENDING, "Back to pending")],
                         validators=[DataRequired()])
    note = TextAreaField("Feedback for the student", filters=STRIP, validators=[Optional(), Length(max=2000)])


class DeclineForm(FlaskForm):
    reason = TextAreaField("Reason", filters=STRIP, validators=[DataRequired("Add a short reason."), Length(max=500)])


class RescheduleForm(AppointmentMoveForm):
    note = TextAreaField("Message to the student", filters=STRIP, validators=[Optional(), Length(max=500)])


class CompleteForm(FlaskForm):
    notes = TextAreaField("Session summary (shared with the student)", filters=STRIP,
                          validators=[Optional(), Length(max=2000)])


class NoteForm(FlaskForm):
    body = TextAreaField("Private note", filters=STRIP,
                         validators=[DataRequired("Write the note first."), Length(max=4000)])


class ExpertTaskForm(TaskForm):
    student_id = IntegerField("Student", validators=[DataRequired("Choose a student.")])


class MessageForm(FlaskForm):
    body = TextAreaField("Message", filters=STRIP, validators=[DataRequired("Write a message first."), Length(max=4000)])


class ExpertProfileForm(FlaskForm):
    title = StringField("Job title", filters=STRIP, validators=[DataRequired("Add your title."), Length(max=120)])
    bio = TextAreaField("Short bio (shown on the public Experts page)", filters=STRIP,
                        validators=[Optional(), Length(max=1500)])
    specializations = StringField("Specialisations", filters=STRIP, validators=[Optional(), Length(max=300)],
                                  description="Comma-separated, e.g. Engineering, Scholarships, SOP review")
    countries = StringField("Countries you advise on", filters=STRIP, validators=[Optional(), Length(max=300)],
                            description="Comma-separated")
    languages = StringField("Languages", filters=STRIP, validators=[Optional(), Length(max=200)])
    years_experience = IntegerField("Years of experience", validators=[Optional(), NumberRange(0, 60)])
    is_available = BooleanField("Accepting new appointment requests")
