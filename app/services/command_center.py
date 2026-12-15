"""Student Command Center (Phase 13): one place that answers "what should I do next?".

Nothing here stores data or keeps a second copy of anything. Every figure is read from the module that already
owns it, through that module's own service:

    profile and preferences      StudentProfile (the profile wizard)
    saved items                  services/shortlist.py
    applications                 Application (services/applications.py)
    dates                        services/deadlines.py (the Deadline Center, with its time-zone rules)
    requirements and documents   services/requirements.py, services/documents.py
    scholarships                 services/scholarship_hub.py
    budget                       services/budget.py (the Cost and Budget Planner) and services/exchange.py
    visa                         services/visa.py (the Visa Center)
    arrival                      services/arrival.py (Arrival and Student Life)
    notifications                services/notification_service.py; reminders stay with services/reminders.py
    recent activity              services/activity.py (the audit log and the visa history, read only)
    visa to arrival path         services/preparation.py

Rules that keep the dashboard honest
* A recommendation exists only because a record says so, and it carries that reason. Nothing is random.
* Each recommendation has a stable key, so the same action is never listed twice. A step that the data shows as done
  (a ticked task, an uploaded document, a confirmed stay) is not recommended.
* When the student has not told Globify enough, the recommendation is to complete the profile, not a guess.
* A journey stage is "Completed" only with evidence in the student's records, and the evidence is shown.
* Every percentage is a count of real records over a stated total. When there is no total there is no percentage.
* No admission, scholarship or visa outcome is ever predicted. Labels say "Potential match", never "eligible".
"""
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import date

from flask import url_for
from sqlalchemy import func
from sqlalchemy.orm import joinedload

from app.models import (Application, ApplicationStatus, ArrivalChecklist, ArrivalFlight, ArrivalStay, Country,
                        Document, DocumentStatus, Program, Scholarship, ShortlistItem, Task, University, VisaStatus)
from app.services import activity as activity_service
from app.services import applications as app_service
from app.services import arrival as arrival_service
from app.services import budget as budget_service
from app.services import deadlines as deadline_service
from app.services import documents as doc_service
from app.services import exchange
from app.services import preparation
from app.services import requirements as req_service
from app.services import roadmap as roadmap_service
from app.services import scholarship_hub
from app.services import shortlist as shortlist_service
from app.services import visa as visa_service
from app.services.applications import SUBMITTED_OR_LATER
from app.services.notification_service import recent, unread_count

# ---------------------------------------------------------------------------------------------
# Vocabulary
# ---------------------------------------------------------------------------------------------
CRITICAL, HIGH, MEDIUM, LOW = "critical", "high", "medium", "low"
PRIORITIES = {CRITICAL: ("Critical", "danger", 0), HIGH: ("High", "warning", 1), MEDIUM: ("Medium", "info", 2),
              LOW: ("Low", "neutral", 3)}

NOT_STARTED, IN_PROGRESS, COMPLETED, ATTENTION = "not_started", "in_progress", "completed", "attention"
STAGE_STATES = {NOT_STARTED: ("Not started", "neutral"), IN_PROGRESS: ("In progress", "info"),
                COMPLETED: ("Completed", "success"), ATTENTION: ("Needs attention", "warning")}

# The tracker speaks the student's language; the stored status (and its own label) is unchanged and still shown.
# "Offer received" and "Enrolled" are not recorded by the application tracker, so they are never displayed.
TRACKER_STATUS = {
    ApplicationStatus.DRAFT: "Planning", ApplicationStatus.PREPARING: "Preparing",
    ApplicationStatus.DOCUMENTS_PENDING: "Preparing", ApplicationStatus.READY_TO_SUBMIT: "Ready to apply",
    ApplicationStatus.SUBMITTED: "Applied", ApplicationStatus.UNDER_REVIEW: "Under review",
    ApplicationStatus.DECISION_PENDING: "Under review", ApplicationStatus.INTERVIEW: "Interview",
    ApplicationStatus.ACCEPTED: "Accepted", ApplicationStatus.REJECTED: "Rejected",
    ApplicationStatus.WITHDRAWN: "Withdrawn",
}

ALERT_WEEK, ALERT_MONTH = 7, 30
MAX_STEPS_ON_DASHBOARD = 6
ACADEMIC_FIELDS = (("current_education", "Current education", 2), ("field_of_study", "Field of study", 2),
                   ("gpa", "Grades (GPA)", 3), ("gpa_scale", "Grading scale", 3), ("english_test", "English test", 4))
PREFERENCE_FIELDS = (("preferred_countries", "Preferred countries", 7), ("preferred_degree", "Degree level", 8),
                     ("preferred_fields", "Fields of study", 8), ("preferred_intake", "Intended intake", 8))

# Arrival tasks grouped by the page they link to (ArrivalChecklist.LINKS), in the order a student meets them.
ARRIVAL_AREAS = (
    ("accommodation", "Accommodation", "home"),
    ("travel", "Travel planning", "send"),
    ("airport", "Airport arrival and first day", "map-pin"),
    ("transport", "Local transportation", "compass"),
    ("banking", "Banking", "wallet"),
    ("connectivity", "SIM and mobile connectivity", "message"),
    ("health", "Health insurance and healthcare", "shield"),
    ("documents", "Important arrival documents", "file"),
    ("local", "Local student information", "users"),
)
_AREA_BY_LINK = {"stays": "accommodation", "flights": "travel", "transport": "transport", "banking": "banking",
                 "connectivity": "connectivity", "health": "health", "documents": "documents", "visa": "documents",
                 "official": "documents", "community": "local", "daily": "local", "work": "local", "contacts": "local"}


def arrival_area(entry):
    """Which preparation area an arrival task belongs to. Tasks on the "On arrival" list without a more specific
    page are the airport and first-day tasks."""
    area = _AREA_BY_LINK.get(entry.link_to or "")
    if area:
        return area
    return "airport" if entry.checklist == ArrivalChecklist.ARRIVAL else None


# ---------------------------------------------------------------------------------------------
# Records
# ---------------------------------------------------------------------------------------------
@dataclass
class Step:
    """One recommended action."""
    key: str
    title: str
    explanation: str
    reason: str
    priority: str
    url: str
    link_label: str
    module: str
    status: str = "To do"
    deadline: date = None
    order: int = 0

    @property
    def priority_label(self):
        return PRIORITIES[self.priority][0]

    @property
    def tone(self):
        return PRIORITIES[self.priority][1]

    @property
    def rank(self):
        return (PRIORITIES[self.priority][2], self.deadline is None,
                self.deadline.toordinal() if self.deadline else 0, self.order)


@dataclass
class Stage:
    key: str
    title: str
    state: str
    evidence: str
    url: str
    link_label: str

    @property
    def state_label(self):
        return STAGE_STATES[self.state][0]

    @property
    def tone(self):
        return STAGE_STATES[self.state][1]


@dataclass
class Metric:
    """A progress figure: `done` of `total` real records. Without a total there is no percentage."""
    key: str
    label: str
    done: int
    total: int
    explanation: str
    url: str
    empty: str = "Not enough information to calculate this yet."

    @property
    def percent(self):
        return round(100 * self.done / self.total) if self.total else None


