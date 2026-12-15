"""Expert workspace. Every route requires the expert role, and every student-related
view goes through ``assigned_student_or_404`` so an expert only ever sees their own students."""
from datetime import date

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.extensions import db
from app.forms.expert import (CompleteForm, DeclineForm, DocumentReviewForm, ExpertProfileForm, ExpertTaskForm,
                              NoteForm, RescheduleForm)
from app.models import (Application, ApplicationStatus, Appointment, AppointmentStatus, Document, DocumentStatus,
                        ExpertProfile, Role, ShortlistItem, StudentNote, Task, TaskStatus, utcnow)
from app.routes import _messaging
from app.services import appointments as appt_service
from app.services import analytics, catalog
from app.services import documents as doc_service
from app.services import expert as scope
from app.services import roadmap as roadmap_service
from app.services import tasks as task_service
from app.services.audit import apply_changes, log_action
from app.services.messages import unread_total
from app.utils.decorators import restrict_blueprint
from app.utils.security import is_safe_redirect_url

bp = Blueprint("expert", __name__)
restrict_blueprint(bp, Role.EXPERT)


def _back(default_endpoint, **kwargs):
    target = request.form.get("next") or request.args.get("next")
    return redirect(target if is_safe_redirect_url(target) else url_for(default_endpoint, **kwargs))


def _own_appointment(appointment_id):
    return Appointment.query.filter_by(id=appointment_id, expert_id=current_user.id).first_or_404()


def _student_choices():
    return [(s.id, s.full_name) for s in scope.assigned_students(current_user)]


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
@bp.route("/dashboard")
def dashboard():
    students = scope.assigned_students(current_user)
    ids = [s.id for s in students]
    attention = scope.attention(current_user)
    now = utcnow()
    upcoming = (Appointment.query.filter(Appointment.expert_id == current_user.id,
                                         Appointment.status.in_({AppointmentStatus.ACCEPTED, AppointmentStatus.RESCHEDULED}),
                                         Appointment.scheduled_at >= now)
                .order_by(Appointment.scheduled_at).limit(5).all())
    stats = {
        "students": len(students),
        "active_applications": (Application.query.filter(Application.student_id.in_(ids),
                                                         Application.status.notin_(ApplicationStatus.CLOSED)).count()
                                if ids else 0),
        "requests": len(attention["requests"]),
        "pending_reviews": len(attention["documents"]),
        "unread_messages": unread_total(current_user.id),
    }
    return render_template("expert/dashboard.html", students=students, stats=stats, attention=attention,
                           upcoming=upcoming, summary=scope.student_summary(ids), today=date.today(),
                           decline_form=DeclineForm(), pipeline=scope.application_pipeline(ids),
                           tasks=scope.pending_tasks(ids), deadlines=scope.important_deadlines(ids),
                           activity=analytics.recent_activity(8, user_ids=ids, actions=scope.STUDENT_ACTIONS))


# ---------------------------------------------------------------------------
# Students
# ---------------------------------------------------------------------------
STUDENT_FILTERS = {"all": "All students", "attention": "Needs attention", "incomplete": "Profile incomplete"}


@bp.route("/students")
def students():
    show = catalog.pick(request.args.get("show"), STUDENT_FILTERS, "all")
    q = catalog.clean_query(request.args.get("q")).lower()
    everyone = scope.assigned_students(current_user)
    summary = scope.student_summary([s.id for s in everyone])
    rows = []
    for s in everyone:
        p, info = s.student_profile, summary[s.id]
        if q and q not in s.full_name.lower() and q not in s.email.lower() and \
                q not in " ".join(p.preferred_country_list).lower():
            continue
        if show == "attention" and not (info["pending_docs"] or info["overdue"]):
            continue
        if show == "incomplete" and p.completion_percentage() == 100:
            continue
        rows.append(s)
    return render_template("expert/students.html", rows=rows, summary=summary, show=show, filters=STUDENT_FILTERS,
                           q=request.args.get("q", ""), total=len(everyone))


TABS = {"overview": "Overview", "applications": "Applications", "shortlist": "Shortlist", "documents": "Documents",
        "deadlines": "Deadlines", "tasks": "Tasks", "appointments": "Appointments", "messages": "Messages",
        "notes": "Private notes"}


