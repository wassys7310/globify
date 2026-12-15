"""Phase 10: Deadline Center pages, ownership, admin management and integration with the existing pages."""
from datetime import date, timedelta

import pytest

from app.extensions import db
from app.models import (AuditLog, Notification, ProgramDeadline, ReminderLog, Role, ScholarshipDeadline,
                        Task, TaskStatus, UniversityDeadline)
from app.models.deadline import DeadlineStatus
from app.services import tasks as task_service
from tests.conftest import login, make_user
from tests.test_deadlines import SOURCE, save, task, track, verified, world  # noqa: F401  (world is a fixture)

BASE = "/student/deadlines"


def soon(n):
    return date.today() + timedelta(days=n)


def official(world, due, code="it", **extra):  # noqa: F811
    return verified(ProgramDeadline(program_id=world[code]["program"].id, intake="September 2027", deadline=due),
                    **extra)


@pytest.fixture
def student(client, world):  # noqa: F811
    login(client, "sam@test.io")
    return client


@pytest.fixture
def admin(client, world):  # noqa: F811
    make_user(Role.ADMIN, "admin@test.io", "Ada Admin")
    login(client, "admin@test.io")
    return client


def page(client, path, status=200):
    response = client.get(path)
    assert response.status_code == status, (path, response.status_code)
    return response.get_data(as_text=True)


# ---------------------------------------------------------------------------
# Access
# ---------------------------------------------------------------------------
PAGES = [BASE, f"{BASE}/calendar", f"{BASE}/timeline", f"{BASE}/reminders", f"{BASE}/reminders/new"]


@pytest.mark.parametrize("path", PAGES)
def test_pages_need_a_student_account(client, world, path):  # noqa: F811
    response = client.get(path)
    assert response.status_code == 302 and "/login" in response.headers["Location"]
    make_user(Role.EXPERT, "eva@test.io")
    login(client, "eva@test.io")
    assert client.get(path).status_code == 403


@pytest.mark.parametrize("path", PAGES)
def test_pages_open_without_any_data(student, path):
    assert "Deadline Center" in page(student, path)


def test_another_students_dates_are_not_found(student, world):  # noqa: F811
    theirs = task(world["other"], soon(5), title="Private plan")
    app = track(world["other"], world["it"]["program"], target=soon(5))
    task_id = theirs.id
    for path in (f"{BASE}/item/task/{task_id}", f"{BASE}/item/target/{app.id}", f"{BASE}/reminders/{task_id}/edit"):
        assert student.get(path).status_code == 404, path
    data = {"title": "Hacked", "due_date": soon(6).isoformat(), "category": "personal"}
    assert student.post(f"{BASE}/reminders/{task_id}/edit", data=data).status_code == 404
    assert student.post(f"/student/tasks/{task_id}/delete").status_code == 404
    assert student.post(f"/student/tasks/{task_id}/status", data={"status": "done"}).status_code == 404
    db.session.expire_all()
    kept = db.session.get(Task, task_id)
    assert kept.title == "Private plan" and kept.status == TaskStatus.TODO
    for path in PAGES:
        assert "Private plan" not in page(student, path)


def test_unknown_items_are_not_found(student, world):  # noqa: F811
    demo = ProgramDeadline(program_id=world["it"]["program"].id, intake="Demo", deadline=soon(5))
    db.session.add(demo)
    db.session.commit()
    for path in (f"item/program/{demo.id}", "item/program/999", "item/secret/1", "timeline/task/1", "timeline/program/999"):
        assert student.get(f"{BASE}/{path}").status_code == 404, path


def test_csrf_is_required(app, world):  # noqa: F811
    app.config["WTF_CSRF_ENABLED"] = True
    try:
        client = app.test_client()
        with client.session_transaction() as session:
            user = world["student"]
            session["_user_id"], session["_fresh"] = user.get_id(), True
        for path in (f"{BASE}/reminders/new", f"{BASE}/reminders/settings", f"{BASE}/timeline/program/1"):
            assert client.post(path, data={"title": "x"}).status_code == 400, path
        assert Task.query.count() == 0
    finally:
        app.config["WTF_CSRF_ENABLED"] = False


