"""Phase 3: student workspace - profile wizard, roadmap, discover, shortlist, compare, applications."""
from datetime import date, timedelta

import pytest

from app.extensions import db
from app.models import (Application, ApplicationStatus, AuditLog, Notification, Program, RoadmapProgress, Role,
                        ShortlistItem, StudentProfile, University)
from app.services import applications as app_service
from app.services.compare import parse_ids, preference_fit
from seed import seed_catalog
from tests.conftest import login, make_user


@pytest.fixture
def student(app):
    seed_catalog()
    db.session.commit()
    return make_user(Role.STUDENT, "sam@test.io", "Sam Student")


@pytest.fixture
def auth(client, student):
    login(client, "sam@test.io")
    return client


def _program(name, short):
    return Program.query.join(University).filter(Program.name == name, University.short_name == short).one()


# ---------------------------------------------------------------------------
# Access
# ---------------------------------------------------------------------------
STUDENT_PAGES = ["/student/dashboard", "/student/profile", "/student/profile/step/1", "/student/profile/step/9",
                 "/student/roadmap", "/student/universities", "/student/programs", "/student/scholarships",
                 "/student/shortlist", "/student/compare", "/student/applications"]


@pytest.mark.parametrize("url", STUDENT_PAGES)
def test_student_pages_render(auth, url):
    assert auth.get(url).status_code == 200


@pytest.mark.parametrize("role", [Role.EXPERT, Role.ADMIN])
def test_other_roles_cannot_use_student_workspace(client, app, role):
    make_user(role, f"{role}@test.io")
    login(client, f"{role}@test.io")
    for url in ("/student/shortlist", "/student/applications", "/student/profile/step/1"):
        assert client.get(url).status_code == 403
    assert client.post("/student/shortlist/toggle", json={"type": "program", "id": 1}).status_code == 403


def test_anonymous_is_sent_to_login(client, student):
    response = client.get("/student/applications")
    assert response.status_code == 302 and "/login" in response.headers["Location"]


def test_unknown_wizard_step_is_404(auth):
    assert auth.get("/student/profile/step/0").status_code == 404
    assert auth.get("/student/profile/step/10").status_code == 404


# ---------------------------------------------------------------------------
# Profile wizard
# ---------------------------------------------------------------------------
def test_wizard_saves_step_advances_and_audits(auth, student):
    response = auth.post("/student/profile/step/2", data={
        "current_education": "Bachelor's (completed)", "institution": "IIT Delhi",
        "field_of_study": "Computer Science", "graduation_year": "2025", "action": "next"})
    assert response.status_code == 302 and response.headers["Location"].endswith("/student/profile/step/3")
    profile = StudentProfile.query.filter_by(user_id=student.id).one()
    assert profile.institution == "IIT Delhi" and profile.graduation_year == 2025
    assert profile.wizard_step == 3
    rows = AuditLog.query.filter_by(action="student_profile.update", entity_id=profile.id).all()
    assert {r.field_name for r in rows} >= {"institution", "field_of_study", "graduation_year"}


def test_wizard_step1_updates_name(auth, student):
    auth.post("/student/profile/step/1", data={"full_name": "Samira Student", "phone": "+39 333 1234567", "action": "exit"})
    assert db.session.get(type(student), student.id).full_name == "Samira Student"


@pytest.mark.parametrize("step,data,message", [
    (1, {"full_name": ""}, "Enter your full name."),
    (1, {"full_name": "A", "phone": "call me"}, "Use digits"),
    # "TOMORROW" is resolved when the test runs: a date computed at collection time goes stale if local
    # midnight passes during the run, and then (correctly) stops being in the future.
    (1, {"full_name": "A", "date_of_birth": "TOMORROW"}, "valid date of birth"),
    (3, {"gpa": "3.5"}, "Choose the grading scale"),
    (3, {"gpa": "11", "gpa_scale": "10"}, "cannot be higher"),
    (4, {"english_test": "Planned", "english_score": "7"}, "Leave the score empty"),
    (5, {"work_experience_years": "-1"}, "from 0 to 50"),
    (6, {"budget_annual": "-5", "budget_currency": "EUR"}, "positive amount"),
    (7, {"preferred_countries": ["Atlantis"]}, "not a valid option"),
])
def test_wizard_validation(auth, step, data, message):
    data = {k: ((date.today() + timedelta(days=1)).isoformat() if v == "TOMORROW" else v) for k, v in data.items()}
    response = auth.post(f"/student/profile/step/{step}", data=data)
    assert response.status_code == 400
    assert message in response.get_data(as_text=True)


