from flask_wtf import FlaskForm
from wtforms import EmailField, SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, Email, Length, Optional

from app.models import ContactMessage


class ContactForm(FlaskForm):
    name = StringField("Full name", validators=[DataRequired("Enter your name."), Length(max=120)])
    email = EmailField("Email address", validators=[DataRequired("Enter your email address."),
                                                    Email("Enter a valid email address."), Length(max=255)])
    topic = SelectField("Topic", choices=[("", "Choose a topic")] + [(t, t) for t in ContactMessage.TOPICS],
                        validators=[DataRequired("Choose a topic.")])
    subject = StringField("Subject", validators=[DataRequired("Enter a subject."), Length(max=160)])
    message = TextAreaField("Message", validators=[
        DataRequired("Enter a message."),
        Length(min=20, max=3000, message="Messages must be between 20 and 3,000 characters."),
    ])
    # Honeypot: hidden from people, often filled in by bots. The route silently drops filled-in submissions.
    website = StringField("Leave this field empty", validators=[Optional()])