# ---------------------------------------------------------------------------
# Overview, calendar and detail
# ---------------------------------------------------------------------------
def test_overview_separates_official_and_own_dates(student, world):  # noqa: F811
    save(world["student"], program=world["it"]["program"])
    official(world, soon(5))
    task(world["student"], soon(-2), title="Late thing")
    html = page(student, BASE)
    for text in ("Official deadline", "Your own date", "Overdue · 2 days ago", "In 5 days", "Important application dates",
                 "not by email or on your phone"):
        assert text in html, text


def test_overview_filters_and_scope(student, world):  # noqa: F811
    save(world["student"], program=world["it"]["program"])
    official(world, soon(5))
    official(world, soon(6), code="de")
    task(world["student"], soon(3), title="Ring the bank")
    html = page(student, f"{BASE}?type=program")
    assert "dl-row" in html and html.count('<li class="dl-row') == 1
    assert page(student, f"{BASE}?status=overdue").count('<li class="dl-row') == 2      # not offered, so ignored
    everything = page(student, f"{BASE}?scope=all")
    assert "Data Science Germany" in everything and "Ring the bank" not in everything
    one = page(student, f"{BASE}?scope=all&country={world['de']['country'].id}")
    assert one.count('<li class="dl-row') == 1


def test_items_without_a_verified_date_point_to_the_official_page(student, world):  # noqa: F811
    save(world["student"], program=world["it"]["program"])
    db.session.add(ProgramDeadline(program_id=world["it"]["program"].id, intake="Demo", deadline=date(2029, 3, 4)))
    db.session.commit()
    html = page(student, BASE)
    assert "No verified deadline recorded" in html and SOURCE in html and "Add my own date" in html
    assert "04 Mar 2029" not in html
    assert '<li class="dl-row' not in page(student, f"{BASE}/calendar?date=2029-03-04")


def test_outdated_record_is_announced_without_its_date(student, world):  # noqa: F811
    save(world["student"], program=world["it"]["program"])
    d = official(world, date(2029, 3, 4), record_status=DeadlineStatus.OUTDATED)
    html = page(student, BASE)
    assert "being checked again" in html and "04 Mar 2029" not in html
    assert "marked as outdated" in page(student, f"{BASE}/item/program/{d.id}")


def test_calendar_month_week_and_navigation(student, world):  # noqa: F811
    save(world["student"], program=world["it"]["program"])
    official(world, date(2029, 3, 14))
    html = page(student, f"{BASE}/calendar?date=2029-03-01")
    assert "March 2029" in html and html.count("cal-chip dl-program") == 1
    assert "date=2029-02-28" in html and "date=2029-04-01" in html
    week = page(student, f"{BASE}/calendar?view=week&date=2029-03-14")
    assert "12 Mar 2029 to 18 Mar 2029" in week and "cal-chip dl-program" in week
    assert "cal-chip dl-" not in page(student, f"{BASE}/calendar?date=2029-04-01")


@pytest.mark.parametrize("query", ["date=nonsense", "date=9999-99-99", "view=year", "date=0001-01-01&view=week",
                                   "date=2100-12-31", "date=2000-01-01", "scope=x&country=abc"])
def test_calendar_survives_bad_input(student, query):
    page(student, f"{BASE}/calendar?{query}")


def test_calendar_keeps_filters_while_navigating(student, world):  # noqa: F811
    save(world["student"], program=world["it"]["program"])
    official(world, date(2029, 3, 14))
    html = page(student, f"{BASE}/calendar?date=2029-03-01&type=program")
    assert "type=program" in html.split("cal-nav")[1].split("cal-tools")[0]


def test_detail_shows_every_recorded_field(student, world):  # noqa: F811
    save(world["student"], program=world["it"]["program"])
    d = official(world, soon(40), timezone="Europe/Rome", title="Second call", note="Upload one PDF.",
                 applicant_group="Non-EU applicants")
    html = page(student, f"{BASE}/item/program/{d.id}")
    for text in ("Second call", "Application deadline", "Data Science Italy", "University of Italy", "Italy",
                 "September 2027", "Europe/Rome", "Non-EU applicants", "Upload one PDF.", "www.example.edu",
                 "01 Dec 2026", "Active", "Preparation timeline", "Planned"):
        assert text in html, text


def test_user_text_is_escaped(student, world):  # noqa: F811
    task(world["student"], soon(2), title="<script>alert(1)</script>")
    for path in (BASE, f"{BASE}/calendar", f"{BASE}/reminders"):
        assert "<script>alert(1)" not in page(student, path)


