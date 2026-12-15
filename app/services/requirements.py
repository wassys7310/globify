"""Requirements & eligibility: compare a student's OWN profile and documents with EXPLICITLY LISTED requirements.

This is never an admission or funding prediction. Each row only says how the student's recorded information
relates to one requirement as currently listed, and pages say so next to every comparison.

Statuses (every comparison returns exactly one)
-----------------------------------------------
Meets listed criterion          the recorded value satisfies the listed value on the same scale or test
Does not meet listed criterion  the recorded value is below (or above, for a maximum) the listed value
Information missing             the profile or documents lack what the comparison needs (never a failure)
Needs manual review             Globify cannot decide: different grading scale or test, text-only conditions,
                                prerequisites, financial rules, files that exist but have not been reviewed...
Requirement not specified       no requirement of this kind is recorded (used for whole categories)
Not applicable                  the listed requirement states it does not apply to the student's recorded
                                nationality or country (its exemption list)

Rules
-----
* Grades are compared only on the same grading scale. There is no conversion between scales (8.0/10 is never
  treated as 80%), and an unknown scale always means "Needs manual review".
* Language scores are compared only on the same test. "Planned" means not taken yet (information missing).
  A listed minimum per section is compared with the student's lowest section score on the same test.
* Previous degree levels use the explicit table DEGREE_RULES. A degree title never proves prerequisites:
  prerequisite rows are always "Needs manual review", and a field match is reported separately.
* Nationality compares the student's nationality and country with the listed entries, by name.
* Age is compared only when the listed requirement gives a limit; within a year of the limit it needs review,
  because the official call decides on which date age is counted.
* A document requirement looks at the student's documents in the linked category. A file existing is not
  proof it is valid: an unreviewed file "Needs manual review"; only a file reviewed in Globify "Meets".
* Unverified (or demo) requirements are compared the same way but are flagged and never presented as
  authoritative.
"""
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import and_, or_
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models import (AdmissionRequirement, Application, ApplicationStatus, Document, DocumentStatus, Program,
                        Scholarship, ScholarshipRequirement, ShortlistItem, University)
from app.models.requirement import CATEGORIES, DOCUMENT_KINDS, MAXIMUM_KINDS, OPERATORS, REQUIRED_LEVELS

MEETS = "Meets listed criterion"
NOT_MET = "Does not meet listed criterion"
MISSING = "Information missing"
MANUAL = "Needs manual review"
NOT_SPECIFIED = "Requirement not specified"
NOT_APPLICABLE = "Not applicable"
STATUSES = (MEETS, NOT_MET, MISSING, MANUAL, NOT_SPECIFIED, NOT_APPLICABLE)
NOT_COMPARABLE = MANUAL       # different grading scale or test: never converted
TONES = {MEETS: "success", NOT_MET: "warning", MISSING: "neutral", MANUAL: "info", NOT_SPECIFIED: "neutral",
         NOT_APPLICABLE: "neutral"}

# Document states shown next to document requirements (the existing review statuses, in plain words).
DOC_NOT_UPLOADED, DOC_UPLOADED, DOC_SUBMITTED, DOC_NEEDS_REVIEW = "Not uploaded", "Uploaded", "Submitted", "Needs review"
SUBMITTED_STATUSES = frozenset(ApplicationStatus.ORDER[ApplicationStatus.ORDER.index(ApplicationStatus.SUBMITTED):])

