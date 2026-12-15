"""Phase 8 - Requirements & Eligibility Intelligence.

One comparison service (services/requirements.py) for program and scholarship requirements, with six explicit
statuses, no score conversion, document status from the existing document records, an action checklist built on
the existing task service (no duplicates), a dashboard summary, Finder and Scholarship Finder integration, admin
management with audit logging, and privacy boundaries. Numbers in comments refer to the Phase 8 test list."""
import html as html_lib
import re
from datetime import date

import pytest
from sqlalchemy import event

from app.extensions import db
from app.models import (AdmissionRequirement, Application, ApplicationStatus, AuditLog, Country, Document,
                        DocumentStatus, Program, Role, Scholarship, ScholarshipRequirement, ShortlistItem,
                        StudentProfile, Task, TaskStatus, University)
from app.services import requirements as req
from seed import seed_catalog, seed_content
from tests.conftest import login, make_user

TODAY = date.today()
VERIFIED = {"is_demo": False, "last_verified": date(2026, 9, 1), "official_url": "https://example.org/admissions",
            "source_label": "Official admissions page"}


# ---------------------------------------------------------------------------------------------
# Fixtures and helpers
# ---------------------------------------------------------------------------------------------
@pytest.fixture
def site(app):
    seed_catalog()
    seed_content()
    db.session.commit()


@pytest.fixture
def program(site):
    return Program.query.join(University).filter(University.short_name == "PoliMi").order_by(Program.id).first()


@pytest.fixture
def reqs(program):
    """A mix of program-specific requirements in every state of verification."""
    u = program.university
    rows = {
        "gpa": AdmissionRequirement(university=u, program=program, kind="gpa", min_value=3.0, scale=4, **VERIFIED),
        "english": AdmissionRequirement(university=u, program=program, kind="english", test="IELTS", min_value=6.5,
                                        min_section=6.0),                                # demo data
        "degree": AdmissionRequirement(university=u, program=program, kind="qualification", required_level="Bachelor",
                                       description="in a related field", is_demo=False),  # real but unverified
        "field": AdmissionRequirement(university=u, program=program, kind="field",
                                      description="Computer Science\nComputer Engineering"),
        "prereq": AdmissionRequirement(university=u, program=program, kind="prerequisite",
                                       description="Calculus and linear algebra (12 ECTS)"),
        "transcript": AdmissionRequirement(university=u, program=program, kind="document",
                                           document_category="transcript"),
        "lor": AdmissionRequirement(university=u, program=program, kind="document", document_category="lor",
                                    description="Two recommendation letters", is_required=False),
    }
    db.session.add_all(rows.values())
    db.session.commit()
    return rows


@pytest.fixture
def sch(site):
    italy = Country.query.filter_by(name="Italy").one()
    s = Scholarship(name="Test Excellence Award", slug="test-excellence-award", country=italy, degree_levels="Master",
                    fields="All fields", status="open", provider="Test Foundation",
                    official_url="https://example.org/award", application_url="https://example.org/award/apply")
    db.session.add(s)
    db.session.commit()
    return s


@pytest.fixture
def criteria(sch):
    rows = {
        "nationality": ScholarshipRequirement(scholarship=sch, kind="nationality", description="Indian\nPakistani",
                                              **VERIFIED),
        "degree": ScholarshipRequirement(scholarship=sch, kind="qualification", required_level="Bachelor",
                                         **VERIFIED),
        "gpa": ScholarshipRequirement(scholarship=sch, kind="gpa", min_value=8, scale=10, **VERIFIED),
        "english": ScholarshipRequirement(scholarship=sch, kind="english", test="TOEFL", min_value=90, **VERIFIED),
        "financial": ScholarshipRequirement(scholarship=sch, kind="financial", description="Family income limit"),
        "cv": ScholarshipRequirement(scholarship=sch, kind="document", document_category="cv"),
    }
    db.session.add_all(rows.values())
    db.session.commit()
    return rows


def _student(email="stu@test.io", **profile):
    user = make_user(Role.STUDENT, email, "Sam Student")
    p = StudentProfile.query.filter_by(user_id=user.id).one()
    for k, v in profile.items():
        setattr(p, k, v)
    db.session.commit()
    return user


COMPLETE = dict(gpa=3.4, gpa_scale=4, english_test="IELTS", english_score="7.0", english_section_min=6.5,
                current_education="Bachelor's (completed)", field_of_study="Computer Science", nationality="Indian",
                date_of_birth=date(2000, 5, 1), work_experience_years=2, preferred_degree="Master",
                preferred_countries="Italy")


def _client(app, email="stu@test.io"):
    c = app.test_client()
    login(c, email)
    return c


def _doc(user, category, status=DocumentStatus.PENDING, application_id=None, title=None):
    d = Document(student_id=user.id, category=category, title=title or f"My {category}",
                 original_filename=f"{category}.pdf", stored_filename=f"{user.id}/{category}-{status}-{application_id}.pdf",
                 status=status, application_id=application_id, size_bytes=10)
    db.session.add(d)
    db.session.commit()
    return d