@dataclass
class Facts:
    """Everything read once per request. Built by `gather`; every section below is a pure function of it."""
    student: object
    profile: object
    today: date
    items: list
    apps: list
    saved: dict
    report: object
    coverage: list
    rejected_docs: list
    done_tasks: set
    open_tasks: list
    roadmap_done: set
    budget_plan: object = None
    budget: object = None
    visa_cases: list = field(default_factory=list)
    visa_case: object = None
    visa_guide: object = None
    visa_entries: list = field(default_factory=list)
    arrival_plans: list = field(default_factory=list)
    arrival_plan: object = None
    arrival_entries: list = field(default_factory=list)
    arrival_suggestions: list = field(default_factory=list)

    @property
    def has_preferences(self):
        p = self.profile
        return bool(p.preferred_country_list or p.preferred_degree or p.preferred_field_list)

    @property
    def open_apps(self):
        return [a for a in self.apps if a.is_open]

    @property
    def statuses(self):
        return {a.status for a in self.apps}

    @property
    def open_items(self):
        return [i for i in self.items if i.status in deadline_service.OPEN]

    @property
    def doc_categories(self):
        return {c for c, _, have, _ in self.coverage if have}

    @property
    def saved_count(self):
        return sum(len(v) for v in self.saved.values())

    @property
    def is_new(self):
        """True when there is nothing yet to personalise anything with."""
        return not (self.has_preferences or self.saved_count or self.apps or self.visa_cases or self.arrival_plans
                    or self.budget_plan is not None)


def _saved(student_id):
    """{"university": [...], "program": [...], "scholarship": [...]} with what each card needs loaded."""
    rows = (ShortlistItem.query.filter_by(student_id=student_id)
            .options(joinedload(ShortlistItem.university).joinedload(University.country),
                     joinedload(ShortlistItem.program).joinedload(Program.university).joinedload(University.country),
                     joinedload(ShortlistItem.scholarship).joinedload(Scholarship.country))
            .order_by(ShortlistItem.created_at.desc(), ShortlistItem.id.desc()).all())
    out = {kind: [] for kind in shortlist_service.MODELS}
    for row in rows:
        if row.target is not None:
            out[row.item_type].append(row)
    return out


def gather(student, profile):
    """Read every source once. A fixed number of queries, whatever the number of records."""
    items = deadline_service.student_items(student)
    apps = (Application.query.filter_by(student_id=student.id)
            .options(joinedload(Application.program).joinedload(Program.university).joinedload(University.country))
            .order_by(Application.updated_at.desc(), Application.id.desc()).all())
    tasks = Task.query.filter_by(student_id=student.id).all()
    facts = Facts(
        student=student, profile=profile, today=deadline_service.local_today(), items=items, apps=apps,
        saved=_saved(student.id), report=req_service.student_report(student.id, profile, with_tasks=True),
        coverage=doc_service.coverage(student.id),
        rejected_docs=Document.query.filter_by(student_id=student.id, status=DocumentStatus.REJECTED).all(),
        done_tasks={t.source_key for t in tasks if t.source_key and t.is_done},
        open_tasks=[t for t in tasks if not t.is_done], roadmap_done=roadmap_service.completed_keys(student.id),
    )
    plans = budget_service.plans_of(student.id)
    if plans:
        facts.budget_plan = plans[0]
        inp = budget_service.parse(budget_service.plan_args(plans[0]))
        facts.budget = budget_service.calculate(inp, exchange.latest(), budget_service.awards_of(student.id))
    facts.visa_cases = visa_service.cases_of(student)
    if facts.visa_cases:
        facts.visa_case = facts.visa_cases[0]
        facts.visa_guide = visa_service.case_guide(facts.visa_case)
        facts.visa_entries = visa_service.checklist(facts.visa_case, facts.visa_guide)
    facts.arrival_plans = arrival_service.plans_of(student)
    if facts.arrival_plans:
        facts.arrival_plan = facts.arrival_plans[0]
        facts.arrival_entries = [e for e in arrival_service.entries_of(facts.arrival_plan) if not e.is_hidden]
    else:
        facts.arrival_suggestions = arrival_service.suggestions(student)
    return facts


# ---------------------------------------------------------------------------------------------
# A. Welcome
# ---------------------------------------------------------------------------------------------
def missing_fields(profile, fields):
    """[(label, wizard step)] of the listed profile fields that are empty."""
    return [(label, step) for name, label, step in fields if not profile._filled(getattr(profile, name))]


def welcome(facts, stages):
    p = facts.profile
    current = current_stage(stages)
    return {
        "name": facts.student.full_name, "first_name": facts.student.first_name,
        "destinations": p.preferred_country_list, "level": p.preferred_degree, "fields": p.preferred_field_list,
        "intake": p.preferred_intake, "nationality": p.nationality, "residence": p.country,
        "completion": p.completion_percentage(),
        "missing_preferences": missing_fields(p, PREFERENCE_FIELDS),
        "next_section": next((s for s in p.section_status() if not s["complete"]), None),
        "stage": current, "completed_stages": sum(s.state == COMPLETED for s in stages), "stage_total": len(stages),
    }


# ---------------------------------------------------------------------------------------------
# B. Overview cards
# ---------------------------------------------------------------------------------------------
def overview(facts, alerts, visa, arrival):
    """Eight cards, each a count of real records with the page that owns them."""
    pending_docs = facts.report.totals["documents_missing"] + len(facts.rejected_docs)
    in_progress = facts.open_apps
    soon = len(alerts["overdue"]) + len(alerts["week"]) + len(alerts["month"])
    scholarships = len(facts.saved["scholarship"])
    if visa["case"] is not None:
        visa_value, visa_hint = visa["case"].status_label, (
            f"{visa['progress'].done} of {visa['progress'].total} documents ready" if visa["progress"].total
            else "No documents on the checklist yet")
    else:
        visa_value, visa_hint = "Not started", "No visa application tracked"
    if arrival["plan"] is not None:
        arrival_value = f"{arrival['progress'].done} of {arrival['progress'].total}"
        arrival_hint = "arrival tasks done"
    else:
        arrival_value, arrival_hint = "Not started", "No arrival plan yet"
    return [
        {"label": "Saved universities", "value": len(facts.saved["university"]), "icon": "university",
         "url": url_for("student.shortlist", tab="university"), "hint": "On your shortlist"},
        {"label": "Saved programs", "value": len(facts.saved["program"]), "icon": "book",
         "url": url_for("student.shortlist", tab="program"), "hint": "On your shortlist"},
        {"label": "Saved scholarships", "value": scholarships, "icon": "award",
         "url": url_for("student.shortlist", tab="scholarship"), "hint": "Followed in the Scholarship Finder"},
        {"label": "Upcoming deadlines", "value": soon, "icon": "clock", "url": url_for("student.deadlines"),
         "hint": "Past the date, or due within 30 days", "tone": "warning" if alerts["overdue"] or alerts["week"] else "default"},
        {"label": "Applications in progress", "value": len(in_progress), "icon": "clipboard",
         "url": url_for("student.applications"), "hint": "Not yet decided or withdrawn"},
        {"label": "Pending documents", "value": pending_docs, "icon": "folder", "url": url_for("student.documents"),
         "hint": "Listed but not uploaded, or changes requested",
         "tone": "warning" if facts.rejected_docs else "default"},
        {"label": "Visa preparation", "value": visa_value, "icon": "shield", "url": url_for("student.visa"),
         "hint": visa_hint},
        {"label": "Arrival preparation", "value": arrival_value, "icon": "compass", "url": url_for("student.arrival"),
         "hint": arrival_hint},
    ]


