"""Deadline Center: one view of every date that matters to a student.

Sources (nothing is stored twice):
* Official dates: ProgramDeadline, UniversityDeadline and ScholarshipDeadline, only when verified and active.
* The student's application target dates (Application.personal_deadline).
* The student's dated tasks: personal reminders, tasks from an expert, and recommended steps added from a timeline.
* The dates in the student's visa applications, and the expiry dates in their visa document checklists.
* The arrival date of the student's arrival plans, and the arrival tasks they gave a date of their own. The dates
  Globify suggests for arrival tasks stay in the plan, so they never flood the reminders.

Every date becomes an `Item` that says whether it is official, recommended or the student's own.

Status rules
  completed  a finished task; a target date whose application was sent; an official application deadline whose
             application (or scholarship application, from the student's own records) was sent
  overdue    an unfinished task or target date in the past; a program or university application deadline that
             passed while the student was tracking an unsent application, if no later round is recorded
  passed     any other official date in the past
  today / soon (within 14 days) / upcoming
"Today" is the day in the deadline's own time zone when one is recorded, else the app's reminder time zone.
"""
from calendar import Calendar
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from zoneinfo import ZoneInfo, available_timezones

from flask import url_for
from sqlalchemy.orm import joinedload, selectinload

from app.extensions import db
from app.models import (Application, ApplicationStatus, ArrivalPlan, ArrivalTask, Program, ProgramDeadline, Scholarship, ScholarshipAward,
                        ScholarshipDeadline, ShortlistItem, Task, University, UniversityDeadline, VisaCase,
                        VisaCaseDocument, VisaStatus)
from app.models.deadline import DeadlineStatus
from app.services.applications import SUBMITTED_OR_LATER

APPROACHING_DAYS = 14
MODELS = {"program": ProgramDeadline, "university": UniversityDeadline, "scholarship": ScholarshipDeadline}

STATUSES = {"overdue": "Overdue", "today": "Due today", "soon": "Approaching", "upcoming": "Upcoming",
            "completed": "Completed", "passed": "Passed"}
STATUS_TONES = {"overdue": "danger", "today": "warning", "soon": "warning", "upcoming": "info",
                "completed": "success", "passed": "neutral"}
OPEN = ("overdue", "today", "soon", "upcoming")
# key -> (label, icon). The key is also the CSS class suffix, so colour is never the only cue.
CATEGORIES = {"university": ("University deadline", "university"), "program": ("Program deadline", "book"),
              "scholarship": ("Scholarship deadline", "award"), "intake": ("Intake date", "graduation"),
              "document": ("Documents", "file"), "visa": ("Visa preparation", "shield"), "arrival": ("Arrival and student life", "compass"),
              "target": ("Application target date", "clipboard"), "personal": ("Personal reminder", "bell")}
# Dates stored in a visa application: source -> (column, title, category). Expiry dates use "visa_expiry".
VISA_DATES = {"visa_submit": ("target_date", "Target visa submission date", "visa"),
              "visa_papers": ("documents_due", "Visa documents due", "document"),
              "visa_appointment": ("appointment_date", "Visa appointment", "visa"),
              "visa_arrival": ("arrival_deadline", "University arrival deadline", "intake")}
VISA_SOURCES = (*VISA_DATES, "visa_expiry")
ARRIVAL_SOURCES = ("arrival_date", "arrival_task")
# Areas of the overview: every category belongs to exactly one. key -> (label, icon, categories)
AREAS = {"applications": ("Applications", "clipboard", ("program", "university", "target", "intake")),
         "scholarships": ("Scholarships", "award", ("scholarship",)),
         "documents": ("Documents", "folder", ("document",)),
         "visa": ("Visa", "stamp", ("visa",)),
         "arrival": ("Arrival", "luggage", ("arrival",)),
         "personal": ("Personal reminders", "bell", ("personal",))}
FILTERS = ("country", "university", "program", "scholarship", "intake", "type", "status")


@lru_cache(maxsize=1)
def time_zones():
    """Region/City names, for menus and validation."""
    return tuple(["UTC"] + sorted(z for z in available_timezones()
                                  if "/" in z and not z.startswith(("Etc/", "posix/", "right/", "SystemV/"))))