# Previous degree required -> {student's current education: (status, explanation)}. Anything else: manual review.
_ABOVE = "Your recorded education is above the listed level."
DEGREE_RULES = {
    "Secondary": {
        "High school": (MANUAL, "Your profile does not say whether you have completed secondary school."),
        "Bachelor's (in progress)": (MEETS, _ABOVE), "Bachelor's (completed)": (MEETS, _ABOVE),
        "Master's (in progress)": (MEETS, _ABOVE), "Master's (completed)": (MEETS, _ABOVE),
    },
    "Bachelor": {
        "High school": (NOT_MET, "A bachelor's degree is listed; your recorded education is high school."),
        "Bachelor's (in progress)": (MANUAL, "Your degree is in progress: check whether applicants who have not "
                                             "graduated yet are accepted."),
        "Bachelor's (completed)": (MEETS, ""),
        "Master's (in progress)": (MANUAL, "Check that you hold the listed degree."),
        "Master's (completed)": (MEETS, _ABOVE),
    },
    "Master": {
        "High school": (NOT_MET, "A master's degree is listed; your recorded education is high school."),
        "Bachelor's (in progress)": (NOT_MET, "A master's degree is listed; your recorded education is a bachelor's."),
        "Bachelor's (completed)": (NOT_MET, "A master's degree is listed; your recorded education is a bachelor's."),
        "Master's (in progress)": (MANUAL, "Your degree is in progress: check whether applicants who have not "
                                           "graduated yet are accepted."),
        "Master's (completed)": (MEETS, ""),
    },
}

# How pages group requirement kinds (see models.requirement.KIND_CATEGORY).
PROGRAM_LAYOUT = (("academic", ("academic",)), ("language", ("language",)), ("degree", ("degree",)),
                  ("documents", ("documents",)), ("other", ("nationality", "financial", "other")))
SCHOLARSHIP_LAYOUT = (("nationality", ("nationality",)), ("degree", ("degree",)), ("academic", ("academic",)),
                      ("language", ("language",)), ("financial", ("financial",)), ("other", ("other",)),
                      ("documents", ("documents",)))
NUMERIC_KINDS = ("gpa", "english", "work", "research", "age")     # kinds whose listed value is a number
TARGET_LIMIT = 40   # programs and scholarships checked at once (the student's own tracked and saved items)
SECTION_MISSING = ("Your overall score meets the listed minimum. Add your lowest section score to compare the "
                   "minimum for each section.")


def _num(value):
    try:
        return float(str(value).strip().replace(",", "."))
    except (TypeError, ValueError):
        return None


def _fmt(value):
    return f"{value:g}" if isinstance(value, (int, float)) else str(value)


def _get(profile, name):
    """Profile attribute or None; works for StudentProfile and the Finder's per-search values."""
    value = getattr(profile, name, None) if profile is not None else None
    return None if isinstance(value, str) and not value.strip() else value


# ---------------------------------------------------------------------------------------------
# One requirement
# ---------------------------------------------------------------------------------------------
@dataclass
class DocState:
    state: str
    detail: str
    tone: str
    title: str = None


@dataclass
class Check:
    requirement: object
    student: str
    status: str
    why: str = ""
    doc: DocState = None

    @property
    def tone(self):
        return TONES[self.status]

    @property
    def category(self):
        return self.requirement.category

    @property
    def unverified(self):
        return self.requirement.verification_state != "verified"

    @property
    def key(self):
        return type(self.requirement).__name__, self.requirement.id

    def __iter__(self):            # (requirement, student, status, tone, why), as earlier phases unpacked it
        return iter((self.requirement, self.student, self.status, self.tone, self.why))


def _gpa(r, p):
    gpa, scale = _get(p, "gpa"), _get(p, "gpa_scale")
    if gpa is None:
        return "Not provided", MISSING, "Add your grades to your profile to compare."
    student = _fmt(gpa) + (f" / {_fmt(scale)}" if scale else "")
    if r.min_value is None or not r.scale:
        return student, MANUAL, "No minimum grade on a stated grading scale is listed: read the requirement."
    if not scale:
        return student, MANUAL, "Your grading scale is not recorded, so grades cannot be compared."
    if float(scale) != float(r.scale):
        return student, MANUAL, (f"Different grading scale (yours out of {_fmt(float(scale))}, listed out of "
                                 f"{_fmt(r.scale)}): grades are not converted.")
    if float(gpa) >= r.min_value:
        return student, MEETS, ""
    return student, NOT_MET, "Below the listed minimum on the same grading scale."