@bp.route("/students/<int:student_id>")
def student_detail(student_id):
    student = scope.assigned_student_or_404(current_user, student_id)
    tab = catalog.pick(request.args.get("tab"), TABS, "overview")
    profile = student.student_profile
    apps = student.applications.order_by(Application.updated_at.desc()).all()
    docs = Document.query.filter_by(student_id=student.id).order_by(Document.status != DocumentStatus.PENDING,
                                                                    Document.uploaded_at.desc()).all()
    tasks = (Task.query.filter_by(student_id=student.id)
             .order_by(Task.status == TaskStatus.DONE, Task.due_date.is_(None), Task.due_date).all())
    appts = (Appointment.query.filter_by(student_id=student.id, expert_id=current_user.id)
             .order_by(Appointment.scheduled_at.desc()).all())
    notes = (StudentNote.query.filter_by(student_id=student.id).order_by(StudentNote.created_at.desc()).all())
    task_form = ExpertTaskForm()
    task_form.application_id.choices = [("", "Not linked")] + [(str(a.id), a.program.name) for a in apps]
    shortlist = student.shortlist_items.order_by(ShortlistItem.created_at.desc()).all()
    checklist = doc_service.checklist(student.id)
    deadlines = scope.important_deadlines([student.id], days=365, limit=50)
    messages = scope.messages_with(current_user, student) if tab in ("messages", "overview") else []
    counts = {"applications": len(apps), "documents": sum(d.status == DocumentStatus.PENDING for d in docs),
              "tasks": sum(not t.is_done for t in tasks), "appointments": sum(a.status == AppointmentStatus.REQUESTED for a in appts),
              "notes": len(notes), "shortlist": len(shortlist), "deadlines": len(deadlines)}
    overview = {"open_apps": sum(a.is_open for a in apps), "missing": sum(c["state"] == "missing" for c in checklist),
                "needs_changes": sum(c["state"] == "rejected" for c in checklist),
                "pending": counts["documents"], "open_tasks": counts["tasks"],
                "next_deadline": deadlines[0] if deadlines else None}
    return render_template("expert/student_detail.html", student=student, profile=profile, tab=tab, tabs=TABS,
                           apps=apps, docs=docs, tasks=tasks, appts=appts, notes=notes, counts=counts,
                           shortlist=shortlist, checklist=checklist, deadlines=deadlines, messages=messages,
                           overview=overview,
                           task_form=task_form, note_form=NoteForm(), review_form=DocumentReviewForm(),
                           roadmap_percent=roadmap_service.progress(student.id), today=date.today(),
                           now_utc=utcnow())


# ---------------------------------------------------------------------------
# Document reviews
# ---------------------------------------------------------------------------
@bp.route("/reviews")
def reviews():
    ids = scope.assigned_ids(current_user)
    show = catalog.pick(request.args.get("show"), {"pending": 1, "all": 1}, "pending")
    query = Document.query.filter(Document.student_id.in_(ids)) if ids else Document.query.filter(db.false())
    if show == "pending":
        query = query.filter(Document.status == DocumentStatus.PENDING)
    docs = query.order_by(Document.uploaded_at).all()
    return render_template("expert/reviews.html", docs=docs, show=show, review_form=DocumentReviewForm())


@bp.route("/documents/<int:document_id>")
def document_detail(document_id):
    doc = db.session.get(Document, document_id)
    if doc is None:
        abort(404)
    student = scope.assigned_student_or_404(current_user, doc.student_id)
    return render_template("expert/document_detail.html", doc=doc, student=student, profile=student.student_profile,
                           history=doc_service.history(doc), review_form=DocumentReviewForm(),
                           next_doc=doc_service.next_pending(doc, scope.assigned_ids(current_user)),
                           preview=doc_service.preview_kind(doc))


@bp.route("/documents/<int:document_id>/review", methods=["POST"])
def document_review(document_id):
    doc = db.session.get(Document, document_id)
    if doc is None:
        abort(404)
    scope.assigned_student_or_404(current_user, doc.student_id)
    form = DocumentReviewForm()
    if not form.validate_on_submit():
        flash("Choose a decision.", "danger")
        return _back("expert.reviews")
    try:
        doc_service.review(doc, current_user, form.status.data, form.note.data)
    except ValueError as exc:
        flash(str(exc), "danger")
        return _back("expert.reviews")
    db.session.commit()
    flash(f"{doc.title}: {doc.status_label.lower()}.", "success")
    return _back("expert.reviews")


# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------
@bp.route("/applications")
def applications():
    ids = scope.assigned_ids(current_user)
    status = catalog.pick(request.args.get("status"), ApplicationStatus.LABELS, "")
    student_id = catalog.positive_int(request.args.get("student"))
    query = Application.query.filter(Application.student_id.in_(ids)) if ids else Application.query.filter(db.false())
    if status:
        query = query.filter(Application.status == status)
    if student_id in ids:
        query = query.filter(Application.student_id == student_id)
    apps = query.order_by(Application.personal_deadline.is_(None), Application.personal_deadline).all()
    return render_template("expert/applications.html", apps=apps, status=status, student_id=student_id,
                           statuses=ApplicationStatus.LABELS, students=_student_choices(), today=date.today())


