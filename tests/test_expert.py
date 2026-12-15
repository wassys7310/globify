"""Phase 5: expert workspace and messaging."""
from datetime import date, timedelta

import pytest

from app.extensions import db
from app.models import (Appointment, AppointmentStatus, AuditLog, Document, DocumentStatus, Message, Notification,
                        Program, Role, StudentNote, StudentProfile, Task, utcnow)
from app.services import messages as msg_service
from seed import seed_catalog
from tests.conftest import login, make_user


@pytest.fixture
def world(app):
    seed_catalog()
    elena = make_user(Role.EXPERT, "elena@test.io", "Elena Expert")
    jonas = make_user(Role.EXPERT, "jonas@test.io", "Jonas Expert")
    mine = make_user(Role.STUDENT, "mine@test.io", "Mina Mine")
    theirs = make_user(Role.STUDENT, "theirs@test.io", "Theo Theirs")
    nobody = make_user(Role.STUDENT, "nobody@test.io", "Nora Nobody")
    StudentProfile.query.filter_by(user_id=mine.id).one().assigned_expert_id = elena.id
    StudentProfile.query.filter_by(user_id=theirs.id).one().assigned_expert_id = jonas.id
    db.session.commit()
    return {"elena": elena, "jonas": jonas, "mine": mine, "theirs": theirs, "nobody": nobody}


@pytest.fixture
def expert(client, world):
    login(client, "elena@test.io")
    return client


def _doc(student, status=DocumentStatus.PENDING):
    doc = Document(student_id=student.id, category="cv", title=f"CV {student.full_name}", original_filename="cv.pdf",
                   stored_filename=f"{student.id}/x{student.id}.pdf", size_bytes=10, status=status)
    db.session.add(doc)
    db.session.commit()
    return doc


def _appt(student, expert, days=5, status=AppointmentStatus.REQUESTED):
    appt = Appointment(student_id=student.id, expert_id=expert.id, consultation_type="CV Review",
                       scheduled_at=utcnow().replace(microsecond=0) + timedelta(days=days), duration_minutes=30,
                       status=status)
    db.session.add(appt)
    db.session.commit()
    return appt


# ---------------------------------------------------------------------------
# Access and scope
# ---------------------------------------------------------------------------
EXPERT_PAGES = ["/expert/dashboard", "/expert/students", "/expert/students?show=attention", "/expert/reviews",
                "/expert/reviews?show=all", "/expert/applications", "/expert/appointments", "/expert/tasks",
                "/expert/tasks?show=overdue", "/expert/notes", "/expert/messages", "/expert/profile"]


@pytest.mark.parametrize("url", EXPERT_PAGES)
def test_expert_pages_render(expert, url):
    assert expert.get(url).status_code == 200


@pytest.mark.parametrize("tab", ["overview", "applications", "documents", "tasks", "appointments", "notes"])
def test_student_detail_tabs(expert, world, tab):
    assert expert.get(f"/expert/students/{world['mine'].id}?tab={tab}").status_code == 200


@pytest.mark.parametrize("role", [Role.STUDENT, Role.ADMIN])
def test_other_roles_cannot_use_expert_workspace(client, app, role):
    make_user(role, f"x-{role}@test.io")
    login(client, f"x-{role}@test.io")
    assert client.get("/expert/dashboard").status_code == 403


def test_expert_sees_only_assigned_students(expert, world):
    listing = expert.get("/expert/students").get_data(as_text=True)
    assert "Mina Mine" in listing and "Theo Theirs" not in listing and "Nora Nobody" not in listing
    for other in ("theirs", "nobody"):
        assert expert.get(f"/expert/students/{world[other].id}").status_code == 404
    assert expert.get(f"/expert/students/{world['jonas'].id}").status_code == 404   # not a student at all


def test_lists_are_scoped(expert, world):
    _doc(world["mine"])
    _doc(world["theirs"])
    reviews = expert.get("/expert/reviews").get_data(as_text=True)
    assert "CV Mina Mine" in reviews and "CV Theo Theirs" not in reviews
    program = Program.query.first()
    from app.models import Application
    db.session.add(Application(student_id=world["theirs"].id, program_id=program.id))
    db.session.commit()
    assert "Theo Theirs" not in expert.get("/expert/applications").get_data(as_text=True)
    assert "Theo Theirs" not in expert.get(f"/expert/applications?student={world['theirs'].id}").get_data(as_text=True)