def _english(r, p):
    test, score_text = _get(p, "english_test"), _get(p, "english_score")
    if not test:
        return "Not provided", MISSING, "Add your English test to your profile to compare."
    if test == "Planned":
        return "Not taken yet", MISSING, "Compare once you have a result."
    student = f"{test} {score_text}".strip() if score_text else test
    if r.min_value is None or not r.test:
        return student, MANUAL, "No minimum score for a named test is listed: read the requirement."
    if test == "Native / English-taught degree":
        return student, MANUAL, "Check whether the program accepts this instead of a test score."
    if test != r.test:
        return student, MANUAL, "Different test: scores are not converted."
    score = _num(score_text)
    if score is None:
        if score_text:
            return student, MANUAL, "Your recorded score is not a number that can be compared."
        return student, MISSING, "Add your overall score to compare."
    if score < r.min_value:
        return student, NOT_MET, "Overall score below the listed minimum."
    if r.min_section is not None:
        section = _get(p, "english_section_min")
        if section is None:
            return student, MISSING, SECTION_MISSING
        student = f"{student} (lowest section {_fmt(section)})"
        if float(section) < r.min_section:
            return student, NOT_MET, "A section score is below the listed minimum for each section."
    return student, MEETS, ""


def _years(r, p):
    years = _get(p, "work_experience_years")
    if years is None:
        return "Not provided", MISSING, "Add your work experience to your profile to compare."
    student = f"{_fmt(years)} year{'' if years == 1 else 's'}"
    if r.min_value is None:
        return student, MANUAL, "No number of years is listed: read the requirement."
    if r.at_most:
        return (student, MEETS, "") if float(years) <= r.min_value else (student, NOT_MET, "More years than listed.")
    return (student, MEETS, "") if float(years) >= r.min_value else (student, NOT_MET, "Fewer years than listed.")


def _mine(p):
    return [v for v in (_get(p, "nationality"), _get(p, "country")) if v]


def _nationality(r, p):
    listed = [n.lower() for n in r.entry_list]
    mine = _mine(p)
    if not mine:
        return "Not provided", MISSING, "Add your nationality to your profile to compare."
    shown = " / ".join(mine)
    if not listed:
        return shown, MANUAL, "The listed criterion has no list to compare with."
    if any(v.lower() in listed for v in mine):
        return shown, MEETS, ""
    return shown, NOT_MET, ("Your recorded nationality and country are not among the listed entries. If the source "
                            "lists groups or regions, check the official list.")


def _qualification(r, p):
    education = _get(p, "current_education")
    if r.required_level not in REQUIRED_LEVELS:
        return education or "—", MANUAL, "The degree requirement is described in text: check it yourself."
    if not education:
        return "Not provided", MISSING, "Add your current education to your profile to compare."
    status, why = DEGREE_RULES[r.required_level].get(education, (MANUAL, "Check your degree against the listing."))
    if r.description and status != NOT_MET:
        why = (why + " " if why else "") + "Any field or subject conditions are checked separately."
    return education, status, why


def _field(r, p):
    fields = [f.lower() for f in r.entry_list]
    mine = _get(p, "field_of_study")
    if not fields:
        return mine or "—", MANUAL, "The listed criterion has no fields to compare with."
    if not mine:
        return "Not provided", MISSING, "Add your field of study to your profile to compare."
    if mine.strip().lower() in fields:
        return mine, MEETS, "Your field of study is listed by name. Subject prerequisites are checked separately."
    return mine, MANUAL, ("Not one of the listed fields by name. Whether a related field is accepted is decided by "
                          "the provider.")


def _age(r, p):
    born = _get(p, "date_of_birth")
    if r.min_value is None:
        return "—", MANUAL, "No age limit is listed as a number: read the requirement."
    if not born:
        return "Not provided", MISSING, "Add your date of birth to your profile to compare."
    today = date.today()
    age = today.year - born.year - ((today.month, today.day) < (born.month, born.day))
    student, limit = f"{age} today", r.min_value
    clear_pass = age <= limit - 1 if r.at_most else age >= limit + 1
    clear_fail = age > limit + 1 if r.at_most else age < limit - 1
    note = "Based on your age today; the official call says on which date age is counted."
    if clear_pass:
        return student, MEETS, note
    if clear_fail:
        return student, NOT_MET, note
    return student, MANUAL, "Your age is within a year of the listed limit, so the date at which age is counted matters."


