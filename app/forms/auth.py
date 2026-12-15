from datetime import date

from flask_wtf import FlaskForm
from wtforms import BooleanField, EmailField, IntegerField, PasswordField, RadioField, SelectField, StringField
from wtforms.validators import (DataRequired, Email, EqualTo, Length, NumberRange, Optional, Regexp,
                                ValidationError)

from app.models import User
from app.utils.choices import EDUCATION_LEVELS
from app.utils.passwords import problems as password_problems

PASSWORD_MIN = 8


# Sign-in options shown on the login page. The choice only names the context the person expects;
# permissions always come from the role stored on the account (see auth.login).
LOGIN_CONTEXTS = {
    "student": ("Student", "Plan your study abroad journey"),
    "expert": ("Expert", "Guide and support students"),
    "admin": ("Admin", "Manage the Globify platform"),
}


class LoginForm(FlaskForm):
    # No server-side default: a request without a role (scripts, older clients) is checked exactly as before.
    # The page pre-selects "Student", so people signing in always send an explicit choice.
    role = RadioField("Sign in as", choices=[(k, v[0]) for k, v in LOGIN_CONTEXTS.items()],
                      validate_choice=False, validators=[Optional()])
    email = EmailField("Email", validators=[DataRequired(), Email(), Length(max=255)])
    password = PasswordField("Password", validators=[DataRequired(), Length(max=128)])
    remember = BooleanField("Keep me signed in")

    def validate_role(self, field):
        if field.data and field.data not in LOGIN_CONTEXTS:
            raise ValidationError("Choose Student, Expert or Admin.")


class RegistrationForm(FlaskForm):
    full_name = StringField("Full name", validators=[DataRequired(), Length(min=2, max=120)])
    email = EmailField("Email", validators=[DataRequired(), Email(), Length(max=255)])
    password = PasswordField("Password", validators=[DataRequired(), Length(min=PASSWORD_MIN, max=128)])
    confirm_password = PasswordField(
        "Confirm password",
        validators=[DataRequired(), EqualTo("password", message="Passwords do not match.")],
    )
    country = StringField("Country of residence", validators=[DataRequired(), Length(max=80)])
    phone = StringField(
        "Phone", validators=[Optional(), Length(max=30),
                             Regexp(r"^\+?[0-9 ()-]{6,25}$", message="Enter a valid phone number.")],
    )
    current_education = SelectField("Current education", choices=EDUCATION_LEVELS, validators=[DataRequired()])
    field_of_study = StringField("Field of study", validators=[DataRequired(), Length(max=120)])
    graduation_year = IntegerField(
        "Graduation year",
        validators=[DataRequired(), NumberRange(min=1970, max=date.today().year + 8,
                                                message="Enter a valid graduation year.")],
    )
    accept_terms = BooleanField(
        "I understand Globify provides guidance and information, not admission guarantees.",
        validators=[DataRequired(message="Please confirm to continue.")],
    )

    def validate_email(self, field):
        if User.query.filter_by(email=User.normalize_email(field.data)).first():
            raise ValidationError("An account with this email already exists. Try signing in.")

    def validate_password(self, field):
        problem = password_problems(field.data, email=self.email.data, name=self.full_name.data)
        if problem:
            raise ValidationError(problem)