# ---------------------------------------------------------------------------
# Document review
# ---------------------------------------------------------------------------
def test_review_document(expert, world):
    doc = _doc(world["mine"])
    expert.post(f"/expert/documents/{doc.id}/review", data={"status": "rejected", "note": ""})
    assert db.session.get(Document, doc.id).status == DocumentStatus.PENDING        # reason required
    expert.post(f"/expert/documents/{doc.id}/review", data={"status": "rejected", "note": "Cut to one page"})
    doc = db.session.get(Document, doc.id)
    assert doc.status == DocumentStatus.REJECTED and doc.review_note == "Cut to one page"
    assert doc.reviewed_by_id == world["elena"].id
    assert Notification.query.filter_by(user_id=world["mine"].id).count() == 1
    assert AuditLog.query.filter_by(action="document.review", entity_id=doc.id).count() == 1


def test_cannot_review_other_experts_documents(expert, world):
    doc = _doc(world["theirs"])
    assert expert.post(f"/expert/documents/{doc.id}/review", data={"status": "verified"}).status_code == 404
    assert db.session.get(Document, doc.id).status == DocumentStatus.PENDING
    assert expert.post("/expert/documents/99999/review", data={"status": "verified"}).status_code == 404


def test_assigned_expert_can_download_but_not_after_reassignment(client, app, world, tmp_path):
    app.config["UPLOAD_FOLDER"] = str(tmp_path)
    doc = _doc(world["mine"])
    (tmp_path / doc.stored_filename).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / doc.stored_filename).write_bytes(b"%PDF-1.4 test")
    login(client, "elena@test.io")
    assert client.get(f"/documents/{doc.id}/download").status_code == 200
    StudentProfile.query.filter_by(user_id=world["mine"].id).one().assigned_expert_id = world["jonas"].id
    db.session.commit()
    assert client.get(f"/documents/{doc.id}/download").status_code == 404
    assert client.get(f"/expert/students/{world['mine'].id}").status_code == 404


# ---------------------------------------------------------------------------
# Appointments
# ---------------------------------------------------------------------------
def test_accept_decline_reschedule_complete_cancel(expert, world):
    a1 = _appt(world["mine"], world["elena"])
    expert.post(f"/expert/appointments/{a1.id}/accept")
    assert db.session.get(Appointment, a1.id).status == AppointmentStatus.ACCEPTED

    day = date.today() + timedelta(days=20)
    expert.post(f"/expert/appointments/{a1.id}/reschedule",
                data={"day": day.isoformat(), "time": "11:00", "duration": "60", "timezone": "UTC", "note": "Clash"})
    a1 = db.session.get(Appointment, a1.id)
    assert a1.status == AppointmentStatus.RESCHEDULED and a1.scheduled_at.hour == 11 and a1.duration_minutes == 60

    a1.scheduled_at = utcnow() - timedelta(hours=2)
    db.session.commit()
    expert.post(f"/expert/appointments/{a1.id}/complete", data={"notes": "Agreed next steps"})
    a1 = db.session.get(Appointment, a1.id)
    assert a1.status == AppointmentStatus.COMPLETED and a1.expert_notes == "Agreed next steps"

    a2 = _appt(world["mine"], world["elena"], days=8)
    expert.post(f"/expert/appointments/{a2.id}/decline", data={"reason": ""})
    assert db.session.get(Appointment, a2.id).status == AppointmentStatus.REQUESTED   # reason required
    expert.post(f"/expert/appointments/{a2.id}/decline", data={"reason": "Away that week"})
    assert db.session.get(Appointment, a2.id).status == AppointmentStatus.REJECTED

    a3 = _appt(world["mine"], world["elena"], days=9, status=AppointmentStatus.ACCEPTED)
    expert.post(f"/expert/appointments/{a3.id}/cancel", data={"reason": "Ill"})
    assert db.session.get(Appointment, a3.id).status == AppointmentStatus.CANCELLED


