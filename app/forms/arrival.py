"""Arrival & Student Life forms for students. The choices of some select fields are set by the routes."""
import re
from datetime import timedelta
from urllib.parse import urlsplit

from flask_wtf import FlaskForm
from wtforms import (DateField, DecimalField, SelectField, SelectMultipleField, StringField, TextAreaField, TimeField,
                     URLField)
from wtforms.validators import DataRequired, Length, NumberRange, Optional, ValidationError

from app.forms.visa import STRIP, optional_id, within
from app.models import ArrivalChecklist, ArrivalContact, ArrivalFlight, ArrivalStay

PHONE = re.compile(r"\+?[0-9][0-9 ()/.\-]{1,38}")
NEAR = within(timedelta(days=3 * 365), "Check the year of this date.")
LATER = within(timedelta(days=8 * 365), "Check the year of this date.")


def web_address(_form, field):
    """Only plain web addresses. "https://bank.example@other.example" looks like one site and opens another."""
    if not field.data:
        return
    try:
        parts = urlsplit(field.data)
        host = parts.hostname
    except ValueError:
        host = None
    if not host or parts.scheme.lower() not in ("http", "https") or "@" in parts.netloc or re.search(r"\s", field.data):
        raise ValidationError("Enter a full web address starting with https://")


def phone_number(_form, field):
    if field.data and not PHONE.fullmatch(field.data):
        raise ValidationError("Use digits, spaces and + ( ) - / only, e.g. +49 30 123456.")


def _refuse(field, message):
    field.errors = [*field.errors, message]
    return False


class StartForm(FlaskForm):
    country = SelectField("Destination country", coerce=optional_id, validators=[DataRequired("Choose a destination.")])
    arrival_date = DateField("Expected arrival date", validators=[Optional(), NEAR])


class PlanForm(FlaskForm):
    university = SelectField("University", coerce=optional_id, validators=[Optional()])
    city = StringField("City", filters=STRIP, validators=[Optional(), Length(max=80)])
    airport = SelectField("Arrival airport", coerce=optional_id, validators=[Optional()])
    arrival_date = DateField("Expected arrival date", validators=[Optional(), NEAR])
    arrival_time = TimeField("Arrival time", validators=[Optional()])
    notes = TextAreaField("Private notes", filters=STRIP, validators=[Optional(), Length(max=4000)])

    def validate_arrival_time(self, field):
        if field.data and not self.arrival_date.data:
            raise ValidationError("Add the date that goes with this time.")


class FlightForm(FlaskForm):
    FIELDS = ("status", "airline", "flight_number", "from_airport", "to_airport", "departs_on", "departs_at", "arrives_on",
              "arrives_at", "baggage", "url", "notes")

    status = SelectField("Status", choices=list(ArrivalFlight.STATUSES.items()), validators=[DataRequired()])
    airline = StringField("Airline", filters=STRIP, validators=[Optional(), Length(max=80)])
    flight_number = StringField("Flight number", filters=STRIP, validators=[Optional(), Length(max=10)])
    from_airport = StringField("Departure airport", filters=STRIP,
                               validators=[DataRequired("Enter the departure airport."), Length(max=120)])
    to_airport = StringField("Arrival airport", filters=STRIP,
                             validators=[DataRequired("Enter the arrival airport."), Length(max=120)])
    departs_on = DateField("Departure date", validators=[Optional(), NEAR])
    departs_at = TimeField("Departure time", validators=[Optional()])
    arrives_on = DateField("Arrival date", validators=[Optional(), NEAR])
    arrives_at = TimeField("Arrival time", validators=[Optional()])
    baggage = StringField("Baggage allowance", filters=STRIP, validators=[Optional(), Length(max=200)])
    url = URLField("Airline website", filters=STRIP, validators=[Optional(), Length(max=500), web_address])
    notes = TextAreaField("Notes", filters=STRIP, validators=[Optional(), Length(max=2000)])

    def validate_flight_number(self, field):
        if field.data and not re.fullmatch(r"[A-Za-z0-9 ]+", field.data):
            raise ValidationError("Use letters and digits, e.g. AB 123.")
        field.data = (field.data or "").upper()

    def validate(self, extra_validators=None):
        ok = super().validate(extra_validators)
        for day, hour in ((self.departs_on, self.departs_at), (self.arrives_on, self.arrives_at)):
            if hour.data and not day.data and not day.errors:
                ok = _refuse(day, "Add the date that goes with this time.")
        if self.departs_on.data and self.arrives_on.data:
            # Crossing the date line can make a flight land on the day before it left.
            days = (self.arrives_on.data - self.departs_on.data).days
            if not -1 <= days <= 3:
                ok = _refuse(self.arrives_on, "Check the arrival date. Add each flight of your journey on its own.")
        return ok

    def values(self):
        # A time is compared with None: midnight is a real arrival time.
        return {name: None if self[name].data in (None, "") else self[name].data for name in self.FIELDS}


