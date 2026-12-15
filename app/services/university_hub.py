"""University Intelligence Hub: everything a student needs to research one university, from the existing
catalogue plus structured, separately verified records, in a fixed number of queries.

What comes from where
---------------------
* Program counts, fields, degree levels, teaching languages, intake months and verified tuition are
  DERIVED from the university's Program records.
* University facts (international students, accommodation, services...) come from UniversityInfo; each
  record has its own source, verification state and date.
* Requirements come from AdmissionRequirement (university-wide or per program) and can be compared with
  the signed-in student's own profile (services/requirements.py). Never an admission prediction.
* Deadlines come from ProgramDeadline and are shown ONLY when verified.
* Scholarships, related universities and country links come from existing relationships.

Honesty rules: no rankings, acceptance rates, statistics or averages. Tuition appears only for verified
programs and only as a range across those programs ("Tuition varies by program").
"""
from collections import Counter
from datetime import date

from sqlalchemy import func
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models import (AdmissionRequirement, CountryInfo, Program, ProgramDeadline, Scholarship, University,
                        UniversityDeadline, UniversityInfo)
from app.services import requirements as req_service

PROGRAM_LIMIT = 12
RELATED_LIMIT = 4
SCHOLARSHIP_LIMIT = 4
PROGRAM_REQUIREMENT_LIMIT = 40
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December")
LEVEL_ORDER = ("Bachelor", "Master", "PhD", "Other")

# General planning steps: not a claim about how this university runs admissions.
GENERAL_STEPS = (
    ("Select a program", "Choose programs that match your field, level, language and budget."),
    ("Review requirements", "Read each program's official academic, language and document requirements."),
    ("Prepare documents", "Transcripts, CV, statement of purpose, references and test results as required."),
    ("Check intake and deadline", "Confirm the intake and the deadline for your applicant group on the official page."),
    ("Submit your application", "Use the application route the university or program specifies."),
    ("Track your application", "Follow up on decisions, interviews and any conditions of an offer."),
    ("Plan funding and visa steps", "Apply for scholarships and prepare your visa or residence application."),
)


def _is_verified(is_demo, last_verified):
    return (not is_demo) and last_verified is not None


def _tokens(values):
    return Counter(part.strip() for value in values if value for part in value.split(",") if part.strip())


def _related(university, fields, same_country):
    """Universities sharing listed program fields, most shared fields first. One aggregate query."""
    if not fields:
        return []
    shared = func.count(func.distinct(Program.field)).label("shared")
    query = (db.session.query(University, shared).join(Program, Program.university_id == University.id)
             .filter(University.id != university.id, Program.field.in_(fields))
             .options(joinedload(University.country)))
    query = query.filter((University.country_id == university.country_id) if same_country
                         else (University.country_id != university.country_id))
    return query.group_by(University.id).order_by(shared.desc(), University.name).limit(RELATED_LIMIT).all()


def summary(university, profile=None, documents=None):
    """Structured data for one university page. `profile` and `documents` are the signed-in student's own
    profile and document index (services/requirements.documents_for), or None."""
    rows = (db.session.query(Program.degree_level, Program.field, Program.language, Program.intake,
                             Program.annual_tuition_eur, Program.is_demo, Program.last_verified)
            .filter(Program.university_id == university.id).all())
    levels = Counter(r[0] for r in rows)
    fields = Counter(r[1] for r in rows)
    verified_tuition = [r[4] for r in rows if r[4] is not None and _is_verified(r[5], r[6])]

    programs = (Program.query.filter_by(university_id=university.id)
                .order_by(Program.degree_level, Program.name).limit(PROGRAM_LIMIT).all())

    requirements = (AdmissionRequirement.query.filter_by(university_id=university.id)
                    .options(joinedload(AdmissionRequirement.program))
                    .order_by(AdmissionRequirement.program_id.isnot(None), AdmissionRequirement.kind).all())
    general = [r for r in requirements if r.program_id is None]
    per_program = [r for r in requirements if r.program_id is not None][:PROGRAM_REQUIREMENT_LIMIT]

    deadlines = (ProgramDeadline.query.join(Program).filter(Program.university_id == university.id,
                                                             ProgramDeadline.published())
                 .options(joinedload(ProgramDeadline.program)).order_by(ProgramDeadline.deadline).all())
    own_deadlines = (UniversityDeadline.query.filter(UniversityDeadline.university_id == university.id,
                                                     UniversityDeadline.published())
                     .order_by(UniversityDeadline.deadline).all())

    own_scholarships = (Scholarship.query.filter_by(university_id=university.id)
                        .options(joinedload(Scholarship.country), joinedload(Scholarship.university))
                        .order_by(Scholarship.name).all())
    country_scholarships = (Scholarship.query.filter(Scholarship.country_id == university.country_id,
                                                     Scholarship.university_id.is_(None))
                            .options(joinedload(Scholarship.country)).order_by(Scholarship.name).all())

    country_topics = {t for (t,) in db.session.query(CountryInfo.topic).filter_by(country_id=university.country_id)}
    info = {item.topic: item for item in UniversityInfo.query.filter_by(university_id=university.id).all()}
    field_names = list(fields)

    return {
        "counts": {"programs": len(rows), "fields": len(fields), "levels": len(levels),
                   "scholarships": len(own_scholarships) + len(country_scholarships)},
        "levels": [(lv, levels[lv]) for lv in LEVEL_ORDER if levels.get(lv)],
        "fields": fields.most_common(),
        "languages": [lang for lang, _ in _tokens(r[2] for r in rows).most_common()],
        "intake_months": [m for m in MONTHS if m in _tokens(r[3] for r in rows)],
        "programs": programs,
        "tuition": {"verified_programs": len(verified_tuition),
                    "min": min(verified_tuition) if verified_tuition else None,
                    "max": max(verified_tuition) if verified_tuition else None},
        "general_requirements": req_service.rows(general, profile, documents) if general else [],
        "program_requirements": req_service.rows(per_program, profile, documents) if per_program else [],
        "compared": profile is not None,
        "deadlines": deadlines,
        "university_deadlines": own_deadlines,
        "today": date.today(),
        "own_scholarships": own_scholarships[:SCHOLARSHIP_LIMIT],
        "country_scholarships": country_scholarships[:SCHOLARSHIP_LIMIT],
        "related_country": _related(university, field_names, same_country=True),
        "related_fields": _related(university, field_names, same_country=False),
        "country_topics": country_topics,
        "info": info,
        "link_groups": university.official_link_groups,
        "steps": GENERAL_STEPS,
    }


def structured(university):
    """Plain, JSON-friendly facts for a future university comparison."""
    data = summary(university)
    return {
        "name": university.name, "id": university.id, "country": university.country.name, "city": university.city,
        "type": university.institution_type, "verified": university.is_verified, "counts": data["counts"],
        "levels": dict(data["levels"]), "fields": dict(data["fields"]), "languages": data["languages"],
        "intake_months": data["intake_months"], "tuition": data["tuition"],
        "requirements": [{"kind": r.kind, "listed": r.listed, "verified": r.is_verified}
                         for r, *_ in data["general_requirements"]],
        "deadlines": [{"program": d.program.name, "intake": d.intake, "deadline": d.deadline.isoformat()}
                      for d in data["deadlines"]],
    }