def test_zero_work_experience_counts_as_answered(auth, student):
    auth.post("/student/profile/step/5", data={"work_experience_years": "0", "action": "next"})
    profile = StudentProfile.query.filter_by(user_id=student.id).one()
    assert profile.work_experience_years == 0
    assert profile.section_status()[4]["complete"] is True


def test_multi_select_steps_store_comma_separated(auth, student):
    auth.post("/student/profile/step/7", data={"preferred_countries": ["Italy", "Sweden"], "action": "next"})
    auth.post("/student/profile/step/8", data={"preferred_degree": "Master",
                                               "preferred_fields": ["Computer Science", "Data Science"]})
    profile = StudentProfile.query.filter_by(user_id=student.id).one()
    assert profile.preferred_country_list == ["Italy", "Sweden"]
    assert profile.preferred_field_list == ["Computer Science", "Data Science"]
    html = auth.get("/student/profile/step/7").get_data(as_text=True)
    assert 'value="Italy" checked' in html


def test_completing_profile_notifies_once(auth, student):
    steps = {
        1: {"full_name": "Sam Student", "phone": "+39 333 1234567", "country": "India", "nationality": "Indian",
            "date_of_birth": "2000-05-01"},
        2: {"current_education": "Bachelor's (completed)", "institution": "IIT", "field_of_study": "CS", "graduation_year": "2024"},
        3: {"gpa": "8", "gpa_scale": "10"},
        4: {"english_test": "IELTS", "english_score": "7.5"},
        5: {"work_experience_years": "1"},
        6: {"budget_annual": "15000", "budget_currency": "EUR"},
        7: {"preferred_countries": ["Italy"]},
        8: {"preferred_degree": "Master", "preferred_fields": ["Computer Science"]},
        9: {"career_goals": "Work in machine learning research."},
    }
    for step, data in steps.items():
        assert auth.post(f"/student/profile/step/{step}", data={**data, "action": "next"}).status_code == 302
    profile = StudentProfile.query.filter_by(user_id=student.id).one()
    assert profile.completion_percentage() == 100
    auth.post("/student/profile/step/9", data={"career_goals": "Updated goals", "action": "next"})
    assert Notification.query.filter_by(user_id=student.id, title="Your profile is complete").count() == 1


# ---------------------------------------------------------------------------
# Shortlist
# ---------------------------------------------------------------------------
def test_shortlist_toggle_json(auth, student):
    program = Program.query.first()
    first = auth.post("/student/shortlist/toggle", json={"type": "program", "id": program.id}).get_json()
    assert first["saved"] is True
    assert ShortlistItem.query.filter_by(student_id=student.id, program_id=program.id).count() == 1
    second = auth.post("/student/shortlist/toggle", json={"type": "program", "id": program.id}).get_json()
    assert second["saved"] is False
    assert ShortlistItem.query.filter_by(student_id=student.id).count() == 0
    assert AuditLog.query.filter(AuditLog.action.in_(["shortlist.add", "shortlist.remove"])).count() == 2


def test_shortlist_toggle_form_ignores_external_next(auth):
    uni = University.query.first()
    response = auth.post("/student/shortlist/toggle", data={"type": "university", "id": uni.id,
                                                            "next": "https://evil.example/"})
    assert response.status_code == 302 and "evil.example" not in response.headers["Location"]


@pytest.mark.parametrize("payload,status", [({"type": "planet", "id": 1}, 400), ({"type": "program", "id": 99999}, 404),
                                            ({"type": "program", "id": "abc"}, 404)])
def test_shortlist_toggle_rejects_bad_input(auth, payload, status):
    assert auth.post("/student/shortlist/toggle", json=payload).status_code == status


def test_saved_state_is_shown_on_public_pages(auth):
    program = Program.query.first()
    auth.post("/student/shortlist/toggle", json={"type": "program", "id": program.id})
    html = auth.get(f"/programs/{program.id}").get_data(as_text=True)
    assert 'aria-pressed="true"' in html and "Saved" in html


def test_shortlist_tabs_and_counts(auth):
    program, uni = Program.query.first(), University.query.first()
    auth.post("/student/shortlist/toggle", json={"type": "program", "id": program.id})
    auth.post("/student/shortlist/toggle", json={"type": "university", "id": uni.id})
    html = auth.get("/student/shortlist?tab=university").get_data(as_text=True)
    assert uni.name in html and program.name not in html