def local_today():
    from app.services.reminders import local_today as today
    return today()


def today_for(zone_name=None):
    try:
        return datetime.now(ZoneInfo(zone_name)).date() if zone_name else local_today()
    except (KeyError, ValueError, OSError):
        return local_today()


@dataclass
class Item:
    source: str                   # program, university, scholarship, target, task or one of VISA_SOURCES and ARRIVAL_SOURCES
    id: int
    title: str
    category: str
    date: date
    nature: str                   # official, recommended or personal
    status: str = "upcoming"
    days_left: int = 0
    record: object = None
    program: object = None
    university: object = None
    scholarship: object = None
    country: object = None
    intake: str = None
    timezone: str = None
    since: date = None            # when the student started following it (for reminders)
    reminder_days: str = None     # the item's own intervals, if set
    warnings: list = field(default_factory=list)

    @property
    def key(self):
        return f"{self.source}-{self.id}"

    @property
    def is_official(self):
        return self.nature == "official"

    @property
    def is_visa(self):
        return self.source in VISA_SOURCES

    @property
    def visa_case(self):
        return (self.record.case if self.source == "visa_expiry" else self.record) if self.is_visa else None

    @property
    def is_arrival(self):
        return self.source in ARRIVAL_SOURCES

    @property
    def arrival_plan(self):
        return (self.record.plan if self.source == "arrival_task" else self.record) if self.is_arrival else None

    @property
    def category_label(self):
        return CATEGORIES[self.category][0]

    @property
    def icon(self):
        return CATEGORIES[self.category][1]

    @property
    def status_label(self):
        return STATUSES[self.status]

    @property
    def tone(self):
        return STATUS_TONES[self.status]

    @property
    def nature_label(self):
        return {"official": "Official deadline", "recommended": "Recommended date",
                "personal": "Your own date"}[self.nature]

    @property
    def target_name(self):
        target = self.program or self.scholarship or self.university
        return target.name if target else None

    @property
    def context(self):
        parts = [self.target_name]
        if self.program:
            parts.append(self.program.university.name)
        if self.country:
            parts.append(self.country.name)
        if self.intake:
            parts.append(self.intake)
        return " · ".join(p for p in parts if p)

    @property
    def when(self):
        if self.status == "completed":
            return "Done"
        n = abs(self.days_left)
        if n == 0:
            return "Today"
        if self.days_left < 0:
            return f"{n} day{'' if n == 1 else 's'} ago"
        return "Tomorrow" if n == 1 else f"In {n} days"

    @property
    def url(self):
        return url_for("student.deadline_item", source=self.source, item_id=self.id)


def _status(days_left, done=False, late="overdue"):
    if done:
        return "completed"
    if days_left < 0:
        return late
    if days_left == 0:
        return "today"
    return "soon" if days_left <= APPROACHING_DAYS else "upcoming"


def _local_day(moment):
    """A stored UTC timestamp as a date in the zone that defines "today"."""
    from app.services.reminders import reminder_zone
    return moment.replace(tzinfo=timezone.utc).astimezone(reminder_zone()).date() if moment else None


# ---------------------------------------------------------------------------------------------
# Building items
# ---------------------------------------------------------------------------------------------
def official_item(source, record, today=None):
    program = record.program if source == "program" else None
    scholarship = record.scholarship if source == "scholarship" else None
    if source == "scholarship":
        university = scholarship.university
        country = scholarship.country or (university.country if university else None)
    else:
        university = program.university if program else record.university
        country = university.country
    left = (record.deadline - (today or today_for(record.timezone))).days
    return Item(source=source, id=record.id, title=record.heading, date=record.deadline, nature="official",
                category=source if record.kind == "application" else record.kind, status=_status(left, late="passed"),
                days_left=left, record=record, program=program, university=university, scholarship=scholarship,
                country=country, intake=record.intake, timezone=record.timezone)