# ---------------------------------------------------------------------------
# Personal reminders
# ---------------------------------------------------------------------------
def reminder(**changes):
    return {"title": "Order translations", "due_date": soon(20).isoformat(), "category": "document", "related": "",
            "description": "Two copies", **changes}


def test_create_edit_complete_and_delete_a_reminder(student, world):  # noqa: F811
    save(world["student"], program=world["it"]["program"])
    related = f"program:{world['it']['program'].id}"
    assert student.post(f"{BASE}/reminders/new", data=reminder(related=related, own_days="y", days=["7", "1"])
                        ).status_code == 302
    t = Task.query.one()
    assert (t.student_id, t.category, t.program_id, t.reminder_days) == (world["student"].id, "document",
                                                                         world["it"]["program"].id, "7,1")
    assert "Order translations" in page(student, f"{BASE}/reminders")
    form = page(student, f"{BASE}/reminders/{t.id}/edit")
    assert f'selected value="{related}"' in form
    assert student.post(f"{BASE}/reminders/{t.id}/edit", data=reminder(title="Order copies", category="visa")
                        ).status_code == 302
    db.session.expire_all()
    t = Task.query.one()
    assert (t.title, t.category, t.program_id, t.reminder_days) == ("Order copies", "visa", None, None)
    student.post(f"/student/tasks/{t.id}/status", data={"status": "done", "next": f"{BASE}/reminders"})
    history = page(student, f"{BASE}/reminders")
    assert "Finished reminders are kept here" not in history and "Order copies" in history
    response = student.post(f"/student/tasks/{t.id}/delete", data={"next": f"{BASE}/reminders"})
    assert response.headers["Location"].endswith(f"{BASE}/reminders") and Task.query.count() == 0
    actions = {a.action for a in AuditLog.query}
    assert {"task.create", "task.update", "task.delete"} <= actions


@pytest.mark.parametrize("changes,message", [
    ({"title": "  "}, "Describe the reminder."), ({"due_date": ""}, "Choose a date."),
    ({"due_date": "2020-01-01"}, "Choose today or a later date."), ({"due_date": "31/12/2027"}, "Choose a date."),
    ({"due_date": (date.today() + timedelta(days=5 * 365)).isoformat()}, "within the next three years"),
    ({"category": "other"}, "Not a valid choice"), ({"days": ["5"]}, "not a valid choice"),
    ({"title": "x" * 161}, "longer than 160")])
def test_reminder_input_is_validated(student, changes, message):
    response = student.post(f"{BASE}/reminders/new", data=reminder(**changes))
    assert response.status_code == 400 and message.lower() in response.get_data(as_text=True).lower()
    assert Task.query.count() == 0


def test_a_reminder_can_only_point_to_saved_or_tracked_items(student, world):  # noqa: F811
    for related in (f"program:{world['it']['program'].id}", "program:999", "user:1", "program:abc"):
        assert student.post(f"{BASE}/reminders/new", data=reminder(related=related)).status_code == 400, related
    assert Task.query.count() == 0


def test_expert_tasks_can_be_completed_but_not_edited(student, world):  # noqa: F811
    expert = make_user(Role.EXPERT, "eva@test.io", "Eva Expert")
    t = task_service.create(world["student"].id, expert, title="Send me your CV", due_date=soon(4))
    db.session.commit()
    html = page(student, f"{BASE}/reminders")
    assert "Send me your CV" in html and f"reminders/{t.id}/edit" not in html
    assert student.get(f"{BASE}/reminders/{t.id}/edit").status_code == 302
    student.post(f"/student/tasks/{t.id}/delete")
    assert Task.query.count() == 1


def test_reminder_times_are_saved_and_validated(student, world):  # noqa: F811
    url = f"{BASE}/reminders/settings"
    student.post(url, data={"days": ["14", "1"]})
    db.session.expire_all()
    assert world["student"].student_profile.reminder_days == "14,1"
    student.post(url, data={"days": ["99"]})
    db.session.expire_all()
    assert world["student"].student_profile.reminder_days == "14,1"
    student.post(url, data={})
    db.session.expire_all()
    assert world["student"].student_profile.reminder_days == ""


def test_opening_the_center_delivers_due_reminders_once(student, world):  # noqa: F811
    task(world["student"], soon(1), title="Call the office")
    for _ in range(3):
        page(student, BASE)
    assert Notification.query.filter_by(title="Task due tomorrow: Call the office").count() == 1
    html = page(student, f"{BASE}/reminders")
    assert "Task due tomorrow: Call the office" in html
    assert ReminderLog.query.count() == 1


