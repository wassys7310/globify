"""Cost & Budget Planner: full-degree costs, confirmed funding and affordability for one study option.

Builds on services/calculator.py (the same cost fields) and adds what the catalogue knows.

Where each amount comes from, in order
--------------------------------------
1. What the student typed. A typed 0 means "this costs nothing"; a blank field means "not entered".
2. A CostFigure for the program, then the university, then the country (demo figures are never used).
3. For tuition, a program's verified annual tuition.
4. For living costs, one combined official figure, only when no separate monthly costs are known.
Anything else is MISSING: it is listed as missing and never filled with an assumption.

Rules used in the arithmetic (also shown on the page)
-----------------------------------------------------
* Living costs are counted for every month of the course.
* Tuition is counted per 12 months of the course, and at least one full year for a chosen program.
* One-off costs are counted once, in the first year.
* Only scholarships recorded as awarded are subtracted: waivers from tuition, stipends from the other costs,
  fixed grants from whatever is left. Funding never exceeds the cost it pays for.
* "Covered" is only said when tuition, accommodation, food, transport and insurance are all known.
"""
from dataclasses import dataclass, field

from sqlalchemy import and_, or_
from sqlalchemy.orm import joinedload, selectinload

from app.extensions import db
from app.models import BudgetPlan, CostFigure, Country, Program, Scholarship, ScholarshipAward, University
from app.services.calculator import COST_FIELDS, CURRENCIES, MAX_AMOUNT
from app.services.exchange import Rates

MAX_DURATION = 72
MAX_PLANS = 30
# Amounts in other currencies (rupees, yen, forints...) run to many more digits than in these.
MAX_AMOUNT_LARGE = 1_000_000_000
EUR_SCALE = {"EUR", "GBP", "USD", "CAD", "AUD", "CHF", "NZD", "SGD"}

FIELDS = {f.name: f for f in COST_FIELDS}
MONTHLY = tuple(f.name for f in COST_FIELDS if f.period == "monthly")
ESSENTIAL = ("tuition", "rent", "food", "transport", "insurance")
GROUPS = {"tuition": "Tuition", "living": "Living costs", "other": "Other costs"}
# The same costs in the groups shown on the budget page: key -> (label, cost names). Every cost is in exactly one.
SPENDING = {"tuition": ("Tuition fees", ("tuition",)), "accommodation": ("Accommodation", ("rent",)),
            "living": ("Living expenses", ("food", "transport", "utilities", "personal", *CostFigure.COMBINED)),
            "travel": ("Travel", ("travel",)),
            "other": ("Insurance, visa and other", ("insurance", "materials", "visa", "setup"))}
BUDGET_PERIODS = {"year": "per year", "total": "for the whole course"}
ACCOMMODATION = CostFigure.ACCOMMODATION
COVERED, GAP, UNKNOWN = "covered", "gap", "unknown"


def currencies():
    """Currencies offered in the planner: the calculator's own list first, then every destination currency."""
    found = {c for (c,) in db.session.query(Country.currency).filter(Country.currency.isnot(None)).distinct() if c}
    return list(CURRENCIES) + sorted(found - set(CURRENCIES))


def max_amount(currency):
    return MAX_AMOUNT if currency in EUR_SCALE else MAX_AMOUNT_LARGE


# ---------------------------------------------------------------------------
# Input
# ---------------------------------------------------------------------------
@dataclass
class PlanInput:
    country: Country = None
    university: University = None
    program: Program = None
    duration: int = None                # months, as typed
    accommodation: str = ""             # "" = no preference
    currency: str = "EUR"               # the currency of the costs
    auto_currency: bool = True          # not chosen explicitly: follows the destination
    entered: dict = field(default_factory=dict)      # {cost field: amount}, only fields that were filled in
    raw: dict = field(default_factory=dict)          # rejected text, shown again next to its error
    budget: float = None
    budget_currency: str = "INR"
    budget_period: str = "year"
    paid: float = None
    errors: dict = field(default_factory=dict)

    @property
    def months(self):
        """Course length: typed, else the chosen program's, else unknown."""
        return self.duration or (self.program.duration_months if self.program else None) or None

    @property
    def has_input(self):
        return bool(self.country or self.entered or self.budget is not None)

    @property
    def title(self):
        target = self.program or self.university or self.country
        return target.name if target else "My budget"