def task_item(task, today=None):
    left = (task.due_date - (today or local_today())).days
    app_program = task.application.program if task.application else None
    program = task.program or app_program
    university = task.university or (program.university if program else None)
    scholarship = task.scholarship
    country = university.country if university else (scholarship.country if scholarship else None)
    return Item(source="task", id=task.id, title=task.title, date=task.due_date, record=task, days_left=left,
                category=task.category or "personal", nature="recommended" if task.anchor_date else "personal",
                status=_status(left, task.is_done), program=program, university=university, scholarship=scholarship,
                country=country, since=_local_day(task.created_at), reminder_days=task.reminder_days)


def target_item(app, today=None):
    left = (app.personal_deadline - (today or local_today())).days
    return Item(source="target", id=app.id, title="Your application target date", category="target", record=app,
                date=app.personal_deadline, nature="personal", days_left=left,
                status=_status(left, app.status not in ApplicationStatus.PRE_SUBMISSION),
                program=app.program, university=app.program.university, country=app.program.university.country,
                since=_local_day(app.created_at))


def _visa_item(case, source, record, day, title, category, today, done=False, late="passed"):
    left = (day - (today or local_today())).days
    return Item(source=source, id=record.id, title=title, date=day, category=category, nature="personal", record=record,
                days_left=left, status=_status(left, done, late), country=case.country,
                since=_local_day(record.created_at))


def _expiry_title(row):
    return {"passport": "Passport expiry", "insurance": "Insurance expiry"}.get(row.document_type, f"Expiry: {row.title}")


def visa_items(student, today=None):
    """Dates of the student's visa applications. Rejected and withdrawn applications have none."""
    cases = VisaCase.query.filter(VisaCase.student_id == student.id, VisaCase.status.notin_(
        (VisaStatus.REJECTED, VisaStatus.WITHDRAWN))).options(joinedload(VisaCase.country),
                                                              joinedload(VisaCase.documents)).order_by(VisaCase.id).all()
    items, passports = [], set()
    for case in cases:
        sent = case.status in VisaStatus.SENT
        rules = {"visa_submit": (sent, "overdue"),
                 "visa_papers": (sent and case.status != VisaStatus.MORE_DOCUMENTS, "overdue"),
                 "visa_appointment": (case.status not in VisaStatus.BEFORE_APPOINTMENT, "passed"),
                 "visa_arrival": (False, "passed")}
        for source, (column, title, category) in VISA_DATES.items():
            day = getattr(case, column)
            if day:
                done, late = rules[source]
                if source == "visa_appointment" and day > (today or local_today()):
                    done = False           # still ahead, e.g. biometrics after sending the form online
                items.append(_visa_item(case, source, case, day, title, category, today, done, late))
        for row in case.documents:
            if row.expires_on is None:
                continue
            if row.document_type == "passport":      # one passport in two applications is one reminder
                if row.expires_on in passports:
                    continue
                passports.add(row.expires_on)
            items.append(_visa_item(case, "visa_expiry", row, row.expires_on, _expiry_title(row), "document", today,
                                    late="overdue"))
    return items


def arrival_items(student, today=None):
    """The arrival date of each plan, and the open or finished tasks the student gave a date."""
    plans = ArrivalPlan.query.filter_by(student_id=student.id).options(
        joinedload(ArrivalPlan.country), joinedload(ArrivalPlan.university),
        selectinload(ArrivalPlan.flights)).order_by(ArrivalPlan.id).all()
    tasks = ArrivalTask.query.join(ArrivalPlan).filter(
        ArrivalPlan.student_id == student.id, ArrivalTask.due_date.isnot(None), ArrivalTask.is_hidden.is_(False))

    def item(source, record, plan, day, title, done, late):
        left = (day - (today or local_today())).days
        return Item(source=source, id=record.id, title=title, date=day, category="arrival", nature="personal",
                    record=record, days_left=left, status=_status(left, done, late), country=plan.country,
                    university=plan.university, since=_local_day(record.created_at))

    return ([item("arrival_date", p, p, p.expected_on, f"Arrival in {p.city or p.country.name_in_sentence}", False,
                  "passed") for p in plans if p.expected_on]
            + [item("arrival_task", t, t.plan, t.due_date, t.title, t.is_done, "overdue") for t in tasks])