# ---------------------------------------------------------------------------
# Timeline
# ---------------------------------------------------------------------------
def test_timeline_page_labels_recommendations_and_adds_steps(student, world):  # noqa: F811
    save(world["student"], program=world["it"]["program"])
    d = official(world, soon(200))
    assert "Data Science Italy" in page(student, f"{BASE}/timeline")
    url = f"{BASE}/timeline/program/{d.id}"
    html = page(student, url)
    assert "These dates are recommendations, not official dates." in html and "official deadline" in html
    assert html.count('name="steps"') == 7
    assert student.post(url, data={"steps": ["documents", "visa"]}).status_code == 302
    assert Task.query.filter_by(student_id=world["student"].id).count() == 2
    student.post(url, data={"steps": ["documents", "visa"]})
    assert Task.query.count() == 2
    html = page(student, url)
    assert html.count('name="steps"') == 5 and "In your plan" in html
    recommended = Task.query.filter_by(category="document").one()
    assert "Recommended date, not an official one" in page(student, f"{BASE}/item/task/{recommended.id}")
    assert "Recommended date, not an official one" in page(student, "/student/tasks")


def test_timeline_update_after_the_official_date_moves(student, world):  # noqa: F811
    save(world["student"], program=world["it"]["program"])
    d = official(world, soon(200))
    url = f"{BASE}/timeline/program/{d.id}"
    student.post(url, data={"steps": ["submit"]})
    d = db.session.get(ProgramDeadline, d.id)
    d.deadline = soon(210)
    db.session.commit()
    assert "The official deadline has changed." in page(student, url)
    student.post(f"{url}/update")
    db.session.expire_all()
    assert Task.query.one().due_date == soon(203)
    assert "The official deadline has changed." not in page(student, url)


def test_no_timeline_for_a_passed_deadline(student, world):  # noqa: F811
    save(world["student"], program=world["it"]["program"])
    d = official(world, soon(-3))
    assert "No timeline for this date" in page(student, f"{BASE}/timeline/program/{d.id}")
    student.post(f"{BASE}/timeline/program/{d.id}", data={"steps": ["submit"]})
    assert Task.query.count() == 0


def test_saving_a_program_mentions_only_a_verified_deadline(student, world):  # noqa: F811
    program_id = world["it"]["program"].id
    body = {"type": "program", "id": program_id}
    db.session.add(ProgramDeadline(program_id=program_id, intake="Demo", deadline=soon(30)))
    db.session.commit()
    assert "deadline" not in student.post("/student/shortlist/toggle", json=body).get_json()["message"].lower()
    student.post("/student/shortlist/toggle", json=body)
    official(world, soon(60))
    message = student.post("/student/shortlist/toggle", json=body).get_json()["message"]
    assert f"Next verified deadline: {soon(60):%d %b %Y}" in message


# ---------------------------------------------------------------------------
# Integration with the existing pages
# ---------------------------------------------------------------------------
def test_dashboard_and_navigation(student, world):  # noqa: F811
    save(world["student"], program=world["it"]["program"])
    official(world, soon(5))
    html = page(student, "/student/dashboard")
    assert 'id="center-title"' in html and 'href="/student/deadlines"' in html and "1 in the next 14 days" in html
    home = page(student, "/")
    assert "Deadline Center" in home and "Deadline tracker" not in home


def test_public_pages_show_active_dates_with_type_and_zone(client, world):  # noqa: F811
    program, uni = world["it"]["program"], world["it"]["uni"]
    official(world, date(2029, 3, 4), kind="document", timezone="Europe/Rome")
    official(world, date(2029, 5, 6), record_status=DeadlineStatus.OUTDATED)
    verified(UniversityDeadline(university_id=uni.id, deadline=date(2029, 7, 8), intake="Autumn"))
    verified(ScholarshipDeadline(scholarship_id=world["scholarship"].id, round_label="R", deadline=date(2029, 9, 10)),
             record_status=DeadlineStatus.INACTIVE)
    for path in (f"/programs/{program.id}", f"/universities/{uni.id}"):
        html = page(client, path)
        assert "04 Mar 2029" in html and "Document submission deadline" in html and "Europe/Rome" in html
        assert "08 Jul 2029" in html and "06 May 2029" not in html
    assert "10 Sep 2029" not in page(client, f"/scholarships/{world['scholarship'].id}")


