"""Phase 4: documents, tasks, notifications, appointments and reminders."""
import io
import os
import time as time_module
import zipfile
from contextlib import contextmanager
from datetime import date, datetime, timedelta

import pytest

from app.extensions import db
from app.models import (Appointment, AppointmentStatus, AuditLog, Document, DocumentStatus, Notification, Role,
                        StudentProfile, Task, TaskStatus, utcnow)
from app.services import appointments as appt_service
from app.services import documents as doc_service
from app.services.notification_service import notify
from app.services.reminders import send_reminders
from seed_data.sample_files import sample_pdf
from tests.conftest import login, make_user

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def docx_bytes():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", "<w:document/>")
    return buf.getvalue()


@pytest.fixture
def setup(app, tmp_path):
    app.config["UPLOAD_FOLDER"] = str(tmp_path)
    expert = make_user(Role.EXPERT, "eva@test.io", "Eva Expert")
    student = make_user(Role.STUDENT, "sam@test.io", "Sam Student")
    StudentProfile.query.filter_by(user_id=student.id).one().assigned_expert_id = expert.id
    db.session.commit()
    return {"student": student, "expert": expert, "root": tmp_path}


@pytest.fixture
def auth(client, setup):
    login(client, "sam@test.io")
    return client


def _upload(client, data, name, title="My file", category="cv"):
    return client.post("/student/documents", content_type="multipart/form-data",
                       data={"title": title, "category": category, "file": (io.BytesIO(data), name)})


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("data,name,mime", [
    (sample_pdf("CV", ["x"]), "cv.pdf", "application/pdf"),
    (PNG, "scan.png", "image/png"),
    (b"\xff\xd8\xff\xe0" + b"\x00" * 32, "photo.JPG", "image/jpeg"),
    (docx_bytes(), "letter.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 32, "old.doc", "application/msword"),
])
def test_upload_accepts_genuine_files(auth, setup, data, name, mime):
    assert _upload(auth, data, name).status_code == 302
    doc = Document.query.one()
    assert doc.mime_type == mime and doc.status == DocumentStatus.PENDING and doc.size_bytes == len(data)
    stored = setup["root"] / doc.stored_filename
    assert stored.read_bytes() == data
    assert doc.stored_filename.startswith(f"{setup['student'].id}/") and name not in doc.stored_filename


@pytest.mark.parametrize("data,name,message", [
    (b"<script>alert(1)</script>", "cv.pdf", "contents do not match"),       # fake PDF
    (sample_pdf("x", ["y"]), "cv.png", "contents do not match"),             # real PDF, wrong extension
    (b"PK\x03\x04not-a-docx", "cv.docx", "contents do not match"),           # zip that isn't Word
    (b"MZ\x90\x00", "setup.exe", "Upload a PDF, JPG, PNG, DOC or DOCX"),     # disallowed type
    (b"", "empty.pdf", "empty"),
])
def test_upload_rejects_bad_files(auth, setup, data, name, message):
    response = _upload(auth, data, name)
    assert response.status_code == 400 and message in response.get_data(as_text=True)
    assert Document.query.count() == 0
    assert not any(p.is_file() for p in setup["root"].rglob("*"))


def test_upload_requires_title_and_category(auth):
    response = auth.post("/student/documents", content_type="multipart/form-data",
                         data={"file": (io.BytesIO(PNG), "a.png")})
    assert response.status_code == 400 and Document.query.count() == 0


def test_request_over_size_limit_is_413(auth, app):
    app.config["MAX_CONTENT_LENGTH"] = 1024
    response = _upload(auth, PNG + b"\x00" * 4096, "big.png")
    assert response.status_code == 413


def test_document_count_quota(auth, app):
    app.config["MAX_DOCUMENTS_PER_STUDENT"] = 1
    assert _upload(auth, PNG, "a.png").status_code == 302
    response = _upload(auth, PNG, "b.png")
    assert response.status_code == 400 and "up to 1 documents" in response.get_data(as_text=True)


def test_upload_notifies_expert_and_audits(auth, setup):
    _upload(auth, PNG, "a.png", title="Passport scan", category="passport")
    assert Notification.query.filter_by(user_id=setup["expert"].id).count() == 1
    assert AuditLog.query.filter_by(action="document.upload").count() == 1


def test_file_access_rules(client, app, setup):
    login(client, "sam@test.io")
    _upload(client, sample_pdf("x", ["y"]), "cv.pdf")
    doc = Document.query.one()
    view = client.get(f"/documents/{doc.id}/view")
    assert view.status_code == 200 and view.headers["X-Content-Type-Options"] == "nosniff"
    assert "sandbox" in view.headers["Content-Security-Policy"] and "no-store" in view.headers["Cache-Control"]
    download = client.get(f"/documents/{doc.id}/download")
    assert download.headers["Content-Disposition"].startswith("attachment")
    client.post("/logout")

    make_user(Role.STUDENT, "other@test.io")
    make_user(Role.EXPERT, "other-expert@test.io")
    make_user(Role.ADMIN, "admin@test.io")
    for email, expected in (("other@test.io", 404), ("other-expert@test.io", 404),
                            ("eva@test.io", 200), ("admin@test.io", 200)):
        login(client, email)
        assert client.get(f"/documents/{doc.id}/download").status_code == expected, email
        client.post("/logout")
    assert client.get(f"/documents/{doc.id}/view").status_code == 302  # anonymous -> login


def test_word_files_are_never_rendered_inline(auth):
    _upload(auth, docx_bytes(), "letter.docx")
    doc = Document.query.one()
    assert auth.get(f"/documents/{doc.id}/view").headers["Content-Disposition"].startswith("attachment")


def test_rename_replace_and_delete(auth, setup):
    _upload(auth, sample_pdf("v1", ["a"]), "v1.pdf", title="SOP")
    doc = Document.query.one()
    doc_service.review(doc, setup["expert"], DocumentStatus.REJECTED, "Too long")
    db.session.commit()
    first_file = setup["root"] / doc.stored_filename

    auth.post(f"/student/documents/{doc.id}/rename", data={"title": "SOP - PoliMi"})
    assert db.session.get(Document, doc.id).title == "SOP - PoliMi"

    response = auth.post(f"/student/documents/{doc.id}/replace", content_type="multipart/form-data",
                         data={"file": (io.BytesIO(PNG), "v2.png")})
    assert response.status_code == 302
    doc = db.session.get(Document, doc.id)
    assert doc.status == DocumentStatus.PENDING and doc.review_note is None and doc.mime_type == "image/png"
    assert not first_file.exists() and (setup["root"] / doc.stored_filename).exists()

    stored = setup["root"] / doc.stored_filename
    auth.post(f"/student/documents/{doc.id}/delete")
    assert Document.query.count() == 0 and not stored.exists()


def test_students_cannot_touch_others_documents(client, app, setup):
    login(client, "sam@test.io")
    _upload(client, PNG, "a.png")
    doc = Document.query.one()
    client.post("/logout")
    make_user(Role.STUDENT, "other@test.io")
    login(client, "other@test.io")
    assert client.post(f"/student/documents/{doc.id}/rename", data={"title": "x"}).status_code == 404
    assert client.post(f"/student/documents/{doc.id}/delete").status_code == 404
    assert Document.query.count() == 1


def test_review_rules(app, setup):
    doc = Document(student_id=setup["student"].id, category="cv", title="CV", original_filename="cv.pdf",
                   stored_filename="x/y.pdf", size_bytes=1)
    db.session.add(doc)
    db.session.flush()
    with pytest.raises(ValueError):
        doc_service.review(doc, setup["expert"], DocumentStatus.REJECTED, "  ")
    doc_service.review(doc, setup["expert"], DocumentStatus.VERIFIED)
    assert doc.status == DocumentStatus.VERIFIED and doc.reviewed_by_id == setup["expert"].id
    assert Notification.query.filter_by(user_id=setup["student"].id).count() == 1


def test_path_traversal_is_blocked(app, setup):
    doc = Document(student_id=setup["student"].id, category="cv", title="x", original_filename="x",
                   stored_filename="../../etc/passwd", size_bytes=1)
    with pytest.raises(FileNotFoundError):
        doc_service.path_for(doc)


# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------
def test_task_crud_and_status(auth, setup):
    due = (date.today() + timedelta(days=5)).isoformat()
    assert auth.post("/student/tasks", data={"title": "Book IELTS", "due_date": due, "priority": "high"}).status_code == 302
    task = Task.query.one()
    assert task.created_by_id == setup["student"].id and task.status == TaskStatus.TODO
    data = auth.post(f"/student/tasks/{task.id}/status", json={"status": "done"}).get_json()
    assert data["done"] is True and db.session.get(Task, task.id).completed_at is not None
    auth.post(f"/student/tasks/{task.id}/edit", data={"title": "Book IELTS (Milan)", "priority": "low"})
    assert db.session.get(Task, task.id).title == "Book IELTS (Milan)"
    auth.post(f"/student/tasks/{task.id}/delete")
    assert Task.query.count() == 0


def test_expert_tasks_are_status_only(auth, setup):
    from app.services import tasks as task_service
    task = task_service.create(setup["student"].id, setup["expert"], title="Shorten SOP")
    db.session.commit()
    assert Notification.query.filter_by(user_id=setup["student"].id).count() == 1
    assert auth.post(f"/student/tasks/{task.id}/edit", data={"title": "hacked"}).status_code == 302
    auth.post(f"/student/tasks/{task.id}/delete")
    assert db.session.get(Task, task.id).title == "Shorten SOP"
    auth.post(f"/student/tasks/{task.id}/status", json={"status": "done"})
    assert db.session.get(Task, task.id).status == TaskStatus.DONE
    assert Notification.query.filter_by(user_id=setup["expert"].id, title="Sam Student completed a task").count() == 1


def test_task_validation_and_privacy(client, auth, setup):
    assert auth.post("/student/tasks", data={"title": ""}).status_code == 400
    far = (date.today() + timedelta(days=900)).isoformat()
    assert auth.post("/student/tasks", data={"title": "x", "due_date": far}).status_code == 400
    assert auth.post("/student/tasks/1/status", json={"status": "nope"}).status_code == 404
    auth.post("/student/tasks", data={"title": "Mine"})
    task = Task.query.one()
    assert auth.post(f"/student/tasks/{task.id}/status", json={"status": "bogus"}).status_code == 400
    client.post("/logout")
    make_user(Role.STUDENT, "other@test.io")
    login(client, "other@test.io")
    assert client.post(f"/student/tasks/{task.id}/status", json={"status": "done"}).status_code == 404


# ---------------------------------------------------------------------------
# Appointments
# ---------------------------------------------------------------------------
def _book(client, expert, day, time="10:00", tz="UTC", duration="30", kind="CV Review"):
    return client.post("/student/appointments", data={
        "expert_id": expert.id, "consultation_type": kind, "day": day.isoformat(), "time": time,
        "duration": duration, "timezone": tz})


def test_booking_converts_local_time_to_utc(auth, setup):
    day = date.today() + timedelta(days=30)
    assert _book(auth, setup["expert"], day, "10:00", "Asia/Kolkata").status_code == 302
    appt = Appointment.query.one()
    assert appt.scheduled_at == datetime(day.year, day.month, day.day, 4, 30)  # IST is UTC+5:30
    assert appt.status == AppointmentStatus.REQUESTED
    assert Notification.query.filter_by(user_id=setup["expert"].id).count() == 1


def test_unknown_timezone_falls_back_to_utc(app):
    assert appt_service.to_utc(date(2026, 1, 5), "09:00", "Mars/Olympus") == datetime(2026, 1, 5, 9, 0)


@pytest.mark.parametrize("delta_days,time,message", [
    # Six hours from now in UTC (the booking's timezone): always inside the 12-hour notice period. The
    # previous "today at 07:00" mixed the machine's local date with a UTC time and could be 12+ hours away.
    ("in 6 hours", None, "at least 12 hours"),
    (200, "10:00", "up to 120 days"),
])
def test_booking_time_rules(auth, setup, delta_days, time, message):
    if delta_days == "in 6 hours":
        start = utcnow() + timedelta(hours=6)
        day, time = start.date(), start.strftime("%H:%M")
    else:
        day = date.today() + timedelta(days=delta_days)
    response = _book(auth, setup["expert"], day, time)
    assert response.status_code == 400 and message in response.get_data(as_text=True)


def test_booking_rejects_overlap_bad_duration_and_non_experts(auth, setup):
    day = date.today() + timedelta(days=10)
    _book(auth, setup["expert"], day, "10:00")
    response = _book(auth, setup["expert"], day, "10:15")
    assert response.status_code == 400 and "already" in response.get_data(as_text=True)
    assert _book(auth, setup["expert"], day, "11:00", duration="90").status_code == 400
    assert _book(auth, setup["student"], day, "12:00").status_code == 400      # a student is not an expert
    assert _book(auth, setup["expert"], day, "10:30").status_code == 302       # back-to-back is fine
    assert Appointment.query.count() == 2


def test_unavailable_expert_cannot_be_booked(auth, setup):
    setup["expert"].expert_profile.is_available = False
    db.session.commit()
    assert _book(auth, setup["expert"], date.today() + timedelta(days=5)).status_code == 400


def _appt(setup, days=5, status=AppointmentStatus.REQUESTED):
    appt = Appointment(student_id=setup["student"].id, expert_id=setup["expert"].id, consultation_type="CV Review",
                       scheduled_at=utcnow().replace(microsecond=0) + timedelta(days=days), duration_minutes=30,
                       status=status)
    db.session.add(appt)
    db.session.commit()
    return appt


def test_expert_transitions(app, setup):
    appt = _appt(setup)
    expert = setup["expert"]
    with pytest.raises(appt_service.AppointmentError):
        appt_service.complete(appt, expert)                       # not confirmed yet
    appt_service.accept(appt, expert)
    assert appt.status == AppointmentStatus.ACCEPTED
    with pytest.raises(appt_service.AppointmentError):
        appt_service.reject(appt, expert, "no")                   # already accepted
    new_start = appt.scheduled_at + timedelta(days=1)
    appt_service.reschedule(appt, expert, new_start, 45, "Moved to fit a class")
    assert (appt.status, appt.scheduled_at, appt.duration_minutes) == (AppointmentStatus.RESCHEDULED, new_start, 45)
    with pytest.raises(appt_service.AppointmentError):
        appt_service.complete(appt, expert)                       # still in the future
    appt.scheduled_at = utcnow() - timedelta(hours=1)
    appt_service.complete(appt, expert, "Great session")
    assert appt.status == AppointmentStatus.COMPLETED and appt.expert_notes == "Great session"
    assert Notification.query.filter_by(user_id=setup["student"].id).count() == 3


def test_reject_requires_reason(app, setup):
    appt = _appt(setup)
    with pytest.raises(appt_service.AppointmentError):
        appt_service.reject(appt, setup["expert"], " ")
    appt_service.reject(appt, setup["expert"], "Fully booked that week")
    assert appt.status == AppointmentStatus.REJECTED


def test_student_move_and_cancel(auth, setup):
    appt = _appt(setup, status=AppointmentStatus.ACCEPTED)
    day = date.today() + timedelta(days=12)
    response = auth.post(f"/student/appointments/{appt.id}/move", data={
        "day": day.isoformat(), "time": "09:00", "duration": "30", "timezone": "UTC"})
    assert response.status_code == 302
    appt = db.session.get(Appointment, appt.id)
    assert appt.status == AppointmentStatus.REQUESTED and appt.scheduled_at.date() == day
    auth.post(f"/student/appointments/{appt.id}/cancel", data={"reason": "Exam clash"})
    appt = db.session.get(Appointment, appt.id)
    assert appt.status == AppointmentStatus.CANCELLED
    note = Notification.query.filter_by(user_id=setup["expert"].id).order_by(Notification.id.desc()).first()
    assert "Exam clash" in note.body
    auth.post(f"/student/appointments/{appt.id}/cancel")
    assert db.session.get(Appointment, appt.id).status == AppointmentStatus.CANCELLED  # no double transition


def test_appointments_are_private(client, auth, setup):
    appt = _appt(setup)
    client.post("/logout")
    make_user(Role.STUDENT, "other@test.io")
    login(client, "other@test.io")
    assert client.post(f"/student/appointments/{appt.id}/cancel").status_code == 404
    assert db.session.get(Appointment, appt.id).status == AppointmentStatus.REQUESTED


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------
def test_notification_inbox_actions(auth, setup):
    sid = setup["student"].id
    first = notify(sid, "Doc verified", link="/student/documents")
    notify(sid, "Welcome")
    db.session.commit()
    assert auth.get("/notifications/api/summary").get_json()["unread"] == 2
    response = auth.get(f"/notifications/{first.id}/open")
    assert response.headers["Location"].endswith("/student/documents")
    assert db.session.get(Notification, first.id).is_read
    auth.post(f"/notifications/{first.id}/read", data={"unread": "1"})
    assert not db.session.get(Notification, first.id).is_read
    assert auth.post("/notifications/read-all", json={}).get_json()["unread"] == 0
    auth.post(f"/notifications/{first.id}/delete")
    assert Notification.query.filter_by(user_id=sid).count() == 1
    assert "Welcome" in auth.get("/notifications/").get_data(as_text=True)
    assert auth.get("/student/notifications").status_code == 302


def test_notifications_are_private_and_links_internal(client, auth, setup):
    other = make_user(Role.STUDENT, "other@test.io")
    theirs = notify(other.id, "Private")
    db.session.commit()
    assert auth.get(f"/notifications/{theirs.id}/open").status_code == 404
    assert auth.post(f"/notifications/{theirs.id}/delete").status_code == 404
    with pytest.raises(ValueError):
        notify(setup["student"].id, "Phish", link="https://evil.example")


def test_every_role_has_an_inbox(client, app):
    for role in (Role.EXPERT, Role.ADMIN):
        make_user(role, f"{role}@test.io")
        login(client, f"{role}@test.io")
        assert client.get("/notifications/").status_code == 200
        client.post("/logout")
    assert client.get("/notifications/").status_code == 302


# ---------------------------------------------------------------------------
# Reminders
# ---------------------------------------------------------------------------
def test_reminders_are_sent_once_per_day(app, setup):
    from app.services import tasks as task_service
    sid = setup["student"].id
    task_service.create(sid, setup["student"], title="Due soon", due_date=date.today() + timedelta(days=1))
    task_service.create(sid, setup["student"], title="Later", due_date=date.today() + timedelta(days=20))
    done = task_service.create(sid, setup["student"], title="Finished", due_date=date.today())
    done.status = TaskStatus.DONE
    appt = _appt(setup, status=AppointmentStatus.ACCEPTED)
    appt.scheduled_at = utcnow() + timedelta(hours=5)
    db.session.commit()
    sent = send_reminders()
    titles = {t for _, t in sent}
    assert "Task due tomorrow: Due soon" in titles
    assert not any("Later" in t or "Finished" in t for t in titles)
    assert {uid for uid, t in sent if t.startswith("Appointment reminder")} == {sid, setup["expert"].id}
    assert send_reminders() == []   # idempotent within the day


def test_send_reminders_cli(app, setup):
    result = app.test_cli_runner().invoke(args=["send-reminders"])
    assert result.exit_code == 0 and "Sent 0 reminder(s)." in result.output


@contextmanager
def server_timezone(app, zone):
    """Run with the server's local time set to `zone`.

    POSIX: the process zone itself (TZ + time.tzset), so the default "server's local time" path is tested.
    Windows has no time.tzset and ignores IANA names in TZ, so there the app's REMINDER_TIMEZONE setting is
    used: the same reminder code, with the zone given explicitly. The assertions are identical either way."""
    if hasattr(time_module, "tzset"):
        previous = os.environ.get("TZ")
        os.environ["TZ"] = zone
        time_module.tzset()
        try:
            yield
        finally:
            if previous is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = previous
            time_module.tzset()
    else:
        previous = app.config.get("REMINDER_TIMEZONE")
        app.config["REMINDER_TIMEZONE"] = zone
        try:
            yield
        finally:
            app.config["REMINDER_TIMEZONE"] = previous


@pytest.mark.parametrize("zone", ["Asia/Kolkata", "Pacific/Kiritimati", "Pacific/Pago_Pago", "UTC"])
def test_same_day_check_converts_local_midnight_to_utc(app, zone):
    """Regression: the same-day cutoff is the server's local midnight expressed in UTC (stored timestamps
    are UTC). Deterministic at any hour: the expected instant is computed independently with zoneinfo."""
    from datetime import time as dtime, timezone
    from zoneinfo import ZoneInfo
    from app.services.reminders import day_start_utc
    with server_timezone(app, zone):
        day = date(2026, 9, 28)
        expected = datetime.combine(day, dtime.min, ZoneInfo(zone)).astimezone(timezone.utc).replace(tzinfo=None)
        assert day_start_utc(day) == expected


@pytest.mark.parametrize("zone", ["Asia/Kolkata", "Pacific/Kiritimati", "Pacific/Pago_Pago"])
def test_reminders_are_idempotent_whatever_the_server_timezone(app, setup, zone):
    """Regression: running reminders twice on the same day sends nothing new, on servers ahead of or
    behind UTC, and the wording still uses the server's local date."""
    from app.services import tasks as task_service
    from app.services.reminders import local_today
    with server_timezone(app, zone):
        sid = setup["student"].id
        task_service.create(sid, setup["student"], title="Due soon", due_date=local_today() + timedelta(days=1))
        db.session.commit()
        assert "Task due tomorrow: Due soon" in {t for _, t in send_reminders()}
        assert send_reminders() == []
        assert Notification.query.filter_by(user_id=sid, title="Task due tomorrow: Due soon").count() == 1


@pytest.mark.parametrize("zone", ["Europe/Rome", "Pacific/Kiritimati", "Pacific/Pago_Pago"])
def test_configured_reminder_timezone_defines_today_on_every_platform(app, zone):
    """REMINDER_TIMEZONE works the same on Windows, macOS and Linux (no process time zone switching)."""
    from datetime import time as dtime, timezone
    from zoneinfo import ZoneInfo
    from app.services.reminders import day_start_utc, local_today
    app.config["REMINDER_TIMEZONE"] = zone
    try:
        before = datetime.now(ZoneInfo(zone)).date()
        today = local_today()
        assert today in {before, datetime.now(ZoneInfo(zone)).date()}              # (midnight may pass mid-test)
        day = date(2026, 3, 29)                                        # a daylight-saving change in Europe
        expected = datetime.combine(day, dtime.min, ZoneInfo(zone)).astimezone(timezone.utc).replace(tzinfo=None)
        assert day_start_utc(day) == expected
    finally:
        app.config["REMINDER_TIMEZONE"] = None
