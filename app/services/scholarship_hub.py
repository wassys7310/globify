"""Scholarship Intelligence: funding coverage, verified deadlines, listed criteria, matching against the
signed-in student's own profile, and real relationships to programs. A fixed number of queries per page.

Matching (never a probability of winning, never a guarantee)
------------------------------------------------------------
Rows come from (a) the student's saved preferences (degree, field, destination) compared with the
scholarship's listed degree levels, fields and country, and (b) structured criteria (ScholarshipRequirement),
compared by the unified rules in services/requirements.py (no conversion between grading scales or tests;
nationality by name; documents from the student's own document records).

Overall label, by explicit rules:
  Needs review           a listed criterion is not met, or a stated preference does not match
  Missing information    nothing needs review, but the profile or documents lack something a criterion needs
  Matches listed criteria every row is met (or not applicable) and at least one criterion is met
  Potential match        anything else (nothing contradicts, but some rows need manual review)
Missing information never means "not eligible", and no label is a probability or a promise of funding.
"""
from datetime import date

from sqlalchemy import case, func
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models import (Country, Program, Scholarship, ScholarshipBenefit, ScholarshipDeadline,
                        ScholarshipRequirement, University)
from app.models.requirement import DOCUMENT_KINDS
from app.services import requirements as req_service

MET, NOT_MET, MISSING = req_service.MEETS, req_service.NOT_MET, req_service.MISSING
LABELS = {"match": ("Matches listed criteria", "success"), "potential": ("Potential match", "info"),
          "review": ("Needs review", "warning"), "missing": ("Missing information", "neutral")}
RELATED_PROGRAM_LIMIT = 6


def _verified(model):
    return model.is_demo.is_(False) & model.last_verified.isnot(None)


def criterion_row(criterion, profile, documents=None):
    """One listed criterion compared with the student's own information (services/requirements.py)."""
    return req_service.check(criterion, profile, documents)


def preference_rows(scholarship, profile):
    """(label, listed, yours, status) comparing saved preferences with the scholarship's listed scope."""
    rows = []
    levels = scholarship.degree_level_list
    if profile.preferred_degree and levels:
        rows.append(("Degree level", ", ".join(levels), profile.preferred_degree,
                     MET if profile.preferred_degree in levels else NOT_MET))
    elif levels:
        rows.append(("Degree level", ", ".join(levels), "Not provided", MISSING))
    fields = scholarship.field_list
    if fields and not any(f.lower() == "all fields" for f in fields):
        mine = profile.preferred_field_list
        if mine:
            ok = any(m.lower() in (f.lower() for f in fields) for m in mine)
            rows.append(("Field", ", ".join(fields), ", ".join(mine), MET if ok else NOT_MET))
        else:
            rows.append(("Field", ", ".join(fields), "Not provided", MISSING))
    if scholarship.country:
        mine = profile.preferred_country_list
        if mine:
            rows.append(("Study country", scholarship.country.name, ", ".join(mine),
                         MET if scholarship.country.name in mine else NOT_MET))
        else:
            rows.append(("Study country", scholarship.country.name, "Not provided", MISSING))
    return rows


def overall(pref_rows, crit_rows):
    statuses = [r[3] for r in pref_rows] + [c.status for c in crit_rows]
    if NOT_MET in statuses:
        return "review"
    if MISSING in statuses:
        return "missing"
    if any(c.status == MET for c in crit_rows) and all(s in (MET, req_service.NOT_APPLICABLE) for s in statuses):
        return "match"
    return "potential"


def related_programs(scholarship, limit=RELATED_PROGRAM_LIMIT):
    """Programs genuinely connected: the program itself, or programs at the university / in the country that
    fit the listed degree levels and fields. Multi-country scholarships have no specific programs."""
    if scholarship.program_id:
        return [scholarship.program], 1
    query = Program.query.join(University).options(joinedload(Program.university).joinedload(University.country))
    if scholarship.university_id:
        query = query.filter(Program.university_id == scholarship.university_id)
    elif scholarship.country_id:
        query = query.filter(University.country_id == scholarship.country_id)
    else:
        return [], 0
    if scholarship.degree_level_list:
        query = query.filter(Program.degree_level.in_(scholarship.degree_level_list))
    fields = [f for f in scholarship.field_list if f.lower() != "all fields"]
    if fields:
        query = query.filter(Program.field.in_(fields))
    total = query.count()
    return query.order_by(University.name, Program.name).limit(limit).all(), total


def summary(scholarship, profile=None, documents=None):
    """`documents` is the signed-in student's own document index (requirements.documents_for), or None."""
    benefits = {b.item: b for b in ScholarshipBenefit.query.filter_by(scholarship_id=scholarship.id)}
    deadlines = (ScholarshipDeadline.query.filter(ScholarshipDeadline.scholarship_id == scholarship.id,
                                                  ScholarshipDeadline.published())
                 .order_by(ScholarshipDeadline.deadline).all())
    criteria = ScholarshipRequirement.query.filter_by(scholarship_id=scholarship.id).order_by(
        ScholarshipRequirement.kind).all()
    programs, program_total = related_programs(scholarship)
    rows = [criterion_row(c, profile, documents) for c in req_service.ordered(criteria, req_service.SCHOLARSHIP_LAYOUT)]
    data = {
        "benefits": [(key, label, benefits.get(key)) for key, label in ScholarshipBenefit.ITEMS.items()],
        "has_benefits": bool(benefits),
        "deadlines": deadlines,
        "today": date.today(),
        "criteria": rows,
        "documents": [c for c in criteria if c.kind in DOCUMENT_KINDS],
        "document_rows": [r for r in rows if r.requirement.kind in DOCUMENT_KINDS],
        "groups": req_service.group(rows, req_service.SCHOLARSHIP_LAYOUT),
        "sources": req_service.source_summary(criteria),
        "programs": programs, "program_total": program_total,
        "compared": profile is not None,
    }
    if profile is not None:
        data["preferences"] = preference_rows(scholarship, profile)
        data["label"] = LABELS[overall(data["preferences"], data["criteria"])]
    return data


