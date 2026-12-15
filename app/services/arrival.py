"""Arrival & Student Life: what is recorded for a destination, and the student's own plan.

Rules that keep the information honest
* A guide record is shown only to students it fits. A narrower record (city, university, airport, nationality or visa
  category) is never shown to anybody else, and the page says when such records exist for other students.
* Every record keeps its trust state, exactly as in the Visa Center. The text of an outdated record is not shown.
* A phone number is shown only while an administrator's verification of its source is valid. Until then the page links
  to the official source and says why there is no number.
* Country, university, visa and budget information is read from where it already lives. Nothing is copied.
* Progress counts the student's own ticks. What is recorded elsewhere (a booked flight, an approved visa) appears as a
  hint and never ticks anything.
"""
from collections import Counter
from dataclasses import dataclass, field
from datetime import timedelta

from flask import url_for
from sqlalchemy import or_
from sqlalchemy.orm import joinedload

from app.arrival_content import ADVICE
from app.extensions import db
from app.models import (Application, ApplicationStatus, ArrivalAirport, ArrivalChecklist, ArrivalChecklistItem,
                        ArrivalFlight, ArrivalGuide, ArrivalPlan, ArrivalStay, ArrivalTask,
                        Country, Program, University, VisaStatus, utcnow)
from app.models.arrival import GUIDE_SECTIONS, GUIDE_TOPICS
from app.models.deadline import DeadlineStatus
from app.services import budget as budget_service, deadlines as deadline_service, exchange, visa as visa_service
from app.services.audit import log_action

MAX_TASKS, MAX_STAYS, MAX_FLIGHTS, MAX_LINKS, MAX_CONTACTS = 60, 20, 10, 60, 20
PLANNER_LISTS = (ArrivalChecklist.ARRIVAL, ArrivalChecklist.SETUP, ArrivalChecklist.MONTH)
# key, heading, first and last day after arrival, and the day used when a student puts a task into the period.
PERIODS = (("early", "Before you arrive", None, -1, None), ("day1", "First 24 hours", 0, 1, 0),
           ("week1", "First week", 2, 7, 4), ("week2", "Second week", 8, 14, 11),
           ("weeks34", "Third and fourth weeks", 15, 30, 22), ("later", "After the first month", 31, None, None),
           ("open", "Other tasks", None, None, None))
PERIOD_LABELS = {key: label for key, label, *_ in PERIODS}
PERIOD_DAYS = {key: day for key, _, _, _, day in PERIODS if day is not None}

# Where each topic also finds information that is already recorded elsewhere.
COUNTRY_TOPICS = {"accommodation": ("accommodation",), "health": ("healthcare",), "daily": ("student_life",),
                  "work": ("work",)}
UNIVERSITY_TOPICS = {"accommodation": ("accommodation",), "health": ("student_services",), "community": ("student_life",),
                     "official": ("international",), "transport": ("campus",)}
VISA_SECTIONS = {"official": "after", "health": "insurance"}


class ArrivalError(ValueError):
    """A user-facing reason why a change was refused."""


# ---------------------------------------------------------------------------------------------
# Who the information is for
# ---------------------------------------------------------------------------------------------
@dataclass
class Context:
    """The selection that decides which records fit. The admin preview builds one without any student."""
    country: object
    university: object = None
    airport: object = None
    city: str = None
    nationality: object = None
    visa_category: object = None
    level: str = None
    student: object = None

    @property
    def place(self):
        return f"{self.city}, {self.country.name}" if self.city else self.country.name

    def fits(self, record):
        return self.fits_place(record) and self.fits_person(record)

    def fits_place(self, record):
        return ((not record.city or (self.city or "").casefold() == record.city.casefold())
                and (record.university_id is None or (self.university and self.university.id == record.university_id))
                and (record.airport_id is None or (self.airport and self.airport.id == record.airport_id)))

    def fits_person(self, record):
        return ((record.nationality_id is None or (self.nationality and self.nationality.id == record.nationality_id))
                and (record.visa_category_id is None
                     or (self.visa_category and self.visa_category.id == record.visa_category_id)))


