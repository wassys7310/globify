"""Regression tests for Requirements & Eligibility (Phase 8 fix): model fields and value validation, the comparison
service (eligible, ineligible, missing data, empty requirements, minimums and maximums, supported and unsupported
comparisons, language overall and section scores, scholarships, unverified data, report structure) and the routes
(checker, dashboard, admin and profile-wizard validation). Complements tests/test_requirements.py."""
import html as html_lib
import re
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import text

from app.extensions import db
from app.models import (AdmissionRequirement, Country, Program, Role, Scholarship, ScholarshipRequirement,
                        ShortlistItem, StudentProfile, University, User)
from app.services import requirements as req
from app.services import scholarship_hub
from seed import seed_catalog, seed_content
from tests.conftest import login, make_user

TODAY = date.today()
VERIFIED = {"is_demo": False, "last_verified": date(2026, 9, 1), "official_url": "https://example.org/source"}


@pytest.fixture
def site(app):
    seed_catalog()
    seed_content()
    db.session.commit()


@pytest.fixture
def program(site):
    return Program.query.join(University).filter(University.short_name == "PoliMi").order_by(Program.id).first()


@pytest.fixture
def sch(site):
    s = Scholarship(name="Regression Award", slug="regression-award", country=Country.query.filter_by(name="Italy").one(),
                    degree_levels="Master", fields="All fields", status="open")
    db.session.add(s)
    db.session.commit()
    return s


def _student(email="stu@test.io", **profile):
    user = make_user(Role.STUDENT, email, "Sam Student")
    p = StudentProfile.query.filter_by(user_id=user.id).one()
    for k, v in profile.items():
        setattr(p, k, v)
    db.session.commit()
    return user


def _client(app, email="stu@test.io"):
    c = app.test_client()
    login(c, email)
    return c


def _text(page):
    return " ".join(html_lib.unescape(re.sub(r"<[^>]+>", " ", page)).split())


def _check(requirement, **profile):
    return req.check(requirement, StudentProfile(**profile))


ELIGIBLE = dict(gpa=3.6, gpa_scale=4, english_test="IELTS", english_score="7.5", english_section_min=7.0,
                current_education="Bachelor's (completed)", field_of_study="Computer Science", nationality="Indian",
                date_of_birth=date(TODAY.year - 25, 1, 1), work_experience_years=2)


# ---------------------------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------------------------
def test_admission_requirement_creation_with_every_field(app, program):
    r = AdmissionRequirement(university=program.university, program=program, kind="english", test="IELTS",
                             min_value=Decimal("6.5"), min_section=6, exemptions="Ireland", source_label="Admissions",
                             **VERIFIED)
    db.session.add(r)
    db.session.commit()
    db.session.expire_all()
    r = db.session.get(AdmissionRequirement, r.id)
    assert (r.kind, r.test, r.min_value, r.min_section, r.operator, r.is_required) == ("english", "IELTS", 6.5, 6.0, ">=", True)
    assert r.exemption_list == ["Ireland"] and r.source_label == "Admissions" and r.program_id == program.id
    assert isinstance(r.min_value, float)                             # numbers are stored as numbers


def test_scholarship_requirement_creation_with_every_field(app, sch):
    c = ScholarshipRequirement(scholarship=sch, kind="age", operator="<=", min_value=35, is_required=False,
                               source_label="Official call")
    d = ScholarshipRequirement(scholarship=sch, kind="document", document_category="transcript")
    q = ScholarshipRequirement(scholarship=sch, kind="qualification", required_level="Bachelor")
    db.session.add_all([c, d, q])
    db.session.commit()
    db.session.expire_all()
    c = db.session.get(ScholarshipRequirement, c.id)
    assert (c.operator, c.at_most, c.optional, c.listed) == ("<=", True, True, "At most 35 years old")
    assert db.session.get(ScholarshipRequirement, d.id).document_label == "Transcript"
    assert db.session.get(ScholarshipRequirement, q.id).listed == "Bachelor's degree"
    assert {x.id for x in sch.criteria} == {c.id, d.id, q.id}         # the relationship still works


