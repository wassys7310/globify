from flask_wtf import FlaskForm
from wtforms import EmailField, PasswordField, StringField
from wtforms.validators import DataRequired, Email, EqualTo, Length, ValidationError

from app.utils.passwords import MAX_LENGTH, problems

STRIP = [lambda v: v.strip() if isinstance(v, str) else v]


class AccountDetailsForm(FlaskForm):
    full_name = StringField("Full name", filters=STRIP, validators=[DataRequired("Enter your name."), Length(max=120)])
    email = EmailField("Email address", filters=STRIP,
                       validators=[DataRequired("Enter your email."), Email("Enter a valid email address."),
                                   Length(max=255)])
    current_password = PasswordField("Current password (needed to change your email)", validators=[Length(max=MAX_LENGTH)])


class ChangePasswordForm(FlaskForm):
    current_password = PasswordField("Current password", validators=[DataRequired("Enter your current password."),
                                                                     Length(max=MAX_LENGTH)])
    new_password = PasswordField("New password", validators=[DataRequired("Choose a new password."), Length(max=MAX_LENGTH)])
    confirm_password = PasswordField("Confirm new password", validators=[
        DataRequired("Confirm your new password."), EqualTo("new_password", message="Passwords do not match.")])

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._user = user

    def validate_new_password(self, field):
        user = self._user
        problem = problems(field.data, email=user.email if user else None, name=user.full_name if user else None)
        if problem:
            raise ValidationError(problem)
        if user is not None and user.check_password(field.data):
            raise ValidationError("Choose a password different from your current one.")