def _text(args, name):
    return str(args.get(name) or "").strip()


def _amount(args, name, currency, out):
    """A typed amount, or None when blank or rejected (the error is recorded in out.errors)."""
    raw = args.get(name)
    raw = "" if raw is None else str(raw).replace(",", "").strip()
    if not raw:
        return None
    limit = max_amount(currency)
    try:
        value = float(raw)
    except ValueError:
        value = -1
    if not 0 <= value <= limit:             # also rejects "nan" and "inf"
        out.errors[name] = f"Enter an amount between 0 and {limit:,}."
        out.raw[name] = raw[:20]
        return None
    return round(value, 2)


def _by_id(model, raw, *options):
    valid = raw.isascii() and raw.isdigit() and len(raw) < 10
    return db.session.get(model, int(raw), options=options) if valid else None


def parse(args):
    """Validate planner parameters (query string, form or saved plan). Never raises; problems go to .errors."""
    out = PlanInput()
    raw_country, raw_uni, raw_program = (_text(args, n) for n in ("country", "university", "program"))
    if raw_country:
        out.country = Country.query.filter_by(slug=raw_country[:80]).first()
        if out.country is None:
            out.errors["country"] = "Choose a destination from the list."
    if raw_uni:
        uni = _by_id(University, raw_uni, joinedload(University.country))
        if uni is None or "country" in out.errors or (out.country and uni.country_id != out.country.id):
            out.errors["university"] = "Choose a university in the selected country."
        else:
            out.university, out.country = uni, uni.country
    if raw_program:
        program = _by_id(Program, raw_program, joinedload(Program.university).joinedload(University.country))
        if (program is None or out.errors.keys() & {"country", "university"}
                or (out.university and program.university_id != out.university.id)
                or (out.country and program.university.country_id != out.country.id)):
            out.errors["program"] = "Choose a program at the selected university."
        else:
            out.program, out.university, out.country = program, program.university, program.university.country

    allowed = currencies()
    chosen = _text(args, "currency").upper()
    if chosen in allowed:
        out.currency, out.auto_currency = chosen, False
    elif out.country is not None and out.country.currency:
        out.currency = out.country.currency
    budget_currency = _text(args, "budget_currency").upper()
    if budget_currency in allowed:
        out.budget_currency = budget_currency
    if _text(args, "budget_period") in BUDGET_PERIODS:
        out.budget_period = _text(args, "budget_period")
    if _text(args, "accommodation") in ACCOMMODATION:
        out.accommodation = _text(args, "accommodation")

    # "months" is the original calculator's parameter; links that use it keep working.
    raw_duration = _text(args, "duration") or _text(args, "months")
    if raw_duration:
        if raw_duration.isascii() and raw_duration.isdigit() and 1 <= int(raw_duration[:6]) <= MAX_DURATION:
            out.duration = int(raw_duration)
        else:
            out.errors["duration"] = f"Enter a whole number of months between 1 and {MAX_DURATION}."
            out.raw["duration"] = raw_duration[:6]

    for cost in (*FIELDS, "living_total"):
        value = _amount(args, cost, out.currency, out)
        if value is not None:
            out.entered[cost] = value
    out.budget = _amount(args, "budget", out.budget_currency, out)
    out.paid = _amount(args, "paid", out.currency, out)
    return out


def params(inp):
    """The query parameters that reproduce an input (used for edit links and redirects after an error)."""
    out = {
        "country": inp.country.slug if inp.country else None,
        "university": inp.university.id if inp.university else None,
        "program": inp.program.id if inp.program else None,
        "duration": inp.duration, "accommodation": inp.accommodation or None,
        "currency": None if inp.auto_currency else inp.currency,
        "budget_currency": inp.budget_currency, "budget_period": inp.budget_period,
        "budget": plain(inp.budget), "paid": plain(inp.paid),
        **{name: plain(value) for name, value in inp.entered.items()}, **inp.raw,
    }
    return {k: v for k, v in out.items() if v is not None}


def plain(value):
    """1200.0 -> "1200", 99.5 -> "99.5": an amount as it would be typed."""
    if value is None:
        return None
    text = f"{value:.2f}"
    return text.rstrip("0").rstrip(".")