def test_verification_fields_persist(app, sch):
    demo = ScholarshipRequirement(scholarship=sch, kind="other", description="Demo row")
    unverified = ScholarshipRequirement(scholarship=sch, kind="other", description="Real", is_demo=False)
    verified = ScholarshipRequirement(scholarship=sch, kind="other", description="Checked", source_label="Call",
                                      **VERIFIED)
    db.session.add_all([demo, unverified, verified])
    db.session.commit()
    states = {r.description: (r.verification_state, r.is_verified) for r in ScholarshipRequirement.query}
    assert states == {"Demo row": ("demo", False), "Real": ("unverified", False), "Checked": ("verified", True)}
    assert req.source_summary(list(ScholarshipRequirement.query)) == {
        "total": 3, "verified": 1, "unverified": 1, "demo": 1, "no_source": 2}


def test_required_is_the_default_and_optional_is_explicit(app, program):
    r = AdmissionRequirement(university=program.university, kind="document", document_category="cv")
    db.session.add(r)
    db.session.commit()
    assert r.is_required is True and r.optional is False
    r.is_required = False
    db.session.commit()
    assert db.session.get(AdmissionRequirement, r.id).optional is True


@pytest.mark.parametrize("values,message", [
    ({"kind": "unknown"}, "Unknown requirement kind"),
    ({"kind": "gpa", "operator": "=="}, "Unsupported comparison"),
    ({"kind": "gpa", "operator": "between"}, "Unsupported comparison"),
    ({"kind": "qualification", "required_level": "PhD"}, "Unknown previous degree level"),
    ({"kind": "document", "document_category": "other"}, "Unknown document category"),
    ({"kind": "english", "test": "TOEIC"}, "Unknown language test"),
    ({"kind": "gpa", "min_value": -1}, "min_value must be zero or more"),
    ({"kind": "english", "min_section": -0.5}, "min_section must be zero or more"),
    ({"kind": "gpa", "scale": 0}, "scale must be positive"),
])
def test_invalid_model_values_are_refused(app, values, message):
    for model in (AdmissionRequirement, ScholarshipRequirement):
        with pytest.raises(ValueError, match=message):
            model(**values)


def test_empty_optional_values_are_normalised(app):
    r = AdmissionRequirement(kind="gpa", operator="", required_level="", document_category="", test="")
    assert (r.operator, r.required_level, r.document_category, r.test) == (">=", None, None, None)


# ---------------------------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------------------------
def _program_rules(program):
    u = program.university
    return [AdmissionRequirement(university=u, program=program, kind="gpa", min_value=3.0, scale=4),
            AdmissionRequirement(university=u, program=program, kind="english", test="IELTS", min_value=6.5,
                                 min_section=6.0),
            AdmissionRequirement(university=u, program=program, kind="qualification", required_level="Bachelor"),
            AdmissionRequirement(university=u, program=program, kind="field", description="Computer Science"),
            AdmissionRequirement(university=u, program=program, kind="nationality", description="Indian")]


def test_eligible_student_meets_every_comparable_criterion(app, program):
    rules = _program_rules(program)
    db.session.add_all(rules)
    db.session.commit()
    user = _student(**ELIGIBLE)
    db.session.add(ShortlistItem(student_id=user.id, item_type="program", program_id=program.id))
    db.session.commit()
    report = req.student_report(user.id, user.student_profile)
    assert [c.status for c in report.targets[0].checks] == [req.MEETS] * len(rules)
    assert report.totals["met"] == len(rules) and report.totals["not_met"] == report.totals["missing"] == 0


def test_ineligible_student_is_shown_as_not_meeting_listed_criteria(app, program):
    rules = _program_rules(program)
    profile = StudentProfile(**{**ELIGIBLE, "gpa": 2.5, "english_score": "6.0", "current_education": "High school",
                                "nationality": "Kenyan", "country": "Kenya"})
    statuses = {r.kind: req.check(r, profile).status for r in rules}
    assert statuses["gpa"] == statuses["english"] == statuses["qualification"] == statuses["nationality"] == req.NOT_MET
    assert statuses["field"] == req.MEETS                              # each requirement is judged on its own


KIND_EXAMPLES = [
    AdmissionRequirement(kind="gpa", min_value=3, scale=4), AdmissionRequirement(kind="english", test="IELTS", min_value=6),
    AdmissionRequirement(kind="work", min_value=1), AdmissionRequirement(kind="age", min_value=30, operator="<="),
    AdmissionRequirement(kind="nationality", description="Indian"), AdmissionRequirement(kind="field", description="Law"),
    AdmissionRequirement(kind="qualification", required_level="Bachelor"),
    AdmissionRequirement(kind="document", document_category="cv"), AdmissionRequirement(kind="prerequisite", description="x"),
    AdmissionRequirement(kind="research", description="x"), AdmissionRequirement(kind="financial", description="x"),
    AdmissionRequirement(kind="other", description="x"),
]