# ---------------------------------------------------------------------------
# Admin
# ---------------------------------------------------------------------------
def values(world, **changes):  # noqa: F811
    return {"university_id": world["it"]["uni"].id, "kind": "application", "title": "", "intake": "September 2027",
            "deadline": soon(90).isoformat(), "timezone": "Europe/Rome", "applicant_group": "", "note": "",
            "record_status": "active", "official_url": SOURCE, "last_verified": date.today().isoformat(), **changes}


NEW = "/admin/university_deadlines/new"


@pytest.mark.parametrize("email,role", [("sam@test.io", None), ("eva@test.io", Role.EXPERT)])
def test_only_admins_manage_deadlines(client, world, email, role):  # noqa: F811
    d = official(world, soon(20))
    if role:
        make_user(role, email)
    login(client, email)
    for path in ("/admin/deadline-center", NEW, f"/admin/deadlines/{d.id}/edit"):
        assert client.get(path).status_code == 403, path
    for path in (NEW, f"/admin/deadline-center/program/{d.id}/status", "/admin/deadline-center/disable-expired",
                 f"/admin/deadlines/{d.id}/verify", f"/admin/deadlines/{d.id}/delete"):
        assert client.post(path, data={"status": "inactive"}).status_code == 403, path
    db.session.expire_all()
    assert ProgramDeadline.query.one().record_status == "active" and UniversityDeadline.query.count() == 0


def test_admin_adds_and_edits_a_deadline(admin, world):  # noqa: F811
    assert admin.post(NEW, data=values(world)).status_code == 302
    d = UniversityDeadline.query.one()
    assert d.is_published and d.timezone == "Europe/Rome" and d.updated_by_id
    edit = f"/admin/university_deadlines/{d.id}/edit"
    assert admin.post(edit, data=values(world, title="Second call", deadline=soon(95).isoformat())).status_code == 302
    db.session.expire_all()
    d = UniversityDeadline.query.one()
    assert (d.title, d.deadline) == ("Second call", soon(95))
    changed = {a.field_name for a in AuditLog.query.filter_by(action="university_deadline.update")}
    assert {"title", "deadline"} <= changed


@pytest.mark.parametrize("changes,message", [
    ({"timezone": "Mars/Base"}, "Not a valid choice"), ({"kind": "party"}, "Not a valid choice"),
    ({"record_status": "gone"}, "Not a valid choice"), ({"university_id": "999"}, "Not a valid choice"),
    ({"deadline": "2099-01-01"}, "Check the year"), ({"deadline": "soon"}, "This field is required"),
    ({"official_url": "javascript:alert(1)"}, "https://"), ({"official_url": ""}, "Add the official source URL"),
    ({"last_verified": ""}, "Add the date you verified it"),
    ({"last_verified": (date.today() + timedelta(days=1)).isoformat()}, "cannot be in the future")])
def test_admin_input_is_validated(admin, world, changes, message):  # noqa: F811
    response = admin.post(NEW, data=values(world, **changes))
    assert response.status_code == 400 and message in response.get_data(as_text=True)
    assert UniversityDeadline.query.count() == 0


def test_duplicates_are_refused(admin, world):  # noqa: F811
    admin.post(NEW, data=values(world))
    response = admin.post(NEW, data=values(world))
    assert response.status_code == 400 and "already recorded" in response.get_data(as_text=True)
    assert admin.post(NEW, data=values(world, applicant_group="Non-EU applicants")).status_code == 302
    assert UniversityDeadline.query.count() == 2


def test_changing_the_date_or_source_needs_a_new_check(admin, world):  # noqa: F811
    d = official(world, soon(50))
    data = values(world, program_id=world["it"]["program"].id, last_verified="2026-12-01", timezone="")
    if date.today() == date(2026, 12, 1):
        pytest.skip("the recorded check is today's")
    url = f"/admin/deadlines/{d.id}/edit"
    for change in ({"deadline": soon(55).isoformat()}, {"deadline": soon(50).isoformat(), "official_url": SOURCE + "/new"}):
        response = admin.post(url, data={**data, **change})
        assert response.status_code == 400 and "Enter the day you checked" in response.get_data(as_text=True)
    ok = {**data, "deadline": soon(55).isoformat(), "last_verified": date.today().isoformat()}
    assert admin.post(url, data=ok).status_code == 302
    db.session.expire_all()
    assert ProgramDeadline.query.one().deadline == soon(55)