# ---------------------------------------------------------------------------
# Catalogue figures
# ---------------------------------------------------------------------------
def usable_figures(country=None, university=None, program=None):
    """Non-demo figures with an official source for a selection, most specific first."""
    scopes = [column == target.id for column, target in (
        (CostFigure.program_id, program), (CostFigure.university_id, university), (CostFigure.country_id, country))
        if target is not None]
    if not scopes:
        return []
    rows = CostFigure.query.filter(or_(*scopes), CostFigure.is_demo.is_(False),
                                   CostFigure.official_url.isnot(None)).all()
    return sorted(rows, key=_specific_first)


def _specific_first(figure):
    return (figure.program_id is None, figure.university_id is None, not figure.is_verified, figure.id)


def _pick(figures, category, inp):
    """The best figure for a category: the closest accommodation or degree-level match, then the narrowest scope."""
    found = [f for f in figures if f.category == category]
    if category == "rent":
        if inp.accommodation:
            found = [f for f in found if f.accommodation in (None, inp.accommodation)]
            found.sort(key=lambda f: f.accommodation is None)
        else:
            found.sort(key=lambda f: f.accommodation is not None)
    elif category == "tuition":
        level = inp.program.degree_level if inp.program else None
        found = [f for f in found if f.degree_level in (None, level)]
        found.sort(key=lambda f: (f.program_id is None, f.university_id is None, f.degree_level is None))
    return found[0] if found else None


def _tuition_years(months, program_chosen):
    return max(1, months / 12) if program_chosen else months / 12


def _native(figure, period, inp):
    """A figure's amount per month, per year or once, as the cost field needs it; None if it can't be worked out."""
    amount = figure.amount
    if period == "once" or figure.period == "once":
        return amount if period == figure.period else None
    if figure.period == "total":
        if not inp.months:
            return None
        yearly = amount / _tuition_years(inp.months, inp.program is not None)
    else:
        yearly = amount * {"month": 12, "semester": 2, "year": 1}[figure.period]
    return yearly / 12 if period == "monthly" else yearly


# ---------------------------------------------------------------------------
# Costs
# ---------------------------------------------------------------------------
@dataclass
class Line:
    name: str
    label: str
    period: str                 # "monthly", "annual" or "once"
    group: str                  # key of GROUPS
    amount: float = None        # per period, in the plan's currency; None = missing
    origin: str = "missing"     # "entered", "listed" or "missing"
    figure: CostFigure = None
    verified: bool = False
    source: str = ""
    source_url: str = None
    first_year: float = 0
    total: float = 0

    @property
    def known(self):
        return self.amount is not None


def _group(name):
    if name == "tuition":
        return "tuition"
    return "living" if name in MONTHLY or name in CostFigure.COMBINED else "other"


def _apply_figure(line, figure, inp, rates, notes):
    """Fill a line from a listed figure, converted to the plan's currency when there is a rate."""
    native = _native(figure, line.period, inp)
    value = rates.convert(native, figure.currency, inp.currency)
    if value is None:
        if native is not None:
            notes.append(f"{line.label}: listed in {figure.currency}, but there is no exchange rate to "
                         f"{inp.currency}, so it is not included.")
        return line
    line.amount, line.origin, line.figure = value, "listed", figure
    line.verified, line.source_url = figure.is_verified, figure.official_url
    line.source = figure.source_label or "Official source"
    return line


def _cost_line(f, figures, inp, rates, notes):
    line = Line(f.name, f.label, f.period, _group(f.name))
    if f.name in inp.entered:
        line.amount, line.origin, line.source = inp.entered[f.name], "entered", "Entered by you"
        return line
    figure = _pick(figures, f.name, inp)
    fee = inp.program.verified_tuition if f.name == "tuition" and inp.program else None
    if fee is not None and (figure is None or figure.program_id is None):
        value = rates.convert(float(fee), "EUR", inp.currency)
        if value is None:
            notes.append(f"Tuition is listed in EUR, but there is no exchange rate to {inp.currency}.")
        else:
            line.amount, line.origin, line.verified = value, "listed", True
            line.source, line.source_url = "Official program page", inp.program.official_url
    elif figure is not None:
        _apply_figure(line, figure, inp, rates, notes)
        if line.known and figure.accommodation:
            line.label = f"{f.label} ({figure.accommodation_label.lower()})"
    return line