@pytest.mark.parametrize("profile", [None, "empty"])
def test_missing_student_data_is_never_treated_as_meeting_a_requirement(app, profile):
    person = StudentProfile() if profile == "empty" else None
    for rule in KIND_EXAMPLES:
        result = req.check(rule, person, documents={})
        assert result.status in (req.MISSING, req.MANUAL), (rule.kind, result.status)
        assert result.status != req.NOT_MET                            # and never as a failure either


def test_empty_requirements_give_a_valid_empty_report(app, site):
    user = _student()
    report = req.student_report(user.id, user.student_profile)
    assert report.targets == [] and report.actions == [] and report.documents == [] and not report.has_targets
    assert report.totals == {"checked": 0, "met": 0, "not_met": 0, "missing": 0, "documents_missing": 0, "manual": 0,
                             "not_applicable": 0, "unverified": 0}
    assert req.student_report(user.id, None).totals["checked"] == 0    # no profile at all: still a report
    program = Program.query.first()
    db.session.add(ShortlistItem(student_id=user.id, item_type="program", program_id=program.id))
    db.session.commit()
    report = req.student_report(user.id, user.student_profile)
    assert report.has_targets and report.checked == 0 and report.targets[0].checks == []
    assert [a.key for a in report.actions] == [f"req:official:program:{program.id}"]


def test_numeric_minimums_and_maximums(app):
    at_least = AdmissionRequirement(kind="work", min_value=2)
    at_most = AdmissionRequirement(kind="work", min_value=2, operator="<=")
    assert _check(at_least, work_experience_years=3).status == req.MEETS
    assert _check(at_least, work_experience_years=1).status == req.NOT_MET
    assert _check(at_most, work_experience_years=1).status == req.MEETS
    assert _check(at_most, work_experience_years=3).status == req.NOT_MET
    assert at_most.listed == "At most 2 years" and at_least.listed == "At least 2 years"
    born = date(TODAY.year - 20, 1, 1)
    assert _check(AdmissionRequirement(kind="age", min_value=18), date_of_birth=born).status == req.MEETS
    assert _check(AdmissionRequirement(kind="age", min_value=30), date_of_birth=born).status == req.NOT_MET
    assert _check(AdmissionRequirement(kind="age", min_value=30, operator="<="), date_of_birth=born).status == req.MEETS


def test_unsupported_comparisons_need_manual_review(app, program):
    # A maximum makes no sense for a grade: it is never guessed.
    result = _check(AdmissionRequirement(kind="gpa", min_value=3, scale=4, operator="<="), gpa=2, gpa_scale=4)
    assert result.status == req.MANUAL and "not compared automatically" in result.why
    # A row written outside the app with a comparison the model refuses (e.g. equality) is shown for review.
    db.session.execute(text("INSERT INTO admission_requirements (university_id, kind, min_value, scale, operator, "
                            "is_required, is_demo, created_at, updated_at) VALUES (:u, 'gpa', 3, 4, '==', 1, 1, "
                            ":now, :now)"), {"u": program.university_id, "now": "2026-01-01 00:00:00"})
    db.session.commit()
    legacy = AdmissionRequirement.query.filter_by(university_id=program.university_id).one()
    result = _check(legacy, gpa=3, gpa_scale=4)
    assert result.status == req.MANUAL and "(==) is not supported" in result.why


def test_language_overall_and_section_scores(app):
    toefl = AdmissionRequirement(kind="english", test="TOEFL", min_value=90, min_section=22)
    assert _check(toefl, english_test="TOEFL", english_score="95", english_section_min=24).status == req.MEETS
    assert _check(toefl, english_test="TOEFL", english_score="95", english_section_min=20).status == req.NOT_MET
    assert _check(toefl, english_test="TOEFL", english_score="85", english_section_min=25).status == req.NOT_MET
    assert _check(toefl, english_test="TOEFL", english_score="95").status == req.MISSING
    assert _check(toefl, english_test="IELTS", english_score="8", english_section_min=8).status == req.MANUAL
    cambridge = AdmissionRequirement(kind="english", test="Cambridge", min_value=180)
    assert _check(cambridge, english_test="Cambridge", english_score="C1").status == req.MANUAL   # not a number