def test_cannot_act_on_other_experts_appointments(expert, world):
    appt = _appt(world["theirs"], world["jonas"])
    assert expert.post(f"/expert/appointments/{appt.id}/accept").status_code == 404
    assert db.session.get(Appointment, appt.id).status == AppointmentStatus.REQUESTED


def test_unknown_action_is_404(expert, world):
    appt = _appt(world["mine"], world["elena"])
    assert expert.post(f"/expert/appointments/{appt.id}/delete").status_code == 404


def test_availability_toggle_blocks_new_requests(client, expert, world):
    expert.post("/expert/availability", data={"available": "0"})
    assert world["elena"].expert_profile.is_available is False
    client.post("/logout")
    login(client, "mine@test.io")
    day = date.today() + timedelta(days=10)
    response = client.post("/student/appointments", data={
        "expert_id": world["elena"].id, "consultation_type": "CV Review", "day": day.isoformat(), "time": "10:00",
        "duration": "30", "timezone": "UTC"})
    assert response.status_code == 400 and Appointment.query.count() == 0


# ---------------------------------------------------------------------------
# Tasks and notes
# ---------------------------------------------------------------------------
def test_expert_creates_task_for_assigned_student(expert, world):
    due = (date.today() + timedelta(days=4)).isoformat()
    expert.post("/expert/tasks", data={"student_id": world["mine"].id, "title": "Rewrite SOP intro", "due_date": due,
                                       "priority": "high"})
    task = Task.query.one()
    assert (task.student_id, task.created_by_id, task.priority) == (world["mine"].id, world["elena"].id, "high")
    assert Notification.query.filter_by(user_id=world["mine"].id).count() == 1
    assert expert.post("/expert/tasks", data={"student_id": world["theirs"].id, "title": "x"}).status_code == 404
    assert Task.query.count() == 1


def test_expert_task_permissions(expert, world):
    from app.services import tasks as task_service
    own = task_service.create(world["mine"].id, world["mine"], title="Student's own")
    set_by_me = task_service.create(world["mine"].id, world["elena"], title="Set by Elena")
    db.session.commit()
    expert.post(f"/expert/tasks/{own.id}/delete")
    assert db.session.get(Task, own.id) is not None                 # can't delete the student's own task
    expert.post(f"/expert/tasks/{own.id}/status", data={"status": "done"})
    assert db.session.get(Task, own.id).is_done                     # but can update its status
    expert.post(f"/expert/tasks/{set_by_me.id}/delete")
    assert db.session.get(Task, set_by_me.id) is None
    theirs = task_service.create(world["theirs"].id, world["theirs"], title="Other")
    db.session.commit()
    assert expert.post(f"/expert/tasks/{theirs.id}/status", data={"status": "done"}).status_code == 404


def test_private_notes(client, expert, world):
    expert.post(f"/expert/students/{world['mine'].id}/notes", data={"body": "Needs a stronger SOP"})
    note = StudentNote.query.one()
    assert note.expert_id == world["elena"].id
    assert "Needs a stronger SOP" in expert.get("/expert/notes").get_data(as_text=True)
    assert expert.post(f"/expert/students/{world['theirs'].id}/notes", data={"body": "x"}).status_code == 404
    assert expert.post(f"/expert/students/{world['mine'].id}/notes", data={"body": "  "}).status_code == 302
    assert StudentNote.query.count() == 1
    client.post("/logout")
    login(client, "mine@test.io")
    for url in ("/student/dashboard", "/student/profile", "/student/messages", "/notifications/"):
        assert "Needs a stronger SOP" not in client.get(url).get_data(as_text=True)


def test_only_author_deletes_note(client, world):
    note = StudentNote(student_id=world["mine"].id, expert_id=world["jonas"].id, body="Jonas's note")
    db.session.add(note)
    db.session.commit()
    login(client, "elena@test.io")
    assert client.post(f"/expert/notes/{note.id}/delete").status_code == 404
    assert db.session.get(StudentNote, note.id) is not None


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------
def test_expert_profile_updates_public_page(client, expert):
    response = expert.post("/expert/profile", data={
        "title": "Senior Advisor", "bio": "I help engineers apply to Europe.", "specializations": "Engineering,  SOP review ,",
        "countries": "Italy, Germany", "languages": "English, Italian", "years_experience": "7", "is_available": "y"})
    assert response.status_code == 302
    from app.models import User
    elena = User.query.filter_by(email="elena@test.io").one()
    assert elena.expert_profile.specializations == "Engineering, SOP review"
    assert "I help engineers apply to Europe." in client.get("/experts").get_data(as_text=True)
    assert expert.post("/expert/profile", data={"title": ""}).status_code == 400