def _official_query(source):
    model = MODELS[source]
    if source == "program":
        loads = [joinedload(model.program).joinedload(Program.university).joinedload(University.country)]
    elif source == "university":
        loads = [joinedload(model.university).joinedload(University.country)]
    else:
        loads = [joinedload(model.scholarship).joinedload(Scholarship.country),
                 joinedload(model.scholarship).joinedload(Scholarship.university).joinedload(University.country)]
    return model.query.options(*loads)


@dataclass
class Following:
    """What a student follows: {id: day they started} per type, plus their applications and tasks."""
    program: dict
    university: dict
    scholarship: dict
    apps: list
    applied_scholarships: set
    programs: dict


def following(student):
    found = {"program": {}, "university": {}, "scholarship": {}}

    def follow(kind, target_id, day):
        found[kind][target_id] = min(day, found[kind].get(target_id, day))

    for row in ShortlistItem.query.filter_by(student_id=student.id):
        follow(row.item_type, row.program_id or row.university_id or row.scholarship_id, _local_day(row.created_at))
    apps = [a for a in Application.query.filter_by(student_id=student.id).options(
        joinedload(Application.program).joinedload(Program.university).joinedload(University.country))
        if a.status != ApplicationStatus.WITHDRAWN]
    for app in apps:
        follow("program", app.program_id, _local_day(app.created_at))
    programs = {p.id: p for p in Program.query.filter(Program.id.in_(list(found["program"]))).options(
        joinedload(Program.university).joinedload(University.country))} if found["program"] else {}
    for program in programs.values():          # university-wide dates also apply to the saved programs there
        follow("university", program.university_id, found["program"][program.id])
    applied = {sid for (sid,) in db.session.query(ScholarshipAward.scholarship_id).filter(
        ScholarshipAward.student_id == student.id, ScholarshipAward.scholarship_id.isnot(None))}
    return Following(**found, apps=apps, applied_scholarships=applied, programs=programs)


def _records(source, ids, *conditions):
    if not ids:
        return []
    column = getattr(MODELS[source], f"{source}_id")
    return _official_query(source).filter(column.in_(list(ids)), *conditions).all()


def _apply_progress(items, follow):
    """Completed / overdue for official application deadlines, from the student's own records."""
    latest = {}
    for item in items:
        if item.record.kind == "application":
            group = (item.source, getattr(item.record, f"{item.source}_id"))
            latest[group] = max(latest.get(group, item.date), item.date)
    for item in items:
        if item.record.kind != "application":
            continue
        target_id = getattr(item.record, f"{item.source}_id")
        if item.source == "scholarship":
            if target_id in follow.applied_scholarships:
                item.status = "completed"
            continue
        apps = [a for a in follow.apps if (a.program_id if item.source == "program" else a.program.university_id)
                == target_id]
        unsent = [a for a in apps if a.status in ApplicationStatus.PRE_SUBMISSION]
        if apps and not unsent:
            item.status = "completed"
        elif item.status == "passed" and item.date == latest[(item.source, target_id)] \
                and any(_local_day(a.created_at) <= item.date for a in unsent):
            item.status = "overdue"


def student_items(student, today=None, follow=None):
    """Every date for one student, soonest first. A fixed number of queries."""
    follow = follow or following(student)
    official = []
    for source, model in MODELS.items():
        since = getattr(follow, source)
        for record in _records(source, since, model.published()):
            item = official_item(source, record, today)
            item.since = since[getattr(record, f"{source}_id")]
            official.append(item)
    _apply_progress(official, follow)
    tasks = Task.query.filter(Task.student_id == student.id, Task.due_date.isnot(None)).options(
        joinedload(Task.application).joinedload(Application.program).joinedload(Program.university)
        .joinedload(University.country),
        joinedload(Task.program).joinedload(Program.university).joinedload(University.country),
        joinedload(Task.university).joinedload(University.country),
        joinedload(Task.scholarship).joinedload(Scholarship.country))
    items = (official + [task_item(t, today) for t in tasks]
             + [target_item(a, today) for a in follow.apps if a.personal_deadline] + visa_items(student, today)
             + arrival_items(student, today))
    return sort_items(items)


