"""Figures for the admin dashboard. Everything is counted from the database; nothing is estimated."""
from datetime import date, datetime, timedelta

from sqlalchemy import Integer, String, and_, case, cast, func

from app.extensions import db
from app.models import (Application, ApplicationStatus, Appointment, AppointmentStatus, AuditLog, ContactMessage,
                        ContactStatus, Country, Document, DocumentStatus, Program, Role, Scholarship, ScholarshipStatus,
                        ShortlistItem, StudentProfile, Task, TaskStatus, University, User, utcnow)


def _rows(labels, counts, order):
    return [(labels.get(k, k), counts.get(k, 0)) for k in order]


def overview():
    users = dict(db.session.query(User.role, func.count(User.id)).group_by(User.role).all())
    unassigned = (StudentProfile.query.join(User, User.id == StudentProfile.user_id)
                  .filter(StudentProfile.assigned_expert_id.is_(None), User.is_active_account.is_(True)).count())
    catalogue = {}
    for label, model in (("Countries", Country), ("Universities", University), ("Programs", Program),
                         ("Scholarships", Scholarship)):
        total = model.query.count()
        verified = model.query.filter(model.is_demo.is_(False), model.last_verified.isnot(None)).count()
        catalogue[label] = {"total": total, "verified": verified}
    return {
        "students": users.get(Role.STUDENT, 0), "experts": users.get(Role.EXPERT, 0),
        "admins": users.get(Role.ADMIN, 0), "unassigned": unassigned,
        "applications": Application.query.count(),
        "open_applications": Application.query.filter(Application.status.notin_(ApplicationStatus.CLOSED)).count(),
        "pending_documents": Document.query.filter_by(status=DocumentStatus.PENDING).count(),
        "appointment_requests": Appointment.query.filter_by(status=AppointmentStatus.REQUESTED).count(),
        "new_contact": ContactMessage.query.filter_by(status=ContactStatus.NEW).count(),
        "catalogue": catalogue,
    }


def applications_by_status():
    counts = dict(db.session.query(Application.status, func.count(Application.id)).group_by(Application.status).all())
    return _rows(ApplicationStatus.LABELS, counts, ApplicationStatus.ORDER)


def applications_by_country(limit=8):
    rows = (db.session.query(Country.name, func.count(Application.id))
            .join(University, University.country_id == Country.id).join(Program, Program.university_id == University.id)
            .join(Application, Application.program_id == Program.id)
            .group_by(Country.name).order_by(func.count(Application.id).desc(), Country.name).limit(limit).all())
    return [(name, n) for name, n in rows]


def documents_by_status():
    counts = dict(db.session.query(Document.status, func.count(Document.id)).group_by(Document.status).all())
    return _rows(DocumentStatus.LABELS, counts, (DocumentStatus.PENDING, DocumentStatus.REJECTED, DocumentStatus.VERIFIED))


def appointments_by_status():
    counts = dict(db.session.query(Appointment.status, func.count(Appointment.id)).group_by(Appointment.status).all())
    order = (AppointmentStatus.REQUESTED, AppointmentStatus.ACCEPTED, AppointmentStatus.RESCHEDULED,
             AppointmentStatus.COMPLETED, AppointmentStatus.CANCELLED, AppointmentStatus.REJECTED)
    return _rows(AppointmentStatus.LABELS, counts, order)


def registrations_by_week(weeks=12, today=None):
    """Student sign-ups per week (Monday-based) for the last `weeks` weeks, oldest first."""
    today = today or date.today()
    this_monday = today - timedelta(days=today.weekday())
    starts = [this_monday - timedelta(weeks=i) for i in range(weeks - 1, -1, -1)]
    since = datetime.combine(starts[0], datetime.min.time())
    created = [c.date() for (c,) in db.session.query(User.created_at)
               .filter(User.role == Role.STUDENT, User.created_at >= since)]
    counts = {s: 0 for s in starts}
    for d in created:
        counts[d - timedelta(days=d.weekday())] = counts.get(d - timedelta(days=d.weekday()), 0) + 1
    return [(f"{s:%d %b}", counts[s]) for s in starts]