def test_shortlists_are_private(client, auth, student):
    program = Program.query.first()
    auth.post("/student/shortlist/toggle", json={"type": "program", "id": program.id})
    other = make_user(Role.STUDENT, "other@test.io")
    client.post("/logout")
    login(client, "other@test.io")
    assert program.name not in client.get("/student/shortlist").get_data(as_text=True)
    assert ShortlistItem.query.filter_by(student_id=other.id).count() == 0


# ---------------------------------------------------------------------------
# Discover
# ---------------------------------------------------------------------------
def test_match_my_preferences(auth, student):
    profile = StudentProfile.query.filter_by(user_id=student.id).one()
    profile.preferred_countries, profile.preferred_degree, profile.preferred_fields = "Sweden", "Master", "Artificial Intelligence"
    db.session.commit()
    html = auth.get("/student/programs?mine=1").get_data(as_text=True)
    assert "MSc Machine Learning" in html
    assert "Showing 1–1 of 1 programs" in html


def test_preference_filter_needs_preferences(auth):
    html = auth.get("/student/programs?mine=1").get_data(as_text=True)
    assert "Showing 1–12 of 46 programs" in html  # ignored until preferences exist


# ---------------------------------------------------------------------------
# Compare
# ---------------------------------------------------------------------------
def test_parse_ids_limits_and_dedupes():
    assert parse_ids(["1,2", "2", "x", "3"]) == ([1, 2, 3], False)
    assert parse_ids(["1,2,3,4,5"]) == ([1, 2, 3, 4], True)


def test_compare_programs_page(auth):
    ids = [p.id for p in Program.query.limit(5)]
    response = auth.get("/student/compare?type=program&ids=" + ",".join(map(str, ids)))
    html = response.get_data(as_text=True)
    assert html.count('class="compare-head"') == 4          # capped at four
    assert "You can compare up to 4" in html
    assert "Not verified. Check the official page." in html  # no invented tuition
    assert "best" not in html.lower().replace("best-", "")   # never ranks


def test_compare_universities_and_unknown_ids(auth):
    ids = [u.id for u in University.query.limit(2)] + [99999]
    html = auth.get("/student/compare?type=university&ids=" + ",".join(map(str, ids))).get_data(as_text=True)
    assert html.count('class="compare-head"') == 2


def test_preference_fit_is_objective(app, student):
    profile = StudentProfile.query.filter_by(user_id=student.id).one()
    profile.preferred_countries, profile.preferred_degree = "Italy", "Master"
    profile.preferred_fields, profile.budget_annual, profile.budget_currency = "Computer Science", 20000, "EUR"
    program = _program("MSc Computer Science and Engineering", "PoliMi")
    fits = {f.label: f.state for f in preference_fit(program, profile)}
    assert fits == {"In your preferred countries": "yes", "Matches your degree level": "yes",
                    "In one of your fields": "yes", "Tuition within your budget": "unknown"}
    program.annual_tuition_eur, program.last_verified, program.is_demo = 4000, date.today(), False
    fits = {f.label: f.state for f in preference_fit(program, profile)}
    assert fits["Tuition within your budget"] == "yes"


# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------
def _create(client, program, **extra):
    return client.post("/student/applications/new", data={"program_id": program.id, **extra})


def test_create_application_and_prevent_duplicates(auth, student):
    program = Program.query.first()
    first = _create(auth, program, personal_deadline=(date.today() + timedelta(days=30)).isoformat())
    app_row = Application.query.filter_by(student_id=student.id).one()
    assert first.headers["Location"].endswith(f"/student/applications/{app_row.id}")
    assert app_row.status == ApplicationStatus.DRAFT
    second = _create(auth, program)
    assert second.headers["Location"].endswith(f"/student/applications/{app_row.id}")
    assert Application.query.count() == 1


def test_create_rejects_missing_program(auth):
    assert auth.post("/student/applications/new", data={"program_id": 99999}).status_code == 404
    assert auth.post("/student/applications/new", data={}).status_code == 302
    assert Application.query.count() == 0


def test_status_change_sets_dates_audits_and_notifies_expert(auth, student):
    expert = make_user(Role.EXPERT, "eva@test.io", "Eva Expert")
    StudentProfile.query.filter_by(user_id=student.id).one().assigned_expert_id = expert.id
    db.session.commit()
    _create(auth, Program.query.first())
    app_row = Application.query.one()
    auth.post(f"/student/applications/{app_row.id}", data={"status": ApplicationStatus.SUBMITTED})
    db.session.refresh(app_row)
    assert app_row.submitted_on == date.today()
    audit = AuditLog.query.filter_by(entity_type="application", entity_id=app_row.id, field_name="status").one()
    assert (audit.old_value, audit.new_value) == ("draft", "submitted")
    assert Notification.query.filter_by(user_id=expert.id).count() == 2  # created + status change
    auth.post(f"/student/applications/{app_row.id}", data={"status": ApplicationStatus.ACCEPTED,
                                                           "submitted_on": app_row.submitted_on.isoformat()})
    db.session.refresh(app_row)
    assert app_row.decided_on == date.today() and not app_row.is_open