def doc_state(category, documents, submitted_application_id=None):
    """The student's documents in one category -> DocState, from the existing review statuses."""
    docs = (documents or {}).get(category, [])
    if not docs:
        return DocState(DOC_NOT_UPLOADED, "Not in your documents yet", "neutral")
    reviewed = [d for d in docs if d.status == DocumentStatus.VERIFIED]
    pending = [d for d in docs if d.status == DocumentStatus.PENDING]
    best = (reviewed or pending or docs)[0]
    if submitted_application_id and any(d.application_id == submitted_application_id for d in docs):
        return DocState(DOC_SUBMITTED, "Linked to your submitted application", "info", best.title)
    if reviewed:
        return DocState(DOC_UPLOADED, "Reviewed in Globify", "success", best.title)
    if pending:
        return DocState(DOC_UPLOADED, "Uploaded, not reviewed yet", "info", best.title)
    return DocState(DOC_NEEDS_REVIEW, "Changes requested by your adviser", "warning", best.title)


def _document(r, documents, submitted_application_id):
    if r.kind != "document":
        return "—", MANUAL, "Prepare it as the source describes; you can keep it in your documents under Other.", None
    if not r.document_category:
        return "—", MANUAL, "Not linked to a document category: check your documents yourself.", None
    if documents is None:
        return "—", MANUAL, "Check your documents.", None
    state = doc_state(r.document_category, documents, submitted_application_id)
    docs = documents.get(r.document_category, [])
    if state.state == DOC_NOT_UPLOADED:
        return state.state, MISSING, "Not in your documents yet.", state
    if any(d.status == DocumentStatus.VERIFIED for d in docs):
        return state.state, MEETS, ("A reviewed file in this category is in your documents. The provider still checks "
                                    "format, certification and translation."), state
    if state.state == DOC_NEEDS_REVIEW:
        return state.state, MANUAL, "Your adviser asked for changes to this document.", state
    return state.state, MANUAL, "Uploaded but not reviewed yet: a file existing does not confirm it meets the requirement.", state


def _exempt(r, profile):
    exempt = [e.lower() for e in r.exemption_list]
    return next((v for v in _mine(profile) if v.lower() in exempt), None) if exempt else None


def _unsupported_comparison(r):
    """An explanation when the listed comparison cannot be applied, else None. The model only accepts ">=" and
    "<=", but rows written by other tools (or older data) could hold anything."""
    if r.kind not in NUMERIC_KINDS:
        return None
    operator = r.operator or ">="
    if operator not in OPERATORS:
        return f"The listed comparison ({operator}) is not supported, so it is not compared automatically."
    if operator == "<=" and r.kind not in MAXIMUM_KINDS:
        return "Listed as a maximum, which is not compared automatically for this kind of requirement."
    return None


def check(requirement, profile, documents=None, submitted_application_id=None):
    """Compare one requirement with the student's own information -> Check."""
    r, kind = requirement, requirement.kind
    exempt = _exempt(r, profile)
    if exempt:
        return Check(r, exempt, NOT_APPLICABLE, f"The listed requirement does not apply to applicants from {exempt}.")
    unsupported = _unsupported_comparison(r)
    if unsupported:
        return Check(r, "—", MANUAL, unsupported + " Read the requirement on the official page.")
    doc = None
    if kind == "gpa":
        student, status, why = _gpa(r, profile)
    elif kind == "english":
        student, status, why = _english(r, profile)
    elif kind == "work":
        student, status, why = _years(r, profile)
    elif kind == "nationality":
        student, status, why = _nationality(r, profile)
    elif kind == "qualification":
        student, status, why = _qualification(r, profile)
    elif kind == "field":
        student, status, why = _field(r, profile)
    elif kind == "prerequisite":
        student, status, why = (_get(profile, "field_of_study") or "—", MANUAL,
                                "Specific prerequisites (courses, credits) are not checked automatically, even when "
                                "your field of study matches.")
    elif kind == "age":
        student, status, why = _age(r, profile)
    elif kind == "research":
        student, status, why = ("Not recorded in your profile", MANUAL,
                                "Globify does not record research experience: check it against the requirement.")
    elif kind == "financial":
        student, status, why = ("—", MANUAL, "Not compared automatically: the provider assesses financial "
                                             "requirements such as proof of funds.")
    elif kind in DOCUMENT_KINDS:
        student, status, why, doc = _document(r, documents, submitted_application_id)
    else:
        student, status, why = "—", MANUAL, "Not compared automatically: read the condition."
    if r.exemption_list and status == NOT_MET and not _mine(profile):
        status, why = MISSING, "Exemptions are listed: add your nationality to see whether one applies."
    return Check(r, student, status, why, doc)