def _save(user, program=None, scholarship=None):
    if program is not None:
        db.session.add(ShortlistItem(student_id=user.id, item_type="program", program_id=program.id))
    if scholarship is not None:
        db.session.add(ShortlistItem(student_id=user.id, item_type="scholarship", scholarship_id=scholarship.id))
    db.session.commit()


def _get(client, url, status=200):
    r = client.get(url)
    assert r.status_code == status, (url, r.status_code)
    return r.get_data(as_text=True)


def _section(html, sid):
    start = html.find(f'id="{sid}-title"')
    assert start != -1, sid
    end = html.find('<section class="hub-section', start)
    return html[start:end if end != -1 else None]


def _text(html):
    return " ".join(html_lib.unescape(re.sub(r"<[^>]+>", " ", html)).split())


def _status(requirement, **profile):
    return req.check(requirement, StudentProfile(**profile)).status


# ---------------------------------------------------------------------------------------------
# 1, 14-17. Program requirements rendering, sources and verification
# ---------------------------------------------------------------------------------------------
def test_program_requirements_render_by_category_for_visitors(client, program, reqs):
    html = _section(_get(client, f"/programs/{program.id}"), "requirements")
    text = _text(html)
    for label in ("Academic requirements", "Language requirements", "Degree prerequisites", "Required documents",
                  "Other explicit conditions"):
        assert label in text
    assert "At least 3 on a 4 scale" in text and "IELTS 6.5, at least 6 in each section" in text
    assert "Bachelor's degree · in a related field" in text and "Computer Science, Computer Engineering" in text
    assert "Calculus and linear algebra (12 ECTS)" in text and "Two recommendation letters" in text
    assert "Optional" in text                                  # the recommendation letters are listed as optional
    # A category with nothing recorded says so; it is never filled in.
    other = text.split("Other explicit conditions", 1)[1]
    assert other.lstrip().startswith("Requirement not specified")
    assert "Your profile" not in text and "Sign in as a student" in text and "not an admission decision" in text.lower()


def test_requirement_source_and_verification_states(client, program, reqs):
    html = _section(_get(client, f"/programs/{program.id}"), "requirements")
    text = _text(html)
    # 14. Source name and link; 15. Verified with its date; 16. Unverified and demo are distinct; 17. no source
    assert 'href="https://example.org/admissions"' in html and "Official admissions page" in text
    assert "Verified Last verified 01 Sep 2026" in text
    assert "Unverified" in text and "Demo data" in text
    assert "No official source recorded" in text
    assert "7 listed requirements: 1 verified, 1 unverified, 5 demo data." in text
    assert "6 without an official source." in text and "not authoritative" in text


def test_verification_state_is_explicit(app):
    r = AdmissionRequirement(kind="gpa", is_demo=True)
    assert r.verification_state == "demo"
    r.is_demo = False
    assert r.verification_state == "unverified"          # real record, not checked against its source yet
    r.last_verified, r.official_url = TODAY, "https://example.org"
    assert r.verification_state == "verified"


def test_unverified_requirements_are_flagged_for_students(app, program, reqs):
    _student(**COMPLETE)
    text = _text(_section(_get(_client(app), f"/programs/{program.id}"), "requirements"))
    assert text.count("confirm it on the official page before relying on it.") == 6     # all but the verified one
    assert "Unverified: confirm it on the official page" in text and "Demo data: confirm it on the official page" in text


def test_missing_requirements_are_stated_plainly(client, app, program):
    text = _text(_section(_get(client, f"/programs/{program.id}"), "requirements"))
    assert "Requirement information unavailable." in text and "At a glance" not in text
    user = _student(**COMPLETE)
    _save(user, program=program)
    text = _text(_get(_client(app), "/student/requirements"))
    assert "Requirement information unavailable. Check the official page." in text
    assert "No structured requirements are recorded in Globify" in text     # and an action to check the source


# ---------------------------------------------------------------------------------------------
# 2. Scholarship requirements rendering
# ---------------------------------------------------------------------------------------------
def test_scholarship_requirements_render(client, sch, criteria):
    html = _get(client, f"/scholarships/{sch.id}")
    text = _text(_section(html, "eligibility"))
    for label in ("Nationality requirements", "Degree prerequisites", "Academic requirements",
                  "Language requirements", "Financial requirements", "Required documents"):
        assert label in text
    assert "Indian, Pakistani" in text and "Bachelor's degree" in text and "At least 8 on a 10 scale" in text
    assert "TOEFL 90" in text and "Family income limit" in text
    assert "Other explicit conditions Requirement not specified" in text
    assert "6 listed requirements: 4 verified, 0 unverified, 2 demo data." in text
    assert "CV" in _text(_section(html, "documents"))
    assert "Your profile" not in text


