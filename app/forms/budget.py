"""Scholarship funding a student records for the budget planner."""
from datetime import date

from flask_wtf import FlaskForm
from wtforms import DateField, FloatField, IntegerField, SelectField, StringField
from wtforms.validators import InputRequired, Length, NumberRange, Optional, ValidationError

from app.extensions import db
from app.models import Country, Scholarship, ScholarshipAward, University
from app.services.budget import MAX_DURATION, currencies, max_amount

STRIP = [lambda v: v.strip() if isinstance(v, str) else v]
AMOUNTS = ("tuition_amount", "grant_amount", "stipend_monthly")


class AwardForm(FlaskForm):
    scholarship_id = SelectField("Scholarship", coerce=int, validators=[InputRequired()])
    title = StringField("Name, if it is not in the list", filters=STRIP, validators=[Optional(), Length(max=200)])
    country_id = SelectField("Valid in (only if it is not in the list)", coerce=int, validators=[Optional()])
    university_id = SelectField("Valid at (only if it is not in the list)", coerce=int, validators=[Optional()])
    status = SelectField("Status", choices=list(ScholarshipAward.STATUSES.items()))
    awarded_on = DateField("Date of the award letter", validators=[Optional()])
    currency = SelectField("Currency of the amounts")
    tuition_percent = FloatField("Tuition waiver (%)", validators=[
        Optional(), NumberRange(min=0, max=100, message="Enter a percentage between 0 and 100.")])
    tuition_amount = FloatField("Fixed tuition reduction per year", validators=[Optional()])
    grant_amount = FloatField("Fixed grant", validators=[Optional()])
    grant_period = SelectField("The grant is paid", choices=list(ScholarshipAward.GRANT_PERIODS.items()))
    stipend_monthly = FloatField("Living stipend per month", validators=[Optional()])
    covers_months = IntegerField("Months covered", validators=[
        Optional(), NumberRange(min=1, max=MAX_DURATION, message=f"Enter between 1 and {MAX_DURATION} months.")])

    def set_choices(self):
        self.scholarship_id.choices = [(0, "Not in the list")] + [
            (i, name) for i, name in db.session.query(Scholarship.id, Scholarship.name).order_by(Scholarship.name)]
        self.country_id.choices = [(0, "Any country")] + [
            (i, name) for i, name in db.session.query(Country.id, Country.name).order_by(Country.name)]
        self.university_id.choices = [(0, "Any university")] + [
            (i, f"{name} ({country})") for i, name, country in
            db.session.query(University.id, University.name, Country.name).join(Country).order_by(University.name)]
        self.currency.choices = [(c, c) for c in currencies()]
        return self

    def validate_awarded_on(self, field):
        if field.data and field.data > date.today():
            raise ValidationError("The award date cannot be in the future.")

    def validate(self, extra_validators=None):
        ok = super().validate(extra_validators)

        def error(field, message):
            nonlocal ok
            field.errors = list(field.errors) + [message]
            ok = False

        if not self.scholarship_id.data and not self.title.data:
            error(self.title, "Choose a scholarship from the list or enter its name.")
        if self.status.data == ScholarshipAward.AWARDED:
            if not self.awarded_on.data and not self.awarded_on.errors:
                error(self.awarded_on, "Add the date of your award letter. Only confirmed awards are counted.")
            if not self.errors and not (self.tuition_percent.data or any(self[n].data for n in AMOUNTS)):
                error(self.tuition_percent, "Enter at least one amount or percentage from your award letter.")
        limit = max_amount(self.currency.data)
        for name in AMOUNTS:
            value = self[name].data
            if value is not None and not 0 <= value <= limit:       # also rejects "nan"
                error(self[name], f"Enter an amount between 0 and {limit:,}.")
        return ok

    def load(self, award):
        """Optional links are stored as NULL but selected as 0."""
        for name in ("scholarship_id", "country_id", "university_id"):
            self[name].data = getattr(award, name) or 0

    def apply_to(self, award):
        scholarship = db.session.get(Scholarship, self.scholarship_id.data) if self.scholarship_id.data else None
        award.scholarship_id = scholarship.id if scholarship else None
        if scholarship is not None:          # the catalogue decides where a listed scholarship can be used
            award.title = scholarship.name
            award.program_id, award.university_id = scholarship.program_id, scholarship.university_id
            award.country_id = scholarship.country_id
        else:
            award.title = self.title.data
            award.program_id, award.university_id = None, self.university_id.data or None
            award.country_id = None if award.university_id else self.country_id.data or None
        award.status = self.status.data
        award.awarded_on = self.awarded_on.data if award.is_awarded else None
        award.currency = self.currency.data
        award.tuition_percent = self.tuition_percent.data or None
        for name in AMOUNTS:
            setattr(award, name, round(self[name].data, 2) if self[name].data else None)
        award.grant_period = self.grant_period.data if award.grant_amount else None
        award.covers_months = self.covers_months.data
        return award