def compare(requirement, profile):
    """(student value, status, explanation) for one requirement (documents are not looked up)."""
    result = check(requirement, profile)
    return result.student, result.status, result.why


def ordered(requirements, layout):
    """Requirements in the page's category order (academic, language, ...), then by kind and id."""
    rank = {category: i for i, (_key, categories) in enumerate(layout) for category in categories}
    return sorted(requirements, key=lambda r: (rank.get(r.category, len(rank)), r.kind, r.id or 0))


def rows(requirements, profile, documents=None, submitted_application_id=None):
    return [check(r, profile, documents, submitted_application_id) for r in requirements]


def group(items, layout):
    """[(key, label, [items])] in the layout's order, including empty groups (shown as "not specified")."""
    out = []
    for key, categories in layout:
        out.append((key, CATEGORIES[key], [i for i in items if i.category in categories]))
    return out


def source_summary(requirements):
    """Counts of verified / unverified / demo requirements, and how many have no official source."""
    states = [r.verification_state for r in requirements]
    return {"total": len(states), "verified": states.count("verified"), "unverified": states.count("unverified"),
            "demo": states.count("demo"), "no_source": sum(1 for r in requirements if not r.official_url)}


# ---------------------------------------------------------------------------------------------
# The signed-in student's documents (category, status and application only: never file contents)
# ---------------------------------------------------------------------------------------------
def documents_for(student_id):
    """{category: [rows with .status, .application_id, .title]} for ONE student's own documents (one query)."""
    out = {}
    for row in (db.session.query(Document.category, Document.status, Document.application_id, Document.title)
                .filter(Document.student_id == student_id).order_by(Document.uploaded_at.desc())):
        out.setdefault(row.category, []).append(row)
    return out


# ---------------------------------------------------------------------------------------------
# Batched requirement facts for lists (Finder cards, program lists): one query, never one per program
# ---------------------------------------------------------------------------------------------
def program_requirements(programs):
    """{program id: [AdmissionRequirement]} (program-specific first, then university-wide)."""
    programs = list(programs)
    if not programs:
        return {}
    ids, unis = [p.id for p in programs], {p.university_id for p in programs}
    specific, general = {}, {}
    for r in (AdmissionRequirement.query
              .filter(or_(AdmissionRequirement.program_id.in_(ids),
                          and_(AdmissionRequirement.program_id.is_(None), AdmissionRequirement.university_id.in_(unis))))
              .order_by(AdmissionRequirement.kind, AdmissionRequirement.id)):
        if r.program_id:
            specific.setdefault(r.program_id, []).append(r)
        else:
            general.setdefault(r.university_id, []).append(r)
    return {p.id: specific.get(p.id, []) + general.get(p.university_id, []) for p in programs}


def data_status(requirements):
    """How complete the recorded requirement data is for one program (never a judgement of the program)."""
    summary = source_summary(requirements)
    kinds = {r.kind for r in requirements}
    has_academic, has_language = bool(kinds & {"gpa", "qualification"}), "english" in kinds
    if not requirements:
        state, label, tone = "unavailable", "Requirement data unavailable", "neutral"
    elif not (has_academic and has_language):
        state, label, tone = "incomplete", "Incomplete requirement data", "warning"
    elif summary["verified"] == summary["total"]:
        state, label, tone = "verified", "Verified requirements", "success"
    else:
        state, label, tone = "published", "Published requirements, not all verified", "info"
    return {"state": state, "label": label, "tone": tone, "academic": has_academic, "language": has_language,
            **summary}