# ---------------------------------------------------------------------------
# Messaging
# ---------------------------------------------------------------------------
def test_can_message_rules(app, world):
    assert msg_service.can_message(world["mine"], world["elena"])
    assert msg_service.can_message(world["elena"], world["mine"])
    assert not msg_service.can_message(world["mine"], world["jonas"])         # not their expert
    assert not msg_service.can_message(world["elena"], world["theirs"])
    assert not msg_service.can_message(world["mine"], world["theirs"])        # student to student
    assert not msg_service.can_message(world["elena"], world["jonas"])        # expert to expert
    assert not msg_service.can_message(world["mine"], world["mine"])


def test_history_survives_reassignment(app, world):
    msg_service.send(world["mine"], world["elena"], "Hello")
    db.session.commit()
    StudentProfile.query.filter_by(user_id=world["mine"].id).one().assigned_expert_id = world["jonas"].id
    db.session.commit()
    assert msg_service.can_message(world["elena"], world["mine"])   # existing conversation stays usable
    assert msg_service.can_message(world["mine"], world["jonas"])   # and the new expert is reachable


def test_send_and_read_flow(client, world):
    login(client, "mine@test.io")
    response = client.post(f"/student/messages?with={world['elena'].id}", data={"body": "Hi Elena"},
                           headers={"Accept": "application/json"})
    assert response.status_code == 200 and response.get_json()["message"]["mine"] is True
    client.post(f"/student/messages?with={world['elena'].id}", data={"body": "One more thing"},
                headers={"Accept": "application/json"})
    # one notification per conversation, not per message
    assert Notification.query.filter_by(user_id=world["elena"].id).count() == 1
    client.post("/logout")

    login(client, "elena@test.io")
    assert msg_service.unread_total(world["elena"].id) == 2
    html = client.get(f"/expert/messages?with={world['mine'].id}").get_data(as_text=True)
    assert "Hi Elena" in html and "One more thing" in html
    assert msg_service.unread_total(world["elena"].id) == 0
    assert Notification.query.filter_by(user_id=world["elena"].id, is_read=False).count() == 0
    first_id = Message.query.order_by(Message.id).first().id
    polled = client.get(f"/expert/messages/poll?with={world['mine'].id}&after={first_id}").get_json()
    assert [m["body"] for m in polled["messages"]] == ["One more thing"]


def test_messaging_is_private(client, world):
    msg_service.send(world["mine"], world["elena"], "Private hello")
    db.session.commit()
    login(client, "jonas@test.io")
    assert client.get(f"/expert/messages?with={world['mine'].id}").status_code == 404
    assert client.get(f"/expert/messages/poll?with={world['mine'].id}").status_code == 404
    assert client.post(f"/expert/messages?with={world['mine'].id}", data={"body": "x"}).status_code == 404
    assert "Private hello" not in client.get("/expert/messages").get_data(as_text=True)


def test_message_validation(client, world):
    login(client, "mine@test.io")
    url = f"/student/messages?with={world['elena'].id}"
    assert client.post(url, data={"body": "   "}, headers={"Accept": "application/json"}).status_code == 400
    assert client.post(url, data={"body": "x" * 4001}, headers={"Accept": "application/json"}).status_code == 400
    assert Message.query.count() == 0
    html = client.post(url, data={"body": "<script>alert(1)</script>"}, follow_redirects=True).get_data(as_text=True)
    assert "<script>alert(1)</script>" not in html and "&lt;script&gt;" in html


def test_student_inbox_shows_assigned_expert_before_any_message(client, world):
    login(client, "mine@test.io")
    html = client.get("/student/messages").get_data(as_text=True)
    assert "Elena Expert" in html and "Say hello" in html