def all_official_items(today=None):
    """Every published official date from today on, for browsing beyond the student's own list."""
    floor = (today or local_today()) - timedelta(days=1)      # a zone behind ours may still be on yesterday
    items = [official_item(source, record, today) for source, model in MODELS.items()
             for record in _official_query(source).filter(model.published(), model.deadline >= floor)]
    return sort_items([i for i in items if i.days_left >= 0])


def sort_items(items):
    return sorted(items, key=lambda i: (i.date, i.title.lower(), i.key))


def find_item(student, source, item_id, today=None):
    """One date for its detail page, or None. Tasks and target dates only if they are the student's own.
    An official date that was verified but is now outdated or inactive is still returned (the page says so),
    because an earlier reminder may link to it. One that was never verified is not."""
    if source == "task":
        task = Task.query.filter_by(id=item_id, student_id=student.id).first()
        return task_item(task, today) if task and task.due_date else None
    if source == "target":
        app = Application.query.filter_by(id=item_id, student_id=student.id).first()
        return target_item(app, today) if app and app.personal_deadline else None
    if source in VISA_SOURCES:
        return next((i for i in visa_items(student, today) if i.source == source and i.id == item_id), None)
    if source in ARRIVAL_SOURCES:
        return next((i for i in arrival_items(student, today) if i.source == source and i.id == item_id), None)
    if source not in MODELS:
        return None
    for item in student_items(student, today):
        if item.source == source and item.id == item_id:
            return item
    record = db.session.get(MODELS[source], item_id)
    return official_item(source, record, today) if record is not None and record.is_verified else None


def unrecorded(student, items, follow=None, today=None):
    """(targets with no upcoming verified application deadline, outdated records for followed targets)."""
    follow = follow or following(student)
    covered = {(i.source, getattr(i.record, f"{i.source}_id")) for i in items
               if i.is_official and i.record.kind == "application" and i.status in ("today", "soon", "upcoming",
                                                                                    "completed")}
    sent = {a.program_id for a in follow.apps if a.status in SUBMITTED_OR_LATER}
    missing = [("program", p) for p in follow.programs.values()
               if p.id not in sent and ("program", p.id) not in covered
               and ("university", p.university_id) not in covered]
    ids = [sid for sid in follow.scholarship if ("scholarship", sid) not in covered
           and sid not in follow.applied_scholarships]
    if ids:
        missing += [("scholarship", s) for s in Scholarship.query.filter(Scholarship.id.in_(ids)).options(
            joinedload(Scholarship.country))]
    outdated = []
    for source, model in MODELS.items():
        outdated += [(source, r) for r in _records(source, getattr(follow, source), model.is_demo.is_(False),
                                                   model.record_status == DeadlineStatus.OUTDATED,
                                                   model.deadline >= (today or local_today()))]
    return sorted(missing, key=lambda pair: pair[1].name.lower()), outdated


# ---------------------------------------------------------------------------------------------
# Filters
# ---------------------------------------------------------------------------------------------
def options(items):
    """Menus built from the dates themselves, so no choice leads to an empty list."""
    def named(attr):
        return sorted({(getattr(i, attr).id, getattr(i, attr).name) for i in items if getattr(i, attr)},
                      key=lambda pair: pair[1].lower())
    used = {i.category for i in items}
    statuses = {i.status for i in items}
    return {"country": named("country"), "university": named("university"), "program": named("program"),
            "scholarship": named("scholarship"),
            "intake": [(x, x) for x in sorted({i.intake for i in items if i.intake})],
            "type": [(k, label) for k, (label, _) in CATEGORIES.items() if k in used],
            "status": [(k, label) for k, label in STATUSES.items() if k in statuses]}


def read_filters(args, choices):
    """Only values that exist in the menus are used; anything else is ignored."""
    chosen = {}
    for name in FILTERS:
        raw = (args.get(name) or "").strip()
        chosen[name] = next((value for value, _ in choices[name] if str(value) == raw), "")
    return chosen