# ---------------------------------------------------------------------------------------------
# F. Deadline alerts (the Deadline Center's own items)
# ---------------------------------------------------------------------------------------------
def alerts(facts):
    """Open Deadline Center dates by urgency. Each date appears in one group only: past, within 7 days, within 30
    days, then later scholarship, application and other deadlines."""
    open_items = facts.open_items
    later = [i for i in open_items if i.status != "overdue" and i.days_left > ALERT_MONTH]
    out = {
        "overdue": [i for i in open_items if i.status == "overdue"],
        "week": [i for i in open_items if i.status != "overdue" and 0 <= i.days_left <= ALERT_WEEK],
        "month": [i for i in open_items if i.status != "overdue" and ALERT_WEEK < i.days_left <= ALERT_MONTH],
        "scholarship": [i for i in later if i.category == "scholarship"],
        "application": [i for i in later if i.category in ("program", "university", "target")],
        "other": [i for i in later if i.category not in ("scholarship", "program", "university", "target")],
        "total": len(open_items),
    }
    out["counts"] = deadline_service.counts(facts.items)
    out["any"] = bool(open_items)
    return out


# ---------------------------------------------------------------------------------------------
# D. Application tracker
# ---------------------------------------------------------------------------------------------
def _official_deadline(facts, app):
    """The next open official application deadline recorded for this program or its university."""
    for item in facts.open_items:
        if item.source == "program" and item.category == "program" and item.program.id == app.program_id:
            return item
        if item.source == "university" and item.category == "university" \
                and item.university.id == app.program.university_id:
            return item
    return None


def _pending(target):
    """(summary text, number) of what is still open for one tracked program in the requirement checker."""
    if target is None:
        return "Not checked", 0
    if not target.checks:
        return "No listed requirements recorded", 0
    docs = sum(1 for c in target.checks if c.doc is not None and c.doc.state == req_service.DOC_NOT_UPLOADED)
    counts = target.counts
    missing = counts[req_service.MISSING] - docs
    parts = []
    if counts[req_service.NOT_MET]:
        parts.append(f"{counts[req_service.NOT_MET]} not met")
    if missing > 0:
        parts.append(f"{missing} information missing")
    if docs:
        parts.append(f"{docs} document{'' if docs == 1 else 's'} missing")
    if counts[req_service.MANUAL]:
        parts.append(f"{counts[req_service.MANUAL]} to review")
    total = counts[req_service.NOT_MET] + max(missing, 0) + docs + counts[req_service.MANUAL]
    return (", ".join(parts) if parts else "None open"), total


OPEN_CHECKS = (req_service.NOT_MET, req_service.MISSING, req_service.MANUAL)


def _open_checks(target):
    """The listed requirements of one program that are still open, in the order the requirement checker uses."""
    rows = [c for c in target.checks if c.status in OPEN_CHECKS] if target is not None else []
    return sorted(rows, key=lambda c: OPEN_CHECKS.index(c.status))


def _next_action(facts, app, pending_total):
    """(text, url) of the one thing to do next for an application, from its stored status."""
    detail = url_for("student.application_detail", application_id=app.id)
    status = app.status
    if status in (ApplicationStatus.DRAFT, ApplicationStatus.PREPARING, ApplicationStatus.DOCUMENTS_PENDING):
        if pending_total:
            return "Work through the open requirements", url_for("student.requirements")
        return "Gather documents and check the official page", detail
    if status == ApplicationStatus.READY_TO_SUBMIT:
        return "Submit on the official portal, then update the status", detail
    if status in (ApplicationStatus.SUBMITTED, ApplicationStatus.UNDER_REVIEW, ApplicationStatus.DECISION_PENDING):
        return "Watch for requests from the university", detail
    if status == ApplicationStatus.INTERVIEW:
        return "Prepare for your interview", detail
    if status == ApplicationStatus.ACCEPTED:
        country_id = app.program.university.country_id
        if any(c.country_id == country_id for c in facts.visa_cases):
            return "Continue your visa preparation", url_for("student.visa")
        return "Start your visa preparation", url_for("student.visa")
    return None, None


def application_cards(student, profile):
    """{application id: tracker row} for the Applications pages. Read-only, like the dashboard."""
    return {row["app"].id: row for row in tracker(gather(student, profile))}


def tracker(facts, limit=None):
    targets = {t.record.id: t for t in facts.report.targets if t.kind == "program"}
    rows = []
    for app in sorted(facts.apps, key=lambda a: (not a.is_open,)):       # stable: most recently updated first
        text, total = _pending(targets.get(app.program_id)) if app.is_open else ("Closed", 0)
        action, action_url = _next_action(facts, app, total)
        official = _official_deadline(facts, app) if app.is_open else None
        rows.append({
            "app": app, "university": app.program.university, "program": app.program,
            "country": app.program.university.country, "status": TRACKER_STATUS.get(app.status, app.status_label),
            "stored_status": app.status_label, "tone": app.status_tone, "official": official,
            "target": app.personal_deadline if app.deadline_active else None,
            "target_days": (app.personal_deadline - facts.today).days if app.deadline_active else None,
            "updated": app.updated_at, "pending": text, "pending_total": total, "action": action,
            "open_checks": _open_checks(targets.get(app.program_id)) if app.is_open else [],
            "stages": app_service.stage_states(app),
            "action_url": action_url, "url": url_for("student.application_detail", application_id=app.id),
        })
    return rows[:limit] if limit else rows


# ---------------------------------------------------------------------------------------------
# I. Financial readiness (the Budget Planner's own calculation)
# ---------------------------------------------------------------------------------------------
INSUFFICIENT_FINANCE = "Not enough information to calculate financial readiness."


def finance(facts):
    r, plan, p = facts.budget, facts.budget_plan, facts.profile
    out = {"plan": plan, "state": budget_service.UNKNOWN, "label": "Not enough information",
           "tone": "neutral", "message": INSUFFICIENT_FINANCE, "profile_budget": p.budget_annual,
           "profile_currency": p.budget_currency, "has_awards": False}
    if r is None:
        out["reason"] = ("Save a plan in the Budget Planner with your destination, costs and available budget."
                         if p.budget_annual is None else
                         "Your profile has a yearly budget, but there is no saved plan with costs to compare it with.")
        return out
    h = r.first_year
    tuition = sum(line.first_year for line in r.known_lines if line.group == "tuition")
    living = sum(line.first_year for line in r.known_lines if line.group == "living")
    other = sum(line.first_year for line in r.known_lines if line.group == "other")
    out.update({
        "currency": r.currency, "tuition": tuition, "living": living, "other": other, "total": h.costs,
        "funding": h.funding, "net": h.net, "budget": h.budget, "budget_amount": plan.budget_amount,
        "budget_currency": plan.budget_currency, "missing": list(h.missing), "reason": h.reason,
        "state": h.state, "difference": h.difference, "uses_unverified": r.uses_unverified,
        "has_awards": any(u.used for u in r.awards), "tuition_known": any(line.name == "tuition"
                                                                         for line in r.known_lines),
    })
    if h.state == budget_service.COVERED:
        out.update(label="Budget covers the known costs", tone="success",
                   message="Your available budget covers the first-year costs in your saved plan.")
    elif h.state == budget_service.GAP:
        out.update(label="Funding gap", tone="warning",
                   message=("Your available budget is short of the known first-year costs"
                            + (" (at least, because some costs are still missing)." if h.at_least else ".")))
    else:
        out["message"] = INSUFFICIENT_FINANCE
    return out