# ---------------------------------------------------------------------------------------------
# 3-10. Comparison rules
# ---------------------------------------------------------------------------------------------
def test_requirement_comparison_on_the_program_page(app, program, reqs):
    _student(**COMPLETE)
    text = _text(_section(_get(_client(app), f"/programs/{program.id}"), "requirements"))
    assert "3.4 / 4 Meets listed criterion" in text
    assert "IELTS 7.0 (lowest section 6.5) Meets listed criterion" in text
    assert "Bachelor's (completed) Meets listed criterion" in text
    assert "Computer Science Meets listed criterion" in text
    assert "Computer Science Needs manual review Specific prerequisites" in text      # prerequisites never assumed
    assert "not an admission decision" in text.lower()


def test_missing_profile_information_is_not_a_failure(app, program, reqs, sch, criteria):
    _student()                                                # empty profile (country India only)
    c = _client(app)
    text = _text(_section(_get(c, f"/programs/{program.id}"), "requirements"))
    assert text.count("Information missing") >= 4
    assert "Does not meet listed criterion" not in text and "Meets listed criterion" not in text
    match = _text(_section(_get(c, f"/scholarships/{sch.id}"), "match"))
    assert "Missing information" in match and "never means you are not eligible" in match


def test_academic_score_comparison(app):
    rule = AdmissionRequirement(kind="gpa", min_value=3.0, scale=4)
    assert _status(rule, gpa=3.0, gpa_scale=4) == req.MEETS
    assert _status(rule, gpa=2.9, gpa_scale=4) == req.NOT_MET
    assert _status(rule) == req.MISSING
    assert req.check(AdmissionRequirement(kind="gpa", description="Good grades"),
                     StudentProfile(gpa=3.5, gpa_scale=4)).status == req.MANUAL      # no listed minimum


def test_incompatible_grading_scales_are_never_converted(app):
    eighty_percent = AdmissionRequirement(kind="gpa", min_value=80, scale=100)
    result = req.check(eighty_percent, StudentProfile(gpa=8.0, gpa_scale=10))
    assert result.status == req.MANUAL == req.NOT_COMPARABLE and "not converted" in result.why
    # Even a far higher grade on another scale is not treated as meeting it.
    assert _status(eighty_percent, gpa=9.9, gpa_scale=10) == req.MANUAL
    unknown = req.check(eighty_percent, StudentProfile(gpa=85))                     # student scale unknown
    assert unknown.status == req.MANUAL and "scale is not recorded" in unknown.why
    assert _status(AdmissionRequirement(kind="gpa", min_value=3), gpa=3.5, gpa_scale=4) == req.MANUAL


def test_language_score_comparison(app):
    ielts = AdmissionRequirement(kind="english", test="IELTS", min_value=6.5)
    assert _status(ielts, english_test="IELTS", english_score="6.5") == req.MEETS
    assert _status(ielts, english_test="IELTS", english_score="6.0") == req.NOT_MET
    assert _status(ielts, english_test="TOEFL", english_score="110") == req.MANUAL       # different test
    assert req.check(ielts, StudentProfile(english_test="Planned")).student == "Not taken yet"
    assert _status(ielts, english_test="Planned") == req.MISSING
    assert _status(ielts, english_test="IELTS") == req.MISSING                          # no score yet
    assert _status(ielts, english_test="Native / English-taught degree") == req.MANUAL
    sections = AdmissionRequirement(kind="english", test="IELTS", min_value=6.5, min_section=6.0)
    assert _status(sections, english_test="IELTS", english_score="7.0") == req.MISSING   # lowest section unknown
    assert _status(sections, english_test="IELTS", english_score="7.0", english_section_min=5.5) == req.NOT_MET
    assert _status(sections, english_test="IELTS", english_score="7.0", english_section_min=6.0) == req.MEETS


def test_nationality_restrictions_and_exemptions(app):
    rule = ScholarshipRequirement(kind="nationality", description="Indian\nPakistani")
    assert _status(rule, nationality="Indian") == req.MEETS
    assert _status(rule, nationality="Kenyan", country="Kenya") == req.NOT_MET
    assert _status(rule) == req.MISSING
    exempt = AdmissionRequirement(kind="english", test="IELTS", min_value=6.5, exemptions="United Kingdom\nIreland")
    result = req.check(exempt, StudentProfile(nationality="Irish", country="Ireland"))
    assert result.status == req.NOT_APPLICABLE and "does not apply to applicants from Ireland" in result.why
    assert _status(exempt, country="India", english_test="IELTS", english_score="7") == req.MEETS