def visa_case_of(student, country_id):
    """The student's visa application for a destination: the open or approved one before a closed one."""
    cases = [c for c in visa_service.cases_of(student) if c.country_id == country_id]
    useful = [c for c in cases if c.status not in (VisaStatus.REJECTED, VisaStatus.WITHDRAWN)]
    return next(iter(useful or cases), None)


def context_for(student, country, university=None, airport=None, city=None, case=None):
    case = case or visa_case_of(student, country.id)
    profile = student.student_profile
    return Context(country, university, airport, city, student=student,
                   nationality=case.nationality if case else visa_service.profile_nationality(profile),
                   visa_category=case.category if case else None, level=case.study_level if case else None)


def context_of(plan):
    return context_for(plan.student, plan.country, plan.university, plan.airport, plan.city)


# ---------------------------------------------------------------------------------------------
# Guide
# ---------------------------------------------------------------------------------------------
@dataclass
class Section:
    key: str
    label: str
    records: list = field(default_factory=list)


@dataclass
class Topic:
    key: str
    title: str
    icon: str
    sections: list = field(default_factory=list)        # [Section] that have records
    missing: list = field(default_factory=list)         # headings without any record
    related: list = field(default_factory=list)         # [(heading, record, page url)] kept elsewhere in Globify
    visa_rules: list = field(default_factory=list)      # [VisaRule]
    links: list = field(default_factory=list)           # [(label, url)]
    advice: tuple = ()
    others: int = 0                                     # records for another nationality or visa type

    def section(self, key):
        return next((s.records for s in self.sections if s.key == key), [])

    @property
    def records(self):
        return [r for s in self.sections for r in s.records]

    @property
    def is_empty(self):
        return not (self.sections or self.related or self.visa_rules)


def shows_phone(record):
    return bool(record.phone) and record.is_verified and not record.is_outdated


def _records(country, topic=None):
    query = ArrivalGuide.query.filter(ArrivalGuide.country_id == country.id,
                                      ArrivalGuide.record_status != DeadlineStatus.INACTIVE)
    if topic:
        query = query.filter(ArrivalGuide.section.startswith(topic + ".", autoescape=True))
    return query.options(joinedload(ArrivalGuide.country), joinedload(ArrivalGuide.university),
                         joinedload(ArrivalGuide.airport), joinedload(ArrivalGuide.nationality),
                         joinedload(ArrivalGuide.visa_category)).order_by(ArrivalGuide.sort_order, ArrivalGuide.id).all()


def _unique_links(rows):
    seen, unique = set(), []
    for label, url in rows:
        if url and url.rstrip("/") not in seen:
            seen.add(url.rstrip("/"))
            unique.append((label, url))
    return unique


def _related(key, ctx):
    """Information on the same subject from Country and University Intelligence. Demo text is left out."""
    rows = []
    for owner, wanted, page in ((ctx.country, COUNTRY_TOPICS, "main.country"),
                                (ctx.university, UNIVERSITY_TOPICS, "universities.detail")):
        for topic in wanted.get(key, ()) if owner is not None else ():
            info = next((i for i in owner.info if i.topic == topic and not i.is_demo), None)
            if info is not None:
                url = url_for(page, slug=owner.slug) if owner is ctx.country else url_for(page, university_id=owner.id)
                rows.append((f"{owner.name}: {info.topic_label}", info, url))
    return rows


def _visa_rules(key, ctx, known_urls):
    """Recorded statements of the Visa Center that belong to this topic, unless the guide quotes the same page."""
    section = VISA_SECTIONS.get(key)
    if section is None or ctx.nationality is None:
        return []
    guide = visa_service.guide(ctx.country, ctx.nationality, ctx.visa_category, ctx.level)
    return [r for r in guide.section(section) if r.official_url not in known_urls] if guide.is_ready else []