# ---------------------------------------------------------------------------------------------
# J. Eligibility readiness (the requirement checker's own report)
# ---------------------------------------------------------------------------------------------
def eligibility(facts):
    report, p = facts.report, facts.profile
    totals = report.totals
    reported = [label for name, label, _ in ACADEMIC_FIELDS if p._filled(getattr(p, name))]
    out = {"report": report, "totals": totals, "missing_academic": missing_fields(p, ACADEMIC_FIELDS),
           "reported": reported, "confirmed": totals["checked"] - totals["unverified"],
           "unverified": totals["unverified"], "pending": totals["not_met"] + totals["missing"]
           + totals["documents_missing"] + totals["manual"]}
    if not report.has_targets:
        out.update(state=NOT_STARTED, label="Nothing to check yet", tone="neutral",
                   why="Track an application or save programs and scholarships to compare their listed "
                       "requirements with your profile.")
    elif not totals["checked"]:
        out.update(state=IN_PROGRESS, label="Check official pages", tone="neutral",
                   why="No structured requirements are recorded for your saved items. Check each official page.")
    elif totals["not_met"]:
        out.update(state=ATTENTION, label="Potential concerns", tone="warning",
                   why=f"{totals['not_met']} listed criterion{'s are' if totals['not_met'] != 1 else ' is'} not met "
                       "by the information in your profile.")
    elif totals["missing"] or totals["documents_missing"]:
        out.update(state=IN_PROGRESS, label="Information missing", tone="info",
                   why="Some listed requirements cannot be compared until you add information or documents.")
    elif totals["manual"]:
        out.update(state=IN_PROGRESS, label="Needs manual review", tone="info",
                   why="Globify cannot decide some listed requirements. Check them on the official page.")
    else:
        out.update(state=COMPLETED, label="Listed criteria met", tone="success",
                   why="Your recorded information meets every listed criterion it could be compared with.")
    return out


# ---------------------------------------------------------------------------------------------
# K. Visa readiness (the Visa Center's own records)
# ---------------------------------------------------------------------------------------------
def visa(facts):
    case = facts.visa_case
    out = {"case": case, "others": max(len(facts.visa_cases) - 1, 0), "progress": None, "pending": [], "done": [],
           "next": None, "appointment": None, "guide_state": None, "destination": None}
    if case is None:
        countries = facts.profile.preferred_country_list
        out["destination"] = countries[0] if countries else None
        out["progress"] = visa_service.Progress(0, 0, [])
        return out
    entries = [e for e in facts.visa_entries if e.counts]
    out["progress"] = visa_service.progress(facts.visa_entries)
    out["pending"] = [e for e in entries if not e.is_done]
    out["done"] = [e for e in entries if e.is_done]
    out["expired"] = [e for e in facts.visa_entries if e.is_expired]
    out["next"], out["appointment"] = visa_service.next_dates(
        visa_service.important_dates(facts.student, case, facts.items))
    out["guide_state"] = facts.visa_guide.state if facts.visa_guide else None
    out["guide_ready"] = bool(facts.visa_guide and facts.visa_guide.is_ready)
    return out


# ---------------------------------------------------------------------------------------------
# L. Arrival readiness (the student's own ticks in Arrival and Student Life)
# ---------------------------------------------------------------------------------------------
def arrival(facts):
    plan = facts.arrival_plan
    out = {"plan": plan, "others": max(len(facts.arrival_plans) - 1, 0), "areas": [], "late": [],
           "suggestions": facts.arrival_suggestions, "progress": None, "days": None, "accommodation": None,
           "flights_booked": 0}
    if plan is None:
        return out
    entries = facts.arrival_entries
    out["progress"] = arrival_service.progress(entries)
    out["days"] = arrival_service.days_until(plan, facts.today)
    out["accommodation"] = arrival_service.accommodation_status(plan)
    out["flights_booked"] = sum(f.status == ArrivalFlight.BOOKED for f in plan.flights)
    out["late"] = [e for e in entries if e.is_late]
    out["next"] = arrival_service.upcoming(entries, 3)
    for key, label, icon in ARRIVAL_AREAS:
        part = [e for e in entries if arrival_area(e) == key]
        if not part:
            continue
        open_ = [e for e in part if not e.is_done]
        out["areas"].append({"key": key, "label": label, "icon": icon, "done": len(part) - len(open_),
                             "total": len(part), "open": open_[:3], "more": max(len(open_) - 3, 0)})
    return out


# ---------------------------------------------------------------------------------------------
# G and H. Recommendations from the catalogue
# ---------------------------------------------------------------------------------------------
def _program_reason(program, profile):
    parts = []
    if profile.preferred_country_list and program.university.country.name in profile.preferred_country_list:
        parts.append(f"in {program.university.country.name}, one of your preferred countries")
    if profile.preferred_degree and program.degree_level == profile.preferred_degree:
        parts.append(f"a {program.degree_level} program, the level you chose")
    if profile.preferred_field_list and program.field in profile.preferred_field_list:
        parts.append(f"in {program.field}, a field you chose")
    if profile.preferred_intake and program.intake and profile.preferred_intake.lower() in program.intake.lower():
        parts.append(f"lists a {profile.preferred_intake} intake")
    return ("It is " + "; ".join(parts) + ".") if parts else "It fits the preferences in your profile."


def preference_programs(profile, query=None):
    """The same filter the student's Programs page uses with "Matching my profile"."""
    query = query if query is not None else Program.query.join(University).join(Country)
    if profile.preferred_country_list:
        query = query.filter(Country.name.in_(profile.preferred_country_list))
    if profile.preferred_degree:
        query = query.filter(Program.degree_level == profile.preferred_degree)
    if profile.preferred_field_list:
        query = query.filter(Program.field.in_(profile.preferred_field_list))
    return query.order_by(Program.name)


def programs(facts, limit=4):
    """{"programs": [(program, reason)], "universities": [(university, reason)]}. Saved items are left out."""
    p = facts.profile
    if not facts.has_preferences:
        return {"programs": [], "universities": [], "needs_preferences": True}
    saved_programs = {row.program_id for row in facts.saved["program"]} | {a.program_id for a in facts.apps}
    saved_unis = {row.university_id for row in facts.saved["university"]}
    query = preference_programs(p).options(joinedload(Program.university).joinedload(University.country))
    if saved_programs:
        query = query.filter(Program.id.notin_(saved_programs))
    rows = query.limit(40).all()
    universities = OrderedDict()
    for program in rows:
        u = program.university
        if u.id not in saved_unis and u.id not in universities:
            universities[u.id] = (u, program)
    shown = list(universities.values())[:limit]
    totals = dict(preference_programs(p).order_by(None).filter(University.id.in_([u.id for u, _ in shown]))
                  .with_entities(Program.university_id, func.count(Program.id)).group_by(Program.university_id)
                  .all()) if shown else {}
    uni_rows = []
    for u, program in shown:
        n = totals.get(u.id, 1)
        uni_rows.append((u, f"Offers {n} program{'' if n == 1 else 's'} matching your preferences, such as "
                            f"{program.name}, in {u.country.name}."))
    return {"programs": [(prog, _program_reason(prog, p)) for prog in rows[:limit]], "universities": uni_rows,
            "needs_preferences": False}