# ---------------------------------------------------------------------------------------------
# The student's requirement checker: their tracked and saved programs and scholarships
# ---------------------------------------------------------------------------------------------
@dataclass
class Target:
    kind: str                       # "program" or "scholarship"
    record: object
    checks: list
    tracked: bool = False
    saved: bool = False
    application_id: int = None

    @property
    def layout(self):
        return PROGRAM_LAYOUT if self.kind == "program" else SCHOLARSHIP_LAYOUT

    @property
    def groups(self):
        return group(self.checks, self.layout)

    @property
    def counts(self):
        out = OrderedDict((s, 0) for s in STATUSES)
        for c in self.checks:
            out[c.status] += 1
        return out

    @property
    def unverified(self):
        return sum(1 for c in self.checks if c.unverified)

    @property
    def label(self):
        """Programs share names across universities, so their label names the university too."""
        r = self.record
        return f"{r.name} ({r.university.name})" if self.kind == "program" else r.name

    @property
    def link(self):
        """(endpoint, params) of the record's requirements on its public page."""
        if self.kind == "program":
            return "programs.detail", {"program_id": self.record.id, "_anchor": "requirements-title"}
        return "scholarships.detail", {"scholarship_id": self.record.id, "_anchor": "eligibility-title"}

    @property
    def url(self):
        from flask import url_for
        endpoint, params = self.link
        return url_for(endpoint, **params)

    @property
    def official_url(self):
        r = self.record
        return getattr(r, "application_url", None) or r.official_url


@dataclass
class Action:
    """One next step. Internal links are stored as (endpoint, params) and built when a page renders them, so the
    checklist can also be computed outside a request (tests, background jobs)."""
    key: str
    title: str
    detail: str
    endpoint: str = None
    params: dict = field(default_factory=dict)
    href: str = None                 # an official (external) page
    application_id: int = None
    needed_for: list = field(default_factory=list)
    task: object = None

    @property
    def external(self):
        return self.href is not None

    @property
    def url(self):
        if self.href:
            return self.href
        from flask import url_for
        return url_for(self.endpoint, **self.params)


@dataclass
class Report:
    targets: list
    totals: dict
    documents: list
    actions: list
    truncated: bool = False
    program_count: int = 0
    scholarship_count: int = 0

    @property
    def has_targets(self):
        return bool(self.targets)

    @property
    def checked(self):
        return self.totals["checked"]


PROFILE_ACTIONS = {
    # kind -> (key, title, wizard step)
    "gpa": ("req:profile:academic", "Add your academic grades and grading scale", 3),
    "english": ("req:profile:english", "Record your language test scores", 4),
    "nationality": ("req:profile:nationality", "Add your nationality", 1),
    "qualification": ("req:profile:education", "Add your current education", 2),
    "field": ("req:profile:field", "Add your field of study", 2),
    "work": ("req:profile:work", "Add your work experience", 5),
    "age": ("req:profile:dob", "Add your date of birth", 1),
}
DOCUMENT_ACTIONS = {
    "transcript": "Upload your transcript", "degree_certificate": "Upload your degree certificate",
    "lor": "Request recommendation letters", "cv": "Upload your CV",
    "sop": "Write and upload your statement of purpose", "passport": "Upload a copy of your passport",
    "english_test": "Upload your language test report", "financial": "Upload your financial documents",
}


