"""What an expert can see and what needs their attention."""
from datetime import date, timedelta

from flask import abort

from app.extensions import db
from app.models import (Application, ApplicationStatus, Appointment, AppointmentStatus, Document, DocumentStatus,
                        Role, StudentProfile, Task, TaskStatus, User, utcnow)


def assigned_ids(expert):
    return [sid for (sid,) in db.session.query(StudentProfile.user_id).filter_by(assigned_expert_id=expert.id)]


def assigned_student_or_404(expert, student_id):
    """The only way expert views load a student: anything not assigned to them is a 404."""
    student = (User.query.join(StudentProfile, StudentProfile.user_id == User.id)
               .filter(User.id == student_id, User.role == Role.STUDENT,
                       StudentProfile.assigned_expert_id == expert.id).first())
    if student is None:
        abort(404)
    return student


def assigned_students(expert):
    return (User.query.join(StudentProfile, StudentProfile.user_id == User.id)
            .filter(StudentProfile.assigned_expert_id == expert.id).order_by(User.full_name).all())


def attention(expert):
    """Counts and items for the dashboard 'needs attention' queue."""
    ids = assigned_ids(expert)
    today = date.today()
    none = Document.query.filter(db.false())
    pending_docs = (Document.query.filter(Document.student_id.in_(ids), Document.status == DocumentStatus.PENDING)
                    .order_by(Document.uploaded_at) if ids else none)
    requests = (Appointment.query.filter_by(expert_id=expert.id, status=AppointmentStatus.REQUESTED)
                .filter(Appointment.scheduled_at > utcnow()).order_by(Appointment.scheduled_at))
    soon_targets = (Application.query.filter(Application.student_id.in_(ids),
                                             Application.status.in_(ApplicationStatus.PRE_SUBMISSION),
                                             Application.personal_deadline.isnot(None),
                                             Application.personal_deadline <= today + timedelta(days=14))
                    .order_by(Application.personal_deadline).all() if ids else [])
    overdue_tasks = (Task.query.filter(Task.student_id.in_(ids), Task.status != TaskStatus.DONE,
                                       Task.due_date < today).order_by(Task.due_date).all() if ids else [])
    return {
        "documents": pending_docs.all(),
        "requests": requests.all(),
        "targets": soon_targets,
        "overdue_tasks": overdue_tasks,
    }


def student_summary(student_ids):
    """Per-student counts used in the students list: {id: {...}}."""
    if not student_ids:
        return {}
    summary = {sid: {"apps": 0, "open_apps": 0, "pending_docs": 0, "open_tasks": 0, "overdue": 0, "latest": None}
               for sid in student_ids}
    for app in (Application.query.filter(Application.student_id.in_(student_ids))
                .order_by(Application.updated_at.desc())):
        s = summary[app.student_id]
        s["apps"] += 1
        s["open_apps"] += app.is_open
        s["latest"] = s["latest"] or app
    for sid, n in (db.session.query(Document.student_id, db.func.count(Document.id))
                   .filter(Document.student_id.in_(student_ids), Document.status == DocumentStatus.PENDING)
                   .group_by(Document.student_id)):
        summary[sid]["pending_docs"] = n
    today = date.today()
    for task in Task.query.filter(Task.student_id.in_(student_ids), Task.status != TaskStatus.DONE):
        summary[task.student_id]["open_tasks"] += 1
        summary[task.student_id]["overdue"] += bool(task.due_date and task.due_date < today)
    return summary


# ---------------------------------------------------------------------------
# Workspace overview helpers (Phase 4). Every query is limited to the expert's assigned students.
# ---------------------------------------------------------------------------
STUDENT_ACTIONS = ("document.upload", "document.replace", "application.create", "application.update",
                   "application.delete", "task.update", "appointment.request", "shortlist.add", "roadmap.complete")


def application_pipeline(student_ids):
    """[(status label, tone, count)] for the students' applications, in workflow order; zero rows left out."""
    if not student_ids:
        return []
    counts = dict(db.session.query(Application.status, db.func.count(Application.id))
                  .filter(Application.student_id.in_(student_ids)).group_by(Application.status).all())
    return [(ApplicationStatus.LABELS[s], ApplicationStatus.TONES[s], counts[s]) for s in ApplicationStatus.ORDER
            if counts.get(s)]


def pending_tasks(student_ids, limit=6):
    if not student_ids:
        return []
    return (Task.query.filter(Task.student_id.in_(student_ids), Task.status != TaskStatus.DONE)
            .order_by(Task.due_date.is_(None), Task.due_date, Task.id).limit(limit).all())


def important_deadlines(student_ids, days=30, today=None, limit=8):
    """Upcoming dates for open applications: the student's own target dates, plus official program deadlines that
    are verified and active. Unverified catalogue dates are never shown as deadlines.
    Returns [{date, kind, title, student, application, verified}] sorted by date."""
    from app.models import ProgramDeadline
    if not student_ids:
        return []
    today = today or date.today()
    horizon = today + timedelta(days=days)
    apps = (Application.query.filter(Application.student_id.in_(student_ids),
                                     Application.status.notin_(ApplicationStatus.CLOSED)).all())
    rows = []
    for a in apps:
        if a.personal_deadline and today <= a.personal_deadline <= horizon:
            rows.append({"date": a.personal_deadline, "kind": "Target date", "title": a.program.name,
                         "student": a.student, "application": a, "verified": False})
    by_program = {}
    for a in apps:
        by_program.setdefault(a.program_id, []).append(a)
    if by_program:
        official = (ProgramDeadline.query.filter(ProgramDeadline.program_id.in_(by_program), ProgramDeadline.published(),
                                                 ProgramDeadline.deadline >= today, ProgramDeadline.deadline <= horizon)
                    .all())
        for d in official:
            for a in by_program[d.program_id]:
                rows.append({"date": d.deadline, "kind": f"Official deadline · {d.intake}", "title": a.program.name,
                             "student": a.student, "application": a, "verified": True})
    rows.sort(key=lambda r: (r["date"], r["student"].full_name))
    return rows[:limit]


def messages_with(expert, student, limit=50):
    from app.models import Message
    return (Message.query.filter(db.or_(db.and_(Message.sender_id == expert.id, Message.recipient_id == student.id),
                                        db.and_(Message.sender_id == student.id, Message.recipient_id == expert.id)))
            .order_by(Message.created_at.desc()).limit(limit).all())