# ---------------------------------------------------------------------------------------------
# Batched facts for lists (cards, comparison, dashboard): one query per kind of fact, never per row
# ---------------------------------------------------------------------------------------------
def card_facts(ids):
    """{scholarship id: {"covered": [labels], "partial": [labels], "next_deadline": date or None,
    "criteria": number of structured criteria, "criteria_verified": how many of them are verified}}."""
    if not ids:
        return {}
    facts = {i: {"covered": [], "partial": [], "next_deadline": None, "criteria": 0, "criteria_verified": 0}
             for i in ids}
    verified = func.sum(case((_verified(ScholarshipRequirement), 1), else_=0))
    for sid, total, ok in (db.session.query(ScholarshipRequirement.scholarship_id, func.count(), verified)
                           .filter(ScholarshipRequirement.scholarship_id.in_(ids))
                           .group_by(ScholarshipRequirement.scholarship_id)):
        facts[sid]["criteria"], facts[sid]["criteria_verified"] = total, int(ok or 0)
    for b in ScholarshipBenefit.query.filter(ScholarshipBenefit.scholarship_id.in_(ids)):
        if b.status == ScholarshipBenefit.COVERED:
            facts[b.scholarship_id]["covered"].append(b.item_label)
        elif b.status == ScholarshipBenefit.PARTIAL:
            facts[b.scholarship_id]["partial"].append(b.item_label)
    rows = (db.session.query(ScholarshipDeadline.scholarship_id, func.min(ScholarshipDeadline.deadline))
            .filter(ScholarshipDeadline.scholarship_id.in_(ids), ScholarshipDeadline.published(),
                    ScholarshipDeadline.kind == "application",
                    ScholarshipDeadline.deadline >= date.today())
            .group_by(ScholarshipDeadline.scholarship_id))
    for sid, when in rows:
        facts[sid]["next_deadline"] = when
        facts[sid]["days_left"] = (when - date.today()).days
    return facts


def card_matches(scholarships, profile, documents=None):
    """{scholarship id: (label, tone)} for list cards (the Scholarship Finder), by the same explicit rules as the
    detail page. One query for every card's criteria; the scholarships' countries must already be loaded."""
    if profile is None or not scholarships:
        return {}
    criteria = {}
    for c in ScholarshipRequirement.query.filter(ScholarshipRequirement.scholarship_id.in_([s.id for s in scholarships])):
        criteria.setdefault(c.scholarship_id, []).append(c)
    return {s.id: LABELS[overall(preference_rows(s, profile),
                                 [criterion_row(c, profile, documents) for c in criteria.get(s.id, [])])]
            for s in scholarships}


def compare_facts(scholarships):
    ids = [s.id for s in scholarships]
    benefits, criteria = {}, {}
    for b in ScholarshipBenefit.query.filter(ScholarshipBenefit.scholarship_id.in_(ids)):
        benefits.setdefault(b.scholarship_id, {})[b.item] = b
    for c in ScholarshipRequirement.query.filter(ScholarshipRequirement.scholarship_id.in_(ids)):
        criteria.setdefault(c.scholarship_id, []).append(c)
    cards = card_facts(ids)
    return {i: {"benefits": benefits.get(i, {}), "criteria": criteria.get(i, []),
                "next_deadline": cards[i]["next_deadline"]} for i in ids}


def upcoming_deadlines(scholarship_ids, days=120, limit=5):
    """Verified deadlines in the next `days` days for the given scholarships (e.g. a student's saved ones)."""
    if not scholarship_ids:
        return []
    today = date.today()
    return (ScholarshipDeadline.query.filter(ScholarshipDeadline.scholarship_id.in_(scholarship_ids),
                                             ScholarshipDeadline.published(), ScholarshipDeadline.deadline >= today,
                                             ScholarshipDeadline.deadline <= date.fromordinal(today.toordinal() + days))
            .options(joinedload(ScholarshipDeadline.scholarship)).order_by(ScholarshipDeadline.deadline)
            .limit(limit).all())


def potential_matches(profile, exclude_ids=(), limit=4):
    """A few scholarships whose listed scope fits the student's saved degree, destinations and fields.
    One bounded query; labels come from the same explicit rules as the detail page."""
    if profile is None or not (profile.preferred_degree or profile.preferred_country_list):
        return []
    query = (Scholarship.query.outerjoin(Country, Scholarship.country_id == Country.id)
             .options(joinedload(Scholarship.country), joinedload(Scholarship.university))
             .filter(Scholarship.status != "closed"))
    if exclude_ids:
        query = query.filter(~Scholarship.id.in_(list(exclude_ids)))
    if profile.preferred_country_list:
        query = query.filter(Country.name.in_(profile.preferred_country_list))
    if profile.preferred_degree:
        query = query.filter(Scholarship.degree_levels.like(f"%{profile.preferred_degree}%"))
    return query.order_by(Scholarship.name).limit(limit).all()