def scholarships(facts, limit=4):
    """Potential matches from the Scholarship Intelligence rules, with their listed funding and next deadline."""
    saved_ids = [row.scholarship_id for row in facts.saved["scholarship"]]
    found = scholarship_hub.potential_matches(facts.profile, exclude_ids=saved_ids, limit=limit)
    if not found:
        return []
    labels = scholarship_hub.card_matches(found, facts.profile, req_service.documents_for(facts.student.id))
    cards = scholarship_hub.card_facts([s.id for s in found])
    p, out = facts.profile, []
    for s in found:
        label, tone = labels.get(s.id, scholarship_hub.LABELS["potential"])
        if label == scholarship_hub.LABELS["match"][0]:
            # Listed criteria are met as far as Globify can compare. That is still not confirmed eligibility.
            label, tone = scholarship_hub.LABELS["potential"]
        reasons = []
        if s.country and s.country.name in p.preferred_country_list:
            reasons.append(f"listed for {s.country.name}")
        if p.preferred_degree and p.preferred_degree in s.degree_level_list:
            reasons.append(f"open to {p.preferred_degree} students")
        fact = cards.get(s.id, {})
        funding = s.funding_type or (("Covers: " + ", ".join(fact["covered"])) if fact.get("covered") else None)
        out.append({"scholarship": s, "label": label, "tone": tone, "funding": funding,
                    "covered": fact.get("covered", []), "deadline": fact.get("next_deadline"),
                    "reason": ("It is " + " and ".join(reasons) + ".") if reasons else
                    "It fits the destination and level in your profile.",
                    "eligibility": s.eligibility})
    return out


# ---------------------------------------------------------------------------------------------
# E. Journey timeline
# ---------------------------------------------------------------------------------------------
def _ticked(facts, key):
    return key in facts.roadmap_done


def journey(facts):
    """Fourteen stages. Each state comes from a record, and the evidence says which one."""
    p, saved, statuses = facts.profile, facts.saved, facts.statuses
    stages = []

    def add(key, title, state, evidence, endpoint, label, **params):
        stages.append(Stage(key, title, state, evidence, url_for(endpoint, **params), label))

    pct = p.completion_percentage()
    add("profile", "Profile completion",
        COMPLETED if pct == 100 else (IN_PROGRESS if pct else NOT_STARTED),
        f"Your profile is {pct}% complete." if pct else "Your profile is empty.", "student.profile", "Open profile")

    countries = p.preferred_country_list
    add("destination", "Destination selection", COMPLETED if countries else NOT_STARTED,
        f"Preferred: {', '.join(countries)}." if countries else "No preferred country in your profile.",
        "student.profile_step", "Choose destinations", step=7)

    n_uni, n_prog = len(saved["university"]), len(saved["program"])
    add("universities", "University research",
        COMPLETED if n_uni else (IN_PROGRESS if n_prog else NOT_STARTED),
        f"{n_uni} universit{'y' if n_uni == 1 else 'ies'} saved." if n_uni else
        ("Programs saved, but no university yet." if n_prog else "No university saved yet."),
        "student.universities", "Browse universities")

    add("programs", "Program selection", COMPLETED if (n_prog or facts.apps) else NOT_STARTED,
        f"{n_prog} program{'' if n_prog == 1 else 's'} saved, {len(facts.apps)} tracked." if (n_prog or facts.apps)
        else "No program saved or tracked yet.", "student.programs", "Browse programs")

    elig = eligibility(facts)
    add("eligibility", "Eligibility review", elig["state"], elig["why"], "student.requirements",
        "Open requirement checker")

    n_sch = len(saved["scholarship"])
    has_award = bool(facts.budget and facts.budget.awards)
    add("scholarships", "Scholarship research", COMPLETED if (n_sch or has_award) else NOT_STARTED,
        f"{n_sch} scholarship{'' if n_sch == 1 else 's'} saved." if n_sch else
        ("A scholarship award is recorded in your budget." if has_award else "No scholarship saved yet."),
        "student.scholarships", "Find scholarships")

    fin = finance(facts)
    if facts.budget is None:
        add("budget", "Budget planning", NOT_STARTED, "No saved budget plan.", "student.budget", "Open budget planner")
    else:
        state = {budget_service.COVERED: COMPLETED, budget_service.GAP: ATTENTION}.get(fin["state"], IN_PROGRESS)
        add("budget", "Budget planning", state, f"Plan '{facts.budget_plan.name}': {fin['label'].lower()}.",
            "student.budget_plan", "Open budget plan", plan_id=facts.budget_plan.id)

    pre = [a for a in facts.apps if a.status in ApplicationStatus.PRE_SUBMISSION]
    sent = [a for a in facts.apps if a.status in SUBMITTED_OR_LATER]
    late = [a for a in pre if a.personal_deadline and a.personal_deadline < facts.today]
    if late:
        state, evidence = ATTENTION, f"{len(late)} target date{'' if len(late) == 1 else 's'} passed before sending."
    elif pre:
        state, evidence = IN_PROGRESS, (f"{len(pre)} application{'' if len(pre) == 1 else 's'} in preparation, "
                                        f"{len(sent)} sent.")
    elif sent:
        state, evidence = COMPLETED, f"{len(sent)} application{'' if len(sent) == 1 else 's'} sent, none in preparation."
    else:
        state, evidence = NOT_STARTED, "No application tracked yet."
    add("preparation", "Application preparation", state, evidence, "student.applications", "Open applications")

    ready = [a for a in facts.apps if a.status == ApplicationStatus.READY_TO_SUBMIT]
    add("submission", "Application submission",
        COMPLETED if sent else (IN_PROGRESS if ready else NOT_STARTED),
        f"{len(sent)} submitted." if sent else (f"{len(ready)} ready to submit." if ready else "Nothing submitted yet."),
        "student.applications", "Open applications")

    waiting = statuses & {ApplicationStatus.SUBMITTED, ApplicationStatus.UNDER_REVIEW, ApplicationStatus.INTERVIEW,
                          ApplicationStatus.DECISION_PENDING}
    if ApplicationStatus.ACCEPTED in statuses:
        state, evidence = COMPLETED, "You recorded an acceptance."
    elif waiting:
        state, evidence = IN_PROGRESS, "Waiting for a decision on at least one application."
    elif ApplicationStatus.REJECTED in statuses and not facts.open_apps:
        state, evidence = ATTENTION, "Your recorded decisions are rejections and no other application is open."
    else:
        state, evidence = NOT_STARTED, "No decision recorded yet."
    add("decision", "Admission decision", state, evidence, "student.applications", "Open applications")

    case = facts.visa_case
    if case is None:
        state, evidence = NOT_STARTED, "No visa application tracked."
    elif case.status == VisaStatus.APPROVED:
        state, evidence = COMPLETED, f"Visa for {case.country.name}: approved (as you recorded)."
    elif case.status in (VisaStatus.REJECTED, VisaStatus.MORE_DOCUMENTS):
        state, evidence = ATTENTION, f"Visa for {case.country.name}: {case.status_label.lower()}."
    elif case.status == VisaStatus.WITHDRAWN:
        state, evidence = NOT_STARTED, f"Visa for {case.country.name}: withdrawn."
    else:
        state, evidence = IN_PROGRESS, f"Visa for {case.country.name}: {case.status_label.lower()}."
    add("visa", "Visa preparation", state, evidence, "student.visa", "Open Visa Center")

    plan = facts.arrival_plan
    if plan is None:
        add("accommodation", "Accommodation preparation", NOT_STARTED, "No arrival plan yet.", "student.arrival",
            "Open Arrival Center")
        add("travel", "Travel preparation", NOT_STARTED, "No arrival plan yet.", "student.arrival",
            "Open Arrival Center")
        add("arrival", "Arrival and student life", NOT_STARTED, "No arrival plan yet.", "student.arrival",
            "Open Arrival Center")
        return stages

    key, label, _ = arrival_service.accommodation_status(plan)
    add("accommodation", "Accommodation preparation",
        COMPLETED if key == ArrivalStay.CONFIRMED else (IN_PROGRESS if key else NOT_STARTED),
        f"Accommodation: {label.lower()}.", "student.arrival_accommodation", "Open accommodation", plan_id=plan.id)

    before = [e for e in facts.arrival_entries if e.checklist == ArrivalChecklist.BEFORE]
    before_done = sum(e.is_done for e in before)
    booked = sum(f.status == ArrivalFlight.BOOKED for f in plan.flights)
    late_before = [e for e in before if e.is_late]
    if before and before_done == len(before) and booked:
        state = COMPLETED
    elif late_before:
        state = ATTENTION
    elif before_done or plan.flights:
        state = IN_PROGRESS
    else:
        state = NOT_STARTED
    add("travel", "Travel preparation", state,
        f"{before_done} of {len(before)} 'before you travel' tasks done, {booked} flight{'' if booked == 1 else 's'} "
        "booked.", "student.arrival_travel", "Open travel", plan_id=plan.id)

    after = [e for e in facts.arrival_entries if e.checklist != ArrivalChecklist.BEFORE]
    after_done = sum(e.is_done for e in after)
    days = arrival_service.days_until(plan, facts.today)
    if after and after_done == len(after):
        state = COMPLETED
    elif any(e.is_late for e in after):
        state = ATTENTION
    elif after_done or (days is not None and days <= 0):
        state = IN_PROGRESS
    else:
        state = NOT_STARTED
    add("arrival", "Arrival and student life", state,
        f"{after_done} of {len(after)} arrival and settling-in tasks done.", "student.arrival_checklist",
        "Open checklist", plan_id=plan.id)
    return stages