def test_degree_prerequisites_are_never_inferred_from_a_title(app):
    bachelor = AdmissionRequirement(kind="qualification", required_level="Bachelor")
    assert _status(bachelor, current_education="Bachelor's (completed)") == req.MEETS
    assert _status(bachelor, current_education="Bachelor's (in progress)") == req.MANUAL
    assert _status(bachelor, current_education="High school") == req.NOT_MET
    assert _status(bachelor, current_education="Other") == req.MANUAL
    assert _status(bachelor) == req.MISSING
    master = AdmissionRequirement(kind="qualification", required_level="Master")
    assert _status(master, current_education="Bachelor's (completed)") == req.NOT_MET
    # A Computer Science degree does not prove that subject prerequisites are satisfied.
    prereq = AdmissionRequirement(kind="prerequisite", description="Algorithms, 6 ECTS")
    assert _status(prereq, field_of_study="Computer Science", current_education="Master's (completed)") == req.MANUAL
    field = AdmissionRequirement(kind="field", description="Computer Science")
    assert _status(field, field_of_study="computer science") == req.MEETS
    assert _status(field, field_of_study="Software Engineering") == req.MANUAL        # related fields: provider decides
    assert _status(AdmissionRequirement(kind="qualification", description="A relevant degree"),
                   current_education="Bachelor's (completed)") == req.MANUAL           # text only: not judged


def test_age_limits_need_review_near_the_limit(app):
    rule = ScholarshipRequirement(kind="age", min_value=35, operator="<=")
    born = lambda years: date(TODAY.year - years, 1, 1)                               # noqa: E731
    assert _status(rule, date_of_birth=born(25)) == req.MEETS
    assert _status(rule, date_of_birth=born(40)) == req.NOT_MET
    assert _status(rule, date_of_birth=born(35)) == req.MANUAL
    assert _status(rule) == req.MISSING


def test_every_status_is_one_of_the_six(app):
    assert req.STATUSES == ("Meets listed criterion", "Does not meet listed criterion", "Information missing",
                            "Needs manual review", "Requirement not specified", "Not applicable")
    kinds = list(AdmissionRequirement.KINDS) + list(ScholarshipRequirement.KINDS)
    for kind in kinds:
        assert req.check(AdmissionRequirement(kind=kind), StudentProfile()).status in req.STATUSES


# ---------------------------------------------------------------------------------------------
# 11-13. Documents
# ---------------------------------------------------------------------------------------------
def test_missing_documents(app, program, reqs):
    user = _student(**COMPLETE)
    _save(user, program=program)
    report = req.student_report(user.id, user.student_profile)
    assert report.totals["documents_missing"] == 2                       # transcript and recommendation letters
    html = _get(_client(app), f"/programs/{program.id}")
    docs = _text(html.split("Required documents and your documents", 1)[1])
    assert "Transcript Not uploaded" in docs and "Upload Transcript" in docs
    assert 'href="/student/documents?category=transcript#upload-title"' in html


def test_existing_document_detection_uses_review_status(app, program, reqs):
    user = _student(**COMPLETE)
    doc = _doc(user, "transcript")
    rule = reqs["transcript"]
    documents = req.documents_for(user.id)
    pending = req.check(rule, user.student_profile, documents)
    assert pending.doc.state == "Uploaded" and pending.status == req.MANUAL           # a file existing is not proof
    doc.status = DocumentStatus.REJECTED
    db.session.commit()
    rejected = req.check(rule, user.student_profile, req.documents_for(user.id))
    assert rejected.doc.state == "Needs review" and rejected.status == req.MANUAL
    doc.status = DocumentStatus.VERIFIED
    db.session.commit()
    assert req.check(rule, user.student_profile, req.documents_for(user.id)).status == req.MEETS
    app_row = Application(student_id=user.id, program_id=program.id, status=ApplicationStatus.SUBMITTED)
    db.session.add(app_row)
    db.session.commit()
    doc.application_id = app_row.id
    db.session.commit()
    submitted = req.check(rule, user.student_profile, req.documents_for(user.id), app_row.id)
    assert submitted.doc.state == "Submitted"
    text = _text(_get(_client(app), f"/programs/{program.id}").split("Required documents and your documents", 1)[1])
    assert "Transcript Submitted" in text
    assert Document.query.count() == 1                                     # nothing duplicated


def test_private_documents_are_never_used_or_exposed_for_others(app, client, program, reqs):
    owner = _student("owner@test.io", **COMPLETE)
    secret = _doc(owner, "transcript", DocumentStatus.VERIFIED, title="OWNER-SECRET-TRANSCRIPT")
    other = _student("other@test.io", **COMPLETE)
    _save(other, program=program)
    # The other student's checks only ever see their own documents.
    report = req.student_report(other.id, other.student_profile)
    transcript = next(c for t in report.targets for c in t.checks if c.requirement.id == reqs["transcript"].id)
    assert transcript.doc.state == "Not uploaded"
    c = _client(app, "other@test.io")
    for url in (f"/programs/{program.id}", "/student/requirements", "/student/dashboard"):
        assert "OWNER-SECRET-TRANSCRIPT" not in _get(c, url)
    assert c.get(f"/documents/{secret.id}/download").status_code == 404
    assert "OWNER-SECRET-TRANSCRIPT" not in _get(client, f"/programs/{program.id}")