def topic_page(key, ctx):
    """Everything recorded about one topic for one selection."""
    title, icon, sections = GUIDE_TOPICS[key]
    topic = Topic(key, title, icon, advice=ADVICE.get(key, ()))
    found = {}
    for record in _records(ctx.country, key):
        if ctx.fits(record):
            found.setdefault(record.section, []).append(record)
        elif ctx.fits_place(record):
            topic.others += 1
    for name, label in sections.items():
        rows = found.get(f"{key}.{name}")
        if rows:
            topic.sections.append(Section(name, label, rows))
        else:
            topic.missing.append(label)
    if found.get("emergency.general"):                  # one number reaches all three: they are not missing
        topic.missing = [label for label in topic.missing if label not in
                         {sections[name] for name in ("police", "ambulance", "fire")}]
    topic.related = _related(key, ctx)
    topic.visa_rules = _visa_rules(key, ctx, {r.official_url for r in topic.records})
    links = []
    if key == "airport" and ctx.airport is not None and ctx.airport.official_url:
        links.append((ctx.airport.name, ctx.airport.official_url))
    if ctx.university is not None and ctx.university.website_url:
        links.append((ctx.university.name, ctx.university.website_url))
    if key in ("official", "work"):
        links += ctx.country.links_in(*visa_service.OFFICIAL_LINK_CATEGORIES)
    topic.links = _unique_links(links)
    return topic


def airports_of(country):
    return (ArrivalAirport.query.filter(ArrivalAirport.country_id == country.id,
                                        ArrivalAirport.record_status != DeadlineStatus.INACTIVE)
            .order_by(ArrivalAirport.name).all())


def nearby_airports(country, city):
    """Recorded airports that serve the city, or none. Never the nearest guess."""
    wanted = (city or "").casefold()
    return [a for a in airports_of(country) if wanted and wanted in {c.casefold() for c in a.city_list}]


def coverage():
    """{country id: {topic: records}} and the countries that have any, for the administrators' overview."""
    counts = {}
    for country_id, section in db.session.query(ArrivalGuide.country_id, ArrivalGuide.section).filter(
            ArrivalGuide.record_status == DeadlineStatus.ACTIVE):
        counts.setdefault(country_id, Counter())[section.split(".")[0]] += 1
    countries = Country.query.filter(Country.id.in_(counts)).order_by(Country.name).all() if counts else []
    return counts, countries


# ---------------------------------------------------------------------------------------------
# Plans
# ---------------------------------------------------------------------------------------------
def plans_of(student):
    """The plan with the next arrival first, then plans without a date, then past ones."""
    rows = ArrivalPlan.query.filter_by(student_id=student.id).options(
        joinedload(ArrivalPlan.country), joinedload(ArrivalPlan.university), joinedload(ArrivalPlan.airport)).all()
    month_ago = deadline_service.local_today() - timedelta(days=31)

    def order(plan):
        day = plan.expected_on
        if day is None:
            return 1, 0, -plan.id
        return (0, day.toordinal(), plan.id) if day >= month_ago else (2, -day.toordinal(), plan.id)
    return sorted(rows, key=order)


def suggestions(student):
    """[(country, university or None, why)]: accepted applications first, then visa applications. No plan exists yet."""
    taken = {p.country_id for p in ArrivalPlan.query.filter_by(student_id=student.id)}
    rows = []
    accepted = (Application.query.filter_by(student_id=student.id, status=ApplicationStatus.ACCEPTED)
                .options(joinedload(Application.program).joinedload(Program.university).joinedload(University.country))
                .order_by(Application.id).all())
    for app in accepted:
        university = app.program.university
        if university.country_id not in taken and all(university is not u for _, u, _ in rows):
            rows.append((university.country, university, "You marked this application as accepted"))
    listed = taken | {c.id for c, _, _ in rows}
    for case in visa_service.cases_of(student):
        if case.country_id not in listed and case.status not in (VisaStatus.REJECTED, VisaStatus.WITHDRAWN):
            listed.add(case.country_id)
            rows.append((case.country, None, "You track a visa application for it"))
    return rows


def _check_details(country, university, airport):
    if university is not None and university.country_id != country.id:
        raise ArrivalError(f"Choose a university in {country.name_in_sentence}.")
    if airport is not None and airport.country_id != country.id:
        raise ArrivalError(f"Choose an airport in {country.name_in_sentence}.")


def create_plan(student, country, university=None, arrival_date=None):
    """The caller commits. One plan per destination."""
    _check_details(country, university, None)
    if ArrivalPlan.query.filter_by(student_id=student.id, country_id=country.id).first():
        raise ArrivalError(f"You already have an arrival plan for {country.name_in_sentence}.")
    city = university.city if university else None
    nearby = nearby_airports(country, city)
    plan = ArrivalPlan(student_id=student.id, country=country, university=university, city=city,
                       arrival_date=arrival_date, airport=nearby[0] if len(nearby) == 1 else None)
    db.session.add(plan)
    db.session.flush()
    log_action("arrival_plan.create", "arrival_plan", plan.id, user=student)      # no content: admins can read the log
    return plan