def _targets(student_id):
    """(programs [(id, tracked, saved, application_id)], scholarships [(id)]) for one student, bounded."""
    tracked = {pid: (aid, status) for aid, pid, status in db.session.query(
        Application.id, Application.program_id, Application.status)
        .filter(Application.student_id == student_id, Application.status.notin_(ApplicationStatus.CLOSED))
        .order_by(Application.updated_at.desc())}
    saved_programs, saved_scholarships = [], []
    for pid, sid in (db.session.query(ShortlistItem.program_id, ShortlistItem.scholarship_id)
                     .filter(ShortlistItem.student_id == student_id,
                             ShortlistItem.item_type.in_(("program", "scholarship")))
                     .order_by(ShortlistItem.created_at.desc())):
        if pid:
            saved_programs.append(pid)
        elif sid:
            saved_scholarships.append(sid)
    program_ids = list(OrderedDict.fromkeys(list(tracked) + saved_programs))
    return tracked, set(saved_programs), program_ids, saved_scholarships


def student_report(student_id, profile, with_tasks=True):
    """Everything the requirement checker and the dashboard summary need, in a fixed number of queries."""
    tracked, saved_programs, program_ids, scholarship_ids = _targets(student_id)
    truncated = len(program_ids) > TARGET_LIMIT or len(scholarship_ids) > TARGET_LIMIT
    program_ids, scholarship_ids = program_ids[:TARGET_LIMIT], scholarship_ids[:TARGET_LIMIT]
    documents = documents_for(student_id) if (program_ids or scholarship_ids) else {}

    targets = []
    if program_ids:
        found = {p.id: p for p in Program.query.filter(Program.id.in_(program_ids))
                 .options(joinedload(Program.university).joinedload(University.country))}
        programs = [found[i] for i in program_ids if i in found]
        reqs = program_requirements(programs)
        for p in programs:
            app_id, status = tracked.get(p.id, (None, None))
            submitted = app_id if status in SUBMITTED_STATUSES else None
            targets.append(Target("program", p, rows(ordered(reqs[p.id], PROGRAM_LAYOUT), profile, documents, submitted),
                                  tracked=p.id in tracked, saved=p.id in saved_programs, application_id=app_id))
    if scholarship_ids:
        found = {s.id: s for s in Scholarship.query.filter(Scholarship.id.in_(scholarship_ids))
                 .options(joinedload(Scholarship.country), joinedload(Scholarship.university))}
        criteria = {}
        for c in (ScholarshipRequirement.query.filter(ScholarshipRequirement.scholarship_id.in_(list(found)))
                  .order_by(ScholarshipRequirement.kind, ScholarshipRequirement.id)):
            criteria.setdefault(c.scholarship_id, []).append(c)
        for sid in scholarship_ids:
            if sid in found:
                targets.append(Target("scholarship", found[sid],
                                      rows(ordered(criteria.get(sid, []), SCHOLARSHIP_LAYOUT), profile, documents),
                                      saved=True))

    # Each requirement record is counted once, even when it applies to several saved programs.
    unique = OrderedDict()
    for t in targets:
        for c in t.checks:
            unique.setdefault(c.key, c)
    checks = list(unique.values())
    doc_needs = OrderedDict()
    for t in targets:
        for c in t.checks:
            if c.requirement.kind == "document" and c.requirement.document_category and c.doc is not None:
                need = doc_needs.setdefault(c.requirement.document_category,
                                            {"category": c.requirement.document_category,
                                             "label": c.requirement.document_label, "state": c.doc, "for": []})
                if t.label not in need["for"]:
                    need["for"].append(t.label)
    totals = {
        "checked": len(checks),
        "met": sum(c.status == MEETS for c in checks),
        "not_met": sum(c.status == NOT_MET for c in checks),
        "missing": sum(c.status == MISSING and c.requirement.kind not in DOCUMENT_KINDS for c in checks),
        "documents_missing": sum(1 for n in doc_needs.values() if n["state"].state == DOC_NOT_UPLOADED),
        "manual": sum(c.status == MANUAL for c in checks),
        "not_applicable": sum(c.status == NOT_APPLICABLE for c in checks),
        "unverified": sum(c.unverified for c in checks),
    }
    report = Report(targets=targets, totals=totals, documents=list(doc_needs.values()), actions=[],
                    truncated=truncated, program_count=sum(t.kind == "program" for t in targets),
                    scholarship_count=sum(t.kind == "scholarship" for t in targets))
    report.actions = actions_for(report, profile)
    if with_tasks and report.actions:
        from app.services import tasks as task_service
        existing = task_service.by_source_keys(student_id, [a.key for a in report.actions])
        for a in report.actions:
            a.task = existing.get(a.key)
    return report