def test_scholarship_eligibility_labels(app, sch):
    db.session.add_all([ScholarshipRequirement(scholarship=sch, kind="nationality", description="Indian"),
                        ScholarshipRequirement(scholarship=sch, kind="gpa", min_value=3, scale=4)])
    db.session.commit()
    prefs = dict(preferred_degree="Master", preferred_countries="Italy")
    eligible = StudentProfile(**ELIGIBLE, **prefs)
    assert scholarship_hub.summary(sch, eligible, {})["label"][0] == "Matches listed criteria"
    assert scholarship_hub.summary(sch, StudentProfile(**{**ELIGIBLE, "gpa": 2.0}, **prefs), {})["label"][0] == \
        "Needs review"
    assert scholarship_hub.summary(sch, StudentProfile(nationality="Indian", **prefs), {})["label"][0] == \
        "Missing information"
    assert "label" not in scholarship_hub.summary(sch, None)              # visitors get no label at all


def test_unverified_requirements_are_counted_and_turned_into_an_action(app, program):
    rules = _program_rules(program)
    for r in rules[:2]:
        for k, v in VERIFIED.items():
            setattr(r, k, v)
    db.session.add_all(rules)
    user = _student(**ELIGIBLE)
    db.session.add(ShortlistItem(student_id=user.id, item_type="program", program_id=program.id))
    db.session.commit()
    report = req.student_report(user.id, user.student_profile)
    assert report.totals["unverified"] == 3
    verify = [a for a in report.actions if a.key == f"req:verify:program:{program.id}"]
    assert verify and "3 listed requirements are not verified" in verify[0].detail


def test_student_report_has_a_stable_structure(app, program, sch):
    db.session.add_all(_program_rules(program) + [
        AdmissionRequirement(university=program.university, program=program, kind="document", document_category="cv"),
        ScholarshipRequirement(scholarship=sch, kind="gpa", min_value=8, scale=10)])
    user = _student()
    db.session.add_all([ShortlistItem(student_id=user.id, item_type="program", program_id=program.id),
                        ShortlistItem(student_id=user.id, item_type="scholarship", scholarship_id=sch.id)])
    db.session.commit()
    report = req.student_report(user.id, user.student_profile)
    assert [(t.kind, t.record.id) for t in report.targets] == [("program", program.id), ("scholarship", sch.id)]
    for target in report.targets:
        assert [key for key, _label, _items in target.groups] == [key for key, _ in target.layout]
        assert set(target.counts) == set(req.STATUSES)
        for c in target.checks:
            assert c.status in req.STATUSES and c.tone and isinstance(c.why, str) and c.requirement is not None
    assert report.documents == [{"category": "cv", "label": "CV", "state": report.documents[0]["state"],
                                 "for": [report.targets[0].label]}]
    assert report.documents[0]["state"].state == "Not uploaded"
    assert set(report.totals) == {"checked", "met", "not_met", "missing", "documents_missing", "manual",
                                  "not_applicable", "unverified"}
    assert all(a.key.startswith("req:") and a.title and a.detail for a in report.actions)


# ---------------------------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------------------------
def test_requirements_page_for_a_student_without_a_profile_row(app, site):
    user = _student()
    StudentProfile.query.filter_by(user_id=user.id).delete()
    db.session.commit()
    c = _client(app)
    page = c.get("/student/requirements")
    assert page.status_code == 200 and "Nothing to check yet." in _text(page.get_data(as_text=True))
    assert StudentProfile.query.filter_by(user_id=user.id).count() == 1        # created once, as elsewhere
    assert c.get("/student/dashboard").status_code == 200


def test_requirements_page_access(app, client, site):
    response = client.get("/student/requirements")
    assert response.status_code == 302 and "/login" in response.headers["Location"]
    assert "next=%2Fstudent%2Frequirements" in response.headers["Location"]
    _student()
    signed_in = _client(app)
    assert signed_in.get("/student/requirements").status_code == 200
    assert signed_in.post("/student/requirements").status_code == 405              # the page itself is GET only


def test_dashboard_summary_for_saved_items_without_requirements(app, site):
    user = _student()
    db.session.add(ShortlistItem(student_id=user.id, item_type="program", program_id=Program.query.first().id))
    db.session.commit()
    summary = _text(_client(app).get("/student/dashboard").get_data(as_text=True)).split("Requirements summary", 1)[1]
    card = summary[:400]
    assert "No structured requirements are recorded yet for your 1 tracked or saved item." in card
    assert "Apparently met" not in card                        # no counts are shown when nothing was checked