def _combined_line(figures, by_name, inp, rates, notes):
    """One living-cost line that replaces the separate monthly lines, or None. Nothing is counted twice."""
    typed = any(name in inp.entered for name in MONTHLY)
    if "living_total" in inp.entered:
        if typed:
            notes.append("Your combined living cost is used instead of the separate monthly costs you entered.")
        return Line("living_total", "Living costs (combined)", "monthly", "living", inp.entered["living_total"],
                    "entered", source="Entered by you")
    if not typed and by_name["rent"].known and by_name["food"].known:
        return None                                              # separate listed figures are more precise
    for category in CostFigure.COMBINED:
        figure = _pick(figures, category, inp)
        if figure is None:
            continue
        if typed:
            notes.append("You entered your own monthly costs, so the listed combined living-cost figure is not used.")
            return None
        label = "Living costs (official minimum)" if category == "proof_of_funds" else "Living costs (combined)"
        line = _apply_figure(Line(category, label, "monthly", "living"), figure, inp, rates, notes)
        if not line.known:
            continue
        if category == "proof_of_funds":
            notes.append("Living costs use the official minimum funds for a student visa or permit. Real costs "
                         "can be higher, especially in large cities.")
        if inp.accommodation:
            notes.append("Accommodation is part of one combined living-cost figure, so your accommodation "
                         "preference does not change it. Enter your own costs for a closer estimate.")
        return line
    return None


def _cost_lines(inp, rates, notes):
    figures = usable_figures(inp.country, inp.university, inp.program)
    lines = [_cost_line(f, figures, inp, rates, notes) for f in COST_FIELDS]
    by_name = {line.name: line for line in lines}
    combined = _combined_line(figures, by_name, inp, rates, notes)
    if combined is not None:
        lines = [line for line in lines if line.name not in MONTHLY]
        lines.insert(1, combined)
    elif inp.accommodation and not by_name["rent"].known and any(f.category == "rent" for f in figures):
        notes.append(f"No accommodation cost is listed for {ACCOMMODATION[inp.accommodation].lower()}.")
    missing = [FIELDS[line.name].label for line in lines if not line.known and line.name in ESSENTIAL]
    return lines, missing


# ---------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------
@dataclass
class Horizon:
    """Costs, funding and affordability for the first year or for the whole course."""
    key: str
    months: int = None
    costs: float = 0
    tuition: float = 0
    tuition_funding: float = 0
    other_funding: float = 0
    missing: list = field(default_factory=list)      # essential cost labels that are not known
    budget: float = None                             # in the plan's currency
    state: str = UNKNOWN
    reason: str = ""
    difference: float = 0                            # money left (covered) or still needed (gap)

    @property
    def funding(self):
        return self.tuition_funding + self.other_funding

    @property
    def net(self):
        return max(self.costs - self.funding, 0)

    @property
    def at_least(self):
        """The gap can only grow, because some costs are still missing."""
        return self.state == GAP and bool(self.missing)


@dataclass
class AwardUse:
    award: ScholarshipAward
    used: bool
    reason: str = ""
    first_year: float = 0
    total: float = 0