def current_stage(stages):
    """The first unfinished stage after the furthest one with progress: where the student is now."""
    last = max((i for i, s in enumerate(stages) if s.state != NOT_STARTED), default=-1)
    for stage in stages[:last + 1]:
        if stage.state == ATTENTION:
            return stage
    for stage in stages[max(last, 0):]:
        if stage.state != COMPLETED:
            return stage
    return None


# ---------------------------------------------------------------------------------------------
# C. My next steps
# ---------------------------------------------------------------------------------------------
_REQ_PRIORITY = {"req:profile": HIGH, "req:doc": HIGH, "req:docfix": HIGH, "req:verify": MEDIUM,
                 "req:official": MEDIUM}


def _item_step(item, facts):
    """A step for one open Deadline Center date within 30 days."""
    days = item.days_left
    if item.status == "overdue":
        priority, status = CRITICAL, f"{-days} day{'' if days == -1 else 's'} late"
    elif days <= ALERT_WEEK:
        priority, status = CRITICAL, "Due today" if days == 0 else f"Due in {days} day{'' if days == 1 else 's'}"
    elif days <= 14:
        priority, status = HIGH, f"Due in {days} days"
    else:
        priority, status = MEDIUM, f"Due in {days} days"
    name = item.target_name or (item.country.name if item.country else None)
    if item.program is not None:
        name = f"{item.program.name}, {item.program.university.name}"
    where = f" ({name})" if name else ""
    if item.category == "scholarship":
        title, module = f"Check the scholarship deadline: {item.title}{where}", "Scholarships"
        explanation = "Confirm the round and what the provider asks for, then plan your submission."
    elif item.category in ("program", "university"):
        title, module = f"Prepare for the application deadline{where}", "Applications"
        explanation = f"{item.title}. Apply through the official portal before this date."
    elif item.category == "target":
        title, module = f"Meet your target date{where}", "Applications"
        explanation = "The date you set yourself for sending this application. " + {
            ApplicationStatus.READY_TO_SUBMIT: "It is marked ready: submit on the official portal, then update it.",
            ApplicationStatus.DOCUMENTS_PENDING: "Its documents are still pending.",
        }.get(item.record.status, "Prepare it, or move the date if your plan changed.")
    elif item.source == "task":
        title, module = f"Finish: {item.title}", "Tasks"
        explanation = "A dated task on your list."
    elif item.is_visa:
        title, module = f"Visa: {item.title}", "Visa Center"
        explanation = "A date from your visa application."
    elif item.is_arrival:
        title, module = f"Arrival: {item.title}", "Arrival"
        explanation = "A date from your arrival plan."
    else:
        title, module = item.title, "Deadline Center"
        explanation = item.category_label
    nature = "an official, verified date" if item.is_official else (
        "a recommended date" if item.nature == "recommended" else "a date you recorded")
    return Step(key=f"date:{item.key}", title=title[:160], explanation=explanation, priority=priority,
                reason=f"{item.category_label} on {item.date:%d %b %Y}, {nature}, in the Deadline Center.",
                url=item.url, link_label="Open in Deadline Center", module=module, status=status, deadline=item.date)


