"""Phase 13: the Student Command Center pages. Access rules, data isolation, links and regressions."""
import re
from contextlib import contextmanager
from datetime import timedelta

import pytest
from sqlalchemy import event

from app.extensions import db
from app.models import ApplicationStatus, Notification, ReminderLog, Role, StudentProfile
from app.services import deadlines as dl
from app.services import reminders
from app.services import tasks as task_service
from tests.conftest import PASSWORD, login, make_user
from tests.test_deadlines import save, track, world  # noqa: F401  (fixture)

PAGES = ("/student/dashboard", "/student/next-steps", "/student/journey")


def today(n=0):
    return dl.local_today() + timedelta(days=n)


def html(response):
    assert response.status_code == 200, response.status_code
    return response.get_data(as_text=True)


def as_student(client, world, who="student"):
    login(client, world[who].email)
    return world[who]


def prefer(student):
    p = student.student_profile
    p.preferred_countries, p.preferred_degree, p.preferred_fields = "Germany", "Master", "Data Science"
    db.session.commit()


# ---------------------------------------------------------------------------
# Access
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("url", PAGES)
def test_pages_need_a_signed_in_student(app, client, users, url):
    response = client.get(url)
    assert response.status_code == 302 and "/login" in response.headers["Location"]
    for role in (Role.EXPERT, Role.ADMIN):
        other = app.test_client()
        login(other, users[role].email)
        assert other.get(url).status_code == 403


@pytest.mark.parametrize("url", PAGES)
def test_pages_render_for_a_new_student(client, users, url):
    login(client, users[Role.STUDENT].email)
    page = html(client.get(url))
    assert "/admin/" not in page
    assert "Sam" in page or url != "/student/dashboard"


def test_new_student_dashboard_is_honest(client, users):
    login(client, users[Role.STUDENT].email)
    page = html(client.get("/student/dashboard"))
    assert "Not enough information to calculate financial readiness." in page
    assert "Complete your study preferences" in page
    assert "No arrival plan yet." in page
    assert not re.search(r"\b\d+% ready\b", page)


def test_dashboard_shows_only_the_signed_in_students_records(client, world):
    track(world["other"], world["it"]["program"], ApplicationStatus.ACCEPTED)
    task_service.create(world["other"].id, world["other"], title="Olga private task", due_date=today(2))
    db.session.commit()
    as_student(client, world)
    for url in PAGES:
        page = html(client.get(url))
        assert "Olga private task" not in page and "Data Science Italy" not in page


def test_next_steps_page_filters_by_priority_and_ignores_unknown_values(client, world):
    student = as_student(client, world)
    prefer(student)
    task_service.create(student.id, student, title="Urgent form", due_date=today(1))
    db.session.commit()
    page = html(client.get("/student/next-steps"))
    assert "Urgent form" in page and "Critical" in page
    critical = html(client.get("/student/next-steps?priority=critical"))
    assert "Urgent form" in critical
    low = html(client.get("/student/next-steps?priority=low"))
    assert "Urgent form" not in low
    assert "Urgent form" in html(client.get("/student/next-steps?priority=<script>"))


def test_every_internal_link_on_the_pages_opens(client, world):
    student = as_student(client, world)
    prefer(student)
    save(student, program=world["de"]["program"])
    save(student, university=world["it"]["uni"])
    track(student, world["de"]["program"], ApplicationStatus.READY_TO_SUBMIT, target=today(6))
    links = set()
    for url in PAGES:
        page = html(client.get(url))
        links |= set(re.findall(r'href="(/student/[^"#]*)', page))
        assert 'href="#"' not in page and 'href=""' not in page
    links = {link.replace("&amp;", "&") for link in links if "logout" not in link}
    assert links
    for link in sorted(links):
        assert client.get(link).status_code == 200, link


def test_dashboard_lists_tracked_applications_with_recorded_status(client, world):
    student = as_student(client, world)
    track(student, world["de"]["program"], ApplicationStatus.SUBMITTED)
    page = html(client.get("/student/dashboard"))
    assert "Data Science Germany" in page and "University of Germany" in page and "Applied" in page