def expert_load():
    rows = (db.session.query(User.full_name, func.count(StudentProfile.id))
            .outerjoin(StudentProfile, StudentProfile.assigned_expert_id == User.id)
            .filter(User.role == Role.EXPERT).group_by(User.id, User.full_name).order_by(User.full_name).all())
    return [(name, n) for name, n in rows]


# ---------------------------------------------------------------------------
# Phase 4: dashboard KPIs, analytics page and catalogue completeness
# ---------------------------------------------------------------------------

# The fields that make a catalogue record useful to students. A record is "complete" when every one is filled.
# Verification (official source + date, not demo) counts as one field.
COMPLETENESS_FIELDS = {
    Country: ("description", "region", "languages", "currency", "popular_fields", "degree_levels",
              "average_cost_info", "application_info", "scholarship_info", "official_links"),
    University: ("city", "description", "website_url", "institution_type", "study_areas", "degree_levels",
                 "tuition_info", "application_requirements", "english_requirement", "deadline_info", "official_links"),
    Program: ("description", "duration_months", "language", "intake", "study_mode", "tuition_info", "requirements",
              "deadline_info", "official_links"),
    Scholarship: ("provider", "description", "degree_levels", "fields", "eligible_nationalities", "funding_type",
                  "eligibility", "required_documents", "deadline_info", "application_url"),
}
FIELD_LABELS = {"official_links": "official links", "duration_months": "duration", "website_url": "website",
                "application_url": "application page", "eligible_nationalities": "eligible nationalities",
                "average_cost_info": "cost information", "application_info": "application information",
                "scholarship_info": "scholarship information", "tuition_info": "tuition information",
                "deadline_info": "deadline information", "english_requirement": "English requirement",
                "application_requirements": "application requirements", "required_documents": "required documents",
                "institution_type": "institution type", "study_mode": "study mode", "study_areas": "study areas",
                "degree_levels": "degree levels", "popular_fields": "popular fields", "funding_type": "funding type"}


def _filled_condition(column):
    if isinstance(column.type, String):
        return and_(column.isnot(None), func.trim(column) != "")
    return column.isnot(None)


def _verified_condition(model):
    return and_(model.is_demo.is_(False), model.last_verified.isnot(None))


def completeness_expression(model):
    """SQL expression: percentage (0-100, whole number) of COMPLETENESS_FIELDS filled, verification included."""
    columns = [getattr(model, name) for name in COMPLETENESS_FIELDS[model]]
    parts = [case((_filled_condition(c), 1), else_=0) for c in columns] + [case((_verified_condition(model), 1), else_=0)]
    total = parts[0]
    for part in parts[1:]:
        total = total + part
    return cast(total * 100 / (len(parts)), Integer)


def _is_filled(value):
    return value is not None and (not isinstance(value, str) or value.strip() != "")


def missing_fields(obj):
    """Human labels of the completeness fields an object lacks (verification last)."""
    names = COMPLETENESS_FIELDS.get(type(obj), ())
    missing = [FIELD_LABELS.get(n, n.replace("_", " ")) for n in names if not _is_filled(getattr(obj, n))]
    if not obj.is_verified:
        missing.append("verification")
    return missing


def completeness_percent(obj):
    names = COMPLETENESS_FIELDS.get(type(obj), ())
    if not names:
        return None
    filled = sum(_is_filled(getattr(obj, n)) for n in names) + (1 if obj.is_verified else 0)
    return int(filled * 100 / (len(names) + 1))