# ---------------------------------------------------------------------------------------------
# 18-19. Action checklist through the existing task service
# ---------------------------------------------------------------------------------------------
def test_action_checklist_creates_tasks_through_the_task_service(app, program, reqs, sch, criteria):
    user = _student(**{**COMPLETE, "nationality": None, "country": None})
    _save(user, program=program, scholarship=sch)
    c = _client(app)
    text = _text(_get(c, "/student/requirements"))
    for title in ("Upload your transcript", "Request recommendation letters", "Upload your CV", "Add your nationality",
                  "Review unverified requirements", "Check the official application page"):
        assert title in text
    keys = [a.key for a in req.student_report(user.id, user.student_profile).actions]
    assert "req:doc:transcript" in keys and "req:profile:nationality" in keys
    r = c.post("/student/requirements/tasks", data={"key": "req:doc:transcript"})
    assert r.status_code == 302
    task = Task.query.filter_by(student_id=user.id, source_key="req:doc:transcript").one()
    assert task.title == "Upload your transcript" and task.created_by_id == user.id
    assert AuditLog.query.filter_by(action="task.create", entity_id=task.id).count() == 1
    assert task.title in _get(c, "/student/tasks")
    assert "In your tasks · To do" in _text(_get(c, "/student/requirements"))


def test_repeated_processing_never_duplicates_tasks(app, program, reqs):
    user = _student(**COMPLETE)
    _save(user, program=program)
    c = _client(app)
    c.post("/student/requirements/tasks", data={"all": "1"})
    first = Task.query.filter_by(student_id=user.id).count()
    assert first >= 3
    for _ in range(2):
        c.post("/student/requirements/tasks", data={"all": "1"})
        c.post("/student/requirements/tasks", data={"key": "req:doc:transcript"})
    assert Task.query.filter_by(student_id=user.id).count() == first
    done = Task.query.filter_by(student_id=user.id, source_key="req:doc:transcript").one()
    done.status = TaskStatus.DONE                         # completing a task never brings it back as a new one
    db.session.commit()
    c.post("/student/requirements/tasks", data={"all": "1"})
    assert Task.query.filter_by(student_id=user.id).count() == first
    from sqlalchemy.exc import IntegrityError             # and the database refuses a duplicate key
    db.session.add(Task(student_id=user.id, title="x", source_key="req:doc:transcript"))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


# ---------------------------------------------------------------------------------------------
# 20. Dashboard summary
# ---------------------------------------------------------------------------------------------
def test_dashboard_summary_reflects_actual_records(app, program, reqs, sch, criteria):
    user = _student(**COMPLETE)
    _save(user, program=program, scholarship=sch)
    _doc(user, "transcript", DocumentStatus.VERIFIED)
    report = req.student_report(user.id, user.student_profile)
    t = report.totals
    assert t["checked"] == len(reqs) + len(criteria) == 13
    statuses = [c.status for target in report.targets for c in target.checks]
    assert t["met"] == statuses.count(req.MEETS) and t["not_met"] == statuses.count(req.NOT_MET)
    assert t["manual"] == statuses.count(req.MANUAL)
    assert t["documents_missing"] == 2                         # recommendation letters, CV
    text = _text(_get(_client(app), "/student/dashboard"))
    summary = text.split("Requirements summary", 1)[1]
    assert f"Requirements checked {t['checked']} Apparently met {t['met']} Not met {t['not_met']}" in summary
    assert f"Documents missing {t['documents_missing']} Needs manual review {t['manual']}" in summary
    assert "does not guarantee admission or funding" in summary


def test_dashboard_summary_without_saved_items(app, site):
    _student(**COMPLETE)
    text = _text(_get(_client(app), "/student/dashboard"))
    assert "Requirements summary" in text and "Nothing to check yet." in text


def test_a_requirement_shared_by_several_programs_is_counted_once(app, program):
    u = program.university
    general = AdmissionRequirement(university=u, kind="english", test="IELTS", min_value=6.5)
    db.session.add(general)
    db.session.commit()
    user = _student(**COMPLETE)
    second = Program.query.filter(Program.university_id == u.id, Program.id != program.id).first()
    _save(user, program=program)
    _save(user, program=second)
    report = req.student_report(user.id, user.student_profile)
    assert report.program_count == 2 and report.totals["checked"] == 1


# ---------------------------------------------------------------------------------------------
# 21-22. Finder and Scholarship Finder
# ---------------------------------------------------------------------------------------------
def test_program_finder_shows_requirement_data(app, client, program, reqs):
    field = program.field
    html = _get(client, f"/finder/results?field={field}")
    card = html.split(f'id="prog-{program.id}"', 1)[1].split("finder-card-foot", 1)[0]
    text = _text(card)
    assert "Published requirements, not all verified" in text and "7 listed · 1 verified" in text
    assert "English requirement listed" in text and "Academic requirements listed" in text
    assert f'href="/programs/{program.id}#requirements-title"' in card
    assert "At least 3 on a 4 scale" in text                            # the structured rows are listed
    other = Program.query.filter(Program.field == field, Program.university_id != program.university_id).first()
    if other is not None:
        other_card = _text(html.split(f'id="prog-{other.id}"', 1)[1].split("finder-card-foot", 1)[0])
        assert "Requirement data unavailable" in other_card and "English requirement not specified" in other_card
    for r in reqs.values():                                           # only some kinds listed -> incomplete
        if r.kind != "document":
            db.session.delete(r)
    db.session.commit()
    card = _text(_get(client, f"/finder/results?field={field}").split(f'id="prog-{program.id}"', 1)[1]
                 .split("finder-card-foot", 1)[0])
    assert "Incomplete requirement data" in card