def next_steps(facts):
    """Every recommended step, deduplicated by key and ordered by priority, then date."""
    steps = OrderedDict()
    order = [0]

    def add(step):
        if step.key in facts.done_tasks or step.key in steps:
            return
        order[0] += 1
        step.order = order[0]
        steps[step.key] = step

    p = facts.profile

    # 1. Dates: the most urgent first. Real records, so they are shown even for a new student.
    for item in facts.open_items:
        if item.days_left <= ALERT_MONTH:
            add(_item_step(item, facts))

    # 2. The profile. Without preferences nothing else can be personalised.
    prefs = missing_fields(p, PREFERENCE_FIELDS[:3])
    if prefs:
        add(Step("profile:preferences", "Complete your study preferences",
                 "Add " + ", ".join(label.lower() for label, _ in prefs) + " so Globify can suggest programs, "
                 "scholarships and next steps for you.",
                 "Your profile does not say where or what you want to study.",
                 HIGH if facts.is_new or len(prefs) == 3 else MEDIUM,
                 url_for("student.profile_step", step=prefs[0][1]), "Add preferences", "Profile", "Missing"))
    academic = missing_fields(p, ACADEMIC_FIELDS)
    if academic:
        add(Step("profile:academic", "Complete your academic information",
                 "Add " + ", ".join(label.lower() for label, _ in academic) + ".",
                 "Requirements and scholarship criteria are compared with this information.",
                 HIGH if not facts.is_new and len(academic) >= 3 else MEDIUM,
                 url_for("student.profile_step", step=academic[0][1]), "Complete profile", "Profile", "Missing"))
    if facts.is_new:
        if not prefs:
            add(Step("explore:finder", "Find programs that match your preferences",
                     "Use the Study Abroad Finder and save the programs you like.",
                     "Your preferences are set but nothing is saved yet.", MEDIUM, url_for("finder.index"),
                     "Open the Finder", "Finder", "Not started"))
        return sorted(steps.values(), key=lambda s: s.rank)

    # 3. Requirements: missing information, missing documents, things to check on the official page.
    actions = [a for a in facts.report.actions if a.task is None or not a.task.is_done]
    official = [a for a in actions if a.key.startswith("req:official:")]
    if len(official) > 2:            # one step for "check the official pages", not one per saved item
        actions = [a for a in actions if not a.key.startswith("req:official:")]
        names = [a.needed_for[0] for a in official if a.needed_for]
        add(Step("req:official:all", f"Check the official pages of {len(official)} saved or tracked items",
                 "Globify cannot compare some of their requirements. The official pages are the authoritative source.",
                 "Including " + ", ".join(names[:3]) + (f" and {len(names) - 3} more." if len(names) > 3 else "."),
                 MEDIUM, url_for("student.requirements"), "Open requirement checker", "Requirements", "To do"))
    for action in actions:
        group = ":".join(action.key.split(":")[:2])
        priority = _REQ_PRIORITY.get(group, MEDIUM)
        targets = action.needed_for[:2]
        reason = ("Listed for " + ", ".join(targets) + (" and others" if len(action.needed_for) > 2 else "") + "."
                  if targets else "From the requirement checker.")
        module = "Documents" if group in ("req:doc", "req:docfix") else (
            "Profile" if group == "req:profile" else "Requirements")
        status = {"req:doc": "Not uploaded", "req:docfix": "Changes requested"}.get(group, "To do")
        if action.task is not None:
            status = action.task.status_label
        add(Step(action.key, action.title, action.detail, reason, priority, action.url,
                 "Open official page" if action.external else "Open", module, status))

    # Documents an adviser asked to change, even when no listed requirement names them.
    for doc in facts.rejected_docs:
        add(Step(f"req:docfix:{doc.category}", f"Update your {doc.category_label.lower()} (changes requested)",
                 doc.review_note or "Your adviser asked for changes to this document.",
                 f"'{doc.title}' was reviewed and needs changes.", HIGH,
                 url_for("student.documents", _anchor=f"cat-{doc.category}"), "Open documents", "Documents",
                 "Changes requested"))

    # 4. Applications.
    for app in facts.open_apps:
        if f"date:target-{app.id}" in steps:          # already listed, with its date and what to do
            continue
        name = f"{app.program.name} ({app.program.university.name})"
        if app.status == ApplicationStatus.READY_TO_SUBMIT:
            add(Step(f"app:submit:{app.id}", f"Submit your application: {name}",
                     "Submit on the university's official portal, then update the status here.",
                     "You marked this application as ready to submit.",
                     HIGH, url_for("student.application_detail", application_id=app.id), "Open application",
                     "Applications", "Ready to apply", app.personal_deadline if app.deadline_active else None))
        elif app.status == ApplicationStatus.DOCUMENTS_PENDING:
            add(Step(f"app:docs:{app.id}", f"Finish the documents for {name}",
                     "Upload what is missing and link it to this application.",
                     "The application's status is 'Documents pending'.", HIGH,
                     url_for("student.documents"), "Open documents", "Documents", "In progress",
                     app.personal_deadline if app.deadline_active else None))
        elif app.status == ApplicationStatus.INTERVIEW:
            add(Step(f"app:interview:{app.id}", f"Prepare for your interview: {name}",
                     "Review the program and your statement, and confirm the interview details.",
                     "The application's status is 'Interview'.", HIGH,
                     url_for("student.application_detail", application_id=app.id), "Open application",
                     "Applications", "Interview"))
    if facts.saved["program"] and not facts.apps:
        add(Step("app:start", "Start tracking an application",
                 "Choose a saved program you will apply to and track its status and target date.",
                 f"You have {len(facts.saved['program'])} saved program{'' if len(facts.saved['program']) == 1 else 's'} "
                 "but no tracked application.", MEDIUM, url_for("student.applications", _anchor="add-application"),
                 "Track an application", "Applications", "Not started"))
    if facts.has_preferences and not facts.saved["program"] and not facts.apps:
        add(Step("explore:programs", "Shortlist programs that match your preferences",
                 "Save the programs you are interested in to compare them and check their requirements.",
                 "No program is saved yet.", MEDIUM, url_for("student.programs", mine=1), "Browse programs",
                 "Programs", "Not started"))

    # 5. Scholarships.
    if facts.has_preferences and not facts.saved["scholarship"]:
        found = scholarship_hub.potential_matches(p, limit=1)
        if found:
            add(Step("scholarship:research", "Research scholarships for your plans",
                     "Open the scholarships listed for your destination and level and save the ones to follow.",
                     "Scholarships are listed for the destination and level in your profile, and none is saved.",
                     MEDIUM, url_for("student.scholarships", mine=1), "Find scholarships", "Scholarships",
                     "Not started"))

    # 6. Budget and financial documents.
    accepted = [a for a in facts.apps if a.status == ApplicationStatus.ACCEPTED]
    if facts.budget is None:
        if p.preferred_country_list or facts.apps:
            add(Step("budget:create", "Plan your study-abroad budget",
                     "Save a plan with your destination, costs and available budget.",
                     "There is no saved budget plan, so financial readiness cannot be calculated.",
                     HIGH if accepted else MEDIUM, url_for("main.cost_calculator"), "Open the planner", "Budget",
                     "Not started"))
    else:
        fin = finance(facts)
        plan_url = url_for("student.budget_plan", plan_id=facts.budget_plan.id)
        if fin["state"] == budget_service.GAP:
            add(Step("budget:gap", "Close your funding gap",
                     "Look for scholarships, adjust the plan or record funding you have confirmed.",
                     f"Your plan '{facts.budget_plan.name}' shows a gap between your budget and the known costs.",
                     HIGH, plan_url, "Open budget plan", "Budget", "Needs attention"))
        elif fin["state"] == budget_service.UNKNOWN:
            add(Step("budget:update", "Update your study-abroad budget",
                     fin.get("reason") or "Add the missing costs or your available budget.",
                     f"Your plan '{facts.budget_plan.name}' does not have enough information yet.",
                     MEDIUM, url_for("student.budget_edit", plan_id=facts.budget_plan.id), "Edit plan", "Budget",
                     "In progress"))
    needs_money_proof = accepted or (facts.visa_case is not None and facts.visa_case.is_open)
    if needs_money_proof and "financial" not in facts.doc_categories:
        add(Step("req:doc:financial", "Prepare your financial documents",
                 "Gather bank statements, sponsor letters or scholarship letters and upload them.",
                 "Visa applications and enrolment usually ask for proof of funds, and none is uploaded.",
                 HIGH, url_for("student.documents", category="financial", _anchor="upload-title"),
                 "Upload documents", "Documents", "Not uploaded"))

    # 7. Visa.
    case = facts.visa_case
    countries_with_case = {c.country_id for c in facts.visa_cases}
    for app in accepted:
        country = app.program.university.country
        if country.id not in countries_with_case:
            countries_with_case.add(country.id)
            add(Step(f"visa:start:{country.id}", f"Start your visa preparation for {country.name}",
                     "Check the recorded requirements for your nationality and start your document checklist.",
                     f"You recorded an acceptance for {app.program.name}.", HIGH, url_for("student.visa"),
                     "Open Visa Center", "Visa Center", "Not started"))
    if case is not None and case.is_open:
        pending = [e for e in facts.visa_entries if e.is_missing]
        if pending:
            due = case.documents_due or case.target_date
            add(Step(f"visa:documents:{case.id}", f"Complete your visa document checklist ({case.country.name})",
                     f"{len(pending)} document{'' if len(pending) == 1 else 's'} still to prepare, such as "
                     f"{pending[0].title}.", "From your visa application's document checklist.",
                     HIGH if due and (due - facts.today).days <= ALERT_MONTH else MEDIUM,
                     url_for("student.visa_documents", case_id=case.id), "Open checklist", "Visa Center",
                     "In progress", due))
        if facts.visa_guide is not None and not facts.visa_guide.is_ready and facts.visa_guide.state != "not_needed":
            add(Step(f"visa:requirements:{case.id}", f"Review the visa requirements for {case.country.name}",
                     "Globify has no complete, current record for your selection. Check the official guidance.",
                     "Your visa application's requirements are not fully recorded.", MEDIUM,
                     url_for("student.visa_case", case_id=case.id), "Open visa application", "Visa Center", "To do"))
    elif case is None and not accepted and any(a.status in SUBMITTED_OR_LATER for a in facts.apps):
        country = next(a.program.university.country.name for a in facts.apps if a.status in SUBMITTED_OR_LATER)
        add(Step("visa:review", "Review visa requirements early",
                 f"See what a student visa for {country} asks for, so you can prepare documents in time.",
                 "You have sent at least one application.", LOW, url_for("student.visa_requirements"),
                 "Open visa requirements", "Visa Center", "Not started"))

    # 8. Arrival.
    plan = facts.arrival_plan
    if plan is None:
        for country, university, why in facts.arrival_suggestions[:1]:
            add(Step(f"arrival:start:{country.id}", f"Start your arrival plan for {country.name}",
                     "Prepare accommodation, travel and your first 30 days.", f"{why}.", MEDIUM,
                     url_for("student.arrival"), "Plan your arrival", "Arrival", "Not started"))
    else:
        days = arrival_service.days_until(plan, facts.today)
        key, label, _ = arrival_service.accommodation_status(plan)
        if key != ArrivalStay.CONFIRMED:
            soon = days is not None and days <= 60
            add(Step(f"arrival:accommodation:{plan.id}", "Review your accommodation options",
                     "Compare your options and confirm a place to stay.",
                     f"Accommodation: {label.lower()}" + (f", and you arrive in {days} days." if soon and days >= 0
                                                          else "."),
                     HIGH if soon else MEDIUM, url_for("student.arrival_accommodation", plan_id=plan.id),
                     "Open accommodation", "Arrival", label))
        late = [e for e in facts.arrival_entries if e.is_late]
        if late:
            add(Step(f"arrival:late:{plan.id}", "Catch up on arrival tasks",
                     f"{len(late)} task{'' if len(late) == 1 else 's'} past the suggested date, such as "
                     f"{late[0].title}.", "From your arrival checklist.", HIGH,
                     url_for("student.arrival_checklist", plan_id=plan.id), "Open checklist", "Arrival",
                     "Behind schedule", late[0].due))
        progress = arrival_service.progress(facts.arrival_entries)
        if progress.left and not late:
            add(Step(f"arrival:prepare:{plan.id}", "Complete your arrival preparation",
                     f"{progress.left} of {progress.total} tasks still open.", "From your arrival checklist.",
                     MEDIUM if days is not None and days <= 60 else LOW,
                     url_for("student.arrival_checklist", plan_id=plan.id), "Open checklist", "Arrival",
                     "In progress"))
    return sorted(steps.values(), key=lambda s: s.rank)