def test_verification_publishes_a_record_and_needs_a_source(admin, world):  # noqa: F811
    d = ProgramDeadline(program_id=world["it"]["program"].id, intake="September 2027", deadline=soon(50))
    db.session.add(d)
    db.session.commit()
    admin.post(f"/admin/deadlines/{d.id}/verify")
    db.session.expire_all()
    assert not ProgramDeadline.query.one().is_verified
    ProgramDeadline.query.one().official_url = SOURCE
    db.session.commit()
    admin.post(f"/admin/deadlines/{d.id}/verify")
    db.session.expire_all()
    assert ProgramDeadline.query.one().is_published and ProgramDeadline.query.one().last_verified == date.today()


def test_outdated_records_return_only_through_verification(admin, world):  # noqa: F811
    d = official(world, soon(50))
    url = f"/admin/deadline-center/program/{d.id}/status"

    def status():
        db.session.expire_all()
        return ProgramDeadline.query.one().record_status
    admin.post(url, data={"status": "outdated"})
    assert status() == "outdated"
    admin.post(url, data={"status": "active"})
    assert status() == "outdated"
    admin.post(f"/admin/deadlines/{d.id}/verify")
    assert status() == "active"
    admin.post(url, data={"status": "inactive"})
    assert status() == "inactive"
    admin.post(url, data={"status": "nonsense"})
    assert status() == "inactive"
    admin.post(url, data={"status": "active"})
    assert status() == "active"
    assert AuditLog.query.filter_by(action="program_deadline.update", field_name="record_status").count() == 4
    assert admin.post("/admin/deadline-center/nothing/1/status", data={"status": "active"}).status_code == 404
    assert admin.post("/admin/deadline-center/program/999/status", data={"status": "active"}).status_code == 404


def test_expired_records_are_disabled_together(admin, world):  # noqa: F811
    old, current = official(world, soon(-10)), official(world, soon(10))
    verified(ScholarshipDeadline(scholarship_id=world["scholarship"].id, round_label="2025", deadline=soon(-30)))
    html = page(admin, "/admin/deadline-center?view=expired")
    assert "2 active records have a date that has passed" in html
    admin.post("/admin/deadline-center/disable-expired")
    db.session.expire_all()
    assert db.session.get(ProgramDeadline, old.id).record_status == "inactive"
    assert db.session.get(ProgramDeadline, current.id).record_status == "active"
    assert ScholarshipDeadline.query.one().record_status == "inactive"
    admin.post(f"/admin/deadline-center/program/{old.id}/status", data={"status": "active"})
    db.session.expire_all()
    assert db.session.get(ProgramDeadline, old.id).record_status == "inactive"       # a past date stays off


def test_admin_overview_views_search_and_pages(admin, world):  # noqa: F811
    for n in range(27):
        official(world, soon(10 + n), intake=f"Intake {n:02d}")
    verified(UniversityDeadline(university_id=world["de"]["uni"].id, deadline=soon(5)))
    db.session.add(ProgramDeadline(program_id=world["de"]["program"].id, intake="Unchecked", deadline=soon(8)))
    db.session.commit()
    first = page(admin, "/admin/deadline-center")
    assert "University of Germany" in first and "page=2" in first and "Intake 26" not in first
    assert "Intake 26" in page(admin, "/admin/deadline-center?page=2")
    assert "Unchecked" in page(admin, "/admin/deadline-center?view=unverified")
    only = page(admin, "/admin/deadline-center?source=university")
    assert "University of Germany" in only and "Intake 00" not in only
    assert "Intake 07" in page(admin, "/admin/deadline-center?q=Intake+07")
    for query in ("view=stale", "view=outdated", "view=inactive", "view=all", "view=x&source=y&page=abc", "q=%25_'"):
        page(admin, f"/admin/deadline-center?{query}")


def test_admin_screens_open(admin, world):  # noqa: F811
    d = verified(UniversityDeadline(university_id=world["it"]["uni"].id, deadline=soon(5)))
    for path in (NEW, "/admin/university_deadlines", f"/admin/university_deadlines/{d.id}/edit", "/admin/deadlines/new",
                 "/admin/deadlines?status=active", "/admin/scholarship_deadlines/new", "/admin/scholarship_deadlines"):
        page(admin, path)