@pytest.fixture
def admin(app, site):
    make_user(Role.ADMIN, "adm@test.io")
    return _client(app, "adm@test.io")


def test_valid_admin_submissions_are_saved(admin, program, sch):
    r = admin.post("/admin/requirements/new", data={
        "university_id": program.university_id, "program_id": program.id, "kind": "work", "operator": "<=",
        "min_value": "2", "description": "For early-career applicants", "is_demo": "y"})
    assert r.status_code == 302
    rule = AdmissionRequirement.query.one()
    assert (rule.operator, rule.min_value, rule.listed) == ("<=", 2.0, "At most 2 years")
    r = admin.post(f"/admin/requirements/{rule.id}/edit", data={
        "university_id": program.university_id, "program_id": program.id, "kind": "work", "operator": ">=",
        "min_value": "1", "is_demo": "y"})
    assert r.status_code == 302 and db.session.get(AdmissionRequirement, rule.id).operator == ">="
    r = admin.post("/admin/scholarship_criteria/new", data={
        "scholarship_id": sch.id, "kind": "english", "test": "IELTS", "min_value": "6.5", "min_section": "6",
        "source_label": "Official call", "official_url": "https://example.org/call", "last_verified": "2026-09-01"})
    assert r.status_code == 302
    criterion = ScholarshipRequirement.query.one()
    assert (criterion.min_section, criterion.is_verified, criterion.source_label) == (6.0, True, "Official call")


@pytest.mark.parametrize("data,message", [
    ({"kind": "gpa", "min_value": "abc", "scale": "4"}, "Not a valid decimal value"),
    ({"kind": "gpa", "min_value": "-1", "scale": "4"}, "Number must be between 0 and 1000"),
    ({"kind": "english", "test": "IELTS", "min_value": "6.5", "min_section": "abc"}, "Not a valid decimal value"),
    ({"kind": "english", "test": "IELTS", "min_value": "6.5", "min_section": "400"}, "Number must be between 0 and 300"),
    ({"kind": "gpa", "min_value": "3", "scale": "4", "operator": "=="}, "Not a valid choice"),
    ({"kind": "gpa", "min_value": "3", "scale": "7"}, "Not a valid choice"),
    ({"kind": "unknown", "description": "x"}, "Not a valid choice"),
    ({"kind": "age", "operator": "<=", "min_value": "5"}, "Enter the age limit"),
])
def test_invalid_admin_submissions_return_400(admin, program, sch, data, message):
    r = admin.post("/admin/requirements/new", data={"university_id": program.university_id, "program_id": 0,
                                                    "is_demo": "y", **data})
    assert r.status_code == 400 and message in r.get_data(as_text=True), message
    r = admin.post("/admin/scholarship_criteria/new", data={"scholarship_id": sch.id, "is_demo": "y", **data})
    assert r.status_code == 400 and message in r.get_data(as_text=True), message
    assert AdmissionRequirement.query.count() == ScholarshipRequirement.query.count() == 0


@pytest.mark.parametrize("value,message", [("abc", "Not a valid decimal value"), ("500", "Enter the score as shown"),
                                           ("-1", "Enter the score as shown")])
def test_invalid_profile_section_scores_return_400_and_are_not_saved(app, site, value, message):
    user = _student(english_test="IELTS", english_score="7.0", english_section_min=6.0)
    r = _client(app).post("/student/profile/step/4", data={"english_test": "IELTS", "english_score": "7.0",
                                                           "english_section_min": value})
    assert r.status_code == 400 and message in r.get_data(as_text=True)
    assert db.session.get(StudentProfile, user.student_profile.id).english_section_min == 6.0


def test_valid_profile_updates_are_saved_and_can_clear_the_score(app, site):
    user = _student()
    c = _client(app)
    assert c.post("/student/profile/step/4", data={"english_test": "TOEFL", "english_score": "100",
                                                   "english_section_min": "24"}).status_code == 302
    profile = db.session.get(StudentProfile, user.student_profile.id)
    assert (profile.english_test, profile.english_score, profile.english_section_min) == ("TOEFL", "100", 24.0)
    assert c.post("/student/profile/step/4", data={"english_test": "TOEFL", "english_score": "100",
                                                   "english_section_min": ""}).status_code == 302
    assert db.session.get(StudentProfile, user.student_profile.id).english_section_min is None
    assert db.session.get(User, user.id).student_profile.english_test == "TOEFL"