# ---------------------------------------------------------------------------
# Appointments
# ---------------------------------------------------------------------------
@bp.route("/appointments")
def appointments():
    now = utcnow()
    mine = Appointment.query.filter_by(expert_id=current_user.id)
    requests_ = (mine.filter(Appointment.status == AppointmentStatus.REQUESTED, Appointment.scheduled_at > now)
                 .order_by(Appointment.scheduled_at).all())
    upcoming = (mine.filter(Appointment.status.in_({AppointmentStatus.ACCEPTED, AppointmentStatus.RESCHEDULED}))
                .order_by(Appointment.scheduled_at).all())
    past = (mine.filter(Appointment.status.in_({AppointmentStatus.COMPLETED, AppointmentStatus.CANCELLED,
                                                AppointmentStatus.REJECTED})
                        | ((Appointment.status == AppointmentStatus.REQUESTED) & (Appointment.scheduled_at <= now)))
            .order_by(Appointment.scheduled_at.desc()).limit(30).all())
    return render_template("expert/appointments.html", requests=requests_, upcoming=upcoming, past=past, now=now,
                           decline_form=DeclineForm(), reschedule_form=RescheduleForm(), complete_form=CompleteForm(),
                           min_day=date.today(), max_day=date.today() + appt_service.MAX_AHEAD,
                           available=bool(current_user.expert_profile and current_user.expert_profile.is_available))


def _appointment_action(appointment_id, action):
    appt = _own_appointment(appointment_id)
    try:
        if action == "accept":
            appt_service.accept(appt, current_user)
            message = "Appointment confirmed. The student has been notified."
        elif action == "decline":
            form = DeclineForm()
            form.validate_on_submit()
            appt_service.reject(appt, current_user, form.reason.data)
            message = "Request declined."
        elif action == "reschedule":
            form = RescheduleForm()
            if not form.validate_on_submit():
                raise appt_service.AppointmentError("Choose a new date and start time.")
            start = appt_service.to_utc(form.day.data, form.time.data, form.timezone.data)
            appt_service.reschedule(appt, current_user, start, int(form.duration.data), form.note.data)
            message = "Appointment moved. The student has been notified."
        elif action == "complete":
            form = CompleteForm()
            form.validate_on_submit()
            appt_service.complete(appt, current_user, form.notes.data)
            message = "Marked as completed."
        elif action == "cancel":
            form = DeclineForm()
            form.validate_on_submit()
            appt_service.cancel(appt, current_user, form.reason.data)
            message = "Appointment cancelled. The student has been notified."
        else:
            abort(404)
    except appt_service.AppointmentError as exc:
        flash(str(exc), "danger")
    else:
        db.session.commit()
        flash(message, "success")
    return _back("expert.appointments")


@bp.route("/appointments/<int:appointment_id>/<action>", methods=["POST"])
def appointment_action(appointment_id, action):
    if action not in {"accept", "decline", "reschedule", "complete", "cancel"}:
        abort(404)
    return _appointment_action(appointment_id, action)


@bp.route("/availability", methods=["POST"])
def availability():
    profile = current_user.expert_profile or ExpertProfile(user_id=current_user.id)
    db.session.add(profile)
    apply_changes(profile, {"is_available": request.form.get("available") == "1"}, entity_type="expert_profile",
                  user=current_user)
    db.session.commit()
    flash("You're accepting new requests." if profile.is_available else
          "New requests are paused. Existing appointments are unchanged.", "success")
    return _back("expert.appointments")


# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------
TASK_FILTERS = {"open": "Open", "overdue": "Overdue", "done": "Done", "all": "All"}


@bp.route("/tasks", methods=["GET", "POST"])
def tasks():
    ids = scope.assigned_ids(current_user)
    form = ExpertTaskForm()
    form.application_id.choices = [("", "Not linked")]
    if request.method == "POST":
        student = scope.assigned_student_or_404(current_user, catalog.positive_int(request.form.get("student_id")) or 0)
        form.application_id.choices += [(str(a.id), a.program.name) for a in student.applications]
        if form.validate_on_submit():
            app_id = catalog.positive_int(form.application_id.data)
            if app_id and not Application.query.filter_by(id=app_id, student_id=student.id).first():
                app_id = None
            task_service.create(student.id, current_user, title=form.title.data, description=form.description.data,
                                due_date=form.due_date.data, priority=form.priority.data, application_id=app_id)
            db.session.commit()
            flash(f"Task added for {student.full_name}. They have been notified.", "success")
        else:
            flash(next(iter(form.errors.values()))[0], "danger")
        return _back("expert.tasks")

    show = catalog.pick(request.args.get("show"), TASK_FILTERS, "open")
    student_id = catalog.positive_int(request.args.get("student"))
    query = Task.query.filter(Task.student_id.in_(ids)) if ids else Task.query.filter(db.false())
    if student_id in ids:
        query = query.filter(Task.student_id == student_id)
    if request.args.get("mine") == "1":
        query = query.filter(Task.created_by_id == current_user.id)
    if show == "open":
        query = query.filter(Task.status != TaskStatus.DONE)
    elif show == "done":
        query = query.filter(Task.status == TaskStatus.DONE)
    elif show == "overdue":
        query = query.filter(Task.status != TaskStatus.DONE, Task.due_date < date.today())
    items = query.order_by(Task.due_date.is_(None), Task.due_date).all()
    return render_template("expert/tasks.html", items=items, show=show, filters=TASK_FILTERS, form=form,
                           students=_student_choices(), student_id=student_id, mine=request.args.get("mine") == "1",
                           today=date.today())