def update_plan(plan, university, airport, city, arrival_date, arrival_time, notes):
    _check_details(plan.country, university, airport)
    plan.university, plan.airport = university, airport
    plan.city = " ".join((city or "").split()) or (university.city if university else None)
    plan.arrival_date, plan.arrival_time = arrival_date, arrival_time
    plan.notes = (notes or "").strip() or None


def delete_plan(plan, student):
    log_action("arrival_plan.delete", "arrival_plan", plan.id, user=student)
    db.session.delete(plan)


def add_row(rows, limit, what, record):
    """Append a flight, stay, link or contact, within a limit that keeps pages and the database sane."""
    if len(rows) >= limit:
        raise ArrivalError(f"You can save up to {limit} {what}.")
    rows.append(record)
    return record


def accommodation_status(plan):
    """(key, label, tone) derived from the saved options: the furthest one counts."""
    for key in (ArrivalStay.CONFIRMED, ArrivalStay.OFFERED, ArrivalStay.APPLIED, ArrivalStay.CONTACTED,
                ArrivalStay.RESEARCHING):
        if any(s.status == key for s in plan.stays):
            return key, ArrivalStay.STATUSES[key], ArrivalStay.TONES[key]
    return None, "No option saved", "warning"


def days_until(plan, today=None):
    day = plan.expected_on
    return (day - (today or deadline_service.local_today())).days if day else None


def warnings(plan, case=None):
    """Conflicts between dates the student recorded themself."""
    rows, arrival = [], plan.expected_on
    if arrival and case is not None and case.arrival_deadline and arrival > case.arrival_deadline:
        rows.append(f"You arrive after {case.arrival_deadline:%d %b %Y}, the university arrival deadline you recorded in "
                    "the Visa Center.")
    flight = plan.last_flight
    if flight and plan.arrival_date and plan.arrival_date != flight.arrives_on:
        rows.append(f"Your last flight lands on {flight.arrives_on:%d %b %Y}, but your plan says "
                    f"{plan.arrival_date:%d %b %Y}. The flight date is used.")
    confirmed = [s for s in plan.stays if s.status == ArrivalStay.CONFIRMED and s.move_in]
    if arrival and confirmed and min(s.move_in for s in confirmed) > arrival:
        rows.append(f"Your confirmed accommodation starts on {min(s.move_in for s in confirmed):%d %b %Y}, after you "
                    "arrive. You may need somewhere temporary until then.")
    return rows


# ---------------------------------------------------------------------------------------------
# Checklists and the first 30 days
# ---------------------------------------------------------------------------------------------
@dataclass
class Entry:
    """One task: a suggestion and/or the student's own row."""
    plan: object
    item: object = None
    row: object = None
    hint: str = None

    @property
    def key(self):
        return f"item-{self.item.id}" if self.item else f"task-{self.row.id}"

    @property
    def title(self):
        return self.item.title if self.item else self.row.title

    @property
    def detail(self):
        return self.item.detail if self.item else None

    @property
    def checklist(self):
        return self.item.checklist if self.item else self.row.checklist

    @property
    def group(self):
        return self.item.group if self.item else self.row.group

    @property
    def link_to(self):
        return self.item.link_to if self.item else None

    @property
    def is_personal(self):
        return self.item is None

    @property
    def is_sourced(self):
        """A task for one destination, with an official source to show."""
        return self.item is not None and self.item.country_id is not None

    @property
    def is_done(self):
        return bool(self.row and self.row.is_done)

    @property
    def is_hidden(self):
        return bool(self.row and self.row.is_hidden)

    @property
    def notes(self):
        return self.row.notes if self.row else None

    @property
    def own_date(self):
        return self.row.due_date if self.row else None

    @property
    def day_offset(self):
        if self.row is not None and self.row.day_offset is not None:
            return self.row.day_offset
        return self.item.day_offset if self.item else None

    @property
    def due(self):
        """The student's own date, else arrival plus the suggested day. A suggestion for before the journey is never
        earlier than the day the plan was made, so a late start does not begin with missed dates."""
        if self.own_date:
            return self.own_date
        arrival = self.plan.expected_on
        if arrival is None or self.day_offset is None:
            return None
        day = arrival + timedelta(days=self.day_offset)
        if self.day_offset < 0:
            started = self.plan.created_at.date()
            day = max(day, min(started, arrival))
        return day

    @property
    def days_left(self):
        return (self.due - deadline_service.local_today()).days if self.due else None

    @property
    def is_late(self):
        return not self.is_done and self.due is not None and self.days_left < 0

    @property
    def period(self):
        arrival = self.plan.expected_on
        day = (self.due - arrival).days if self.due and arrival else (None if self.own_date else self.day_offset)
        if day is None:
            return "open"
        for key, _, first, last, _ in PERIODS[:-1]:
            if (first is None or day >= first) and (last is None or day <= last):
                return key
        return "open"