# ---------------------------------------------------------------------------------------------
# O. Progress analytics
# ---------------------------------------------------------------------------------------------
def analytics(facts, stages, visa_info, arrival_info):
    p = facts.profile
    fields = [f for _, _, group in p.PROFILE_SECTIONS for f in group]
    filled = sum(p._filled(getattr(p, f)) for f in fields)
    have = sum(1 for _, _, uploaded, _ in facts.coverage if uploaded)
    verified = sum(1 for _, _, _, ok in facts.coverage if ok)
    apps = [a for a in facts.apps if a.status != ApplicationStatus.WITHDRAWN]
    sent = [a for a in apps if a.status in SUBMITTED_OR_LATER]
    metrics = [
        Metric("journey", "Overall journey", sum(s.state == COMPLETED for s in stages), len(stages),
               "Journey stages completed, out of 14. A stage counts only when your records show it is done; it is "
               "not an average of the other figures.", url_for("student.journey")),
        Metric("profile", "Profile completion", filled, len(fields),
               "Profile fields filled in, out of the fields the profile wizard asks for.", url_for("student.profile")),
        Metric("applications", "Application preparation", len(sent), len(apps),
               "Tracked applications sent (submitted or later), out of all tracked applications except withdrawn "
               "ones.", url_for("student.applications"), "No application tracked yet."),
        Metric("documents", "Document preparation", have, len(facts.coverage),
               f"Core document types with at least one upload ({verified} verified by an adviser), out of "
               f"{len(facts.coverage)} core types.", url_for("student.documents")),
        Metric("visa", "Visa preparation", visa_info["progress"].done, visa_info["progress"].total,
               "Required documents on your visa checklist marked as prepared, out of the required documents "
               "listed.", url_for("student.visa"), "No visa checklist yet."),
        Metric("arrival", "Arrival preparation",
               arrival_info["progress"].done if arrival_info["progress"] else 0,
               arrival_info["progress"].total if arrival_info["progress"] else 0,
               "Arrival tasks you ticked, out of the tasks on your arrival checklist (hidden ones not counted).",
               url_for("student.arrival"), "No arrival plan yet."),
    ]
    return metrics


# ---------------------------------------------------------------------------------------------
# M. Notifications and N. saved items
# ---------------------------------------------------------------------------------------------
def notifications(student, limit=6):
    """The existing in-app notifications. Reminders are sent only by services/reminders.py, which already
    respects the student's reminder settings and never sends the same reminder twice."""
    return {"items": recent(student.id, limit), "unread": unread_count(student.id),
            "reminder_days": student.student_profile.reminder_days if student.student_profile else None}


def saved_items(facts, limit=5):
    """The student's shortlist, by kind, linking to the original records."""
    out = []
    for kind, label in (("university", "Universities"), ("program", "Programs"), ("scholarship", "Scholarships")):
        rows = facts.saved[kind]
        out.append({"kind": kind, "label": label, "count": len(rows), "rows": rows[:limit],
                    "url": url_for("student.shortlist", tab=kind)})
    return out


def preparation_path(facts):
    """The visa and arrival steps for one destination: the student's current visa application and the arrival plan
    for the same country. Without a visa application it follows the arrival plan alone."""
    case, plan = facts.visa_case, facts.arrival_plan
    if case is not None and (match := preparation.matching_plan(facts.arrival_plans, case)) is not plan:
        return preparation.path(case, match, facts.visa_entries, None, facts.today)
    return preparation.path(case, plan, facts.visa_entries, facts.arrival_entries if plan else None, facts.today)


# ---------------------------------------------------------------------------------------------
# The whole page
# ---------------------------------------------------------------------------------------------
@dataclass
class Center:
    facts: Facts
    welcome: dict
    cards: list
    steps: list
    alerts: dict
    stages: list
    tracker: list
    finance: dict
    eligibility: dict
    visa: dict
    arrival: dict
    scholarships: list
    programs: dict
    saved: list
    notifications: dict
    metrics: list
    pipeline: list
    path: list
    activity: list

    @property
    def top_steps(self):
        return self.steps[:MAX_STEPS_ON_DASHBOARD]

    @property
    def step_counts(self):
        counts = OrderedDict((key, 0) for key in PRIORITIES)
        for step in self.steps:
            counts[step.priority] += 1
        return counts


def build(student, profile):
    facts = gather(student, profile)
    stages = journey(facts)
    alert = alerts(facts)
    visa_info, arrival_info = visa(facts), arrival(facts)
    return Center(
        facts=facts, welcome=welcome(facts, stages), cards=overview(facts, alert, visa_info, arrival_info),
        steps=next_steps(facts), alerts=alert, stages=stages, tracker=tracker(facts), finance=finance(facts),
        eligibility=eligibility(facts), visa=visa_info, arrival=arrival_info, scholarships=scholarships(facts),
        programs=programs(facts), saved=saved_items(facts), notifications=notifications(student),
        metrics=analytics(facts, stages, visa_info, arrival_info), pipeline=app_service.pipeline(facts.apps),
        path=preparation_path(facts), activity=activity_service.recent(student),
    )


__all__ = ["build", "gather", "next_steps", "journey", "current_stage", "finance", "eligibility", "visa", "arrival",
           "alerts", "tracker", "analytics", "programs", "scholarships", "saved_items", "notifications",
           "PRIORITIES", "STAGE_STATES", "TRACKER_STATUS", "INSUFFICIENT_FINANCE", "Step", "Stage", "Metric"]
