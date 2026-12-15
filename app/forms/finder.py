"""Study Abroad Finder wizard. Choices are filled from the catalogue at request time; validation
rules for grades and English scores are the same ones the profile wizard uses."""
from datetime import date

from flask_wtf import FlaskForm
from wtforms import BooleanField, DecimalField, IntegerField, RadioField, SelectField, StringField
from wtforms.validators import Length, NumberRange, Optional, ValidationError

from app.forms.profile import ENGLISH_TESTS, GPA_SCALES, MultiCheckboxField, _SCORE_LESS
from app.services.calculator import CURRENCIES
from app.services.catalog import DURATIONS
from app.services.finder import MAX_BUDGET, MAX_TUITION, YEARS_AHEAD
from app.utils.choices import EDUCATION_LEVELS

STRIP = [lambda v: v.strip() if isinstance(v, str) else v]


class FinderForm(FlaskForm):
    # Step 1-3: what and where (these become the shareable search)
    field = MultiCheckboxField("Fields of study", choices=[])
    level = RadioField("Degree", choices=[], default="", validators=[Optional()])
    country = MultiCheckboxField("Countries", choices=[])
    # Step 4-5: personal information (kept for this browser session only, never put in the URL)
    current_education = SelectField("Current or most recent education", choices=EDUCATION_LEVELS, validators=[Optional()])
    field_of_study = StringField("Field of your previous degree", filters=STRIP, validators=[Optional(), Length(max=120)])
    gpa = DecimalField("Grade point average", places=2, validators=[Optional(), NumberRange(0, 100)])
    gpa_scale = SelectField("Grading scale", choices=GPA_SCALES, validators=[Optional()])
    work_experience_years = DecimalField("Years of work experience", places=1,
                                         validators=[Optional(), NumberRange(0, 50, "Enter a number from 0 to 50.")])
    english_test = SelectField("English test", choices=ENGLISH_TESTS, validators=[Optional()])
    english_score = StringField("Overall score", filters=STRIP, validators=[Optional(), Length(max=20)])
    # Step 6: budget (planning preferences)
    max_tuition = IntegerField("Maximum annual tuition (EUR)",
                               validators=[Optional(), NumberRange(0, MAX_TUITION, "Enter an amount from 0 to 200,000.")])
    listed_tuition = BooleanField("Only show programs whose verified tuition is within this limit")
    budget = IntegerField("Total yearly budget (tuition and living costs)",
                          validators=[Optional(), NumberRange(0, MAX_BUDGET, "Enter a positive amount.")])
    living = IntegerField("Yearly living-cost budget",
                          validators=[Optional(), NumberRange(0, MAX_BUDGET, "Enter a positive amount.")])
    currency = SelectField("Currency", choices=[(c, c) for c in CURRENCIES], default="EUR")
    # Step 7: timing
    intake = MultiCheckboxField("Intake months", choices=[])
    year = SelectField("Target year", choices=[], validators=[Optional()])
    # Step 8: preferences
    language = MultiCheckboxField("Language of instruction", choices=[])
    duration = SelectField("Maximum program length", choices=[("", "Any length")] + list(DURATIONS.items()),
                           validators=[Optional()])
    scholarships = BooleanField("Show potential scholarship opportunities", default=True)

    def fill_choices(self, opts):
        self.field.choices = [(f, f) for f in opts["fields"]]
        self.level.choices = [("", "Not sure yet")] + [(lv, lv) for lv in opts["levels"]]
        self.country.choices = [(c.slug, c.name) for c in opts["countries"]]
        self.intake.choices = [(m, m) for m in opts["intakes"]]
        self.language.choices = [(lang, lang) for lang in opts["languages"]]
        this_year = date.today().year
        self.year.choices = [("", "Flexible")] + [(str(y), str(y)) for y in range(this_year, this_year + YEARS_AHEAD + 1)]
        return self

    def validate_gpa(self, field):
        if field.data is None:
            return
        if not self.gpa_scale.data:
            raise ValidationError("Choose the grading scale for your GPA.")
        if float(field.data) > float(self.gpa_scale.data):
            raise ValidationError("Your GPA cannot be higher than the grading scale.")

    def validate_english_score(self, field):
        if field.data and self.english_test.data in _SCORE_LESS:
            raise ValidationError("Leave the score empty for this option.")
        if field.data and not self.english_test.data:
            raise ValidationError("Choose which test the score is from.")

    def validate_budget(self, field):
        # Only compared when everything is in EUR: nothing is converted between currencies.
        if field.data is None or self.currency.data != "EUR":
            return
        if self.max_tuition.data is not None and self.max_tuition.data > field.data:
            raise ValidationError("Your total budget is lower than your maximum tuition.")
        if self.living.data is not None and self.living.data > field.data:
            raise ValidationError("Your total budget is lower than your living-cost budget.")

    # ---- mapping ----
    def criteria_args(self):
        """The shareable part of the search (no grades or scores)."""
        args = {"field": self.field.data or [], "level": self.level.data or None, "country": self.country.data or [],
                "language": self.language.data or [], "intake": self.intake.data or [],
                "duration": self.duration.data or None, "max_tuition": self.max_tuition.data,
                "listed_tuition": "1" if (self.listed_tuition.data and self.max_tuition.data is not None) else None,
                "budget": self.budget.data, "living": self.living.data,
                "currency": self.currency.data if (self.budget.data is not None or self.living.data is not None) else None,
                "year": self.year.data or None, "scholarships": None if self.scholarships.data else "0"}
        return {k: v for k, v in args.items() if v not in (None, "", [])}

    def personal(self):
        """Personal answers for this browser session. Empty answers are stored as None so they override
        the profile for this search without ever clearing the saved profile."""
        return {
            "current_education": self.current_education.data or None,
            "field_of_study": self.field_of_study.data or None,
            "gpa": float(self.gpa.data) if self.gpa.data is not None else None,
            "gpa_scale": float(self.gpa_scale.data) if self.gpa_scale.data else None,
            "work_experience_years": float(self.work_experience_years.data)
            if self.work_experience_years.data is not None else None,
            "english_test": self.english_test.data or None,
            "english_score": (self.english_score.data or None) if self.english_test.data not in _SCORE_LESS else None,
        }