def catalogue_completeness():
    """Per catalogue type: totals, verified, average completeness and how often each field is filled."""
    out = []
    for label, model, endpoint in (("Universities", University, "admin.universities"),
                                   ("Countries", Country, "admin.countries"),
                                   ("Programs", Program, "admin.programs"),
                                   ("Scholarships", Scholarship, "admin.scholarships")):
        total = model.query.count()
        if not total:
            out.append({"label": label, "endpoint": endpoint, "total": 0, "verified": 0, "average": None,
                        "complete": 0, "fields": []})
            continue
        expr = completeness_expression(model)
        average = db.session.query(func.avg(expr)).scalar() or 0
        complete = db.session.query(func.count(model.id)).filter(expr >= 100).scalar()
        verified = model.query.filter(_verified_condition(model)).count()
        selects = [func.sum(case((_filled_condition(getattr(model, n)), 1), else_=0)) for n in COMPLETENESS_FIELDS[model]]
        filled = db.session.query(*selects).one()
        fields = sorted(((FIELD_LABELS.get(n, n.replace("_", " ")), int((filled[i] or 0) * 100 / total))
                         for i, n in enumerate(COMPLETENESS_FIELDS[model])), key=lambda row: row[1])
        out.append({"label": label, "endpoint": endpoint, "total": total, "verified": verified,
                    "average": int(round(average)), "complete": complete, "fields": fields})
    return out


def kpis():
    """Headline counts for the admin dashboard. Every number is a live count."""
    users = dict(db.session.query(User.role, func.count(User.id)).filter(User.is_active_account.is_(True))
                 .group_by(User.role).all())
    return {
        "students": users.get(Role.STUDENT, 0),
        "experts": users.get(Role.EXPERT, 0),
        "universities": University.query.count(),
        "programs": Program.query.count(),
        "scholarships": Scholarship.query.count(),
        "countries": Country.query.count(),
        "active_applications": Application.query.filter(Application.status.notin_(ApplicationStatus.CLOSED)).count(),
        "pending_documents": Document.query.filter_by(status=DocumentStatus.PENDING).count(),
    }


def registrations_by_month(months=12, today=None):
    """Student sign-ups per calendar month for the last `months` months, oldest first."""
    today = today or date.today()
    starts = []
    year, month = today.year, today.month
    for _ in range(months):
        starts.append(date(year, month, 1))
        year, month = (year - 1, 12) if month == 1 else (year, month - 1)
    starts.reverse()
    since = datetime.combine(starts[0], datetime.min.time())
    counts = {s: 0 for s in starts}
    for (created,) in db.session.query(User.created_at).filter(User.role == Role.STUDENT, User.created_at >= since):
        key = date(created.year, created.month, 1)
        if key in counts:
            counts[key] += 1
    return [(f"{s:%b}", counts[s]) for s in starts]   # oldest first; the chart is captioned "Last 12 months"


def _split_counts(values, limit):
    counts = {}
    display = {}
    for raw in values:
        for part in (raw or "").split(","):
            name = part.strip()
            if name:
                key = name.lower()
                counts[key] = counts.get(key, 0) + 1
                display.setdefault(key, name)
    rows = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:limit]
    return [(display[k], n) for k, n in rows]


def preferred_destinations(limit=8):
    """Countries students list in their own profile preferences."""
    return _split_counts([v for (v,) in db.session.query(StudentProfile.preferred_countries)], limit)


def preferred_study_areas(limit=8):
    """Study areas students list in their profile preferences."""
    return _split_counts([v for (v,) in db.session.query(StudentProfile.preferred_fields)], limit)


def applications_by_field(limit=8):
    rows = (db.session.query(Program.field, func.count(Application.id)).join(Application, Application.program_id == Program.id)
            .group_by(Program.field).order_by(func.count(Application.id).desc(), Program.field).limit(limit).all())
    return [(name, n) for name, n in rows]


def shortlist_by_type():
    counts = dict(db.session.query(ShortlistItem.item_type, func.count(ShortlistItem.id))
                  .group_by(ShortlistItem.item_type).all())
    return [("Universities", counts.get("university", 0)), ("Programs", counts.get("program", 0)),
            ("Scholarships", counts.get("scholarship", 0))]


