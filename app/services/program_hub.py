"""Program Intelligence: everything about one program, from existing records, in a fixed number of queries.

* Requirements: AdmissionRequirement rows for this program ("program-specific") and the university's
  university-wide rows ("general university requirements"), grouped by category (academic, language, degree,
  documents, other) and compared with the signed-in student's own profile and documents by
  services/requirements.py. Never an admission prediction.
* Tuition: the program's annual figure, shown only when the program record is verified (with its source
  and date). No averages, no conversions.
* Deadlines: ProgramDeadline rows and the university's own UniversityDeadline rows, shown only when verified and
  active.
* Scholarships: program-specific, university-wide and country-wide, each labelled with its scope.
* Preferences: the existing compare.preference_fit (field, degree, countries, budget) against the
  student's saved profile, shown as "N of M confirmed". Never a probability.
* Curriculum, other costs and the application procedure come from ProgramInfo, only when recorded.
"""
from datetime import date

from sqlalchemy import case
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models import (AdmissionRequirement, CountryInfo, Program, ProgramDeadline, ProgramInfo, Scholarship,
                        University, UniversityDeadline)
from app.services import compare as compare_service
from app.services import requirements as req_service

RELATED_LIMIT = 4
SCHOLARSHIP_LIMIT = 4

# General planning steps: not a description of this program's own procedure.
GENERAL_STEPS = (
    ("Check requirements", "Compare your background with the program's official entry and language requirements."),
    ("Prepare documents", "Transcripts, degree certificate, CV, statement of purpose, references, test results."),
    ("Check the intake", "Confirm which intake you are applying for."),
    ("Check the deadline", "Confirm the deadline for your applicant group on the official page."),
    ("Apply through the official channel", "Use the application route the university specifies."),
    ("Track your application", "Record it in Globify and follow up on decisions and conditions."),
    ("Prepare funding", "Apply for scholarships early: their deadlines can come before the program's."),
    ("Prepare your visa after admission", "Follow the official immigration guidance once you have an offer."),
)


def summary(program, profile=None, documents=None, submitted_application_id=None):
    """`profile`/`documents` are the signed-in student's own records (None for everyone else)."""
    university = program.university
    requirements = (AdmissionRequirement.query
                    .filter(AdmissionRequirement.university_id == university.id,
                            (AdmissionRequirement.program_id == program.id) | AdmissionRequirement.program_id.is_(None))
                    .order_by(AdmissionRequirement.program_id.is_(None), AdmissionRequirement.kind).all())
    specific = [r for r in requirements if r.program_id == program.id]
    general = [r for r in requirements if r.program_id is None]

    deadlines = (ProgramDeadline.query.filter(ProgramDeadline.program_id == program.id,
                                              ProgramDeadline.published())
                 .order_by(ProgramDeadline.deadline).all())
    university_deadlines = (UniversityDeadline.query.filter(UniversityDeadline.university_id == university.id,
                                                            UniversityDeadline.published())
                            .order_by(UniversityDeadline.deadline).all())

    scholarship_rows = (Scholarship.query
                        .filter((Scholarship.program_id == program.id)
                                | ((Scholarship.university_id == university.id) & Scholarship.program_id.is_(None))
                                | ((Scholarship.country_id == university.country_id)
                                   & Scholarship.university_id.is_(None) & Scholarship.program_id.is_(None)))
                        .options(joinedload(Scholarship.country), joinedload(Scholarship.university))
                        .order_by(Scholarship.name).all())
    scopes = {"Program-specific": [], "University-wide": [], "Country-wide": []}
    for s in scholarship_rows:
        scopes.setdefault(s.scope, []).append(s)

    info = {item.topic: item for item in ProgramInfo.query.filter_by(program_id=program.id).all()}
    country_topics = {t for (t,) in db.session.query(CountryInfo.topic).filter_by(country_id=university.country_id)}

    related = (Program.query.filter(Program.field == program.field, Program.id != program.id)
               .options(joinedload(Program.university).joinedload(University.country))
               .order_by(case((Program.degree_level == program.degree_level, 0), else_=1), Program.name)
               .limit(RELATED_LIMIT).all())

    layout = req_service.PROGRAM_LAYOUT
    specific_rows = req_service.rows(req_service.ordered(specific, layout), profile, documents, submitted_application_id)
    general_rows = req_service.rows(req_service.ordered(general, layout), profile, documents, submitted_application_id)
    fits = compare_service.preference_fit(program, profile) if profile is not None else []
    known = [f for f in fits if f.state in ("yes", "no")]

    return {
        "specific_requirements": specific_rows,
        "general_requirements": general_rows,
        "requirement_groups": req_service.group(specific_rows + general_rows, req_service.PROGRAM_LAYOUT),
        "requirement_sources": req_service.source_summary(requirements),
        "documents_checked": documents is not None,
        "compared": profile is not None,
        "deadlines": deadlines,
        "university_deadlines": university_deadlines,
        "today": date.today(),
        "intakes": [m.strip() for m in (program.intake or "").split(",") if m.strip()],
        "scholarships": {scope: rows[:SCHOLARSHIP_LIMIT] for scope, rows in scopes.items()},
        "scholarship_counts": {scope: len(rows) for scope, rows in scopes.items()},
        "info": info,
        "country_topics": country_topics,
        "related": related,
        "fits": fits,
        "fits_confirmed": sum(f.state == "yes" for f in known),
        "fits_checked": len(fits),
        "link_groups": program.official_link_groups,
        "steps": GENERAL_STEPS,
    }


def compare_facts(programs):
    """Facts for the comparison table, for up to a few programs, in three queries (no per-program queries)."""
    ids = [p.id for p in programs]
    uni_ids = {p.university_id for p in programs}
    deadlines = {}
    for d in (ProgramDeadline.query.filter(ProgramDeadline.program_id.in_(ids), ProgramDeadline.published())
              .order_by(ProgramDeadline.deadline)):
        deadlines.setdefault(d.program_id, []).append(d)
    reqs = {}
    for r in AdmissionRequirement.query.filter(AdmissionRequirement.university_id.in_(uni_ids)):
        reqs.setdefault(("p", r.program_id) if r.program_id else ("u", r.university_id), []).append(r)
    schol = {}
    for s in Scholarship.query.filter(Scholarship.program_id.in_(ids)
                                      | (Scholarship.university_id.in_(uni_ids) & Scholarship.program_id.is_(None))):
        key = ("p", s.program_id) if s.program_id else ("u", s.university_id)
        schol[key] = schol.get(key, 0) + 1
    return {p.id: {"deadlines": deadlines.get(p.id, []),
                   "requirements": reqs.get(("p", p.id), []) + reqs.get(("u", p.university_id), []),
                   "scholarships": schol.get(("p", p.id), 0) + schol.get(("u", p.university_id), 0)}
            for p in programs}