def test_finder_compares_with_this_searchs_own_answers(app, client, program, reqs):
    client.post("/finder/", data={"field": program.field, "gpa": "3.5", "gpa_scale": "4"})
    text = _text(_get(client, f"/finder/results?field={program.field}").split(f'id="prog-{program.id}"', 1)[1]
                 .split("finder-card-foot", 1)[0])
    assert "3.5 / 4 Meets listed criterion" in text


def test_scholarship_finder_shows_listed_criteria_labels(app, client, sch, criteria):
    visitor = _get(client, "/scholarships/?q=Test+Excellence")
    assert "6 eligibility criteria listed, 4 verified" in _text(visitor)
    assert "compared with your profile, not a prediction" not in visitor           # labels need the student's own profile
    user = _student(**{**COMPLETE, "gpa": 8.5, "gpa_scale": 10, "english_test": "TOEFL", "english_score": "100"})
    c = _client(app)

    def label(url="/scholarships/?q=Test+Excellence"):
        card = _text(_get(c, url)).split("Test Excellence Award", 1)[1]
        assert "%" not in card.split("compared with your profile, not a prediction", 1)[0]       # never a percentage
        return card

    for url in ("/scholarships/?q=Test+Excellence", "/student/scholarships?q=Test+Excellence"):
        assert "Missing information Listed scope and criteria compared with your profile, not a prediction" in label(url)   # the CV is not uploaded
    _doc(user, "cv")                                                                        # uploaded, not reviewed
    assert "Potential match Listed scope and criteria compared with your profile, not a prediction" in label()
    db.session.delete(criteria["financial"])
    Document.query.filter_by(student_id=user.id).update({"status": DocumentStatus.VERIFIED})
    db.session.commit()
    assert "Matches listed criteria Listed scope and criteria compared with your profile, not a prediction" in label()
    user.student_profile.english_score = "80"
    db.session.commit()
    assert "Needs review Listed scope and criteria compared with your profile, not a prediction" in label()


# ---------------------------------------------------------------------------------------------
# 23-27. Admin management, authorization, audit, invalid input, CSRF
# ---------------------------------------------------------------------------------------------
@pytest.fixture
def admin(app, site):
    make_user(Role.ADMIN, "adm@test.io")
    return _client(app, "adm@test.io")


def test_admin_manages_requirements_with_the_new_fields(admin, program, sch):
    r = admin.post("/admin/requirements/new", data={
        "university_id": program.university_id, "program_id": program.id, "kind": "english", "test": "IELTS",
        "min_value": "6.5", "min_section": "6", "operator": ">=", "exemptions": "Ireland", "optional": "y",
        "source_label": "Admissions page", "official_url": "https://example.org/a", "last_verified": "2026-09-01"})
    assert r.status_code == 302
    rule = AdmissionRequirement.query.one()
    assert (rule.program_id, rule.min_section, rule.is_required, rule.exemption_list, rule.is_verified) == \
        (program.id, 6.0, False, ["Ireland"], True)
    assert f"/programs/{program.id}#requirements-title" in admin.get(f"/admin/requirements/{rule.id}/edit").get_data(as_text=True)
    assert "English test: IELTS 6.5, at least 6 in each section (optional)" in _text(_get(admin, "/admin/requirements"))
    r = admin.post("/admin/scholarship_criteria/new", data={
        "scholarship_id": sch.id, "kind": "document", "document_category": "transcript", "is_demo": "y"})
    assert r.status_code == 302
    criterion = ScholarshipRequirement.query.one()
    assert criterion.document_category == "transcript" and criterion.is_required is True   # required unless ticked
    assert "Transcript" in _section(_get(admin, f"/scholarships/{sch.id}"), "documents")


def test_admin_edits_are_audited_field_by_field(admin, program):
    rule = AdmissionRequirement(university=program.university, program=program, kind="qualification",
                                required_level="Bachelor")
    db.session.add(rule)
    db.session.commit()
    r = admin.post(f"/admin/requirements/{rule.id}/edit", data={
        "university_id": program.university_id, "program_id": program.id, "kind": "qualification",
        "required_level": "Master", "description": "in Engineering", "is_demo": "y"})
    assert r.status_code == 302 and db.session.get(AdmissionRequirement, rule.id).required_level == "Master"
    changes = {a.field_name: (a.old_value, a.new_value) for a in
               AuditLog.query.filter_by(entity_type="admission_requirement", entity_id=rule.id)}
    assert changes["required_level"] == ("Bachelor", "Master") and changes["description"][1] == "in Engineering"
    admin.post(f"/admin/requirements/{rule.id}/delete")
    assert AuditLog.query.filter_by(action="admission_requirement.delete").count() == 1


