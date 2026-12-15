"""Recent activity on the student dashboard, read from records that already exist. Nothing is written here.

Sources
* AuditLog: what the student did (applications, documents, tasks, saved items, plans) and reviews of their documents.
* VisaCaseEvent: the history of the student's own visa applications. It is kept out of the audit log on purpose.

Only the actions listed below are shown. Sign-ins and security events stay on the account page. Several fields
changed in one save are shown as one line.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta

from flask import url_for
from sqlalchemy import and_, or_

from app.extensions import db
from app.models import (Application, ApplicationStatus, AuditLog, Document, DocumentStatus, Program, Scholarship, Task,
                        TaskStatus, University, VisaCase)
from app.models.visa import VisaCaseEvent
from app.roadmap import ROADMAP_STEPS
from app.services.deadlines import _local_day

OWN_ACTIONS = ("application.create", "application.update", "application.delete", "document.upload", "document.replace",
               "document.delete", "task.create", "task.update", "shortlist.add", "appointment.request",
               "roadmap.complete", "arrival_plan.create")
SAVED = {"university": (University, "universities.detail", "university_id"),
         "program": (Program, "programs.detail", "program_id"),
         "scholarship": (Scholarship, "scholarships.detail", "scholarship_id")}
FIELD_LABELS = {"personal_deadline": "target date", "submitted_on": "submission date", "decided_on": "decision date",
                "notes": "notes"}
SAME_SAVE = timedelta(seconds=5)
READ = 60           # log rows read per request, before they are merged and cut to the limit


@dataclass
class Event:
    title: str
    detail: str
    icon: str
    at: datetime
    url: str = None
    tone: str = "info"

    @property
    def day(self):
        return _local_day(self.at)


def _names(model, ids):
    return {row.id: row for row in model.query.filter(model.id.in_(ids))} if ids else {}


def _log_rows(student):
    own_documents = db.session.query(Document.id).filter(Document.student_id == student.id)
    return (AuditLog.query.filter(or_(
        and_(AuditLog.user_id == student.id, AuditLog.action.in_(OWN_ACTIONS)),
        and_(AuditLog.action == "document.review", AuditLog.entity_id.in_(own_documents))))
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(READ).all())


def _merge(rows):
    """Rows of one save (same action and record, seconds apart) become one. A status change is the one kept."""
    merged = []
    for row in rows:
        last = merged[-1] if merged else None
        if last is not None and row.field_name and (last.action, last.entity_id) == (row.action, row.entity_id) \
                and abs(last.created_at - row.created_at) <= SAME_SAVE:
            if row.field_name == "status":
                merged[-1] = row
            continue
        merged.append(row)
    return merged


def recent(student, limit=7):
    """The student's latest events, newest first."""
    rows = _merge(_log_rows(student))

    def ids(*kinds):
        return {r.entity_id for r in rows if r.entity_type in kinds and r.entity_id}

    apps = {a.id: a for a in Application.query.filter(Application.student_id == student.id,
                                                      Application.id.in_(ids("application")))} if rows else {}
    docs, tasks = _names(Document, ids("document")), _names(Task, ids("task"))
    saved = {kind: _names(model, ids(kind)) for kind, (model, _, _) in SAVED.items()}
    steps = {s.key: s.title for s in ROADMAP_STEPS}
    events = [e for e in (_event(r, apps, docs, tasks, saved, steps) for r in rows) if e is not None]
    visa = (VisaCaseEvent.query.join(VisaCase).filter(VisaCase.student_id == student.id)
            .order_by(VisaCaseEvent.created_at.desc(), VisaCaseEvent.id.desc()).limit(limit).all())
    events += [Event(e.label, f"Visa application, {e.case.country.name}"
                     + (f": {e.new_value}" if e.kind == "status" and e.new_value else ""),
                     "stamp", e.created_at, url_for("student.visa_case", case_id=e.case_id)) for e in visa]
    return sorted(events, key=lambda e: e.at, reverse=True)[:limit]


def _event(row, apps, docs, tasks, saved, steps):
    kind, verb = row.action.split(".", 1)
    at = row.created_at
    if kind == "application":
        app = apps.get(row.entity_id)
        if verb == "delete":
            return Event("Stopped tracking an application", row.note or "", "clipboard", at, tone="neutral")
        if app is None:
            return None
        url, name = url_for("student.application_detail", application_id=app.id), app.program.name
        if verb == "create":
            return Event("Started tracking an application", name, "clipboard", at, url)
        if row.field_name == "status":
            label = ApplicationStatus.LABELS.get(row.new_value, row.new_value)
            return Event(f"Application status: {label}", name, "activity", at, url,
                         ApplicationStatus.TONES.get(row.new_value, "info"))
        return Event(f"Updated the {FIELD_LABELS.get(row.field_name, 'application')}", name, "edit", at, url)
    if kind == "document":
        doc = docs.get(row.entity_id)
        if verb == "delete":
            return Event("Deleted a document", row.note or "", "trash", at, tone="neutral")
        if doc is None:
            return None
        url = url_for("student.documents", _anchor=f"doc-{doc.id}")
        if verb == "review":
            if row.new_value == DocumentStatus.PENDING:
                return None
            ok = row.new_value == DocumentStatus.VERIFIED
            return Event("Document verified" if ok else "Document needs changes", doc.title,
                         "shield" if ok else "alert", at, url, "success" if ok else "danger")
        return Event("Uploaded a new version" if verb == "replace" else "Uploaded a document", doc.title, "upload", at, url)
    if kind == "task":
        task = tasks.get(row.entity_id)
        if task is None or (verb == "update" and (row.field_name, row.new_value) != ("status", TaskStatus.DONE)):
            return None
        done = verb == "update"
        return Event("Completed a task" if done else "Added a task", task.title, "check-square" if done else "plus", at,
                     url_for("student.tasks", show="all", _anchor=f"task-{task.id}"), "success" if done else "info")
    if kind == "shortlist":
        target = saved.get(row.entity_type, {}).get(row.entity_id)
        if target is None:
            return None
        _, endpoint, param = SAVED[row.entity_type]
        return Event(f"Saved a {row.entity_type}", target.name, "bookmark", at, url_for(endpoint, **{param: target.id}))
    if kind == "appointment":
        return Event("Requested an appointment", row.note or "", "calendar", at, url_for("student.appointments"))
    if kind == "roadmap":
        return Event("Completed a roadmap step", steps.get(row.note, ""), "map", at, url_for("student.roadmap"), "success")
    if kind == "arrival_plan":
        return Event("Started an arrival plan", "", "luggage", at, url_for("student.arrival"))
    return None
