"""Application tracking rules."""
from datetime import date

from app.extensions import db
from app.models import Application, ApplicationStatus, AuditLog
from app.services.audit import apply_changes, log_action
from app.services.notification_service import notify

# Linear stages shown in the status stepper; terminal outcomes are shown separately.
STAGES = (ApplicationStatus.DRAFT, ApplicationStatus.PREPARING, ApplicationStatus.DOCUMENTS_PENDING,
          ApplicationStatus.READY_TO_SUBMIT, ApplicationStatus.SUBMITTED, ApplicationStatus.UNDER_REVIEW,
          ApplicationStatus.INTERVIEW, ApplicationStatus.DECISION_PENDING)
OUTCOMES = (ApplicationStatus.ACCEPTED, ApplicationStatus.REJECTED, ApplicationStatus.WITHDRAWN)
SUBMITTED_OR_LATER = frozenset(STAGES[STAGES.index(ApplicationStatus.SUBMITTED):]) | {
    ApplicationStatus.ACCEPTED, ApplicationStatus.REJECTED}


def stage_states(app):
    """[(status, label, state)] where state is 'done', 'current' or 'todo' for the stepper."""
    if app.status in OUTCOMES:
        reached = len(STAGES) if app.status != ApplicationStatus.WITHDRAWN else 0
    else:
        reached = STAGES.index(app.status)
    states = []
    for i, status in enumerate(STAGES):
        if app.status in OUTCOMES:
            state = "done" if i < reached else "todo"
        else:
            state = "done" if i < reached else ("current" if i == reached else "todo")
        states.append((status, ApplicationStatus.LABELS[status], state))
    return states


# How the list is summarised: every stored status belongs to exactly one step. Withdrawn applications are in none.
PIPELINE = (
    ("preparing", "Preparing", "edit", (ApplicationStatus.DRAFT, ApplicationStatus.PREPARING,
                                        ApplicationStatus.DOCUMENTS_PENDING)),
    ("ready", "Ready to submit", "check-square", (ApplicationStatus.READY_TO_SUBMIT,)),
    ("sent", "Submitted", "send", (ApplicationStatus.SUBMITTED, ApplicationStatus.UNDER_REVIEW)),
    ("decision", "Interview or decision", "message", (ApplicationStatus.INTERVIEW, ApplicationStatus.DECISION_PENDING)),
    ("decided", "Decided", "award", (ApplicationStatus.ACCEPTED, ApplicationStatus.REJECTED)),
)


def pipeline(apps):
    """[{key, label, icon, count}] for the status overview, in the order an application moves."""
    return [{"key": key, "label": label, "icon": icon, "count": sum(a.status in statuses for a in apps)}
            for key, label, icon, statuses in PIPELINE]


def days_left(app, today=None):
    if not app.deadline_active:
        return None
    return (app.personal_deadline - (today or date.today())).days


def create(student, program, *, personal_deadline=None, notes=None):
    app = Application(student_id=student.id, program_id=program.id, status=ApplicationStatus.DRAFT,
                      personal_deadline=personal_deadline, notes=notes)
    db.session.add(app)
    db.session.flush()
    log_action("application.create", "application", app.id, note=program.name, user=student)
    _notify_expert(student, f"{student.full_name} started tracking an application",
                   f"{program.name} - {program.university.name}")
    return app


def update(app, student, data):
    """Apply edits with sensible date defaults. Returns the audited changes."""
    today = date.today()
    new_status = data.get("status", app.status)
    if new_status in SUBMITTED_OR_LATER and not data.get("submitted_on") and not app.submitted_on:
        data["submitted_on"] = today
    if new_status in (ApplicationStatus.ACCEPTED, ApplicationStatus.REJECTED) and not data.get("decided_on") \
            and not app.decided_on:
        data["decided_on"] = today
    old_status = app.status
    changes = apply_changes(app, data, entity_type="application", user=student)
    if app.status != old_status:
        _notify_expert(student, f"{student.full_name}: application status changed",
                       f"{app.program.name} is now '{app.status_label}'.")
    return changes


def history(app, limit=30):
    return (AuditLog.query.filter_by(entity_type="application", entity_id=app.id)
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(limit).all())


def _notify_expert(student, title, body):
    profile = student.student_profile
    if profile and profile.assigned_expert_id:
        notify(profile.assigned_expert_id, title, body=body)
