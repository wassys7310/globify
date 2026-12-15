"""Study cost estimator. Every figure comes from the visitor; nothing is assumed about a destination."""
from dataclasses import dataclass, field

CURRENCIES = ("EUR", "GBP", "USD", "CAD", "AUD", "SEK", "CHF", "INR")
MAX_AMOUNT = 1_000_000


@dataclass(frozen=True)
class CostField:
    name: str
    label: str
    period: str  # "monthly", "annual" or "once"
    help: str = ""


COST_FIELDS = (
    CostField("tuition", "Tuition fees", "annual", "From the official program page. Enter 0 if there is no tuition."),
    CostField("rent", "Rent", "monthly", "Room or apartment, including any shared bills."),
    CostField("food", "Food and groceries", "monthly"),
    CostField("transport", "Local transport", "monthly", "Public transport pass or equivalent."),
    CostField("utilities", "Phone, internet and utilities", "monthly"),
    CostField("personal", "Personal and leisure", "monthly"),
    CostField("insurance", "Health insurance", "annual", "Check what your destination requires."),
    CostField("materials", "Books and study materials", "annual"),
    CostField("visa", "Visa and permit fees", "once"),
    CostField("travel", "Travel to your destination", "once"),
    CostField("setup", "Deposit and setting up", "once", "Rental deposit, furniture, first purchases."),
)


def _amount(raw):
    try:
        value = float(str(raw).replace(",", "").strip() or 0)
    except ValueError:
        return None
    if value < 0 or value > MAX_AMOUNT:
        return None
    return value


@dataclass
class Estimate:
    currency: str = "EUR"
    months: int = 12
    values: dict = field(default_factory=dict)
    errors: dict = field(default_factory=dict)

    def _sum(self, period):
        return sum(self.values.get(f.name, 0) for f in COST_FIELDS if f.period == period)

    @property
    def monthly_living(self):
        return self._sum("monthly")

    @property
    def annual_fixed(self):
        return self._sum("annual")

    @property
    def one_off(self):
        return self._sum("once")

    @property
    def living_for_period(self):
        return self.monthly_living * self.months

    @property
    def yearly_total(self):
        """Recurring costs for the chosen number of months (annual items pro-rated)."""
        return self.living_for_period + self.annual_fixed * self.months / 12

    @property
    def first_year_total(self):
        return self.yearly_total + self.one_off

    @property
    def has_input(self):
        return any(self.values.values())


def estimate_from(args):
    est = Estimate()
    currency = (args.get("currency") or "EUR").upper()
    est.currency = currency if currency in CURRENCIES else "EUR"
    try:
        months = int(args.get("months") or 12)
    except ValueError:
        months = 12
    est.months = min(max(months, 1), 24)
    for f in COST_FIELDS:
        value = _amount(args.get(f.name, 0))
        if value is None:
            est.errors[f.name] = f"Enter an amount between 0 and {MAX_AMOUNT:,}."
            value = 0
        est.values[f.name] = value
    return est