def apply_filters(items, chosen):
    def keep(item):
        for name in ("country", "university", "program", "scholarship"):
            if chosen.get(name) and getattr(getattr(item, name), "id", None) != chosen[name]:
                return False
        return ((not chosen.get("intake") or item.intake == chosen["intake"])
                and (not chosen.get("type") or item.category == chosen["type"])
                and (not chosen.get("status") or item.status == chosen["status"]))
    return [i for i in items if keep(i)]


def counts(items):
    result = {key: 0 for key in STATUSES}
    for item in items:
        result[item.status] += 1
    return result


def areas(items):
    """[{key, label, icon, open, next}] for the overview: open dates per area, and the next one from today on."""
    out = []
    for key, (label, icon, categories) in AREAS.items():
        rows = [i for i in items if i.category in categories and i.status in OPEN]
        out.append({"key": key, "label": label, "icon": icon, "open": len(rows),
                    "next": next((i for i in rows if i.days_left >= 0), None)})
    return out


def in_area(items, key):
    return [i for i in items if i.category in AREAS[key][2]] if key else items


def horizon(items, weeks=12, today=None):
    """[{start, end, items}] for the coming weeks (Monday first, this week included), open dates only."""
    today = today or local_today()
    monday = today - timedelta(days=today.weekday())
    out = [{"start": monday + timedelta(weeks=n), "end": monday + timedelta(weeks=n, days=6), "items": []}
           for n in range(weeks)]
    for item in items:
        n = (item.date - monday).days // 7
        if item.status in OPEN and item.status != "overdue" and 0 <= n < weeks:
            out[n]["items"].append(item)
    return out


def grouped(items):
    """[(status, label, items)] in display order; finished and passed dates show the most recent first."""
    groups = []
    for key, label in STATUSES.items():
        rows = [i for i in items if i.status == key]
        if rows:
            groups.append((key, label, rows if key in OPEN else rows[::-1]))
    return groups


# ---------------------------------------------------------------------------------------------
# Calendar
# ---------------------------------------------------------------------------------------------
FIRST_YEAR, LAST_YEAR = 2000, 2100


def parse_day(text):
    """"2027-01-15" or "2027-01" -> date, or None for anything invalid or out of range."""
    text = (text or "").strip()
    try:
        day = date.fromisoformat(text + "-01" if len(text) == 7 else text)
    except ValueError:
        return None
    return day if FIRST_YEAR <= day.year <= LAST_YEAR else None


def calendar_data(items, view="month", day=None, today=None):
    """Weeks of days (Monday first) with their items, plus the neighbouring periods for navigation."""
    today = today or local_today()
    day = day or today
    if view == "week":
        start = day - timedelta(days=day.weekday())
        weeks = [[start + timedelta(days=n) for n in range(7)]]
        previous, following_, label = start - timedelta(days=7), start + timedelta(days=7), None
        first, last = weeks[0][0], weeks[0][-1]
        label = f"{first.day} {first:%b %Y} to {last.day} {last:%b %Y}"
    else:
        first = day.replace(day=1)
        last = (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        weeks = Calendar(firstweekday=0).monthdatescalendar(day.year, day.month)
        previous, following_, label = first - timedelta(days=1), last + timedelta(days=1), f"{first:%B %Y}"
    by_day = {}
    for item in items:
        by_day.setdefault(item.date, []).append(item)
    return {"view": view, "label": label, "day": day, "first": first, "last": last,
            "previous": previous if previous.year >= FIRST_YEAR else None,
            "next": following_ if following_.year <= LAST_YEAR else None,
            "weeks": [[{"date": d, "in_period": first <= d <= last, "is_today": d == today, "items": by_day.get(d, [])}
                       for d in week] for week in weeks],
            "items": [i for i in items if first <= i.date <= last]}


def dashboard_summary(student, limit=5):
    """The Deadline Center card on the student dashboard."""
    items = student_items(student)
    open_items = [i for i in items if i.status in OPEN]
    return {"counts": counts(items), "items": open_items[:limit], "open": len(open_items), "total": len(items)}