def test_journey_page_shows_fourteen_stages_with_evidence(client, world):
    student = as_student(client, world)
    prefer(student)
    page = html(client.get("/student/journey"))
    for title in ("Profile completion", "Destination selection", "Scholarship research", "Visa preparation",
                  "Arrival and student life"):
        assert title in page
    assert "Preferred: Germany." in page


# ---------------------------------------------------------------------------
# Notifications: the existing system, no duplicates
# ---------------------------------------------------------------------------
def test_opening_the_pages_sends_no_reminders(client, world):
    student = as_student(client, world)
    task_service.create(student.id, student, title="Pay deposit", due_date=today(1))
    db.session.commit()
    for url in PAGES * 2:
        html(client.get(url))
    assert Notification.query.filter_by(user_id=student.id).count() == 0 and ReminderLog.query.count() == 0
    sent = reminders.send_reminders()                       # the scheduled command still sends it, once
    assert [title for _, title in sent] == ["Task due tomorrow: Pay deposit"]
    assert reminders.send_reminders() == []


@contextmanager
def writes():
    """Every INSERT, UPDATE or DELETE sent to the database inside the block."""
    seen = []

    def spy(conn, cursor, statement, *args):
        if statement.lstrip().split(" ", 1)[0].upper() in ("INSERT", "UPDATE", "DELETE"):
            seen.append(statement)
    event.listen(db.engine, "before_cursor_execute", spy)
    try:
        yield seen
    finally:
        event.remove(db.engine, "before_cursor_execute", spy)


@pytest.mark.parametrize("url", PAGES)
def test_pages_write_nothing_to_the_database(client, world, url):
    student = as_student(client, world)
    prefer(student)
    save(student, program=world["de"]["program"])
    track(student, world["de"]["program"], ApplicationStatus.READY_TO_SUBMIT, target=today(2))
    task_service.create(student.id, student, title="Pay deposit", due_date=today(-1))
    db.session.commit()
    with writes() as seen:
        html(client.get(url))
        html(client.get(url))
    assert seen == []


def test_pages_do_not_create_a_missing_profile(app, client):
    user = make_user(Role.STUDENT, "bare@test.io", "Bare Student")
    db.session.delete(user.student_profile)
    db.session.commit()
    login(client, "bare@test.io")
    with writes() as seen:
        for url in PAGES:
            assert "Complete your study preferences" in html(client.get(url)) or url == "/student/journey"
    assert seen == []
    assert StudentProfile.query.filter_by(user_id=user.id).count() == 0


def test_notifications_on_the_dashboard_are_the_students_own(client, world):
    db.session.add_all([Notification(user_id=world["other"].id, title="Olga notice"),
                        Notification(user_id=world["student"].id, title="Sam notice")])
    db.session.commit()
    as_student(client, world)
    page = html(client.get("/student/dashboard"))
    assert "Sam notice" in page and "Olga notice" not in page


# ---------------------------------------------------------------------------
# Regression: the rest of the app keeps working
# ---------------------------------------------------------------------------
def test_sidebar_links_to_the_new_pages(client, users):
    login(client, users[Role.STUDENT].email)
    page = html(client.get("/student/dashboard"))
    assert 'href="/student/next-steps"' in page and 'href="/student/journey"' in page
    assert 'href="/student/deadlines"' in page


def test_admin_and_expert_areas_are_unchanged(app, client, users):
    login(client, users[Role.ADMIN].email)
    assert client.get("/admin/dashboard").status_code == 200
    expert = app.test_client()
    login(expert, users[Role.EXPERT].email)
    assert expert.get("/expert/dashboard").status_code == 200
    assert expert.get("/student/dashboard").status_code == 403


def test_pages_do_not_change_anything_on_get(client, world):
    student = as_student(client, world)
    track(student, world["de"]["program"])
    before = [(a.id, a.status, a.updated_at) for a in student.applications]
    for url in PAGES:
        html(client.get(url))
    db.session.expire_all()
    assert [(a.id, a.status, a.updated_at) for a in student.applications] == before


def test_inactive_student_cannot_open_the_pages(client, app):
    make_user(Role.STUDENT, "off@test.io", "Off Student", active=False)
    login(client, "off@test.io", PASSWORD)
    assert client.get("/student/dashboard").status_code == 302