@pytest.mark.parametrize("data,message", [
    ({"kind": "gpa", "min_value": "6", "operator": "<=", "scale": "10"}, "only used for age limits"),
    ({"kind": "english", "test": "IELTS", "min_value": "6", "min_section": "7"}, "cannot be higher than the overall"),
    ({"kind": "gpa", "min_value": "3", "scale": "4", "min_section": "2"}, "only applies to a language test"),
    ({"kind": "work", "min_value": "2", "document_category": "cv"}, "only applies to a document requirement"),
    ({"kind": "qualification"}, "Choose the previous degree level or describe the requirement"),
    ({"kind": "field"}, "List the entries, one per line"),
    ({"kind": "age", "min_value": "150"}, "Enter the age limit"),
    ({"kind": "document", "description": "CV", "official_url": "javascript:alert(1)"}, "starting with https://"),
    ({"kind": "document", "description": "CV", "required_level": "PhD"}, "Not a valid choice"),
])
def test_invalid_requirement_input_is_refused(admin, program, data, message):
    r = admin.post("/admin/requirements/new", data={"university_id": program.university_id, "program_id": 0,
                                                    "is_demo": "y", **data})
    assert r.status_code == 400 and message in r.get_data(as_text=True)
    assert AdmissionRequirement.query.count() == 0


def test_invalid_checklist_input_is_ignored(app, program, reqs):
    user = _student(**COMPLETE)
    _save(user, program=program)
    c = _client(app)
    for data in ({"key": "req:doc:../../etc"}, {"key": "anything"}, {}):
        r = c.post("/student/requirements/tasks", data=data)
        assert r.status_code == 302
    assert Task.query.count() == 0
    assert "not on your current checklist" in _get(c, "/student/requirements")


@pytest.mark.parametrize("role", [Role.STUDENT, Role.EXPERT])
def test_only_admins_modify_official_requirement_records(app, program, reqs, role):
    make_user(role, "who@test.io")
    c = _client(app, "who@test.io")
    rule = reqs["gpa"]
    for url in ("/admin/requirements", "/admin/requirements/new", f"/admin/requirements/{rule.id}/edit"):
        assert c.get(url).status_code == 403
    assert c.post("/admin/requirements/new", data={"university_id": program.university_id, "kind": "gpa",
                                                   "min_value": "1", "scale": "4", "is_demo": "y"}).status_code == 403
    assert c.post(f"/admin/requirements/{rule.id}/delete").status_code == 403
    assert c.post("/admin/scholarship_criteria/new", data={"kind": "other"}).status_code == 403
    assert AdmissionRequirement.query.count() == len(reqs) and db.session.get(AdmissionRequirement, rule.id).min_value == 3.0


def test_requirement_pages_need_the_student_role(app, client, site):
    assert client.get("/student/requirements").status_code == 302                  # visitors sign in first
    assert client.post("/student/requirements/tasks", data={"all": "1"}).status_code == 302
    for role in (Role.EXPERT, Role.ADMIN):
        make_user(role, f"{role}@test.io")
        c = _client(app, f"{role}@test.io")
        assert c.get("/student/requirements").status_code == 403
        assert c.post("/student/requirements/tasks", data={"all": "1"}).status_code == 403
    assert Task.query.count() == 0


def test_csrf_is_required_for_checklist_and_admin_changes(app, program, reqs):
    user = _student(**COMPLETE)
    _save(user, program=program)
    make_user(Role.ADMIN, "adm@test.io")
    student, admin = _client(app), _client(app, "adm@test.io")
    app.config["WTF_CSRF_ENABLED"] = True
    try:
        assert student.post("/student/requirements/tasks", data={"all": "1"}).status_code == 400
        assert admin.post("/admin/requirements/new", data={"university_id": program.university_id, "kind": "other",
                                                           "description": "x", "is_demo": "y"}).status_code == 400
        html = _get(student, "/student/requirements")
        assert 'name="csrf_token"' in html
    finally:
        app.config["WTF_CSRF_ENABLED"] = False
    assert Task.query.count() == 0 and AdmissionRequirement.query.count() == len(reqs)