@dataclass
class Result:
    input: PlanInput
    rates: Rates
    lines: list
    first_year: Horizon
    full: Horizon                # months is None when the course length is unknown
    years: list                  # [(label, cost)]
    awards: list                 # [AwardUse]
    notes: list

    @property
    def currency(self):
        return self.input.currency

    @property
    def monthly(self):
        return sum(line.amount for line in self.lines if line.period == "monthly" and line.known)

    @property
    def one_off(self):
        return sum(line.amount for line in self.lines if line.period == "once" and line.known)

    @property
    def annual(self):
        """Recurring costs of the first study year, without its one-off costs."""
        return self.first_year.costs - self.one_off

    @property
    def known_lines(self):
        return [line for line in self.lines if line.known]

    @property
    def missing_lines(self):
        return [line for line in self.lines if not line.known]

    @property
    def horizon(self):
        """The whole course when its length is known, otherwise the first year."""
        return self.full if self.full.months else self.first_year

    def _charted(self, line):
        return line.total if self.full.months else line.first_year

    @property
    def breakdown(self):
        """[(label, amount)] for the charted horizon, largest first, without zero rows."""
        rows = [(line.label, self._charted(line)) for line in self.known_lines]
        return sorted([r for r in rows if r[1] > 0], key=lambda r: -r[1])

    @property
    def groups(self):
        return {key: sum(self._charted(line) for line in self.known_lines if line.group == key) for key in GROUPS}

    @property
    def spending(self):
        """The costs in the groups students ask about, for both periods: [{key, label, first_year, full, known,
        basis, missing, included}]. `basis` says where the amounts come from: "entered" by the student, or listed
        with an official source ("verified" or "unverified"). `included` marks accommodation that is part of one
        combined living-cost figure."""
        combined = any(line.known and line.name in CostFigure.COMBINED for line in self.lines)
        rows = []
        for key, (label, names) in SPENDING.items():
            lines = [line for line in self.lines if line.name in names]
            known = [line for line in lines if line.known]
            basis = {"entered" if line.origin == "entered" else ("verified" if line.verified else "unverified")
                     for line in known}
            included = combined and key == "accommodation" and not known
            rows.append({"key": key, "label": label, "known": bool(known), "included": included,
                         "first_year": sum(line.first_year for line in known),
                         "full": sum(line.total for line in known),
                         "basis": [b for b in ("entered", "verified", "unverified") if b in basis],
                         "missing": [] if included else [line.label for line in lines if not line.known]})
        return rows

    @property
    def remaining(self):
        """What is still to be paid after confirmed funding and the amount already paid."""
        return max(self.horizon.net - (self.input.paid or 0), 0)

    @property
    def rate(self):
        """Budget-currency units for one unit of the cost currency, or None."""
        return self.rates.rate(self.currency, self.input.budget_currency)

    def in_budget_currency(self, amount):
        return self.rates.convert(amount, self.currency, self.input.budget_currency)

    @property
    def left_out(self):
        """Non-essential costs with no figure, named next to a "covered" result so nobody forgets them."""
        return [line.label for line in self.missing_lines if line.name not in ESSENTIAL]

    @property
    def uses_minimum(self):
        return any(line.name == "proof_of_funds" for line in self.lines)

    @property
    def uses_unverified(self):
        return any(line.origin == "listed" and not line.verified for line in self.lines)


def _spread(lines, months, program_chosen, attr):
    for line in lines:
        if line.known:
            years = _tuition_years(months, program_chosen) if line.name == "tuition" else months / 12
            setattr(line, attr, line.amount * {"monthly": months, "annual": years, "once": 1}[line.period])


def _award_applies(award, inp):
    """(applies, reason it does not)."""
    if not award.is_awarded:
        return False, "Not counted: you have recorded an application, not an award."
    for target, chosen, word in ((award.program_id, inp.program, "program"),
                                 (award.university_id, inp.university, "university"),
                                 (award.country_id, inp.country, "country")):
        if target:
            if chosen is None or chosen.id != target:
                return False, f"Not counted: it is for a specific {word} ({award.scope_label})."
            break
    levels = award.scholarship.degree_level_list if award.scholarship else []
    if levels and inp.program and inp.program.degree_level not in levels:
        return False, f"Not counted: it is for {', '.join(levels)} level."
    return True, ""


def _fund(horizon, uses, inp, rates, attr):
    """Subtract confirmed awards from one horizon. Each kind of funding only pays for the costs it is meant for."""
    months = horizon.months
    tuition_left, other_left = horizon.tuition, horizon.costs - horizon.tuition
    for use in uses:
        if not use.used:
            continue
        award = use.award
        factor = rates.rate(award.currency, inp.currency) or 0
        covered = min(months, award.covers_months or months)
        share = covered / months
        years = _tuition_years(months, inp.program is not None) * share
        percent = award.tuition_percent or 0
        if percent >= 100 and share == 1:            # a full waiver settles tuition even if the fee is not known
            horizon.missing = [m for m in horizon.missing if m != FIELDS["tuition"].label]
        waiver = min(tuition_left, horizon.tuition * percent / 100 * share
                     + (award.tuition_amount or 0) * factor * years)
        tuition_left -= waiver
        stipend = min(other_left, (award.stipend_monthly or 0) * factor * covered)
        other_left -= stipend
        grant = (award.grant_amount or 0) * factor * (1 if award.grant_period == "once" else years)
        grant_tuition = min(tuition_left, grant)
        tuition_left -= grant_tuition
        grant_other = min(other_left, grant - grant_tuition)
        other_left -= grant_other
        horizon.tuition_funding += waiver + grant_tuition
        horizon.other_funding += stipend + grant_other
        setattr(use, attr, waiver + stipend + grant_tuition + grant_other)