class StayForm(FlaskForm):
    FIELDS = ("kind", "status", "name", "address", "url", "cost", "currency", "period", "deposit", "distance_km",
              "transport", "move_in", "move_out", "notes")
    AMOUNT = [Optional(), NumberRange(min=0, max=10_000_000, message="Enter an amount of 0 or more.")]

    kind = SelectField("Type", choices=list(ArrivalStay.KINDS.items()), validators=[DataRequired()])
    status = SelectField("Status", choices=list(ArrivalStay.STATUSES.items()), validators=[DataRequired()])
    name = StringField("Name", filters=STRIP, validators=[DataRequired("Give this option a name."), Length(max=160)])
    address = StringField("Address or area", filters=STRIP, validators=[Optional(), Length(max=200)])
    url = URLField("Link to the offer", filters=STRIP, validators=[Optional(), Length(max=500), web_address])
    cost = DecimalField("Cost", places=2, validators=AMOUNT)
    currency = StringField("Currency", filters=STRIP, validators=[Optional(), Length(max=3)])
    period = SelectField("Cost is", choices=[("", "Choose")] + list(ArrivalStay.PERIODS.items()), validators=[Optional()])
    deposit = DecimalField("Deposit", places=2, validators=AMOUNT)
    distance_km = DecimalField("Distance from university (km)", places=1, validators=[
        Optional(), NumberRange(min=0, max=1000, message="Enter a distance from 0 to 1,000 km.")])
    transport = StringField("Way to the university", filters=STRIP, validators=[Optional(), Length(max=200)])
    move_in = DateField("Move in", validators=[Optional(), NEAR])
    move_out = DateField("Move out", validators=[Optional(), LATER])
    checks = SelectMultipleField("What you checked", choices=list(ArrivalStay.CHECKS.items()), validators=[Optional()])
    notes = TextAreaField("Notes", filters=STRIP, validators=[Optional(), Length(max=4000)])

    def validate_currency(self, field):
        if field.data and not (field.data.isascii() and field.data.isalpha() and len(field.data) == 3):
            raise ValidationError("Use a three-letter code such as EUR.")
        field.data = (field.data or "").upper()

    def validate(self, extra_validators=None):
        ok = super().validate(extra_validators)
        if self.move_in.data and self.move_out.data and self.move_out.data < self.move_in.data:
            ok = _refuse(self.move_out, "Moving out cannot be before moving in.")
        if (self.cost.data is not None or self.deposit.data is not None) and not self.currency.data:
            ok = _refuse(self.currency, "Add the currency.")
        if self.cost.data is not None and not self.period.data:
            ok = _refuse(self.period, "Say what the cost covers.")
        return ok

    def values(self):
        data = {name: None if self[name].data == "" else self[name].data for name in self.FIELDS}
        if data["cost"] is None:
            data["period"] = None
            if data["deposit"] is None:
                data["currency"] = None
        data["checks"] = ",".join(key for key in ArrivalStay.CHECKS if key in (self.checks.data or [])) or None
        return data


class TaskForm(FlaskForm):
    """Notes, the student's own date, or another period of the first 30 days (checked by the service)."""
    due_date = DateField("Due date", validators=[Optional(), NEAR])
    period = StringField("Period", validators=[Optional(), Length(max=10)])
    notes = TextAreaField("Notes", filters=STRIP, validators=[Optional(), Length(max=2000)])


class NewTaskForm(TaskForm):
    title = StringField("Task", filters=STRIP, validators=[DataRequired("Describe the task."), Length(max=160)])
    checklist = SelectField("Checklist", choices=list(ArrivalChecklist.LISTS.items()), validators=[DataRequired()])
    group = SelectField("Group", choices=list(ArrivalChecklist.GROUPS.items()), default="personal",
                        validators=[Optional()])


class LinkForm(FlaskForm):
    title = StringField("Name", filters=STRIP, validators=[DataRequired("Name this link."), Length(max=160)])
    url = URLField("Web address", filters=STRIP,
                   validators=[DataRequired("Enter the web address."), Length(max=500), web_address])
    notes = StringField("Note", filters=STRIP, validators=[Optional(), Length(max=500)])


class ContactForm(FlaskForm):
    name = StringField("Name", filters=STRIP, validators=[DataRequired("Enter a name."), Length(max=120)])
    kind = SelectField("Who is it?", choices=list(ArrivalContact.KINDS.items()), validators=[DataRequired()])
    phone = StringField("Phone", filters=STRIP, validators=[Optional(), Length(max=40), phone_number])
    email = StringField("Email", filters=STRIP, validators=[Optional(), Length(max=160)])
    notes = StringField("Note", filters=STRIP, validators=[Optional(), Length(max=500)])

    def validate_email(self, field):
        if field.data and not re.fullmatch(r"[^@\s<>\"]+@[^@\s<>\"]+\.[^@\s<>\"]+", field.data):
            raise ValidationError("Enter a valid email address.")

    def validate(self, extra_validators=None):
        ok = super().validate(extra_validators)
        if ok and not (self.phone.data or self.email.data or self.notes.data):
            return _refuse(self.phone, "Add a phone number, an email address or a note.")
        return ok
