"""Cost & Budget Planner records: sourced cost figures, exchange rates, a student's scholarship awards and plans."""
from app.extensions import db
from .base import TimestampMixin, VerifiableMixin, utcnow

MONEY = db.Numeric(14, 2, asdecimal=False)


class CostFigure(VerifiableMixin, TimestampMixin, db.Model):
    """One numeric cost stated by an official source, for exactly one country, university or program.

    The free-text CountryInfo / UniversityInfo / ProgramInfo entries stay the place for explanations; this table
    holds only amounts the planner can calculate with. Demo figures are never used in a calculation, and figures
    that have not been verified are always labelled as such."""
    __tablename__ = "cost_figures"
    __table_args__ = (
        db.CheckConstraint(
            "(CASE WHEN country_id IS NULL THEN 0 ELSE 1 END"
            " + CASE WHEN university_id IS NULL THEN 0 ELSE 1 END"
            " + CASE WHEN program_id IS NULL THEN 0 ELSE 1 END) = 1",
            name="ck_cost_figure_single_scope"),
        db.CheckConstraint("amount >= 0", name="ck_cost_figure_amount"),
    )

    # Keys match services.calculator.COST_FIELDS, plus two combined living-cost figures.
    CATEGORIES = {
        "tuition": "Tuition fees", "rent": "Accommodation", "food": "Food and groceries",
        "transport": "Local transport", "utilities": "Phone, internet and utilities",
        "personal": "Personal and leisure", "insurance": "Health insurance",
        "materials": "Books and study materials", "visa": "Visa and permit fees",
        "travel": "Travel to the destination", "setup": "Deposit and setting up",
        "living_total": "Living costs (one combined figure)",
        "proof_of_funds": "Minimum funds for a student visa or permit",
    }
    COMBINED = ("living_total", "proof_of_funds")      # in order of preference
    PERIODS = {"month": "per month", "semester": "per semester", "year": "per year", "once": "one-off",
               "total": "for the whole program"}
    ACCOMMODATION = {"university": "University housing", "shared": "Shared flat or room",
                     "private": "Private studio or flat", "homestay": "Homestay"}

    id = db.Column(db.Integer, primary_key=True)
    country_id = db.Column(db.Integer, db.ForeignKey("countries.id", ondelete="CASCADE"), index=True)
    university_id = db.Column(db.Integer, db.ForeignKey("universities.id", ondelete="CASCADE"), index=True)
    program_id = db.Column(db.Integer, db.ForeignKey("programs.id", ondelete="CASCADE"), index=True)
    category = db.Column(db.String(20), nullable=False)
    amount = db.Column(MONEY, nullable=False)
    currency = db.Column(db.String(3), nullable=False)
    period = db.Column(db.String(10), nullable=False)
    accommodation = db.Column(db.String(20))        # only for "rent": which kind of housing the figure is for
    degree_level = db.Column(db.String(20))         # only for "tuition": empty = every level
    applicant_group = db.Column(db.String(80))      # e.g. "Non-EU applicants", as the source states it
    note = db.Column(db.String(300))
    source_label = db.Column(db.String(160))

    country = db.relationship("Country")
    university = db.relationship("University")
    program = db.relationship("Program")

    @property
    def scope_name(self):
        target = self.program or self.university or self.country
        return target.name if target else "?"

    @property
    def category_label(self):
        return self.CATEGORIES.get(self.category, self.category)

    @property
    def period_label(self):
        return self.PERIODS.get(self.period, self.period)

    @property
    def accommodation_label(self):
        return self.ACCOMMODATION.get(self.accommodation)

    @property
    def status_label(self):
        return f"Verified {self.last_verified:%d %b %Y}" if self.is_verified else "Not yet verified"

    @property
    def name(self):
        return f"{self.scope_name}: {self.category_label}"


class ExchangeRate(db.Model):
    """Units of `currency` for 1 EUR on `rate_date`, as published by `source`."""
    __tablename__ = "exchange_rates"
    __table_args__ = (db.UniqueConstraint("currency", "rate_date", name="uq_exchange_rate_day"),
                      db.CheckConstraint("rate > 0", name="ck_exchange_rate_positive"))

    id = db.Column(db.Integer, primary_key=True)
    currency = db.Column(db.String(3), nullable=False)
    rate = db.Column(db.Float, nullable=False)
    rate_date = db.Column(db.Date, nullable=False, index=True)
    source = db.Column(db.String(80), nullable=False)
    fetched_at = db.Column(db.DateTime, default=utcnow, nullable=False)


class ScholarshipAward(TimestampMixin, db.Model):
    """Scholarship funding in a student's own records. Only AWARDED entries ever reduce a budget."""
    __tablename__ = "scholarship_awards"

    APPLIED, AWARDED = "applied", "awarded"
    STATUSES = {APPLIED: "Applied, no decision yet", AWARDED: "Awarded (I have the award letter)"}
    GRANT_PERIODS = {"year": "per year", "once": "one-off"}

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    scholarship_id = db.Column(db.Integer, db.ForeignKey("scholarships.id", ondelete="SET NULL"), index=True)
    title = db.Column(db.String(200), nullable=False)    # kept even if the catalogue entry is removed
    # Where the award can be used. Copied from the catalogue entry, or chosen by the student. All empty: anywhere.
    country_id = db.Column(db.Integer, db.ForeignKey("countries.id", ondelete="CASCADE"))
    university_id = db.Column(db.Integer, db.ForeignKey("universities.id", ondelete="CASCADE"))
    program_id = db.Column(db.Integer, db.ForeignKey("programs.id", ondelete="CASCADE"))
    status = db.Column(db.String(20), nullable=False, default=APPLIED)
    awarded_on = db.Column(db.Date)
    currency = db.Column(db.String(3), nullable=False, default="EUR")
    tuition_percent = db.Column(db.Float)                # 100 = full waiver
    tuition_amount = db.Column(MONEY)                    # fixed reduction per year
    grant_amount = db.Column(MONEY)
    grant_period = db.Column(db.String(10))
    stipend_monthly = db.Column(MONEY)
    covers_months = db.Column(db.Integer)                # empty: the whole course

    student = db.relationship("User")
    scholarship = db.relationship("Scholarship")
    country = db.relationship("Country")
    university = db.relationship("University")
    program = db.relationship("Program")

    @property
    def is_awarded(self):
        return self.status == self.AWARDED

    @property
    def scope_label(self):
        target = self.program or self.university or self.country
        return target.name if target else "Any destination"


class BudgetPlan(TimestampMixin, db.Model):
    """A saved planner input. Results are recalculated on every view, so new figures and rates are picked up."""
    __tablename__ = "budget_plans"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    country_id = db.Column(db.Integer, db.ForeignKey("countries.id", ondelete="SET NULL"))
    university_id = db.Column(db.Integer, db.ForeignKey("universities.id", ondelete="SET NULL"))
    program_id = db.Column(db.Integer, db.ForeignKey("programs.id", ondelete="SET NULL"))
    duration_months = db.Column(db.Integer)
    accommodation = db.Column(db.String(20))
    currency = db.Column(db.String(3), nullable=False)
    budget_amount = db.Column(MONEY)
    budget_currency = db.Column(db.String(3), nullable=False)
    budget_period = db.Column(db.String(10), nullable=False)
    paid_amount = db.Column(MONEY)
    costs = db.Column(db.JSON, nullable=False, default=dict)     # {cost field: amount the student entered}

    student = db.relationship("User")
    country = db.relationship("Country")
    university = db.relationship("University")
    program = db.relationship("Program")
