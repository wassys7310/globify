"""Side-by-side comparison of programs or universities.

The comparison shows objective facts and how each option relates to the student's
own stated preferences. It never ranks options or labels one as "best".
"""
from dataclasses import dataclass

from app.extensions import db
from app.models import Program, University, Scholarship

MAX_COMPARE = 4
KINDS = ("program", "university", "scholarship")


def parse_ids(raw_values, limit=MAX_COMPARE):
    """Accepts ['1', '2,3'] style input. Returns (ids, truncated)."""
    ids = []
    for raw in raw_values:
        for part in str(raw).split(","):
            part = part.strip()
            if part.isdigit() and int(part) not in ids:
                ids.append(int(part))
    return ids[:limit], len(ids) > limit


def load(kind, ids):
    model = {"program": Program, "university": University, "scholarship": Scholarship}[kind]
    found = {obj.id: obj for obj in db.session.query(model).filter(model.id.in_(ids)).all()} if ids else {}
    return [found[i] for i in ids if i in found]


@dataclass
class Fit:
    label: str
    state: str  # "yes", "no" or "unknown"
    note: str = ""


def _yes_no(condition):
    return "yes" if condition else "no"


def preference_fit(item, profile):
    """Objective checks against what the student told us. 'unknown' when data is missing."""
    if profile is None or isinstance(item, Scholarship):
        return []      # scholarships are matched against their listed criteria (services/scholarship_hub.py)
    program = item if isinstance(item, Program) else None
    university = program.university if program else item
    fits = []

    countries = profile.preferred_country_list
    if countries:
        fits.append(Fit("In your preferred countries", _yes_no(university.country.name in countries)))
    else:
        fits.append(Fit("In your preferred countries", "unknown", "Add preferred countries to your profile"))

    if program:
        if profile.preferred_degree:
            fits.append(Fit("Matches your degree level", _yes_no(program.degree_level == profile.preferred_degree)))
        fields = profile.preferred_field_list
        if fields:
            fits.append(Fit("In one of your fields", _yes_no(program.field in fields)))
        if profile.budget_annual is None:
            fits.append(Fit("Tuition within your budget", "unknown", "Add a budget to your profile"))
        elif program.annual_tuition_eur is None or not program.is_verified or (profile.budget_currency or "EUR") != "EUR":
            fits.append(Fit("Tuition within your budget", "unknown", "No verified tuition in EUR to compare"))
        else:
            fits.append(Fit("Tuition within your budget", _yes_no(program.annual_tuition_eur <= profile.budget_annual),
                            "Tuition only; living costs not included"))
    else:
        if profile.preferred_degree:
            fits.append(Fit("Offers your degree level", _yes_no(profile.preferred_degree in university.degree_level_list)))
    return fits