def scholarship_activity(limit=6):
    """Most-saved scholarships, how many students saved any, and the catalogue by listing status."""
    top = (db.session.query(Scholarship.name, func.count(ShortlistItem.id))
           .join(ShortlistItem, ShortlistItem.scholarship_id == Scholarship.id)
           .group_by(Scholarship.id, Scholarship.name).order_by(func.count(ShortlistItem.id).desc(), Scholarship.name)
           .limit(limit).all())
    savers = (db.session.query(func.count(func.distinct(ShortlistItem.student_id)))
              .filter(ShortlistItem.scholarship_id.isnot(None)).scalar() or 0)
    status = dict(db.session.query(Scholarship.status, func.count(Scholarship.id)).group_by(Scholarship.status).all())
    by_status = [(ScholarshipStatus.LABELS.get(k, k), n) for k, n in sorted(status.items(), key=lambda kv: -kv[1])]
    return {"top": [(n, c) for n, c in top], "savers": savers, "by_status": by_status}


def expert_workload():
    """One row per expert: assigned students and the work waiting on them. Counted, never estimated."""
    experts = User.query.filter_by(role=Role.EXPERT).order_by(User.full_name).all()
    if not experts:
        return []
    assigned = {}
    for student_id, expert_id in db.session.query(StudentProfile.user_id, StudentProfile.assigned_expert_id).filter(
            StudentProfile.assigned_expert_id.isnot(None)):
        assigned.setdefault(expert_id, []).append(student_id)
    owner = {sid: eid for eid, ids in assigned.items() for sid in ids}
    open_apps, pending_docs, open_tasks = {}, {}, {}
    if owner:
        for sid, n in (db.session.query(Application.student_id, func.count(Application.id))
                       .filter(Application.student_id.in_(owner), Application.status.notin_(ApplicationStatus.CLOSED))
                       .group_by(Application.student_id)):
            open_apps[owner[sid]] = open_apps.get(owner[sid], 0) + n
        for sid, n in (db.session.query(Document.student_id, func.count(Document.id))
                       .filter(Document.student_id.in_(owner), Document.status == DocumentStatus.PENDING)
                       .group_by(Document.student_id)):
            pending_docs[owner[sid]] = pending_docs.get(owner[sid], 0) + n
        for sid, n in (db.session.query(Task.student_id, func.count(Task.id))
                       .filter(Task.student_id.in_(owner), Task.status != TaskStatus.DONE).group_by(Task.student_id)):
            open_tasks[owner[sid]] = open_tasks.get(owner[sid], 0) + n
    upcoming = dict(db.session.query(Appointment.expert_id, func.count(Appointment.id))
                    .filter(Appointment.status.in_(AppointmentStatus.UPCOMING), Appointment.scheduled_at >= utcnow())
                    .group_by(Appointment.expert_id).all())
    requests = dict(db.session.query(Appointment.expert_id, func.count(Appointment.id))
                    .filter(Appointment.status == AppointmentStatus.REQUESTED, Appointment.scheduled_at >= utcnow())
                    .group_by(Appointment.expert_id).all())
    return [{"expert": e, "students": len(assigned.get(e.id, [])), "open_applications": open_apps.get(e.id, 0),
             "pending_documents": pending_docs.get(e.id, 0), "open_tasks": open_tasks.get(e.id, 0),
             "upcoming": upcoming.get(e.id, 0), "requests": requests.get(e.id, 0)} for e in experts]