def _items_for(country):
    return (ArrivalChecklistItem.query.filter(
        ArrivalChecklistItem.record_status == DeadlineStatus.ACTIVE,
        or_(ArrivalChecklistItem.country_id.is_(None), ArrivalChecklistItem.country_id == country.id))
        .order_by(ArrivalChecklistItem.sort_order, ArrivalChecklistItem.id).all())


def hints(plan, case=None):
    """What the student already recorded elsewhere, by the page a task links to."""
    found = {}
    case = case or visa_case_of(plan.student, plan.country_id)
    if case is not None:
        found["visa"] = f"Visa Center: {case.status_label.lower()}"
    booked = sum(f.status == ArrivalFlight.BOOKED for f in plan.flights)
    if plan.flights:
        found["flights"] = f"{len(plan.flights)} flight{'' if len(plan.flights) == 1 else 's'} saved, {booked} booked"
    if plan.stays:
        found["stays"] = f"Accommodation: {accommodation_status(plan)[1].lower()}"
    if plan.contacts:
        found["contacts"] = f"{len(plan.contacts)} contact{'' if len(plan.contacts) == 1 else 's'} saved"
    return found


def entries_of(plan, case=None):
    """Every task of the plan, hidden ones included."""
    rows = {t.item_id: t for t in plan.tasks if t.item_id}
    recorded = hints(plan, case)
    entries = [Entry(plan, item, rows.pop(item.id, None), recorded.get(item.link_to)) for item in _items_for(plan.country)]
    entries += [Entry(plan, None, t) for t in plan.tasks if t.item_id is None]
    # The suggestion was withdrawn. Keep what the student did with it; drop what they never really used.
    return entries + [Entry(plan, None, t) for t in rows.values() if not t.is_hidden]


@dataclass
class Progress:
    total: int
    done: int

    @property
    def percent(self):
        return round(100 * self.done / self.total) if self.total else 0

    @property
    def left(self):
        return self.total - self.done


def progress(entries, *lists):
    counted = [e for e in entries if not e.is_hidden and (not lists or e.checklist in lists)]
    return Progress(len(counted), sum(e.is_done for e in counted))


def by_due(entries):
    """Open before done, then by date. Tasks without a date keep their order at the end."""
    return sorted(entries, key=lambda e: (e.is_done, e.due is None, e.due.toordinal() if e.due else 0))


def upcoming(entries, limit=6):
    """The next open tasks. Before arrival these are the preparation tasks, because their dates come first."""
    return by_due([e for e in entries if not e.is_done and not e.is_hidden])[:limit]


def planner(entries):
    """[(period key, heading, [Entry], Progress)] of the first 30 days. Empty periods at the edges are left out."""
    rows = [e for e in entries if e.checklist in PLANNER_LISTS and not e.is_hidden]
    result = []
    for key, label, *_ in PERIODS:
        part = [e for e in rows if e.period == key]
        if part or key in PERIOD_DAYS:
            result.append((key, label, by_due(part), progress(part)))
    return result


def entry_of(plan, key):
    return next((e for e in entries_of(plan) if e.key == key), None)


def _row_of(entry):
    if entry.row is None:
        item = entry.item
        entry.row = ArrivalTask(item_id=item.id, checklist=item.checklist, group=item.group, title=item.title,
                                is_done=False, is_hidden=False)
        entry.plan.tasks.append(entry.row)
    return entry.row


