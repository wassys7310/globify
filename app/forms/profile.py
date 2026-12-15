"""The nine profile wizard steps. Each form maps 1:1 to StudentProfile columns (plus the user's name in step 1)."""
import re
from datetime import date

from flask_wtf import FlaskForm
from wtforms import (DateField, DecimalField, IntegerField, SelectField, SelectMultipleField, StringField,
                     TextAreaField, widgets)
from wtforms.validators import DataRequired, Length, NumberRange, Optional, Regexp, ValidationError

from app.utils.choices import EDUCATION_LEVELS

PHONE_PATTERN = r"^\+?[0-9 ()\-]{6,20}$"


class MultiCheckboxField(SelectMultipleField):
    widget = widgets.ListWidget(prefix_label=False)
    option_widget = widgets.CheckboxInput()

    def pre_validate(self, form):
        # Choices are validated against the offered options.
        values = dict(self.choices or [])
        for value in self.data or []:
            if value not in values:
                raise ValidationError(f"'{value}' is not a valid option.")


def _blank_to_none(value):
    return value.strip() or None if isinstance(value, str) else value


STRIP = [lambda v: v.strip() if isinstance(v, str) else v]


class PersonalForm(FlaskForm):
    full_name = StringField("Full name", filters=STRIP, validators=[DataRequired("Enter your full name."), Length(max=120)])
    phone = StringField("Phone number", filters=STRIP, validators=[
        Optional(), Regexp(PHONE_PATTERN, message="Use digits, spaces and an optional leading +."), Length(max=30)])
    country = StringField("Country of residence", filters=STRIP, validators=[Optional(), Length(max=80)])
    nationality = StringField("Nationality", filters=STRIP, validators=[Optional(), Length(max=80)])
    city = StringField("City", filters=STRIP, validators=[Optional(), Length(max=80)])
    date_of_birth = DateField("Date of birth", validators=[Optional()])

    def validate_date_of_birth(self, field):
        if field.data and not (date(1940, 1, 1) <= field.data <= date.today()):
            raise ValidationError("Enter a valid date of birth.")


class EducationForm(FlaskForm):
    current_education = SelectField("Current education", choices=EDUCATION_LEVELS, validators=[Optional()])
    institution = StringField("School or university", filters=STRIP, validators=[Optional(), Length(max=160)])
    field_of_study = StringField("Field of study", filters=STRIP, validators=[Optional(), Length(max=120)])
    graduation_year = IntegerField("Graduation year (actual or expected)", validators=[
        Optional(), NumberRange(1970, date.today().year + 8, "Enter a year between 1970 and %(max)s.")])


GPA_SCALES = [("", "Select a scale"), ("4", "Out of 4"), ("5", "Out of 5"), ("10", "Out of 10"),
              ("20", "Out of 20"), ("30", "Out of 30"), ("100", "Out of 100 (percentage)")]


class AcademicForm(FlaskForm):
    gpa = DecimalField("Grade point average", places=2, validators=[Optional(), NumberRange(0, 100)])
    gpa_scale = SelectField("Grading scale", choices=GPA_SCALES, validators=[Optional()])
    academic_notes = TextAreaField("Academic highlights", filters=STRIP, validators=[Optional(), Length(max=2000)])

    def validate_gpa(self, field):
        if field.data is None:
            return
        if not self.gpa_scale.data:
            raise ValidationError("Choose the grading scale for your GPA.")
        if float(field.data) > float(self.gpa_scale.data):
            raise ValidationError("Your GPA cannot be higher than the grading scale.")


ENGLISH_TESTS = [("", "Select a test"), ("IELTS", "IELTS Academic"), ("TOEFL", "TOEFL iBT"),
                 ("PTE", "PTE Academic"), ("Cambridge", "Cambridge C1 Advanced / C2 Proficiency"),
                 ("Duolingo", "Duolingo English Test"), ("Native / English-taught degree", "Native speaker or English-taught degree"),
                 ("Planned", "Not taken yet - planning to"), ("Other", "Other")]
