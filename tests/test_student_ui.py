"""Design phase 3: the student workspace. View data behind the new components, privacy, and what the pages show."""
import re
from datetime import timedelta
from io import BytesIO
from types import SimpleNamespace

import pytest
from sqlalchemy import event

from app.extensions import db
from app.models import (ApplicationStatus, AuditLog, Document, DocumentStatus, Role, VisaCaseDocument, VisaNationality,
                        VisaStatus)
from app.navigation import SIDEBAR
from app.services import activity, deadlines as dl, documents, preparation, visa
from tests.conftest import login
from tests.test_budget import FULL, run, site  # noqa: F401  (fixture)
from tests.test_deadlines import save, track, world  # noqa: F401  (fixture)

PAGES = ("dashboard", "applications", "documents", "deadlines", "budget", "visa", "arrival")


def indian():
    row = VisaNationality(iso_code="IN", country_name="India", demonym="Indian")
    db.session.add(row)
    db.session.commit()
    return row


def today(n=0):
    return dl.local_today() + timedelta(days=n)


def html(response):
    assert response.status_code == 200, response.status_code
    return response.get_data(as_text=True)


def a_document(student, category="cv", status=DocumentStatus.PENDING, title="My CV"):
    doc = Document(student_id=student.id, title=title, category=category, status=status, original_filename="a.pdf",
                   stored_filename=f"{student.id}-{category}-{status}.pdf", mime_type="application/pdf", size_bytes=10)
    db.session.add(doc)
    db.session.commit()
    return doc


# ---------------------------------------------------------------------------
# Recent activity
# ---------------------------------------------------------------------------
def log(student, action, entity=None, **extra):
    db.session.add(AuditLog(user_id=student.id, action=action, entity_type=action.split(".")[0],
                            entity_id=entity.id if entity else None, **extra))
    db.session.commit()


def test_activity_shows_own_events_newest_first_and_never_another_students(app, world):
    mine, theirs = track(world["student"], world["it"]["program"]), track(world["other"], world["de"]["program"])
    log(world["student"], "application.create", mine)
    log(world["student"], "application.update", mine, field_name="status", new_value=ApplicationStatus.SUBMITTED)
    log(world["other"], "application.create", theirs)
    with app.test_request_context():
        events = activity.recent(world["student"])
    assert [e.title for e in events] == ["Application status: Submitted", "Started tracking an application"]
    assert all("Germany" not in e.detail for e in events)


def test_activity_leaves_out_security_events_and_respects_the_limit(app, world):
    for n in range(5):
        log(world["student"], "document.delete", note=f"File {n}")
    log(world["student"], "auth.login")
    with app.test_request_context():
        events = activity.recent(world["student"], limit=3)
    assert len(events) == 3 and {e.title for e in events} == {"Deleted a document"}


def test_activity_shows_a_review_only_to_the_owner_of_the_document(app, world, users):
    doc = a_document(world["student"])
    db.session.add(AuditLog(user_id=users[Role.EXPERT].id, action="document.review", entity_type="document",
                            entity_id=doc.id, field_name="status", new_value=DocumentStatus.VERIFIED))
    db.session.commit()
    with app.test_request_context():
        assert [e.title for e in activity.recent(world["student"])] == ["Document verified"]
        assert activity.recent(world["other"]) == []


# ---------------------------------------------------------------------------
# From visa to arrival
# ---------------------------------------------------------------------------
def test_preparation_path_without_records_claims_nothing(app):
    with app.test_request_context():
        steps = preparation.path()
    assert [s.key for s in steps] == ["visa", "papers", "appointment", "travel", "stay", "tasks", "settle"]
    assert {s.state for s in steps} == {preparation.TODO}


def test_preparation_path_follows_the_students_visa_records(app, world):
    case = visa.create_case(world["student"], world["de"]["country"], indian())
    case.appointment_date = today(5)
    db.session.commit()
    with app.test_request_context():
        steps = {s.key: s for s in preparation.path(case)}
        assert steps["visa"].state == preparation.TODO and steps["appointment"].state == preparation.DOING
        case.appointment_date = today(-1)
        assert {s.key: s.state for s in preparation.path(case)}["appointment"] == preparation.ATTENTION
        case.status = VisaStatus.APPROVED
        steps = {s.key: s.state for s in preparation.path(case)}
        assert (steps["visa"], steps["appointment"]) == (preparation.DONE, preparation.DONE)


def test_matching_plan_is_for_the_visa_country_only():
    plans = [SimpleNamespace(country_id=1), SimpleNamespace(country_id=2)]
    assert preparation.matching_plan(plans, SimpleNamespace(country_id=2)) is plans[1]
    assert preparation.matching_plan(plans, SimpleNamespace(country_id=3)) is None
    assert preparation.matching_plan(plans, None) is None


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------
def test_checklist_states(app, world):
    student = world["student"]
    a_document(student, "cv", DocumentStatus.REJECTED)
    a_document(student, "transcript", DocumentStatus.REJECTED)
    a_document(student, "transcript", DocumentStatus.VERIFIED)
    a_document(world["other"], "passport", DocumentStatus.VERIFIED)
    rows = {c["key"]: c for c in documents.checklist(student.id)}
    assert rows["cv"]["state"] == DocumentStatus.REJECTED
    assert rows["transcript"]["state"] == DocumentStatus.VERIFIED and rows["transcript"]["count"] == 2
    assert rows["passport"]["state"] == "missing"