def _judge(horizon, inp, rates):
    """Set the affordability state. Missing information never turns into "covered"."""
    if horizon.months is None:
        horizon.reason = "Add the course duration to see the full-degree cost."
        return
    if inp.budget is None:
        horizon.reason = "Add your available budget to see whether it covers these costs."
        return
    amount = inp.budget
    if horizon.key == "full" and inp.budget_period == "year":
        amount *= _tuition_years(horizon.months, True)
    horizon.budget = rates.convert(amount, inp.budget_currency, inp.currency)
    if horizon.budget is None:
        horizon.reason = (f"There is no exchange rate between {inp.budget_currency} and {inp.currency}. "
                          f"Enter your budget in {inp.currency} instead.")
        return
    difference = round(horizon.budget - horizon.net, 2)
    if difference < 0:
        horizon.state, horizon.difference = GAP, -difference
    elif horizon.missing:
        horizon.reason = "Not enough information yet. Still missing: " + ", ".join(horizon.missing) + "."
    else:
        horizon.state, horizon.difference = COVERED, difference


def _by_year(lines, months):
    """[(label, cost)] for each study year; only useful for courses longer than a year."""
    if not months or months <= 12:
        return []
    recurring = sum(line.amount * (12 if line.period == "monthly" else 1)
                    for line in lines if line.known and line.period != "once")
    one_off = sum(line.amount for line in lines if line.known and line.period == "once")
    years = []
    for n in range((months + 11) // 12):
        span = min(12, months - 12 * n)
        label = f"Year {n + 1}" + ("" if span == 12 else f" ({span} months)")
        years.append((label, recurring * span / 12 + (one_off if n == 0 else 0)))
    return years


def calculate(inp, rates, awards=()):
    """The complete result for an input. `awards` are the student's own ScholarshipAward records."""
    notes = []
    lines, missing = _cost_lines(inp, rates, notes)
    months, first_months = inp.months, min(inp.months or 12, 12)
    uses = []
    for award in awards:
        used, reason = _award_applies(award, inp)
        if used and rates.rate(award.currency, inp.currency) is None and (
                award.tuition_amount or award.grant_amount or award.stipend_monthly):
            used, reason = False, f"Not counted: no exchange rate from {award.currency} to {inp.currency}."
        uses.append(AwardUse(award, used, reason))

    horizons = []
    for key, span, attr in (("first_year", first_months, "first_year"), ("full", months, "total")):
        h = Horizon(key, span, missing=list(missing))
        if span:
            _spread(lines, span, inp.program is not None, attr)
            h.costs = sum(getattr(line, attr) for line in lines)
            h.tuition = sum(getattr(line, attr) for line in lines if line.name == "tuition")
            _fund(h, uses, inp, rates, attr)
        _judge(h, inp, rates)
        horizons.append(h)
    return Result(inp, rates, lines, horizons[0], horizons[1], _by_year(lines, months), uses, notes)


# ---------------------------------------------------------------------------
# Choices, scholarships and saved plans
# ---------------------------------------------------------------------------
def university_options(country):
    """[(id, label)] of universities in a country."""
    if country is None:
        return []
    rows = (db.session.query(University.id, University.name).filter(University.country_id == country.id)
            .order_by(University.name))
    return [(i, name) for i, name in rows]


def program_options(university):
    """[(id, label, duration in months)] of programs at a university."""
    if university is None:
        return []
    rows = (db.session.query(Program.id, Program.name, Program.degree_level, Program.duration_months)
            .filter(Program.university_id == university.id).order_by(Program.degree_level, Program.name))
    return [(i, f"{name} ({level})", months) for i, name, level, months in rows]


def awards_of(student_id):
    return (ScholarshipAward.query.filter_by(student_id=student_id)
            .options(joinedload(ScholarshipAward.scholarship), joinedload(ScholarshipAward.country),
                     joinedload(ScholarshipAward.university), joinedload(ScholarshipAward.program))
            .order_by(ScholarshipAward.status.desc(), ScholarshipAward.id).all())


def possible_scholarships(inp, limit=4):
    """Listed scholarships whose scope fits the selection. Information only: never part of a calculation."""
    if inp.country is None:
        return []
    scopes = [and_(Scholarship.country_id == inp.country.id, Scholarship.university_id.is_(None),
                   Scholarship.program_id.is_(None))]
    if inp.university:
        scopes.append(and_(Scholarship.university_id == inp.university.id, Scholarship.program_id.is_(None)))
    if inp.program:
        scopes.append(Scholarship.program_id == inp.program.id)
    rows = Scholarship.query.filter(or_(*scopes)).options(selectinload(Scholarship.benefits)).all()
    if inp.program:
        rows = [s for s in rows if not s.degree_level_list or inp.program.degree_level in s.degree_level_list]
    rows.sort(key=lambda s: (s.program_id is None, s.university_id is None, s.name))
    return rows[:limit]


_STORED_COSTS = (*FIELDS, "living_total")


def plan_args(plan):
    """A saved plan as planner parameters, so it goes through the same validation as any other input."""
    costs = plan.costs if isinstance(plan.costs, dict) else {}
    return {
        **{k: v for k, v in costs.items() if k in _STORED_COSTS},
        "country": plan.country.slug if plan.country else None,
        "university": plan.university_id, "program": plan.program_id, "duration": plan.duration_months,
        "accommodation": plan.accommodation, "currency": plan.currency, "budget": plan.budget_amount,
        "budget_currency": plan.budget_currency, "budget_period": plan.budget_period, "paid": plan.paid_amount,
    }


def store(plan, inp, name):
    """Copy a validated input into a plan. The caller checks ownership and commits."""
    plan.name = (" ".join((name or "").split()) or inp.title)[:120]
    plan.country_id = inp.country.id if inp.country else None
    plan.university_id = inp.university.id if inp.university else None
    plan.program_id = inp.program.id if inp.program else None
    plan.duration_months, plan.accommodation = inp.duration, inp.accommodation or None
    plan.currency = inp.currency
    plan.budget_amount, plan.budget_currency = inp.budget, inp.budget_currency
    plan.budget_period, plan.paid_amount = inp.budget_period, inp.paid
    plan.costs = dict(inp.entered)
    return plan


def plans_of(student_id):
    return (BudgetPlan.query.filter_by(student_id=student_id)
            .options(joinedload(BudgetPlan.country), joinedload(BudgetPlan.university), joinedload(BudgetPlan.program))
            .order_by(BudgetPlan.updated_at.desc(), BudgetPlan.id.desc()).all())


# ---------------------------------------------------------------------------
# Country comparison
# ---------------------------------------------------------------------------
MAX_COUNTRIES = 4
COMPARE_FIELDS = (("tuition", "Tuition per year"), ("living_total", "Living costs per month"),
                  ("insurance", "Health insurance per year"))


def compare(args, rates):
    """([Result], errors) for the chosen countries. Every country uses the same duration and budget; typed costs
    are per country, in that country's currency (parameters like "tuition_germany")."""
    slugs = list(dict.fromkeys(raw[:80] for raw in args.getlist("country") if raw))
    found = {c.slug: c for c in Country.query.filter(Country.slug.in_(slugs[:MAX_COUNTRIES]))}
    shared = {name: args.get(name) for name in ("duration", "budget", "budget_currency", "budget_period")}
    errors, results = {}, []
    if len(slugs) > MAX_COUNTRIES:
        errors["country"] = f"You can compare up to {MAX_COUNTRIES} countries, so the first {MAX_COUNTRIES} are shown."
    for slug in slugs[:MAX_COUNTRIES]:
        if slug not in found:
            continue
        own = {name: args.get(f"{name}_{slug}") for name, _ in COMPARE_FIELDS}
        inp = parse({**shared, **own, "country": slug})
        for name, message in inp.errors.items():
            errors[name if name in shared else f"{name}_{slug}"] = message
        results.append(calculate(inp, rates))
    return results, errors