def test_application_date_validation(auth):
    _create(auth, Program.query.first())
    app_row = Application.query.one()
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    for data in ({"status": "submitted", "submitted_on": tomorrow},
                 {"status": "accepted", "submitted_on": "2026-01-10", "decided_on": "2026-01-01"},
                 {"status": "not-a-status"}):
        assert auth.post(f"/student/applications/{app_row.id}", data=data).status_code == 400


def test_applications_are_private(client, auth, student):
    _create(auth, Program.query.first())
    app_row = Application.query.one()
    client.post("/logout")
    make_user(Role.STUDENT, "other@test.io")
    login(client, "other@test.io")
    assert client.get(f"/student/applications/{app_row.id}").status_code == 404
    assert client.post(f"/student/applications/{app_row.id}", data={"status": "withdrawn"}).status_code == 404
    assert client.post(f"/student/applications/{app_row.id}/delete").status_code == 404
    assert db.session.get(Application, app_row.id).status == ApplicationStatus.DRAFT


def test_delete_application(auth):
    _create(auth, Program.query.first())
    app_row = Application.query.one()
    assert auth.post(f"/student/applications/{app_row.id}/delete").status_code == 302
    assert Application.query.count() == 0
    assert AuditLog.query.filter_by(action="application.delete").count() == 1


def test_application_filters(auth, student):
    p1, p2 = Program.query.limit(2).all()
    _create(auth, p1)
    _create(auth, p2)
    closed = Application.query.filter_by(program_id=p2.id).one()
    closed.status = ApplicationStatus.WITHDRAWN
    db.session.commit()
    assert p2.name not in auth.get("/student/applications").get_data(as_text=True).split("Track an application")[0]
    assert p2.name in auth.get("/student/applications?show=closed").get_data(as_text=True)


def test_stage_states_and_target_dates(app, student):
    program = Program.query.first()
    row = Application(student_id=student.id, program=program, status=ApplicationStatus.READY_TO_SUBMIT,
                      personal_deadline=date.today() - timedelta(days=3))
    states = [s for _, _, s in app_service.stage_states(row)]
    assert states[:3] == ["done"] * 3 and states[3] == "current" and states[4:] == ["todo"] * 4
    assert app_service.days_left(row) == -3          # overdue before submission
    row.status = ApplicationStatus.SUBMITTED
    assert app_service.days_left(row) is None        # target date no longer applies
    row.status = ApplicationStatus.WITHDRAWN
    assert all(s == "todo" for _, _, s in app_service.stage_states(row))


def test_track_button_on_program_page(auth):
    program = Program.query.first()
    html = auth.get(f"/programs/{program.id}").get_data(as_text=True)
    assert "Track this application" in html
    _create(auth, program)
    assert "You are tracking this application" in auth.get(f"/programs/{program.id}").get_data(as_text=True)


# ---------------------------------------------------------------------------
# Roadmap and dashboard
# ---------------------------------------------------------------------------
def test_roadmap_toggle(auth, student):
    data = auth.post("/student/roadmap/profile", json={"complete": True}).get_json()
    assert data == {"key": "profile", "complete": True, "percent": 8}
    assert RoadmapProgress.query.filter_by(student_id=student.id).count() == 1
    auth.post("/student/roadmap/profile", data={"complete": "0"})
    assert RoadmapProgress.query.filter_by(student_id=student.id).count() == 0
    assert auth.post("/student/roadmap/unknown", json={"complete": True}).status_code == 404


def test_roadmap_hints_never_auto_complete(auth, student):
    auth.post("/student/shortlist/toggle", json={"type": "program", "id": Program.query.first().id})
    html = auth.get("/student/roadmap").get_data(as_text=True)
    assert "You have programs on your shortlist." in html
    assert RoadmapProgress.query.count() == 0


def test_dashboard_ignores_target_dates_after_submission(auth, student):
    program = Program.query.first()
    db.session.add(Application(student_id=student.id, program_id=program.id, status=ApplicationStatus.SUBMITTED,
                               personal_deadline=date.today() - timedelta(days=5), submitted_on=date.today()))
    db.session.commit()
    html = auth.get("/student/dashboard").get_data(as_text=True)
    assert "overdue" not in html