# ---------------------------------------------------------------------------------------------
# 28. Privacy
# ---------------------------------------------------------------------------------------------
def test_comparisons_use_only_the_signed_in_students_own_profile(app, client, program, reqs, sch, criteria):
    owner = _student("owner@test.io", **{**COMPLETE, "gpa": 3.77, "english_score": "7.5", "nationality": "Nepalese"})
    _save(owner, program=program, scholarship=sch)
    expert = make_user(Role.EXPERT, "exp@test.io", "Eva Expert")
    owner.student_profile.assigned_expert_id = expert.id
    db.session.commit()
    other = _student("other@test.io")
    viewers = {"visitor": client, "other": _client(app, "other@test.io"), "expert": _client(app, "exp@test.io")}
    for name, viewer in viewers.items():
        for url in (f"/programs/{program.id}", f"/scholarships/{sch.id}", f"/universities/{program.university_id}",
                    f"/finder/results?field={program.field}", "/scholarships/"):
            html = _get(viewer, url)
            for secret in ("3.77", "IELTS 7.5", "Nepalese", "owner@test.io"):
                assert secret not in html, (name, url, secret)
    assert "Your profile" not in _section(_get(viewers["expert"], f"/programs/{program.id}"), "requirements")
    other_report = req.student_report(other.id, other.student_profile)
    assert not other_report.targets                                      # nothing of the owner's saved items


def test_the_checker_never_loads_the_whole_catalogue(app, program, reqs):
    user = _student(**COMPLETE)
    c = _client(app)

    def count(url):
        n = {"q": 0}

        def hit(*_a, **_k):
            n["q"] += 1
        event.listen(db.engine, "before_cursor_execute", hit)
        try:
            c.get(url)
        finally:
            event.remove(db.engine, "before_cursor_execute", hit)
        return n["q"]

    def save_more(programs, scholarships):
        for p in programs:
            _save(user, program=p)
            db.session.add(AdmissionRequirement(university_id=p.university_id, program_id=p.id, kind="gpa",
                                                min_value=3, scale=4))
        for s in scholarships:
            _save(user, scholarship=s)
            db.session.add(ScholarshipRequirement(scholarship_id=s.id, kind="nationality", description="Indian"))
        db.session.commit()

    save_more([program], Scholarship.query.order_by(Scholarship.id).limit(1).all())
    urls = ("/student/requirements", "/student/dashboard")
    for url in urls:
        c.get(url)
    before = {url: count(url) for url in urls}
    save_more(Program.query.filter(Program.id != program.id).limit(12).all(),
              Scholarship.query.order_by(Scholarship.id).offset(1).limit(6).all())
    for url in urls:
        c.get(url)
    for url, n in before.items():
        assert count(url) - n <= 1, url                               # constant, not one query per item


# ---------------------------------------------------------------------------------------------
# Profile: the optional lowest section score
# ---------------------------------------------------------------------------------------------
def test_lowest_section_score_in_the_profile_wizard(app, site):
    user = _student()
    c = _client(app)
    r = c.post("/student/profile/step/4", data={"english_test": "Planned", "english_section_min": "6"})
    assert r.status_code == 400 and "Add the test and its overall score first" in r.get_data(as_text=True)
    r = c.post("/student/profile/step/4", data={"english_test": "IELTS", "english_score": "7.0",
                                                "english_section_min": "6.5"})
    assert r.status_code == 302
    assert db.session.get(StudentProfile, user.student_profile.id).english_section_min == 6.5
    assert AuditLog.query.filter_by(entity_type="student_profile", field_name="english_section_min").count() == 1


# ---------------------------------------------------------------------------------------------
# 29-39. Existing features keep working
# ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("url", ["/", "/destinations/italy", "/universities/", "/universities/1", "/programs/",
                                 "/programs/1", "/scholarships/", "/finder/", "/finder/results?field=Physics",
                                 "/search?q=milan", "/login", "/register"])
def test_existing_public_features(client, site, url):
    _get(client, url)


@pytest.mark.parametrize("role,urls", [
    (Role.STUDENT, ["/student/dashboard", "/student/documents", "/student/applications", "/student/tasks",
                    "/student/profile", "/student/shortlist", "/student/compare"]),
    (Role.EXPERT, ["/expert/dashboard", "/expert/students", "/expert/reviews", "/expert/tasks"]),
    (Role.ADMIN, ["/admin/dashboard", "/admin/requirements", "/admin/scholarship_criteria", "/admin/audit-logs"]),
])
def test_existing_workspaces(app, site, role, urls):
    make_user(role, "who@test.io")
    c = _client(app, "who@test.io")
    for url in urls:
        _get(c, url)


def test_existing_applications_and_expert_access_rules(app, program, reqs):
    user = _student(**COMPLETE)
    c = _client(app)
    r = c.post("/student/applications/new", data={"program_id": program.id})
    assert r.status_code in (302, 303)
    application = Application.query.filter_by(student_id=user.id).one()
    assert "Tracked application" in _get(c, "/student/requirements")                # tracked programs are checked
    expert = make_user(Role.EXPERT, "exp@test.io", "Eva Expert")
    e = _client(app, "exp@test.io")
    assert e.get(f"/expert/students/{user.id}").status_code == 404                 # not assigned: no access
    user.student_profile.assigned_expert_id = expert.id
    db.session.commit()
    assert e.get(f"/expert/students/{user.id}").status_code == 200
    assert application.id