# ---------------------------------------------------------------------------
# Readable activity feed built from the audit log
# ---------------------------------------------------------------------------
ACTIVITY_TEXT = {
    "user.create": ("created an account", "user"), "user.password_reset": ("reset a password", "shield"),
    "auth.login": ("signed in", "user"), "auth.logout": ("signed out", "logout"),
    "auth.login_failed": ("had a failed sign-in attempt", "lock"), "auth.login_blocked": ("was blocked from signing in", "lock"),
    "auth.login_throttled": ("was paused after repeated sign-in attempts", "lock"),
    "auth.login_wrong_context": ("tried to sign in from the wrong portal", "lock"),
    "auth.register": ("registered", "user"), "auth.password_changed": ("changed their password", "shield"),
    "auth.password_change_failed": ("failed to change their password", "shield"),
    "auth.sessions_revoked": ("signed out on every device", "shield"), "user.create_admin": ("created an administrator", "shield"),
    "contact.create": ("sent a contact message", "mail"), "roadmap.reopen": ("reopened a roadmap step", "route"),
    "visa_case.create": ("started a visa application", "stamp"), "visa_case.delete": ("deleted a visa application", "stamp"),
    "arrival_plan.create": ("started an arrival plan", "luggage"), "arrival_plan.delete": ("deleted an arrival plan", "luggage"),
    "document.upload": ("uploaded a document", "file"),
    "document.replace": ("uploaded a new document version", "file"), "document.review": ("reviewed a document", "file-check"),
    "document.delete": ("deleted a document", "trash"), "document.update": ("renamed a document", "file"),
    "application.create": ("started tracking an application", "clipboard"),
    "application.delete": ("removed an application", "clipboard"), "application.update": ("updated an application", "clipboard"),
    "task.create": ("added a task", "check-square"), "task.update": ("updated a task", "check-square"),
    "task.delete": ("deleted a task", "check-square"), "note.create": ("added a private note", "notes"),
    "note.delete": ("deleted a private note", "notes"), "appointment.request": ("requested an appointment", "calendar"),
    "shortlist.add": ("saved to a shortlist", "bookmark"), "shortlist.remove": ("removed from a shortlist", "bookmark"),
    "settings.update": ("changed platform settings", "settings"),
    "notification.broadcast": ("sent an announcement", "bell"), "export.csv": ("exported a report", "download"),
    "roadmap.complete": ("completed a roadmap step", "route"),
}
_VERBS = {"create": ("created", "plus"), "update": ("updated", "edit"), "delete": ("deleted", "trash"),
          "verify": ("verified", "shield"), "publish": ("published", "external"), "unpublish": ("unpublished", "eye")}


def describe(log):
    """(sentence after the actor's name, icon name) for one audit entry."""
    if log.action in ACTIVITY_TEXT:
        return ACTIVITY_TEXT[log.action]
    entity, _, verb = log.action.rpartition(".")
    word, icon = _VERBS.get(verb, (verb.replace("_", " "), "activity"))
    thing = (entity or log.entity_type or "record").replace("_", " ")
    if log.field_name and verb == "update":
        return f"changed the {log.field_name.replace('_', ' ')} of a {thing}", icon
    return f"{word} a {thing}", icon


def recent_activity(limit=10, user_ids=None, actions=None):
    """Latest audit entries as {log, text, icon}. Optionally limited to actors and to action names."""
    query = AuditLog.query
    if user_ids is not None:
        if not user_ids:
            return []
        query = query.filter(AuditLog.user_id.in_(user_ids))
    if actions is not None:
        query = query.filter(AuditLog.action.in_(actions))
    rows = query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(limit).all()
    return [{"log": log, "text": describe(log)[0], "icon": describe(log)[1]} for log in rows]


APPLICATION_STAGES = (
    ("Preparing", (ApplicationStatus.DRAFT, ApplicationStatus.PREPARING, ApplicationStatus.DOCUMENTS_PENDING,
                   ApplicationStatus.READY_TO_SUBMIT)),
    ("Submitted", (ApplicationStatus.SUBMITTED, ApplicationStatus.UNDER_REVIEW, ApplicationStatus.INTERVIEW,
                   ApplicationStatus.DECISION_PENDING)),
    ("Accepted", (ApplicationStatus.ACCEPTED,)),
    ("Closed", (ApplicationStatus.REJECTED, ApplicationStatus.WITHDRAWN)),
)


def application_stages():
    """Applications grouped into four stages, for the dashboard ring chart."""
    counts = dict(db.session.query(Application.status, func.count(Application.id)).group_by(Application.status).all())
    return [(label, sum(counts.get(s, 0) for s in statuses)) for label, statuses in APPLICATION_STAGES]