_SCORE_LESS = {"Native / English-taught degree", "Planned"}


class EnglishForm(FlaskForm):
    english_test = SelectField("English test", choices=ENGLISH_TESTS, validators=[Optional()])
    english_score = StringField("Overall score", filters=STRIP, validators=[Optional(), Length(max=20)])
    english_section_min = DecimalField("Lowest section score (optional)", places=1,
                                       validators=[Optional(), NumberRange(0, 300, "Enter the score as shown on your report.")])
    english_test_date = DateField("Test date (taken or planned)", validators=[Optional()])

    def validate_english_score(self, field):
        test = self.english_test.data
        if field.data and test in _SCORE_LESS:
            raise ValidationError("Leave the score empty for this option.")
        if field.data and not re.fullmatch(r"[0-9A-Za-z .+/-]{1,20}", field.data):
            raise ValidationError("Enter the score as shown on your report.")

    def validate_english_section_min(self, field):
        # Only meaningful next to an overall score on the same test; never converted between tests.
        if field.data is not None and (self.english_test.data in _SCORE_LESS or not self.english_test.data
                                       or not self.english_score.data):
            raise ValidationError("Add the test and its overall score first, or leave this empty.")


class WorkForm(FlaskForm):
    work_experience_years = DecimalField("Years of relevant work experience", places=1,
                                         validators=[Optional(), NumberRange(0, 50, "Enter a number from 0 to 50.")])
    work_experience_summary = TextAreaField("Summary", filters=STRIP, validators=[Optional(), Length(max=2000)])


CURRENCIES = [("EUR", "EUR"), ("GBP", "GBP"), ("USD", "USD"), ("CAD", "CAD"), ("AUD", "AUD"),
              ("SEK", "SEK"), ("CHF", "CHF"), ("INR", "INR")]


class BudgetForm(FlaskForm):
    budget_currency = SelectField("Currency", choices=CURRENCIES, default="EUR")
    budget_annual = IntegerField("Yearly budget for tuition and living costs", validators=[
        Optional(), NumberRange(0, 10_000_000, "Enter a positive amount.")])


class CountriesForm(FlaskForm):
    preferred_countries = MultiCheckboxField("Countries you are considering", choices=[])


DEGREES = [("", "Select a degree level"), ("Bachelor", "Bachelor"), ("Master", "Master"), ("PhD", "PhD")]
INTAKES = [("", "No preference"), ("September / autumn", "September / autumn"),
           ("January / February / spring", "January / February / spring"), ("Flexible", "Flexible")]


class ProgramsForm(FlaskForm):
    preferred_degree = SelectField("Degree level", choices=DEGREES, validators=[Optional()])
    preferred_fields = MultiCheckboxField("Fields you are interested in", choices=[])
    preferred_intake = SelectField("Preferred intake", choices=INTAKES, validators=[Optional()])


class GoalsForm(FlaskForm):
    career_goals = TextAreaField("Career goals", filters=STRIP, validators=[Optional(), Length(max=3000)])


# step number -> (form class, heading, short description)
WIZARD_STEPS = {
    1: (PersonalForm, "Personal information", "How we and your expert can reach you."),
    2: (EducationForm, "Education", "Your current or most recent studies."),
    3: (AcademicForm, "Academic performance", "Grades help match you to realistic programs."),
    4: (EnglishForm, "English language test", "Most programs taught in English ask for a test score."),
    5: (WorkForm, "Work experience", "Enter 0 if you have none. That is a complete answer."),
    6: (BudgetForm, "Budget", "Your own yearly budget. We only use it to compare against verified costs."),
    7: (CountriesForm, "Preferred countries", "Choose the destinations you are considering."),
    8: (ProgramsForm, "Preferred programs", "The level, fields and intake you are aiming for."),
    9: (GoalsForm, "Career goals", "What you hope to do after your studies."),
}
TOTAL_STEPS = len(WIZARD_STEPS)