def actions_for(report, profile):
    """Next steps derived from the report: missing profile data, missing documents, requirements to check on the
    official page. Each has a stable key so it becomes at most one task."""
    actions = OrderedDict()

    def add(key, title, detail, endpoint=None, params=None, href=None, target=None, application_id=None):
        action = actions.setdefault(key, Action(key, title[:160], detail, endpoint, params or {}, href, application_id))
        if target and target not in action.needed_for:
            action.needed_for.append(target)

    for t in report.targets:
        name = t.label
        for c in t.checks:
            kind = c.requirement.kind
            if c.status == MISSING and kind in PROFILE_ACTIONS:
                key, title, step = PROFILE_ACTIONS[kind]
                if kind == "english" and _get(profile, "english_test") == "Planned":
                    title = "Record your language test score once you have it"
                elif kind == "english" and c.why == SECTION_MISSING:
                    key, title = "req:profile:english_section", "Record your lowest language test section score"
                add(key, title, "Needed to compare a listed requirement with your profile.",
                    "student.profile_step", {"step": step}, target=name)
            elif kind == "document" and c.doc is not None and c.doc.state in (DOC_NOT_UPLOADED, DOC_NEEDS_REVIEW):
                category, label = c.requirement.document_category, c.requirement.document_label
                if c.doc.state == DOC_NOT_UPLOADED:
                    add(f"req:doc:{category}", DOCUMENT_ACTIONS.get(category, f"Upload your {label.lower()}"),
                        "Listed as an optional document." if c.requirement.optional else "Listed as a required document.",
                        "student.documents", {"category": category, "_anchor": "upload-title"}, target=name)
                else:
                    add(f"req:docfix:{category}", f"Update your {label.lower()} (changes requested)",
                        "Your adviser asked for changes to this document.",
                        "student.documents", {"_anchor": f"cat-{category}"}, target=name)
    for t in report.targets:
        name, kind, rid = t.label, t.kind, t.record.id
        endpoint, params = t.link
        official = t.official_url if (t.official_url or "").lower().startswith(("https://", "http://")) else None
        if t.unverified:
            n = t.unverified
            add(f"req:verify:{kind}:{rid}", f"Review unverified requirements: {name}",
                f"{n} listed requirement{'s are' if n != 1 else ' is'} not verified against the official source yet. "
                f"Confirm on the official page before relying on {'them' if n != 1 else 'it'}.",
                endpoint, params, href=official, target=name, application_id=t.application_id)
        manual = t.counts[MANUAL]
        if manual or not t.checks:
            reason = (f"{manual} requirement{'s need' if manual != 1 else ' needs'} manual review." if manual
                      else "No structured requirements are recorded in Globify.")
            add(f"req:official:{kind}:{rid}", f"Check the official application page: {name}",
                f"{reason} The official page is the authoritative source.", endpoint, params, href=official,
                target=name, application_id=t.application_id)
    return list(actions.values())


def add_tasks(user, report, keys):
    """Create tasks for the chosen actions through the existing task service. Actions that already have a task
    (any status) are skipped, so repeating the request never duplicates tasks. Returns (created, skipped)."""
    from app.services import tasks as task_service

    wanted = set(keys)
    created = skipped = 0
    for action in report.actions:
        if action.key not in wanted:
            continue
        if action.task is not None:
            skipped += 1
            continue
        where = f" Official page: {action.href}" if action.external else ""
        description = (f"{action.detail} For: {', '.join(action.needed_for)}." if action.needed_for else action.detail)
        action.task = task_service.create(user.id, user, title=action.title, description=description + where,
                                          application_id=action.application_id, source_key=action.key)
        created += 1
    return created, skipped