def _task_for_expert(task_id):
    task = db.session.get(Task, task_id)
    if task is None:
        abort(404)
    scope.assigned_student_or_404(current_user, task.student_id)
    return task


@bp.route("/tasks/<int:task_id>/status", methods=["POST"])
def task_status(task_id):
    task = _task_for_expert(task_id)
    try:
        task_service.set_status(task, current_user, request.form.get("status", ""))
    except task_service.TaskError as exc:
        flash(str(exc), "danger")
    else:
        db.session.commit()
    return _back("expert.tasks")


@bp.route("/tasks/<int:task_id>/delete", methods=["POST"])
def task_delete(task_id):
    task = _task_for_expert(task_id)
    try:
        task_service.delete(task, current_user)
    except task_service.TaskError as exc:
        flash(str(exc), "danger")
    else:
        db.session.commit()
        flash("Task deleted.", "success")
    return _back("expert.tasks")


# ---------------------------------------------------------------------------
# Private notes
# ---------------------------------------------------------------------------
@bp.route("/notes")
def notes():
    ids = scope.assigned_ids(current_user)
    student_id = catalog.positive_int(request.args.get("student"))
    q = catalog.clean_query(request.args.get("q"))
    query = StudentNote.query.filter(StudentNote.student_id.in_(ids)) if ids else StudentNote.query.filter(db.false())
    if student_id in ids:
        query = query.filter(StudentNote.student_id == student_id)
    if q:
        query = query.filter(catalog.ilike(StudentNote.body, q))
    items = query.order_by(StudentNote.created_at.desc()).limit(200).all()
    return render_template("expert/notes.html", items=items, students=_student_choices(), student_id=student_id, q=q,
                           form=NoteForm())


@bp.route("/students/<int:student_id>/notes", methods=["POST"])
def note_create(student_id):
    student = scope.assigned_student_or_404(current_user, student_id)
    form = NoteForm()
    if form.validate_on_submit():
        note = StudentNote(student_id=student.id, expert_id=current_user.id, body=form.body.data)
        db.session.add(note)
        db.session.flush()
        log_action("note.create", "student_note", note.id, user=current_user)
        db.session.commit()
        flash("Note saved. Only experts and administrators can see it.", "success")
    else:
        flash(next(iter(form.errors.values()))[0], "danger")
    return _back("expert.student_detail", student_id=student.id, tab="notes")


@bp.route("/notes/<int:note_id>/delete", methods=["POST"])
def note_delete(note_id):
    note = StudentNote.query.filter_by(id=note_id, expert_id=current_user.id).first_or_404()
    scope.assigned_student_or_404(current_user, note.student_id)
    log_action("note.delete", "student_note", note.id, user=current_user)
    db.session.delete(note)
    db.session.commit()
    flash("Note deleted.", "success")
    return _back("expert.notes")


# ---------------------------------------------------------------------------
# Messages
# ---------------------------------------------------------------------------
@bp.route("/messages", methods=["GET", "POST"])
def messages():
    return _messaging.inbox("expert.messages")


@bp.route("/messages/poll")
def messages_poll():
    return _messaging.poll("expert.messages")


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------
@bp.route("/profile", methods=["GET", "POST"])
def profile():
    profile = current_user.expert_profile
    if profile is None:
        profile = ExpertProfile(user_id=current_user.id)
        db.session.add(profile)
        db.session.flush()
    form = ExpertProfileForm(obj=profile)
    if form.validate_on_submit():
        clean_list = lambda v: ", ".join(p.strip() for p in (v or "").split(",") if p.strip()) or None  # noqa: E731
        changes = apply_changes(profile, {
            "title": form.title.data, "bio": form.bio.data or None,
            "specializations": clean_list(form.specializations.data), "countries": clean_list(form.countries.data),
            "languages": form.languages.data or None, "years_experience": form.years_experience.data,
            "is_available": form.is_available.data,
        }, entity_type="expert_profile", user=current_user)
        db.session.commit()
        flash("Profile saved." if changes else "No changes to save.", "success" if changes else "info")
        return redirect(url_for("expert.profile"))
    return render_template("expert/profile.html", form=form, profile=profile), 400 if request.method == "POST" else 200