def set_done(entry, done):
    """Tick, or take a tick back. Notes and dates stay as they are."""
    row = _row_of(entry)
    if row.is_done != done:
        row.is_done, row.done_at = done, utcnow() if done else None
    return row


def set_hidden(entry, hidden):
    if entry.is_personal:
        raise ArrivalError("Delete your own tasks instead of hiding them.")
    row = _row_of(entry)
    row.is_hidden = hidden
    return row


def edit_task(entry, notes=None, due_date=None, period=None):
    """Notes and the student's own date. `period` moves a planner task when there is no date to count from."""
    if period and period not in PERIOD_DAYS:
        raise ArrivalError("Choose one of the listed periods.")
    row = _row_of(entry)
    row.notes, row.due_date = (notes or "").strip() or None, due_date
    if period and entry.checklist in PLANNER_LISTS and period != entry.period:
        row.day_offset, row.due_date = PERIOD_DAYS[period], None
    return row


def add_task(plan, title, checklist, group=None, due_date=None, notes=None, period=None):
    title = " ".join(title.split())[:160]
    if checklist not in ArrivalChecklist.LISTS:
        raise ArrivalError("Choose one of the listed checklists.")
    if period and period not in PERIOD_DAYS:
        raise ArrivalError("Choose one of the listed periods.")
    if sum(t.item_id is None for t in plan.tasks) >= MAX_TASKS:
        raise ArrivalError(f"You can add up to {MAX_TASKS} tasks of your own.")
    if any(e.title.casefold() == title.casefold() and e.checklist == checklist and not e.is_hidden
           for e in entries_of(plan)):
        raise ArrivalError("This task is already on the list.")
    if checklist == ArrivalChecklist.BEFORE:
        group, period = group if group in ArrivalChecklist.GROUPS else "personal", None
    else:
        group = None
    task = ArrivalTask(title=title, checklist=checklist, group=group, due_date=due_date, is_done=False, is_hidden=False,
                       day_offset=PERIOD_DAYS[period] if period and not due_date else None,
                       notes=(notes or "").strip() or None)
    plan.tasks.append(task)
    return task


# ---------------------------------------------------------------------------------------------
# Money: estimates come from the Cost & Budget Planner, never from here
# ---------------------------------------------------------------------------------------------
@dataclass
class Money:
    estimate: float = None
    currency: str = None
    source: str = None
    url: str = None
    verified: bool = None             # None = the student's own figures
    plan: object = None               # their budget plan for the destination


def money_for(country, student=None):
    finance = visa_service.living_estimate(country, student)
    plan = next((p for p in budget_service.plans_of(student.id) if p.country_id == country.id), None) if student else None
    return Money(finance.estimate, finance.estimate_currency, finance.estimate_source, finance.estimate_url,
                 finance.estimate_verified, plan)


def share_of_budget(stay, money):
    """The option's monthly cost as a percentage of the estimated monthly living costs, or None."""
    if stay.monthly_cost is None or not stay.currency or not money.estimate:
        return None
    cost = stay.monthly_cost
    if stay.currency != money.currency:
        cost = exchange.latest().convert(cost, stay.currency, money.currency)
    return round(100 * cost / money.estimate) if cost is not None else None


# ---------------------------------------------------------------------------------------------
# Emergency center
# ---------------------------------------------------------------------------------------------
NUMBER_SECTIONS = ("general", "police", "ambulance", "fire", "medical")


def emergency_numbers(topic):
    """[(heading, [records])] for the services people call first."""
    return [(section.label, section.records) for section in topic.sections if section.key in NUMBER_SECTIONS]


# ---------------------------------------------------------------------------------------------
# Student dashboard
# ---------------------------------------------------------------------------------------------
def dashboard_summary(student):
    """The Arrival card on the student dashboard, or None when there is no plan."""
    plans = plans_of(student)
    if not plans:
        return None
    plan = plans[0]
    entries = entries_of(plan)
    return {"plan": plan, "progress": progress(entries), "days": days_until(plan), "next": upcoming(entries, 3),
            "accommodation": accommodation_status(plan), "others": len(plans) - 1}