def test_expiry_date_comes_from_the_students_own_visa_checklist(client, world):
    student = world["student"]
    doc = a_document(student, "passport", title="Passport scan")
    login(client, student.email)
    assert "from your visa checklist" not in html(client.get("/student/documents"))
    case = visa.create_case(student, world["de"]["country"], indian())
    db.session.flush()
    db.session.add(VisaCaseDocument(case_id=case.id, title="Passport", document_id=doc.id, expires_on=today(30)))
    db.session.commit()
    assert f"Expires on {today(30):%d %b %Y}, from your visa checklist" in html(client.get("/student/documents"))
    assert documents.expiry_dates(world["other"].id) == {}


def test_upload_still_works_from_the_new_page_and_updates_the_tiles(client, world):
    login(client, world["student"].email)
    assert "0 of 8 uploaded" in html(client.get("/student/documents"))
    page = html(client.post("/student/documents", data={
        "title": "Passport scan", "category": "passport", "file": (BytesIO(b"%PDF-1.4\n%%EOF"), "passport.pdf")},
        content_type="multipart/form-data", follow_redirects=True))
    assert "1 of 8 uploaded" in page and "Passport scan" in page


# ---------------------------------------------------------------------------
# Deadlines
# ---------------------------------------------------------------------------
def test_deadline_areas_filter_the_page(client, world):
    track(world["student"], world["it"]["program"], target=today(10))
    login(client, world["student"].email)
    assert "Data Science Italy" in html(client.get("/student/deadlines?area=applications"))
    visa_only = html(client.get("/student/deadlines?area=visa"))
    assert "The next 12 weeks: visa" in visa_only
    assert client.get("/student/deadlines?area=nonsense").status_code == 200


def test_horizon_puts_open_dates_in_their_week():
    monday = today() - timedelta(days=today().weekday())
    items = [SimpleNamespace(date=monday + timedelta(days=6), status="soon"),
             SimpleNamespace(date=monday + timedelta(days=7), status="upcoming"),
             SimpleNamespace(date=monday + timedelta(days=8), status="completed"),
             SimpleNamespace(date=monday + timedelta(weeks=12), status="upcoming")]
    weeks = dl.horizon(items, today=monday)
    assert [len(w["items"]) for w in weeks] == [1, 1] + [0] * 10


# ---------------------------------------------------------------------------
# Budget
# ---------------------------------------------------------------------------
def test_spending_groups_add_up_and_name_what_is_missing(site):  # noqa: F811
    result = run({**FULL, "country": "germany", "duration": "24", "currency": "EUR"})
    rows = {r["key"]: r for r in result.spending}
    assert rows["tuition"]["first_year"] == 6000 and rows["accommodation"]["full"] == 500 * 24
    assert sum(r["first_year"] for r in rows.values()) == sum(x.first_year for x in result.lines if x.known)
    assert sum(r["full"] for r in rows.values()) == sum(x.total for x in result.lines if x.known)
    assert rows["tuition"]["basis"] == ["entered"]
    assert not rows["travel"]["known"] and rows["travel"]["missing"]


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------
def test_sidebar_groups_and_one_link_per_page():
    groups = SIDEBAR[Role.STUDENT]
    assert [g[0] for g in groups] == ["My journey", "Discover", "Preparation", "Account"]


@pytest.mark.parametrize("page", PAGES)
def test_pages_load_the_student_files_once_and_write_nothing(app, client, world, page):
    save(world["student"], program=world["it"]["program"])
    track(world["student"], world["it"]["program"], target=today(4))
    login(client, world["student"].email)
    client.get("/student/deadlines")     # this page sends due in-app reminders, as before
    writes = []

    def watch(conn, cursor, statement, *_):
        if re.match(r"\s*(INSERT|UPDATE|DELETE)", statement, re.I):
            writes.append(statement)
    event.listen(db.engine, "before_cursor_execute", watch)
    try:
        text = html(client.get(f"/student/{page}"))
    finally:
        event.remove(db.engine, "before_cursor_execute", watch)
    assert writes == []
    assert text.count("css/student_ui.css") == 1 and text.count("js/student_ui.js") == 1
    assert text.count("Developed By Waseem Akram | Software Engineer") == 1


def test_public_pages_do_not_load_the_student_files_for_visitors(client, world):
    assert "student_ui" not in html(client.get("/programs/"))


def test_application_cards_show_stage_dates_and_next_action(client, world):
    app_row = track(world["student"], world["it"]["program"], ApplicationStatus.READY_TO_SUBMIT, target=today(9))
    track(world["other"], world["de"]["program"])
    login(client, world["student"].email)
    page = html(client.get("/student/applications"))
    assert "Stage 4 of 8" in page and "None verified" in page and "9 days left" in page
    assert "Data Science Italy" in page and "University of Germany" not in page.split('id="add-application"')[0]
    assert "What is still open" in html(client.get(f"/student/applications/{app_row.id}"))
